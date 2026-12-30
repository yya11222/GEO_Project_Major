"""
GEO System - LEGACY v1 scoring validation (kept for reproducibility)
--------------------------------------------------------------------
This script checks the OLD seven-signal GEO score against the v1 labels in
data/dataset.csv (build_dataset.py: Gemini saw the first 1,500 characters of
each page). It is no longer the production formula: the current score is the
passage-evidence GEO v2 score validated by validate_geo_v2.py on
data/dataset_v2.csv. The v1 formula is reproduced below so the numbers quoted
in docs/EVIDENCE.md (overall ROC AUC 0.437, average precision 0.198 vs a 0.224
base rate) can still be regenerated.

Usage:
    python validate_geo_score.py
    python validate_geo_score.py --data data/dataset.csv --json data/scoring_validation_v1.json
"""

import argparse
import itertools
import json
import math

import pandas as pd
from scipy.stats import spearmanr
from sklearn.metrics import average_precision_score, roc_auc_score

# Legacy v1 weights and saturation points (identical to geo_score.py before v2).
V1_WEIGHTS = {
    "structure": 0.18, "semantic_relevance": 0.18, "citation_quality": 0.16,
    "factual_density": 0.14, "entity_coverage": 0.12, "credibility": 0.12,
    "readability": 0.10,
}
ENTITY_DENSITY_SATURATION = 4.0
FACTUAL_DENSITY_SATURATION = 5.0
AUTHORITATIVE_LINK_SATURATION = 5
EXTERNAL_LINK_SATURATION = 10

SIGNALS = [
    "structure", "semantic_relevance", "citation_quality", "factual_density",
    "entity_coverage", "credibility", "readability",
]


def _clamp(value, low=0.0, high=100.0):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return low
    return max(low, min(high, value))


def _clamp_low(value, low=0.0):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return low
    return max(low, value)


def v1_score_rows(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for r in df.itertuples():
        auth = _clamp_low(r.authoritative_links)
        ext = _clamp_low(r.external_links)
        signals = {
            "structure": round(_clamp(r.structure_score), 2),
            "semantic_relevance": round(_clamp(r.semantic_relevance), 2),
            "citation_quality": round(_clamp(
                min(auth, AUTHORITATIVE_LINK_SATURATION) / AUTHORITATIVE_LINK_SATURATION * 60
                + min(ext, EXTERNAL_LINK_SATURATION) / EXTERNAL_LINK_SATURATION * 40
            ), 2),
            "factual_density": round(_clamp(_clamp_low(r.factual_density) / FACTUAL_DENSITY_SATURATION * 100), 2),
            "entity_coverage": round(_clamp(_clamp_low(r.entity_density) / ENTITY_DENSITY_SATURATION * 100), 2),
            "credibility": round(_clamp(r.credibility), 2),
            "readability": round(_clamp(r.readability_flesch), 2),
        }
        overall = round(sum(signals[k] * V1_WEIGHTS[k] for k in SIGNALS), 2)
        rows.append({"overall": overall, **signals})
    return pd.DataFrame(rows)


def pairwise_within_question(df: pd.DataFrame, scores) -> float:
    """P[cited page outscores non-cited page] among pages of the same question."""
    tmp = df[["query", "cited"]].assign(s=list(scores))
    wins = total = 0.0
    for _, g in tmp.groupby("query"):
        pos = g[g["cited"] == 1]["s"].values
        neg = g[g["cited"] == 0]["s"].values
        for a, b in itertools.product(pos, neg):
            total += 1
            wins += 1.0 if a > b else 0.5 if a == b else 0.0
    return wins / total if total else float("nan")


def top_k(df: pd.DataFrame, scores, k: int = 3):
    tmp = df[["query", "cited"]].assign(s=list(scores))
    precs, hits = [], []
    for _, g in tmp.groupby("query"):
        if len(g) < k or g["cited"].sum() == 0:
            continue
        top = g.sort_values("s", ascending=False).head(k)
        precs.append(top["cited"].mean())
        hits.append(float(top["cited"].sum() > 0))
    return (sum(precs) / len(precs), sum(hits) / len(hits)) if precs else (float("nan"), float("nan"))


def random_reference(df: pd.DataFrame, k: int = 3):
    precs, hits = [], []
    for _, g in df.groupby("query"):
        n, pos = len(g), int(g["cited"].sum())
        if n < k or pos == 0:
            continue
        precs.append(pos / n)
        hits.append(1 - math.comb(n - pos, k) / math.comb(n, k))
    return sum(precs) / len(precs), sum(hits) / len(hits)


def metric_row(df, y, rate, scores):
    p3, h3 = top_k(df, scores)
    return {
        "roc_auc": round(roc_auc_score(y, scores), 4),
        "average_precision": round(average_precision_score(y, scores), 4),
        "spearman_vs_cited_rate": round(spearmanr(scores, rate).statistic, 4),
        "pairwise_within_question": round(pairwise_within_question(df, scores), 4),
        "precision_at_3": round(p3, 4),
        "hit_at_3": round(h3, 4),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/dataset.csv")
    ap.add_argument("--json", default="", help="optional path to write the results as JSON")
    args = ap.parse_args()

    df = pd.read_csv(args.data).dropna(subset=["cited"]).reset_index(drop=True)
    y = df["cited"].astype(int).values
    rate = df["cited_rate"].astype(float).values
    S = v1_score_rows(df)

    n, pos = len(df), int(y.sum())
    print(f"LEGACY v1 formula on {n} labelled pages, {df['query'].nunique()} questions, "
          f"cited share {pos / n:.1%}")
    print("Overall = weighted sum of the old 7 signals: "
          + ", ".join(f"{k} {v:g}" for k, v in V1_WEIGHTS.items()) + "\n")

    results = {"formula": "legacy-v1", "rows": n, "queries": int(df["query"].nunique()),
               "cited_share": round(pos / n, 4), "weights": V1_WEIGHTS, "scores": {}}
    header = f"{'signal':22s} {'AUC':>6s} {'AvgPrec':>8s} {'Spearman':>9s} {'Pairwise':>9s} {'P@3':>6s} {'Hit@3':>6s}"
    print(header)
    print("-" * len(header))
    for name in ["overall"] + SIGNALS:
        m = metric_row(df, y, rate, S[name].values)
        results["scores"][name] = m
        print(f"{name:22s} {m['roc_auc']:6.3f} {m['average_precision']:8.3f} "
              f"{m['spearman_vs_cited_rate']:9.3f} {m['pairwise_within_question']:9.3f} "
              f"{m['precision_at_3']:6.3f} {m['hit_at_3']:6.3f}")

    rp, rh = random_reference(df)
    results["random_reference"] = {"roc_auc": 0.5, "average_precision": round(pos / n, 4),
                                   "precision_at_3": round(rp, 4), "hit_at_3": round(rh, 4)}
    print("-" * len(header))
    print(f"{'random ranking':22s} {0.500:6.3f} {pos / n:8.3f} {'0.000':>9s} {0.500:9.3f} {rp:6.3f} {rh:6.3f}")
    print("\nThis is the retired v1 score. Current formula: validate_geo_v2.py.")

    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2)
        print(f"\nSaved {args.json}")


if __name__ == "__main__":
    main()
