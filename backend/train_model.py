"""
GEO System - Citation Probability Model Training (Sprint 4, part 2)
-------------------------------------------------------------------------
Trains the XGBoost citation-probability model described in the report.

Training data comes from the PostgreSQL `dataset` view when it contains rows
(populated by build_dataset.py). Otherwise it falls back to data/dataset.csv.
Older CSV rows may be missing the factual/entity/link features added in the
progress report; this script enriches them from the cached pages and, when
needed, a fresh HTML fetch for the link counts, then caches the result in
data/dataset_enriched.csv.

Outputs:
    models/citation_model.joblib   model + feature names + metadata for /predict
    models/model_metrics.json      held-out evaluation metrics

Usage:
    python train_model.py
    python train_model.py --refresh-features
"""

import argparse
import csv
import glob
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

import numpy as np
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import KFold, StratifiedKFold
from xgboost import XGBClassifier

from content_collector import (
    factual_density,
    fetch_html,
    flesch_reading_ease,
    parse_content,
    structure_score,
)
from feature_schema import MODEL_FEATURES, FEATURE_DEFAULTS
from geo_score import credibility_score
from nlp_features import entity_density, semantic_relevance_score

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
MODEL_DIR = os.path.join(BASE_DIR, "models")
DEFAULT_DATASET = os.path.join(DATA_DIR, "dataset.csv")
ENRICHED_DATASET = os.path.join(DATA_DIR, "dataset_enriched.csv")
FEATURE_CACHE = os.path.join(DATA_DIR, "feature_cache.json")
MODEL_PATH = os.path.join(MODEL_DIR, "citation_model.joblib")
METRICS_PATH = os.path.join(MODEL_DIR, "model_metrics.json")

LABEL_COLUMNS = ["query", "url", "runs", "cited_runs", "cited_rate", "cited"]


def _to_float(value, default=None):
    if value is None or value == "":
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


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


def load_database_rows():
    """Returns rows from the Neon/PostgreSQL dataset view, or [] if unavailable."""
    try:
        import db
        conn = db.connect()
        if not conn:
            return []
        try:
            db.init_schema(conn)
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM dataset ORDER BY query, url")
                cols = [d.name for d in cur.description]
                rows = [dict(zip(cols, row)) for row in cur.fetchall()]
            return rows
        finally:
            conn.close()
    except Exception as exc:
        print(f"! PostgreSQL dataset unavailable ({str(exc)[:120]}); using CSV")
        return []


def load_csv_rows(path):
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def build_cache_index():
    """Map URL -> newest cached page dict from data/cache/*.json.

    Several cache-version files can exist for the same URL. Keeping the one
    with the latest fetched_at guarantees the fixed page extraction (for
    example has_structured_data) is used instead of an older cached copy.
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


def _features_from_cached_page(page, query):
    """Recomputes every MODEL_FEATURE from a cached page (v1/v2 cache format)."""
    content = page.get("content") or {}
    features = page.get("features") or {}
    text = page.get("text") or ""

    # content from older caches does not have the new fields; derive them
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
    feature_inputs = {
        "has_author_byline": bool(content.get("author")),
        "has_meta_description": bool(content.get("meta_description")),
        "has_structured_data": bool(content.get("has_structured_data")),
        "ad_density_percent": content.get("ad_density_percent", 0),
    }
    return {
        "structure_score": features.get("structure_score", structure_score(parsed_like)),
        "readability_flesch": features.get("readability_flesch", flesch_reading_ease(text)),
        "semantic_relevance": semantic_relevance_score(text, query) if text and query else 0.0,
        "credibility": credibility_score(feature_inputs),
        "ad_density_percent": content.get("ad_density_percent", features.get("ad_density_percent", 0)),
        "word_count": content.get("word_count", features.get("word_count", len(text.split()))),
        "has_author": int(bool(content.get("author"))),
        "has_meta_description": int(bool(content.get("meta_description"))),
        "has_structured_data": int(bool(content.get("has_structured_data"))),
        "image_alt_coverage_percent": features.get("image_alt_coverage_percent")
        if features.get("image_alt_coverage_percent") is not None else 0.0,
        "entity_density": page.get("entity_density") if page.get("entity_density") is not None
        else entity_density(text),
        "factual_density": content.get("factual_density")
        if content.get("factual_density") is not None else factual_density(text),
        "external_links": content.get("external_links"),
        "authoritative_links": content.get("authoritative_links"),
    }


def _fetch_link_features(url):
    """Fetches a page once and returns its link / factual counts."""
    try:
        html = fetch_html(url, timeout=12)
        parsed = parse_content(html, url)
        return {
            "external_links": int(parsed.get("external_links", 0) or 0),
            "authoritative_links": int(parsed.get("authoritative_links", 0) or 0),
            "factual_density": float(parsed.get("factual_density", 0.0) or 0.0),
        }
    except Exception:
        return None


def enrich_rows(rows, refresh=False):
    """
    Ensures every row has all MODEL_FEATURES. Uses data/dataset_enriched.csv
    and data/feature_cache.json as caches so repeated training is fast.
    """
    if not refresh and os.path.exists(ENRICHED_DATASET):
        cached = load_csv_rows(ENRICHED_DATASET)
        # Reuse only when both the labelled rows (query, url, labels) and the
        # feature columns match, so relabelled data is never served from cache.
        label_keys = lambda items: sorted(tuple(str(r.get(k)) for k in LABEL_COLUMNS) for r in items)
        if cached and label_keys(cached) == label_keys(rows) and all(
            all(c in r and r[c] not in (None, "") for c in MODEL_FEATURES) for r in cached
        ):
            print(f"Using cached enriched dataset ({len(cached)} rows)")
            return cached

    cache_index = build_cache_index()
    feature_cache = load_json(FEATURE_CACHE, {})

    # Figure out which URLs need a network fetch for link counts.
    need_links = []
    for row in rows:
        url = row.get("url")
        needs = any(
            row.get(c) in (None, "") for c in ("external_links", "authoritative_links")
        ) and not all(
            feature_cache.get(url, {}).get(k) is not None
            for k in ("external_links", "authoritative_links")
        )
        if url and needs:
            need_links.append(url)
    need_links = sorted(set(need_links))
    if need_links:
        print(f"Fetching link features for {len(need_links)} pages (one-time enrichment)...")
        with ThreadPoolExecutor(max_workers=6) as pool:
            futures = {pool.submit(_fetch_link_features, url): url for url in need_links}
            done = 0
            for fut in as_completed(futures):
                url = futures[fut]
                result = fut.result()
                if result:
                    feature_cache.setdefault(url, {}).update(result)
                done += 1
                if done % 10 == 0 or done == len(need_links):
                    print(f"  enriched {done}/{len(need_links)}")
        save_json(FEATURE_CACHE, feature_cache)

    enriched, dropped = [], 0
    for row in rows:
        url = row.get("url")
        base = {k: row.get(k) for k in MODEL_FEATURES}
        missing = [k for k in MODEL_FEATURES if base.get(k) in (None, "")]
        if missing:
            page = cache_index.get(url)
            if page:
                derived = _features_from_cached_page(page, row.get("query", ""))
                for k in missing:
                    if derived.get(k) is not None:
                        base[k] = derived[k]
            fc = feature_cache.get(url) or {}
            for k in ("external_links", "authoritative_links", "factual_density"):
                if base.get(k) in (None, "") and fc.get(k) is not None:
                    base[k] = fc[k]
        if any(base.get(k) in (None, "") for k in MODEL_FEATURES):
            dropped += 1
            continue
        out = {k: row.get(k) for k in LABEL_COLUMNS}
        for key in MODEL_FEATURES:
            out[key] = _to_float(base[key], FEATURE_DEFAULTS[key])
        enriched.append(out)

    if dropped:
        print(f"! Dropped {dropped} rows that still have missing features")
    if enriched:
        os.makedirs(DATA_DIR, exist_ok=True)
        cols = LABEL_COLUMNS + MODEL_FEATURES
        with open(ENRICHED_DATASET, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(enriched)
        print(f"Saved enriched dataset to {ENRICHED_DATASET} ({len(enriched)} rows)")
    return enriched


def train(rows, seed=42, n_splits=5):
    if len(rows) < 10:
        raise SystemExit(
            f"Only {len(rows)} usable training rows. Run build_dataset.py first "
            "(or check that data/dataset.csv exists)."
        )
    X = np.asarray(
        [[float(r.get(c) if r.get(c) not in (None, "") else FEATURE_DEFAULTS[c]) for c in MODEL_FEATURES] for r in rows],
        dtype="float32",
    )
    y = np.asarray([int(float(r["cited"])) for r in rows], dtype="int32")
    classes, counts = np.unique(y, return_counts=True)
    if len(classes) < 2:
        raise SystemExit(
            f"Training data has only one class ({counts.tolist()}); cannot train a classifier. "
            "Add more varied labelled pages with build_dataset.py."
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

    # Honest evaluation: k-fold cross-validation over all labelled rows, scored on
    # the pooled out-of-fold predictions. A single holdout split is too small and
    # can contain only one class, which makes its metrics meaningless.
    if counts.min() >= 2:
        folds = int(max(2, min(n_splits, int(counts.min()))))
        splitter = StratifiedKFold(n_splits=folds, shuffle=True, random_state=seed)
        evaluation = f"stratified {folds}-fold cross-validation (out-of-fold predictions)"
    else:
        folds = int(min(n_splits, len(y)))
        splitter = KFold(n_splits=folds, shuffle=True, random_state=seed)
        evaluation = f"{folds}-fold cross-validation (out-of-fold predictions; one class has a single example)"

    oof = np.zeros(len(y), dtype="float64")
    fold_auc = []
    for fold_no, (tr, te) in enumerate(splitter.split(X, y), start=1):
        model = fit(make_model(), X[tr], y[tr], sample_weight[tr] if sample_weight is not None else None)
        proba = model.predict_proba(X[te])[:, 1]
        oof[te] = proba
        if len(np.unique(y[te])) > 1:
            fold_auc.append({"fold": fold_no, "roc_auc": round(float(roc_auc_score(y[te], proba)), 4)})

    pred = (oof >= 0.5).astype(int)
    auc = float(roc_auc_score(y, oof)) if len(np.unique(y)) > 1 else None
    metrics = {
        "rows": int(len(rows)),
        "queries": len({r.get("query") for r in rows}),
        "unique_urls": len({r.get("url") for r in rows}),
        "class_counts": class_counts,
        "positive_share": round(float(counts[1]) / len(y), 4),
        "evaluation": evaluation,
        "cv_folds": folds,
        "fold_roc_auc": fold_auc,
        "accuracy": round(float(accuracy_score(y, pred)), 4),
        "precision": round(float(precision_score(y, pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y, pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y, pred, zero_division=0)), 4),
        "roc_auc": round(auc, 4) if auc is not None else None,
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
    print(f"  accuracy: {metrics['accuracy']}  f1: {metrics['f1']}  roc_auc: {metrics['roc_auc']}  (majority baseline {metrics['majority_baseline_accuracy']})")
    print(f"  training-row prediction range: {fitted.min():.3f} - {fitted.max():.3f} (mean {fitted.mean():.3f})")
    for warning in warnings:
        print(f"  ! {warning}")
    return artifact


def main():
    ap = argparse.ArgumentParser(description="Train the GEO citation probability model")
    ap.add_argument("--dataset", default=DEFAULT_DATASET, help="CSV fallback dataset")
    ap.add_argument("--refresh-features", action="store_true",
                    help="ignore cache and recompute enriched features")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--folds", type=int, default=5, help="cross-validation folds for evaluation")
    args = ap.parse_args()

    db_rows = load_database_rows()
    if db_rows:
        print(f"Loaded {len(db_rows)} rows from PostgreSQL dataset view")
        rows = db_rows
    else:
        rows = load_csv_rows(args.dataset)
        print(f"Loaded {len(rows)} rows from {args.dataset}")

    if not rows:
        raise SystemExit("No training rows found. Run build_dataset.py first.")

    rows = enrich_rows(rows, refresh=args.refresh_features)
    train(rows, seed=args.seed, n_splits=args.folds)


if __name__ == "__main__":
    main()
