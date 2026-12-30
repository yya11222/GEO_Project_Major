"""
GEO System - Passage-level dataset builder (v2)
-----------------------------------------------
Why a second dataset?

The first dataset (build_dataset.py) showed Gemini only the first 1,500
characters of each page. That is the page introduction, not the passage an
answer engine retrieves to answer a question. Statistics, quotations and
citations that appear further down the page were never seen by the engine,
so page-level GEO signals could not possibly influence its citation choice.

This builder simulates retrieval-augmented generation more faithfully:

  1. Each candidate page (from data/seed.csv) is split into overlapping
     passages of ~110 words.
  2. For each query, the passage of each page with the highest SBERT cosine
     similarity to the query is retrieved. This is what the "answer engine"
     gets to see, together with the page title and domain.
  3. Gemini answers the question from those passages and may cite only the
     few that answer best (about 40% of the pool), repeated 3 times with the
     source order shuffled. Position bias is therefore averaged out.
  4. cited_rate = share of runs citing the page, cited = 1 if >= 0.5.

Every successful Gemini run is saved immediately, so the script is resumable
after a quota stop. Labels go to data/labels_cache_v2.json, rows to
data/dataset_v2.csv.

Usage:
    python build_dataset_v2.py
    python build_dataset_v2.py --runs 3 --model gemini-3.6-flash
"""

import argparse
import csv
import hashlib
import json
import os
import random
import re
import time

import numpy as np

from build_dataset import (
    QuotaExceeded, ask_gemini, cite_limit_for, load_json, load_seed, save_json,
)
from nlp_features import get_sbert_model
import train_model as tm

HERE = os.path.dirname(os.path.abspath(__file__))
PROMPT_VERSION = "v2-passage-rag"
DEFAULT_MODEL = "gemini-3.6-flash"
PASSAGE_WORDS = 110
PASSAGE_STRIDE = 55
MIN_PASSAGES = 4


def split_passages(text: str):
    words = text.split()
    if not words:
        return []
    if len(words) <= PASSAGE_WORDS:
        return [" ".join(words)]
    chunks = []
    for start in range(0, len(words) - PASSAGE_WORDS + 1, PASSAGE_STRIDE):
        chunks.append(" ".join(words[start:start + PASSAGE_WORDS]))
    return chunks


def best_passage(text: str, query: str, model, query_vec=None):
    """Returns (passage_text, cosine_similarity, n_passages)."""
    chunks = split_passages(text)
    if not chunks:
        return "", 0.0, 0
    if query_vec is None:
        query_vec = model.encode([query], normalize_embeddings=True)[0]
    emb = model.encode(chunks, normalize_embeddings=True, batch_size=64, show_progress_bar=False)
    sims = emb @ query_vec
    best = int(np.argmax(sims))
    return chunks[best], float(sims[best]), len(chunks)


def build_passages(pools, pages, cache_file):
    """query -> url -> {passage, similarity, n_passages}. Cached on disk."""
    cache = load_json(cache_file, {})
    model = get_sbert_model()
    changed = False
    for query, urls in pools.items():
        qcache = cache.setdefault(query, {})
        available = [u for u in urls if u in pages]
        if all(u in qcache for u in available) and qcache:
            continue
        qvec = model.encode([query], normalize_embeddings=True)[0]
        for url in available:
            if url in qcache:
                continue
            passage, sim, n = best_passage(pages[url].get("text") or "", query, model, qvec)
            qcache[url] = {"passage": passage, "similarity": round(sim, 4), "n_passages": n}
            changed = True
        save_json(cache_file, cache)
    if changed:
        save_json(cache_file, cache)
    return cache


def pool_signature(query, passages_by_url, limit):
    raw = PROMPT_VERSION + str(limit) + query + "|".join(
        f"{u}::{hashlib.sha1(p['passage'].encode()).hexdigest()[:8]}"
        for u, p in sorted(passages_by_url.items())
    )
    return hashlib.sha1(raw.encode()).hexdigest()[:12]


def build_prompt(query, ordered_sources, limit):
    blocks = []
    for i, s in enumerate(ordered_sources, start=1):
        blocks.append(f"[{i}] {s['title']} ({s['domain']})\n{s['passage']}")
    sources = "\n\n".join(blocks)
    return (
        "You are an answer engine. Answer the question in about 100 words using ONLY the "
        "numbered sources below. Cite with square brackets like [1] or [2]. "
        f"You may cite AT MOST {limit} different sources: choose only the ones that "
        "answer the question best, and ignore the rest.\n\n"
        f"Question: {query}\n\nSources:\n{sources}\n\nAnswer:"
    )


def label_query(query, sources, runs, call_delay, seed, model, label_cache, cache_file):
    """Returns (counts, completed_runs, models_used). Raises QuotaExceeded."""
    urls = [s["url"] for s in sources]
    limit = cite_limit_for(len(sources))
    sig = pool_signature(query, {s["url"]: {"passage": s["passage"]} for s in sources}, limit)
    entry = label_cache.get(query)
    if not entry or entry.get("signature") != sig:
        entry = {"signature": sig, "runs": [], "run_models": []}
        label_cache[query] = entry
    run_models = entry.setdefault("run_models", [])

    for i in range(len(entry["runs"]), runs):
        rng = random.Random(f"{seed}-{query}-{i}")
        order = sources[:]
        rng.shuffle(order)
        answer = ask_gemini(build_prompt(query, order, limit), model)
        cited_idx = {int(n) for n in re.findall(r"\[(\d+)\]", answer)}
        entry["runs"].append([order[j - 1]["url"] for j in sorted(cited_idx) if 1 <= j <= len(order)])
        run_models.append(model)
        save_json(cache_file, label_cache)
        time.sleep(call_delay)

    counts = {u: sum(1 for run in entry["runs"][:runs] if u in run) for u in urls}
    return counts, min(len(entry["runs"]), runs), sorted(set(run_models[:runs]))


def write_rows(pools, pages, passages, label_cache, runs, threshold, out_file):
    cols = ["query", "url", "runs", "cited_runs", "cited_rate", "cited",
            "passage_similarity", "n_passages", "passage"]
    rows = []
    for query, urls in pools.items():
        entry = label_cache.get(query) or {}
        if len(entry.get("runs") or []) < runs:
            continue
        available = [u for u in urls if u in pages]
        for url in available:
            p = passages.get(query, {}).get(url)
            if not p:
                continue
            cited_runs = sum(1 for run in entry["runs"][:runs] if url in run)
            rate = round(cited_runs / runs, 3)
            rows.append({
                "query": query, "url": url, "runs": runs, "cited_runs": cited_runs,
                "cited_rate": rate, "cited": int(rate >= threshold),
                "passage_similarity": p["similarity"], "n_passages": p["n_passages"],
                "passage": p["passage"],
            })
    if rows:
        with open(out_file, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(rows)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", default=os.path.join(HERE, "data", "seed.csv"))
    ap.add_argument("--out", default=os.path.join(HERE, "data"))
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--threshold", type=float, default=0.5)
    ap.add_argument("--call-delay", type=float, default=13.0)
    ap.add_argument("--random-seed", type=int, default=42)
    ap.add_argument("--max-calls", type=int, default=200,
                    help="stop gracefully after this many Gemini calls in this invocation")
    ap.add_argument("--refresh-passages", action="store_true")
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    label_file = os.path.join(args.out, "labels_cache_v2.json")
    passages_file = os.path.join(args.out, "passages_v2.json")
    dataset_file = os.path.join(args.out, "dataset_v2.csv")
    if args.refresh_passages and os.path.exists(passages_file):
        os.remove(passages_file)

    pools = load_seed(args.seed)
    pages = tm.build_cache_index()
    print(f"Seed: {len(pools)} queries; pages in cache: {len(pages)}", flush=True)
    passages = build_passages(pools, pages, passages_file)
    label_cache = load_json(label_file, {})

    calls_made, quota_hit = 0, False
    for query, urls in pools.items():
        available = [u for u in urls if u in pages and u in passages.get(query, {})]
        if len(available) < MIN_PASSAGES:
            print(f"Skipping (too few cached pages): {query}", flush=True)
            continue
        entry = label_cache.get(query) or {}
        cached_runs = len(entry.get("runs") or [])
        if cached_runs >= args.runs:
            continue
        if calls_made >= args.max_calls:
            print(f"Reached --max-calls {args.max_calls}; stopping (resume later).", flush=True)
            break
        print(f"Labelling: {query} ({len(available)} pages, {cached_runs}/{args.runs} runs cached)", flush=True)
        sources = []
        for u in available:
            content = (pages[u].get("content") or {})
            sources.append({
                "url": u,
                "title": content.get("title") or u,
                "domain": content.get("domain") or "",
                "passage": passages[query][u]["passage"],
            })
        try:
            # cap the number of Gemini calls per invocation
            done_now = len((label_cache.get(query) or {}).get("runs") or [])
            target_runs = min(args.runs, done_now + (args.max_calls - calls_made))
            before = done_now
            counts, done, models_used = label_query(
                query, sources, target_runs,
                args.call_delay, args.random_seed, args.model, label_cache, label_file,
            )
            calls_made += len((label_cache.get(query) or {}).get("runs") or []) - before
        except QuotaExceeded as e:
            print(f"\n*** Gemini quota reached: {str(e)[:160]}", flush=True)
            print("*** Progress is saved; rerun later to continue.", flush=True)
            quota_hit = True
            break
        except Exception as e:
            print(f"   ! labelling failed for '{query}': {type(e).__name__}: {str(e)[:200]}", flush=True)
            continue
        if done < args.runs:
            print(f"   ! only {done}/{args.runs} runs succeeded", flush=True)

    rows = write_rows(pools, pages, passages, label_cache, args.runs, args.threshold, dataset_file)
    labelled_queries = sum(1 for q in pools if len((label_cache.get(q) or {}).get("runs") or []) >= args.runs)
    print(f"\nFully labelled queries: {labelled_queries}/{len(pools)}; rows written: {len(rows)}", flush=True)
    if rows:
        pos = sum(r["cited"] for r in rows)
        print(f"Cited share: {pos}/{len(rows)} = {pos/len(rows):.1%}", flush=True)
    if quota_hit:
        print("Stopped early because of the Gemini quota.", flush=True)


if __name__ == "__main__":
    main()
