"""
GEO System - Honest model evaluation for the XGBoost citation model (v2 dataset)
--------------------------------------------------------------------------------
Reads data/dataset_v2_model.csv (built by validate_geo_v2.py) and compares,
using cross-validation that keeps all pages of one question together (so the
test questions are never seen in training):

    1. Answer relevance only     logistic regression on answer_relevance
                                 (a single retrieval feature)
    2. XGBoost, all model features
    3. XGBoost + URL/domain features (gov, edu, wikipedia, org, depth)

Metrics:
    ROC AUC and average precision   (average precision is compared with the cited share)
    precision@3 and hit@3 per question: "does the model rank the really-cited pages
    near the top of each question's pool?" (compared with a random ranking)

Repeated over several random fold assignments, because the dataset is small.

Usage:
    python evaluate_grouped.py
    python evaluate_grouped.py --data data/dataset_v2_model.csv --repeats 5
"""

import argparse
import math
from urllib.parse import urlparse

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from feature_schema import MODEL_FEATURES

LABEL_LIKE = {"cited", "cited_runs", "cited_rate", "runs"}
K = 3


def domain_features(url: str) -> dict:
    p = urlparse(str(url))
    host = p.netloc.lower().split(":")[0].removeprefix("www.")
    return {
        "dom_gov": int(host.endswith(".gov") or ".gov." in host),
        "dom_edu": int(host.endswith(".edu") or ".edu." in host or ".ac." in host),
        "dom_wikipedia": int("wikipedia.org" in host),
        "dom_org": int(host.endswith(".org")),
        "dom_com": int(host.endswith(".com")),
        "url_depth": len([s for s in p.path.split("/") if s]),
    }


def xgb(pos_weight):
    return XGBClassifier(
        n_estimators=200, max_depth=3, learning_rate=0.05, subsample=0.8,
        colsample_bytree=0.8, min_child_weight=2, scale_pos_weight=pos_weight,
        eval_metric="logloss", random_state=42, n_jobs=1,
    )


def lr():
    return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                         LogisticRegression(class_weight="balanced", max_iter=1000))


def ranking_metrics(df, proba, k=K):
    """precision@k and hit@k per question, using the model's scores to rank each pool."""
    tmp = df[["query", "cited"]].copy()
    tmp["p"] = proba
    precs, hits = [], []
    for _, g in tmp.groupby("query"):
        if len(g) < k or g["cited"].sum() == 0:
            continue
        top = g.sort_values("p", ascending=False).head(k)
        precs.append(top["cited"].mean())
        hits.append(float(top["cited"].sum() > 0))
    return float(np.mean(precs)), float(np.mean(hits))


def random_reference(df, k=K):
    precs, hits = [], []
    for _, g in df.groupby("query"):
        n, pos = len(g), int(g["cited"].sum())
        if n < k or pos == 0:
            continue
        precs.append(pos / n)
        hits.append(1 - math.comb(n - pos, k) / math.comb(n, k))
    return float(np.mean(precs)), float(np.mean(hits))


def evaluate(df, y, groups, X, make_model, repeats, folds):
    rows = []
    for r in range(repeats):
        oof = np.zeros(len(y))
        splitter = StratifiedGroupKFold(n_splits=folds, shuffle=True, random_state=r)
        for tr, te in splitter.split(X, y, groups):
            m = make_model()
            m.fit(X.iloc[tr], y.iloc[tr])
            oof[te] = m.predict_proba(X.iloc[te])[:, 1]
        p3, h3 = ranking_metrics(df, oof)
        rows.append([roc_auc_score(y, oof), average_precision_score(y, oof), p3, h3])
    a = np.array(rows)
    return a.mean(axis=0), a.std(axis=0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/dataset_v2_model.csv")
    ap.add_argument("--folds", type=int, default=5)
    ap.add_argument("--repeats", type=int, default=5)
    args = ap.parse_args()

    df = pd.read_csv(args.data).dropna(subset=["cited"]).reset_index(drop=True)
    missing = [c for c in MODEL_FEATURES if c not in df.columns]
    if missing:
        raise SystemExit(
            f"{args.data} is missing model features {missing}. "
            "Run validate_geo_v2.py first to build the v2 passage dataset."
        )
    y = df["cited"].astype(int)
    groups = df["query"]
    base_cols = list(MODEL_FEATURES)
    X_base = df[base_cols].astype(float)
    dom = pd.DataFrame([domain_features(u) for u in df["url"]])
    X_dom = pd.concat([X_base, dom], axis=1)

    n, pos = len(df), int(y.sum())
    pos_weight = (n - pos) / max(pos, 1)
    print(f"{n} rows, {groups.nunique()} questions, cited share {pos / n:.1%}")
    print(f"features used: {base_cols}\n")

    results = {
        "Answer relevance only (logistic regression)":
            evaluate(df, y, groups, X_base[["answer_relevance"]], lr, args.repeats, args.folds),
        "XGBoost, current features":
            evaluate(df, y, groups, X_base, lambda: xgb(pos_weight), args.repeats, args.folds),
        "XGBoost + domain features":
            evaluate(df, y, groups, X_dom, lambda: xgb(pos_weight), args.repeats, args.folds),
    }

    rp, rh = random_reference(df)
    print(f"Grouped {args.folds}-fold CV, {args.repeats} repeats (mean +- std). "
          f"Test questions are never in training.\n")
    print(f"{'Model':<48}{'ROC AUC':>14}{'Avg precision':>16}{f'Precision@{K}':>16}{f'Hit@{K}':>14}")
    for name, res in results.items():
        m, s = res
        print(f"{name:<48}" + "".join(f"{m[i]:>9.3f}+-{s[i]:.2f}" for i in range(4)))
    print(f"{'Random ranking (reference)':<48}{0.5:>14.3f}{pos / n:>16.3f}{rp:>16.3f}{rh:>14.3f}")
    print(f"{'Majority baseline accuracy':<48}{max(pos, n - pos) / n:>14.3f}")
    print("\nHow to read it: ROC AUC 0.5 and average precision equal to the cited share mean 'no skill'. "
          f"Precision@{K} / Hit@{K} compare against the random-ranking row.")


if __name__ == "__main__":
    main()
