"""
GEO System - Citation Probability Model Training (v2)
-----------------------------------------------------
Trains the XGBoost citation-probability model described in the report.

Training data is data/dataset_v2_model.csv, built by validate_geo_v2.py from
passage-level citation labels (build_dataset_v2.py): each row is a
(question, page) pair with the evidence measured on the passage an answer
engine would retrieve, plus page-level context. Every feature in
feature_schema.MODEL_FEATURES must be present.

The model is evaluated with question-grouped cross-validation (all pages of a
question stay in the same fold), then refit on every row for the saved
artifact.

Outputs:
    models/citation_model.joblib   model + feature names + metadata for /predict
    models/model_metrics.json      cross-validation metrics

Usage:
    python validate_geo_v2.py        # builds data/dataset_v2_model.csv
    python train_model.py
"""

import argparse
import csv
import glob
import json
import os
from datetime import datetime, timezone

import numpy as np
from sklearn.metrics import (
    accuracy_score, average_precision_score, f1_score, precision_score,
    recall_score, roc_auc_score,
)
from sklearn.model_selection import StratifiedGroupKFold, StratifiedKFold
from xgboost import XGBClassifier

from feature_schema import MODEL_FEATURES, FEATURE_DEFAULTS

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
MODEL_DIR = os.path.join(BASE_DIR, "models")
DEFAULT_DATASET = os.path.join(DATA_DIR, "dataset_v2_model.csv")
MODEL_PATH = os.path.join(MODEL_DIR, "citation_model.joblib")
METRICS_PATH = os.path.join(MODEL_DIR, "model_metrics.json")

LABEL_COLUMNS = ["query", "url", "runs", "cited_runs", "cited_rate", "cited"]
K = 3


def load_json(path, default):
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return default
    return default


def save_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)


def load_csv_rows(path):
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def build_cache_index():
    """Map URL -> newest cached page dict from data/cache/*.json.

    Used by the dataset builders (build_dataset_v2.py / validate_geo_v2.py) to
    read the text and page-level measurements collected at labelling time.
    """
    index = {}
    for path in glob.glob(os.path.join(DATA_DIR, "cache", "*.json")):
        try:
            with open(path, encoding="utf-8") as f:
                page = json.load(f)
            url = page.get("url")
            if not url:
                continue
            previous = index.get(url)
            if previous is None or str(page.get("fetched_at") or "") >= str(previous.get("fetched_at") or ""):
                index[url] = page
        except Exception:
            continue
    return index


def _ranking_metrics(df, scores):
    """Precision@K and hit@K per question: does the model rank cited pages near the top?"""
    by_question = {}
    for query, cited, score in zip(df["query"], df["cited"], scores):
        by_question.setdefault(query, []).append((float(score), int(cited)))
    precs, hits = [], []
    for items in by_question.values():
        if len(items) < K or sum(c for _, c in items) == 0:
            continue
        top = sorted(items, key=lambda x: x[0], reverse=True)[:K]
        precs.append(sum(c for _, c in top) / K)
        hits.append(float(any(c for _, c in top)))
    return (round(float(np.mean(precs)), 4) if precs else None,
            round(float(np.mean(hits)), 4) if hits else None)


def train(rows, seed=42, n_splits=5):
    if len(rows) < 10:
        raise SystemExit(
            f"Only {len(rows)} usable training rows. Run validate_geo_v2.py first "
            "(it needs data/dataset_v2.csv and data/passages_v2.json)."
        )
    missing = [c for c in MODEL_FEATURES if c not in rows[0]]
    if missing:
        raise SystemExit(
            f"Dataset is missing model features {missing}. "
            "Training data must be the v2 passage dataset (data/dataset_v2_model.csv) "
            "built by validate_geo_v2.py."
        )
    df = {
        "query": [r.get("query", "") for r in rows],
        "cited": np.asarray([int(float(r["cited"])) for r in rows], dtype="int32"),
    }
    X = np.asarray(
        [[float(r.get(c) if r.get(c) not in (None, "") else FEATURE_DEFAULTS[c]) for c in MODEL_FEATURES] for r in rows],
        dtype="float32",
    )
    y = df["cited"]
    classes, counts = np.unique(y, return_counts=True)
    if len(classes) < 2:
        raise SystemExit(
            f"Training data has only one class ({counts.tolist()}); cannot train a classifier. "
            "Add more varied labelled pages with build_dataset_v2.py."
        )
    class_counts = {str(int(c)): int(n) for c, n in zip(classes, counts)}
    minority_share = float(counts.min() / counts.sum())

    # Only rebalance when the labels are strongly imbalanced. With a reasonable
    # share of both classes the predicted probability stays close to the
    # observed citation rate; balanced weights distort it, which we flag.
    sample_weight = None
    if minority_share < 0.2:
        per_class_weight = len(y) / (len(classes) * counts)
        sample_weight = np.asarray([per_class_weight[int(v)] for v in y], dtype="float32")

    def make_model():
        return XGBClassifier(
            n_estimators=200,
            max_depth=3,
            learning_rate=0.06,
            subsample=0.9,
            colsample_bytree=0.9,
            reg_lambda=2.0,
            min_child_weight=1,
            objective="binary:logistic",
            eval_metric="logloss",
            random_state=seed,
            n_jobs=2,
        )

    def fit(model, X_part, y_part, weights):
        if weights is not None:
            model.fit(X_part, y_part, sample_weight=weights)
        else:
            model.fit(X_part, y_part)
        return model

    # Honest evaluation: question-grouped stratified k-fold CV, scored on the
    # pooled out-of-fold predictions. A single holdout split is too small and
    # can contain only one class, which makes its metrics meaningless.
    groups = np.asarray(df["query"])
    n_groups = len(set(groups))
    if n_groups >= 2 and counts.min() >= 2:
        folds = int(max(2, min(n_splits, int(counts.min()), n_groups)))
        splitter = StratifiedGroupKFold(n_splits=folds, shuffle=True, random_state=seed)
        evaluation = f"question-grouped stratified {folds}-fold cross-validation (out-of-fold predictions)"
    else:
        folds = int(max(2, min(n_splits, int(counts.min()), len(y))))
        splitter = StratifiedKFold(n_splits=folds, shuffle=True, random_state=seed)
        evaluation = f"stratified {folds}-fold cross-validation (out-of-fold predictions)"

    oof = np.zeros(len(y), dtype="float64")
    fold_auc = []
    for fold_no, (tr, te) in enumerate(splitter.split(X, y, groups), start=1):
        model = fit(make_model(), X[tr], y[tr], sample_weight[tr] if sample_weight is not None else None)
        proba = model.predict_proba(X[te])[:, 1]
        oof[te] = proba
        if len(np.unique(y[te])) > 1:
            fold_auc.append({"fold": fold_no, "roc_auc": round(float(roc_auc_score(y[te], proba)), 4)})

    pred = (oof >= 0.5).astype(int)
    auc = float(roc_auc_score(y, oof)) if len(np.unique(y)) > 1 else None
    ap = float(average_precision_score(y, oof)) if len(np.unique(y)) > 1 else None
    p_at_k, hit_at_k = _ranking_metrics(df, oof)
    metrics = {
        "rows": int(len(rows)),
        "queries": n_groups,
        "unique_urls": len({r.get("url") for r in rows}),
        "class_counts": class_counts,
        "positive_share": round(float(counts[1] if len(counts) > 1 else 0) / len(y), 4),
        "evaluation": evaluation,
        "cv_folds": folds,
        "fold_roc_auc": fold_auc,
        "accuracy": round(float(accuracy_score(y, pred)), 4),
        "precision": round(float(precision_score(y, pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y, pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y, pred, zero_division=0)), 4),
        "roc_auc": round(auc, 4) if auc is not None else None,
        "average_precision": round(ap, 4) if ap is not None else None,
        "precision_at_3": p_at_k,
        "hit_at_3": hit_at_k,
        "majority_baseline_accuracy": round(float(max(counts) / len(y)), 4),
        "balanced_class_weights": sample_weight is not None,
        "probabilities_calibrated_to_citation_rate": sample_weight is None,
    }

    # Refit on all available rows for the saved artifact.
    final_model = fit(make_model(), X, y, sample_weight)
    fitted = final_model.predict_proba(X)[:, 1]

    warnings = []
    if len(rows) < 100:
        warnings.append("fewer than 100 training rows; treat probabilities as indicative only")
    if minority_share < 0.2:
        warnings.append("strongly imbalanced labels; the model uses balanced class weights, so the probability is approximate")
    if float(fitted.std()) < 1e-6:
        warnings.append("the model gives nearly identical predictions for every training page; more varied labelled pages are needed")
    if auc is not None and auc < 0.6:
        warnings.append(f"cross-validated ROC AUC is low ({auc:.2f}); the measured features do not separate cited and uncited pages well yet")
    metrics["warnings"] = warnings

    timestamp = datetime.now(timezone.utc)
    version = f"xgboost-{timestamp.strftime('%Y%m%d')}-{len(rows)}rows"
    artifact = {
        "model": final_model,
        "feature_names": MODEL_FEATURES,
        "model_version": version,
        "trained_at": timestamp.isoformat(),
        "training_rows": int(len(rows)),
        "metrics": metrics,
    }
    os.makedirs(MODEL_DIR, exist_ok=True)
    import joblib
    joblib.dump(artifact, MODEL_PATH)
    save_json(METRICS_PATH, {"model_version": version, "trained_at": artifact["trained_at"], **metrics})
    print("\nTraining complete")
    print(f"  model: {MODEL_PATH}")
    print(f"  version: {version}")
    print(f"  rows: {len(rows)}  class counts: {metrics['class_counts']}")
    print(f"  {evaluation}")
    print(f"  accuracy: {metrics['accuracy']}  f1: {metrics['f1']}  roc_auc: {metrics['roc_auc']}  "
          f"avg_precision: {metrics['average_precision']}  (majority baseline {metrics['majority_baseline_accuracy']})")
    print(f"  precision@3: {metrics['precision_at_3']}  hit@3: {metrics['hit_at_3']}")
    print(f"  training-row prediction range: {fitted.min():.3f} - {fitted.max():.3f} (mean {fitted.mean():.3f})")
    for warning in warnings:
        print(f"  ! {warning}")
    return artifact


def main():
    ap = argparse.ArgumentParser(description="Train the GEO citation probability model")
    ap.add_argument("--dataset", default=DEFAULT_DATASET,
                    help="CSV with labels + MODEL_FEATURES (built by validate_geo_v2.py)")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--folds", type=int, default=5, help="cross-validation folds for evaluation")
    args = ap.parse_args()

    rows = load_csv_rows(args.dataset)
    if not rows:
        raise SystemExit(
            f"No training rows found at {args.dataset}. Run validate_geo_v2.py first "
            "(it needs data/dataset_v2.csv and data/passages_v2.json)."
        )
    print(f"Loaded {len(rows)} rows from {args.dataset}")
    train(rows, seed=args.seed, n_splits=args.folds)


if __name__ == "__main__":
    main()
