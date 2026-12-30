"""
GEO System - Validating the passage-evidence GEO score (v2)
-----------------------------------------------------------
Uses the passage-level labels in data/dataset_v2.csv (build_dataset_v2.py).
For every (question, page) pair Gemini was shown the page's most relevant
passage - the way a retrieval-augmented answer engine reads a page - and chose
which sources to cite.

The script
  1. rebuilds every evidence signal for those pairs from the same passage the
     answer engine saw (plus page-level diagnostics from the page cache),
  2. writes data/dataset_v2_features.csv (analysis table) and
     data/dataset_v2_model.csv (labels + MODEL_FEATURES for train_model.py),
  3. reports how each individual signal separates cited from uncited pages,
  4. fits the scoring weights with non-negative logistic regression inside a
     question-grouped cross-validation, so weights are always tested on
     questions that were not used to fit them.

Metrics
    ROC AUC          probability a cited page scores above a non-cited page
    Avg precision    precision-recall summary; a random ranker gets the cited share
    Spearman         rank correlation with the continuous citation rate
    Pairwise         share of (cited, non-cited) pairs within the same question
                     where the cited page gets the higher score (0.5 = coin flip)
    Precision@3 / Hit@3
                     rank each question's pool by the score: how many of the
                     top 3 are cited / does the top 3 contain any cited page

Usage:
    python validate_geo_v2.py
    python validate_geo_v2.py --save-weights data/geo_v2_weights.json
"""

import argparse
import itertools
import json
import math
import os

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import expit
from scipy.stats import spearmanr
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold

from content_collector import structure_score
from evidence_features import (
    CITATIONS_SATURATION, QUOTATIONS_SATURATION, STATISTICS_SATURATION,
    clamp, normalize_density, passage_features,
)
from feature_schema import MODEL_FEATURES
from geo_score import compute_geo_score, credibility_score
import train_model as tm

HERE = os.path.dirname(os.path.abspath(__file__))
K = 3

# Signals an answer model can see in the retrieved passage.
PASSAGE_SIGNALS = ["answer_relevance", "statistics", "quotations", "source_citations", "readability"]
# Page-level diagnostics (GEO-16 / Google E-E-A-T literature). The simulated
# answer engine never saw the full page, so the experiment cannot validate them.
PAGE_SIGNALS = [
    "structure_score", "credibility", "entity_density", "word_count",
    "ad_density_percent", "external_links", "authoritative_links",
]
LABEL_COLS = ["query", "url", "runs", "cited_runs", "cited_rate", "cited"]


def build_features(data_csv, passages_json, legacy_csv=None):
    df = pd.read_csv(data_csv).dropna(subset=["cited"]).reset_index(drop=True)
    with open(passages_json, encoding="utf-8") as f:
        passages = json.load(f)
    pages = tm.build_cache_index()
    legacy = pd.read_csv(legacy_csv or os.path.join(HERE, "data", "dataset.csv"))
    legacy = legacy.drop_duplicates("url").set_index("url")

    rows = []
    for r in df.itertuples():
        page = pages.get(r.url) or {}
        content = page.get("content") or {}
        feats = page.get("features") or {}
        text = page.get("text") or ""
        p = passages.get(r.query, {}).get(r.url) or {}
        passage = p.get("passage") or (r.passage if isinstance(r.passage, str) else "")
        pf = passage_features(passage, r.query)
        similarity = float(p.get("similarity", r.passage_similarity if pd.notna(r.passage_similarity) else 0.0))
        old = legacy.loc[r.url] if r.url in legacy.index else None

        signals = {
            "answer_relevance": round(clamp(similarity * 100), 2),
            "statistics": normalize_density(pf["passage_statistics"], STATISTICS_SATURATION),
            "quotations": normalize_density(pf["passage_quotations"], QUOTATIONS_SATURATION),
            "source_citations": normalize_density(pf["passage_citations"], CITATIONS_SATURATION),
            "readability": round(clamp(pf["passage_readability"]), 2),
        }

        headings = content.get("headings") or {"h1": [], "h2": [], "h3": []}
        parsed_like = {
            "headings": headings,
            "has_structured_data": bool(content.get("has_structured_data")),
            "num_paragraphs": content.get("num_paragraphs", 0),
            "num_list_items": content.get("num_list_items", 0),
            "ad_density_percent": content.get("ad_density_percent", 0),
            "num_images": content.get("num_images", 0),
            "num_images_with_alt": content.get("num_images_with_alt", 0),
        }
        trust_inputs = {
            "has_author_byline": bool(content.get("author")),
            "has_meta_description": bool(content.get("meta_description")),
            "has_structured_data": bool(content.get("has_structured_data")),
            "ad_density_percent": content.get("ad_density_percent", 0),
        }
        ext = content.get("external_links")
        if ext is None and old is not None:
            ext = old.get("external_links")
        auth = content.get("authoritative_links")
        if auth is None and old is not None:
            auth = old.get("authoritative_links")
        entity = page.get("entity_density")
        if entity is None and old is not None:
            entity = old.get("entity_density")

        page_feats = {
            "structure_score": float(feats.get("structure_score", structure_score(parsed_like)) or 0),
            "credibility": float(credibility_score(trust_inputs)),
            "ad_density_percent": float(content.get("ad_density_percent", 0) or 0),
            "word_count": float(content.get("word_count", len(text.split())) or 0),
            "has_author": int(bool(content.get("author"))),
            "has_structured_data": int(bool(content.get("has_structured_data"))),
            "entity_density": float(entity or 0),
            "external_links": float(ext or 0),
            "authoritative_links": float(auth or 0),
        }

        rows.append({
            "query": r.query, "url": r.url,
            "runs": int(r.runs), "cited_runs": int(r.cited_runs),
            "cited_rate": float(r.cited_rate), "cited": int(r.cited),
            **signals,
            "passage_statistics": pf["passage_statistics"],
            "passage_quotations": pf["passage_quotations"],
            "passage_citations": pf["passage_citations"],
            "passage_readability": pf["passage_readability"],
            "passage_words": pf["passage_words"],
            "passage_query_coverage": pf["passage_query_coverage"],
            "whole_page_semantic_v1": float(old["semantic_relevance"]) if old is not None else np.nan,
            **page_feats,
        })
    out = pd.DataFrame(rows)
    return out, df


def write_model_csv(out, path):
    """Label + model feature columns expected by train_model.py / feature_schema.py."""
    frame = out.reindex(columns=LABEL_COLS + MODEL_FEATURES).copy()
    for col in MODEL_FEATURES:
        frame[col] = pd.to_numeric(frame[col], errors="coerce").fillna(0.0)
    frame.to_csv(path, index=False)
    return frame


def metric_row(df, y, scores):
    scores = np.asarray(scores, dtype=float)
    tmp = df[["query", "cited"]].assign(s=scores)
    p3, h3, wins, tot = [], [], 0.0, 0.0
    for _, g in tmp.groupby("query"):
        pos = g[g.cited == 1]["s"].values
        neg = g[g.cited == 0]["s"].values
        for a, b in itertools.product(pos, neg):
            tot += 1
            wins += 1.0 if a > b else 0.5 if a == b else 0.0
        if len(g) >= K and g.cited.sum() > 0:
            top = g.sort_values("s", ascending=False).head(K)
            p3.append(top.cited.mean())
            h3.append(float(top.cited.sum() > 0))
    rate = df["cited_rate"].astype(float)
    return {
        "roc_auc": round(roc_auc_score(y, scores), 4),
        "average_precision": round(average_precision_score(y, scores), 4),
        "spearman_vs_cited_rate": round(float(spearmanr(scores, rate).statistic), 4)
        if np.std(scores) > 0 else 0.0,
        "pairwise_within_question": round(wins / tot, 4) if tot else float("nan"),
        "precision_at_3": round(float(np.mean(p3)), 4) if p3 else float("nan"),
        "hit_at_3": round(float(np.mean(h3)), 4) if h3 else float("nan"),
    }


def random_reference(df, k=K):
    precs, hits = [], []
    for _, g in df.groupby("query"):
        n, pos = len(g), int(g["cited"].sum())
        if n < k or pos == 0:
            continue
        precs.append(pos / n)
        hits.append(1 - math.comb(n - pos, k) / math.comb(n, k))
    return {"roc_auc": 0.5, "average_precision": round(float(df["cited"].mean()), 4),
            "spearman_vs_cited_rate": 0.0, "pairwise_within_question": 0.5,
            "precision_at_3": round(float(np.mean(precs)), 4) if precs else float("nan"),
            "hit_at_3": round(float(np.mean(hits)), 4) if hits else float("nan")}


def fit_nonneg_logit(X, y, l2=0.5, pos_weight=True):
    """Non-negative logistic regression: a weak signal can get zero weight, never a negative one."""
    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=float)
    n, d = X.shape
    weights = np.where(y == 1, (n - y.sum()) / max(y.sum(), 1), 1.0) if pos_weight else np.ones(n)

    def loss(params):
        b, w = params[0], params[1:]
        p = expit(X @ w + b)
        eps = 1e-9
        ll = -np.mean(weights * (y * np.log(p + eps) + (1 - y) * np.log(1 - p + eps)))
        return ll + l2 * np.sum(w ** 2) / n

    res = minimize(loss, np.r_[0.0, np.full(d, 0.5 / d)], method="L-BFGS-B",
                   bounds=[(-6, 6)] + [(0, None)] * d)
    return res.x  # [intercept, weights...]


def grouped_cv(df, X, y, repeats=10, folds=5, l2=0.5):
    """Question-grouped repeated CV: test questions are never used to fit weights."""
    metrics = []
    n_groups = df["query"].nunique()
    folds = max(2, min(folds, n_groups))
    for r in range(repeats):
        oof = np.zeros(len(y))
        splitter = StratifiedGroupKFold(n_splits=folds, shuffle=True, random_state=r)
        for tr, te in splitter.split(X, y, df["query"].values):
            w = fit_nonneg_logit(X.iloc[tr].values, y[tr], l2=l2)
            oof[te] = X.iloc[te].values @ w[1:] + w[0]
        metrics.append(metric_row(df, y, oof))
    keys = list(metrics[0])
    mean = {k: round(float(np.mean([m[k] for m in metrics])), 4) for k in keys}
    std = {k: round(float(np.std([m[k] for m in metrics])), 4) for k in keys}
    return mean, std


def fmt(name, m, s=None):
    s = s or {}
    cells = []
    for k in ("roc_auc", "average_precision", "spearman_vs_cited_rate",
              "pairwise_within_question", "precision_at_3", "hit_at_3"):
        cells.append(f"{m[k]:.3f}" + (f"+-{s[k]:.2f}" if s else "     "))
    return f"{name:44s}" + "".join(f"{c:>12}" for c in cells)


def normalise_weights(names, raw):
    raw = np.clip(np.asarray(raw, dtype=float), 0, None)
    total = raw.sum()
    if total <= 0:
        return {n: round(1.0 / len(names), 4) for n in names}
    w = [round(float(v / total), 4) for v in raw]
    # make rounded weights add up to exactly 1.0
    top = int(np.argmax(w))
    w[top] = round(w[top] + (1.0 - sum(w)), 4)
    return dict(zip(names, w))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=os.path.join(HERE, "data", "dataset_v2.csv"))
    ap.add_argument("--passages", default=os.path.join(HERE, "data", "passages_v2.json"))
    ap.add_argument("--features-out", default=os.path.join(HERE, "data", "dataset_v2_features.csv"))
    ap.add_argument("--model-csv", default=os.path.join(HERE, "data", "dataset_v2_model.csv"))
    ap.add_argument("--save-weights", default="")
    ap.add_argument("--json", default="", help="optional path to save every metric as JSON")
    ap.add_argument("--repeats", type=int, default=10)
    ap.add_argument("--l2", type=float, default=0.5)
    args = ap.parse_args()

    out, _ = build_features(args.data, args.passages)
    out.to_csv(args.features_out, index=False)
    write_model_csv(out, args.model_csv)
    y = out["cited"].astype(int).values
    n, pos = len(out), int(y.sum())
    print(f"{n} labelled page-question pairs, {out['query'].nunique()} questions, "
          f"cited {pos} ({pos / n:.1%})")
    print(f"Saved {args.features_out} and {args.model_csv}\n")

    header = f"{'signal':44s}{'AUC':>12}{'AvgPrec':>12}{'Spearman':>12}{'Pairwise':>12}{'P@3':>12}{'Hit@3':>12}"
    print(header)
    print("-" * len(header))
    results = {"rows": n, "queries": int(out["query"].nunique()),
               "cited_share": round(pos / n, 4), "univariate": {}, "cv": {}}
    for col in (PASSAGE_SIGNALS + ["passage_statistics", "passage_quotations", "passage_citations",
                                   "passage_readability", "passage_words", "passage_query_coverage",
                                   "whole_page_semantic_v1"] + PAGE_SIGNALS):
        if col in out and out[col].nunique(dropna=True) > 1:
            m = metric_row(out, y, out[col].fillna(out[col].median()).values)
            results["univariate"][col] = m
            print(fmt(col, m))
        else:
            print(f"{col:44s} (constant/absent)")
    ref = random_reference(out)
    results["random_reference"] = ref
    print(fmt("random ranking (reference)", ref))

    print(f"\nQuestion-grouped {min(5, out['query'].nunique())}-fold CV, {args.repeats} repeats "
          "(non-negative logistic, weights fitted inside each fold)")
    print(header)
    print("-" * len(header))
    candidate_sets = {
        "answer relevance only": ["answer_relevance"],
        "passage evidence (5 signals)": PASSAGE_SIGNALS,
        "relevance + statistics + quotations": ["answer_relevance", "statistics", "quotations"],
        "relevance + source citations": ["answer_relevance", "source_citations"],
        "relevance + readability": ["answer_relevance", "readability"],
        "passage evidence + page context": PASSAGE_SIGNALS + PAGE_SIGNALS,
        "page context only (not seen by engine)": PAGE_SIGNALS,
    }
    for name, cols in candidate_sets.items():
        m, s = grouped_cv(out, out[cols].fillna(0), y, args.repeats, 5, args.l2)
        results["cv"][name] = {"mean": m, "std": s, "signals": cols}
        print(fmt(name, m, s))

    # Final weights on all labelled pairs -> DEFAULT_WEIGHTS in geo_score.py
    X = out[PASSAGE_SIGNALS].fillna(0)
    params = fit_nonneg_logit(X.values, y, l2=args.l2)
    weights = normalise_weights(PASSAGE_SIGNALS, params[1:])
    print("\nFinal fit on all labelled pairs (non-negative logistic, passage signals):")
    for c, raw, w in zip(PASSAGE_SIGNALS, params[1:], weights.values()):
        print(f"  {c:18s} raw coefficient {raw:7.3f}   normalised weight {w:.4f}")
    print(f"  intercept {params[0]:.3f}")

    # In-sample score with those exact weights (optimistic; the CV rows above are the honest estimate)
    scores = []
    for r in out.itertuples():
        g = compute_geo_score(
            answer_relevance=r.answer_relevance,
            passage_statistics=r.passage_statistics,
            passage_quotations=r.passage_quotations,
            passage_citations=r.passage_citations,
            passage_readability=r.passage_readability,
            weights=weights,
        )
        scores.append(g["overall_geo_score"])
    in_sample = metric_row(out, y, np.asarray(scores))
    results["final_weights"] = weights
    results["in_sample_score_with_final_weights"] = in_sample
    print("\nGEO v2 score with the final weights on these same rows (in-sample, optimistic):")
    print(fmt("GEO v2 score (in-sample)", in_sample))

    payload = {
        "signals": PASSAGE_SIGNALS,
        "weights": weights,
        "intercept": round(float(params[0]), 4),
        "raw_coefficients": {c: round(float(w), 4) for c, w in zip(PASSAGE_SIGNALS, params[1:])},
        "rows": n, "queries": int(out["query"].nunique()), "cited_share": round(pos / n, 4),
        "l2": args.l2,
    }
    if args.save_weights:
        with open(args.save_weights, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
        print(f"Saved {args.save_weights}")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump({**results, **payload}, f, indent=2)
        print(f"Saved {args.json}")


if __name__ == "__main__":
    main()
