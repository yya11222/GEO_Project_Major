"""
GEO System - Dataset Builder (data pipeline), version 2
-------------------------------------------------------------
Builds the labeled dataset that the XGBoost / Random Forest models train on.

How the labels are made (simulated generative engine, reproducible):
  1. data/seed.csv lists, for each query, a pool of candidate pages.
  2. Every page is fetched + analysed once (cached on disk, with retries).
  3. For each query, Gemini gets the query plus the pool as numbered sources and
     must write a SHORT answer citing only the few most useful sources
     (about 40% of the pool), like a real answer engine with limited citation slots.
     This is repeated several times with the source order shuffled, because LLM
     output is non-deterministic and source order creates position bias.
  4. cited_rate = share of runs citing the page; cited = 1 if cited_rate >= threshold.
  5. Every successful Gemini run is saved to data/labels_cache.json immediately, so
     the script is RESUMABLE: if the free daily quota runs out, rerun it tomorrow
     and it continues where it stopped without repeating any calls.

Outputs: PostgreSQL tables (if DATABASE_URL is set), data/dataset.csv,
         data/quality_report.json, data/failures.csv

Usage:
    python build_dataset.py --seed data/seed.csv --runs 3
"""

import argparse
import csv
import hashlib
import json
import os
import random
import re
import sqlite3
import time
from collections import Counter
from datetime import datetime, timezone

from content_collector import analyze_url
from nlp_features import semantic_relevance_score, entity_density, get_spacy
from geo_score import credibility_score
import db

FEATURE_COLUMNS = [
    "structure_score", "readability_flesch", "semantic_relevance", "credibility",
    "ad_density_percent", "word_count", "has_author", "has_meta_description",
    "has_structured_data", "image_alt_coverage_percent",
    "entity_density", "factual_density", "external_links", "authoritative_links",
]
MIN_WORDS = 100            # pages shorter than this are treated as unusable
MIN_POOL = 4               # a query needs at least this many usable pages
SNIPPET_CHARS = 1500       # how much of each page the "engine" gets to see
CACHE_VERSION = "v4"       # bump when page extraction logic changes
PROMPT_VERSION = "v2-limited-citations"
DEFAULT_MODEL = "gemini-3.6-flash"


class QuotaExceeded(Exception):
    pass


# ---------- small json helpers ----------

def load_json(path, default):
    if os.path.exists(path):
        # utf-8-sig tolerates a BOM if the file was written by Windows PowerShell.
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    return default


def save_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, path)


# ---------- 1. seed + fetching (cache, retries, failure cache) ----------

def load_seed(path):
    pools = {}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            q, u = row["query"].strip(), row["url"].strip()
            if q and u:
                pools.setdefault(q, [])
                if u not in pools[q]:
                    pools[q].append(u)
    return pools


def cache_path(cache_dir, url):
    key = hashlib.sha1(f"{CACHE_VERSION}:{url}".encode()).hexdigest()
    return os.path.join(cache_dir, key + ".json")


def fetch_page(url, cache_dir, retries=3, delay=1.0):
    """Returns (page_dict, None) on success or (None, error_message)."""
    path = cache_path(cache_dir, url)
    if os.path.exists(path):
        return load_json(path, None), None

    last_error = ""
    for attempt in range(1, retries + 1):
        try:
            result = analyze_url(url, "")
            page = {
                "url": url,
                "content": result["content"],
                "features": result["geo_features"],
                "text": result["full_text"][:20000],
                "entity_density": entity_density(result["full_text"]),
                "fetched_at": datetime.now(timezone.utc).isoformat(),
            }
            save_json(path, page)
            time.sleep(delay)
            return page, None
        except Exception as e:
            last_error = f"{type(e).__name__}: {e}"
            time.sleep(delay * attempt * 2)
    return None, last_error


def classify_error(err):
    m = re.search(r"(\d{3}) (?:Client|Server) Error", err)
    if m:
        return f"HTTP {m.group(1)}"
    for key in ("Timeout", "SSLError", "ConnectionError", "TooManyRedirects", "InvalidURL"):
        if key in err:
            return key
    return err.split(":")[0][:40]


# ---------- 2. labelling with the simulated engine ----------

def cite_limit_for(pool_size):
    return max(2, round(0.4 * pool_size))


def build_label_prompt(query, ordered_pages, limit):
    sources = "\n\n".join(
        f"[{i}] {p['content']['title']}\n{p['text'][:SNIPPET_CHARS]}"
        for i, p in enumerate(ordered_pages, start=1)
    )
    return (
        "You are an answer engine. Answer the question in about 100 words using ONLY the "
        "numbered sources below. Cite with square brackets like [1] or [2]. "
        f"You may cite AT MOST {limit} different sources: choose only the ones that "
        "answer the question best, and ignore the rest.\n\n"
        f"Question: {query}\n\nSources:\n{sources}\n\nAnswer:"
    )


def ask_gemini(prompt, model=DEFAULT_MODEL):
    import google.generativeai as genai
    from dotenv import load_dotenv
    load_dotenv()
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY not found in .env")
    genai.configure(api_key=key)
    for attempt in range(3):
        try:
            return genai.GenerativeModel(model).generate_content(prompt).text
        except Exception as e:
            msg = str(e)
            is_limit = ("429" in msg or "quota" in msg.lower()
                        or "ResourceExhausted" in type(e).__name__)
            if not is_limit:
                raise
            if "per day" in msg.lower() or "perday" in msg.lower():
                raise QuotaExceeded(msg.splitlines()[0][:200])      # daily limit: stop the run
            print("   (per-minute limit reached, waiting 65 seconds, then retrying)")
            time.sleep(65)                                           # per-minute limit: wait
    raise QuotaExceeded("rate limit kept failing after 3 retries")


def pool_signature(urls, limit):
    # The model name is recorded per run instead of in the signature, so a
    # partially labelled query can be finished by a fallback model when one
    # model's daily quota runs out (completed runs are never discarded).
    raw = PROMPT_VERSION + str(limit) + "|".join(sorted(urls))
    return hashlib.sha1(raw.encode()).hexdigest()[:12]


def label_pool(query, pages, runs, call_delay, seed, model, label_cache, cache_file):
    """
    Returns (counts, completed_runs, models_used). Completed runs are read from the
    cache when available; only missing runs call Gemini. Raises QuotaExceeded if
    the daily limit is hit (progress so far is already saved).
    """
    urls = [p["url"] for p in pages]
    limit = cite_limit_for(len(pages))
    sig = pool_signature(urls, limit)

    entry = label_cache.get(query)
    if not entry or entry.get("signature") != sig:
        entry = {"signature": sig, "runs": [], "run_models": []}   # pool or prompt changed: start over
        label_cache[query] = entry

    run_models = entry.setdefault("run_models", [])
    for i in range(len(entry["runs"]), runs):
        rng = random.Random(f"{seed}-{query}-{i}")
        order = pages[:]
        rng.shuffle(order)                            # removes position bias
        try:
            answer = ask_gemini(build_label_prompt(query, order, limit), model)
        except QuotaExceeded:
            raise
        except Exception as e:
            print(f"   ! Gemini call failed: {str(e)[:150]}")
            continue
        cited_idx = {int(n) for n in re.findall(r"\[(\d+)\]", answer)}
        entry["runs"].append([order[j - 1]["url"] for j in sorted(cited_idx) if 1 <= j <= len(order)])
        run_models.append(model)
        save_json(cache_file, label_cache)            # save after EVERY successful call
        time.sleep(call_delay)

    counts = {u: sum(1 for run in entry["runs"][:runs] if u in run) for u in urls}
    return counts, min(len(entry["runs"]), runs), sorted(set(run_models[:runs]))


# ---------- 3. assemble rows, quality checks, write outputs ----------

def make_row(query, page, cited_runs, runs, threshold):
    f, c = page["features"], page["content"]
    rate = round(cited_runs / runs, 3)
    return {
        "query": query,
        "url": page["url"],
        "structure_score": f["structure_score"],
        "readability_flesch": f["readability_flesch"],
        "semantic_relevance": semantic_relevance_score(page["text"], query),
        "credibility": credibility_score(f),
        "ad_density_percent": f["ad_density_percent"],
        "word_count": f["word_count"],
        "has_author": int(bool(f["has_author_byline"])),
        "has_meta_description": int(bool(f["has_meta_description"])),
        "has_structured_data": int(bool(c["has_structured_data"])),
        "image_alt_coverage_percent": f["image_alt_coverage_percent"],
        "entity_density": page["entity_density"],
        "factual_density": c["factual_density"],
        "external_links": c["external_links"],
        "authoritative_links": c["authoritative_links"],
        "runs": runs,
        "cited_runs": cited_runs,
        "cited_rate": rate,
        "cited": int(rate >= threshold),
    }


def quality_report(rows, failure_summary, skipped_short, skipped_pools):
    n = len(rows)
    missing = {c: sum(1 for r in rows if r.get(c) in (None, "")) for c in FEATURE_COLUMNS}
    pos = sum(1 for r in rows if r["cited"] == 1)
    seen, dupes = set(), 0
    for r in rows:
        key = (r["query"], r["url"])
        dupes += key in seen
        seen.add(key)
    warnings = []
    if n and not 0.2 <= pos / n <= 0.8:
        warnings.append("labels are imbalanced; check the label rule or add more varied pages")
    if n < 100:
        warnings.append("fewer than 100 rows; too small to train reliably")
    return {
        "scope": "all rows currently in the database (counts marked 'this_run' are from the latest run only)",
        "rows": n,
        "queries": len({r["query"] for r in rows}),
        "unique_pages": len({r["url"] for r in rows}),
        "duplicate_rows": dupes,
        "missing_values_per_feature": missing,
        "label_cited_1": pos,
        "label_cited_0": n - pos,
        "label_balance_cited_share": round(pos / n, 3) if n else None,
        "fetch_failures_this_run": failure_summary,
        "pages_skipped_too_short_this_run": skipped_short,
        "queries_not_labelled_this_run": skipped_pools,
        "warnings": warnings,
    }


def write_outputs(rows, pages, out_dir):
    """Fallback when no PostgreSQL is configured: CSV + SQLite."""
    cols = ["query", "url"] + FEATURE_COLUMNS + ["runs", "cited_runs", "cited_rate", "cited"]
    with open(os.path.join(out_dir, "dataset.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)

    sq = sqlite3.connect(os.path.join(out_dir, "geo.db"))
    sq.execute("DROP TABLE IF EXISTS pages")
    sq.execute("DROP TABLE IF EXISTS samples")
    sq.execute("CREATE TABLE pages (url TEXT PRIMARY KEY, title TEXT, domain TEXT, "
               "word_count INTEGER, fetched_at TEXT)")
    sq.execute("CREATE TABLE samples (query TEXT, url TEXT REFERENCES pages(url), "
               + ", ".join(f"{c} REAL" for c in FEATURE_COLUMNS)
               + ", runs INTEGER, cited_runs INTEGER, cited_rate REAL, cited INTEGER, "
               "PRIMARY KEY (query, url))")
    for p in pages.values():
        sq.execute("INSERT INTO pages VALUES (?,?,?,?,?)",
                   (p["url"], p["content"]["title"], p["content"]["domain"],
                    p["content"]["word_count"], p["fetched_at"]))
    for r in rows:
        sq.execute(f"INSERT INTO samples VALUES ({','.join('?' * len(cols))})",
                   [r[c] for c in cols])
    sq.commit()
    sq.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", default="data/seed.csv")
    ap.add_argument("--out", default="data")
    ap.add_argument("--runs", type=int, default=3, help="Gemini runs per query")
    ap.add_argument("--model", default=DEFAULT_MODEL, help="Gemini model name")
    ap.add_argument("--threshold", type=float, default=0.5,
                    help="cited = 1 if cited_rate >= this value")
    ap.add_argument("--fetch-delay", type=float, default=1.0)
    ap.add_argument("--call-delay", type=float, default=13.0,
                    help="seconds between Gemini calls (13 keeps you under 5 requests/minute)")
    ap.add_argument("--random-seed", type=int, default=42)
    ap.add_argument("--retry-failed", action="store_true",
                    help="retry URLs that failed on an earlier run")
    args = ap.parse_args()

    try:
        get_spacy()
    except Exception:
        raise SystemExit("spaCy model missing. Run:  pip install spacy  and  "
                         "python -m spacy download en_core_web_sm   then try again.")

    os.makedirs(args.out, exist_ok=True)
    cache_dir = os.path.join(args.out, "cache")
    os.makedirs(cache_dir, exist_ok=True)
    label_file = os.path.join(args.out, "labels_cache.json")
    failed_file = os.path.join(args.out, "failed_urls.json")
    label_cache = load_json(label_file, {})
    failed_cache = {} if args.retry_failed else load_json(failed_file, {})

    pools = load_seed(args.seed)
    print(f"Seed: {len(pools)} queries, {sum(len(v) for v in pools.values())} query-page pairs")

    pages, failures, skipped_short = {}, {}, 0
    for q, urls in pools.items():
        for u in urls:
            if u in pages or u in failures:
                continue
            if u in failed_cache:
                failures[u] = failed_cache[u]
                continue
            page, err = fetch_page(u, cache_dir, delay=args.fetch_delay)
            if err:
                failures[u] = err
                failed_cache[u] = err
                print(f"  x failed: {u} ({err[:90]})")
            elif page["content"]["word_count"] < MIN_WORDS:
                skipped_short += 1
                print(f"  - skipped (too short): {u}")
            else:
                pages[u] = page
                print(f"  + fetched: {u}")
    save_json(failed_file, failed_cache)

    rows, skipped_pools, quota_hit = [], [], False
    for q, urls in pools.items():
        pool = [pages[u] for u in urls if u in pages]
        if len(pool) < MIN_POOL:
            print(f"Skipping (only {len(pool)} usable pages, need {MIN_POOL}): {q}")
            skipped_pools.append(q)
            continue
        cached_runs = len((label_cache.get(q) or {}).get("runs") or [])
        print(f"Labelling: {q} ({len(pool)} pages x {args.runs} runs, cites at most {cite_limit_for(len(pool))}"
              + (f", {cached_runs} run(s) cached)" if cached_runs else ")"))
        try:
            counts, done, models_used = label_pool(q, pool, args.runs, args.call_delay,
                                                   args.random_seed, args.model, label_cache, label_file)
        except QuotaExceeded as e:
            print(f"\n*** Gemini daily quota reached ({e}).")
            print("*** Progress is saved. Run the same command again later (or with --model "
                  "set to a model with a higher limit) and it will continue where it stopped.\n")
            quota_hit = True
            break
        if done < args.runs:
            print(f"   ! only {done}/{args.runs} runs succeeded; query skipped, rerun to finish it")
            skipped_pools.append(q)
            continue
        rows += [make_row(q, p, counts[p["url"]], args.runs, args.threshold) for p in pool]

    with open(os.path.join(args.out, "failures.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["url", "error"])
        w.writerows(failures.items())

    failure_summary = dict(Counter(classify_error(e) for e in failures.values()))

    conn = db.connect()
    if conn:
        db.init_schema(conn)
        if rows:
            db.save_all(conn, {r["url"]: pages[r["url"]] for r in rows}, rows)
        report_rows = db.export_dataset(conn, os.path.join(args.out, "dataset.csv"))
        conn.close()
        print(f"Saved to PostgreSQL; dataset view now has {len(report_rows)} rows")
    else:
        print("DATABASE_URL not set: writing CSV + SQLite fallback instead")
        write_outputs(rows, pages, args.out)
        report_rows = rows

    report = quality_report(report_rows, failure_summary, skipped_short, skipped_pools)
    usable_queries = sum(1 for urls in pools.values() if len([u for u in urls if u in pages]) >= MIN_POOL)
    completed = []
    for q, urls in pools.items():
        entry = label_cache.get(q) or {}
        if len(entry.get("runs") or []) >= args.runs:
            completed.append(q)
    report["usable_seed_queries"] = usable_queries
    report["fully_labelled_queries"] = len(completed)
    report["label_models"] = sorted({
        m for q in completed for m in ((label_cache.get(q) or {}).get("run_models") or [])
    })
    with open(os.path.join(args.out, "quality_report.json"), "w") as f:
        json.dump(report, f, indent=2)

    print(f"\nFully labelled queries: {len(completed)} / {usable_queries}")
    print("Quality report:")
    print(json.dumps({k: v for k, v in report.items() if k != "missing_values_per_feature"}, indent=2))
    if quota_hit:
        print("\nNOTE: labelling stopped early because of the Gemini quota (see message above).")


if __name__ == "__main__":
    main()
