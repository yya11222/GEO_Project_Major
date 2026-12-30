"""
GEO System - Citation Probability Predictor
----------------------------------------------
Loads the trained XGBoost model (models/citation_model.joblib) and turns a
page's GEO feature vector into a citation probability plus per-feature
contributions (SHAP values from the boosted trees).
"""

import os
from functools import lru_cache

import numpy as np

from feature_schema import MODEL_FEATURES, FEATURE_LABELS, FEATURE_DEFAULTS

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, "models", "citation_model.joblib")


class PredictorUnavailable(RuntimeError):
    pass


@lru_cache(maxsize=1)
def _load_artifact(path=MODEL_PATH):
    if not os.path.exists(path):
        raise PredictorUnavailable(
            "Citation prediction model is not trained yet. Run: python train_model.py"
        )
    import joblib
    try:
        artifact = joblib.load(path)
    except Exception as exc:  # corrupted/incompatible artifact
        raise PredictorUnavailable(f"Could not load prediction model: {exc}") from exc
    required = {"model", "feature_names", "model_version"}
    if not required.issubset(artifact.keys()):
        raise PredictorUnavailable("Prediction model artifact is incomplete.")
    if list(artifact.get("feature_names") or []) != list(MODEL_FEATURES):
        raise PredictorUnavailable(
            "The saved citation model was trained on an older feature set. "
            "Retrain it with: python validate_geo_v2.py && python train_model.py"
        )
    return artifact


def model_status() -> dict:
    try:
        artifact = _load_artifact()
        return {
            "available": True,
            "model_version": artifact.get("model_version"),
            "trained_at": artifact.get("trained_at"),
            "metrics": artifact.get("metrics", {}),
            "features": artifact.get("feature_names", []),
        }
    except Exception as exc:
        return {"available": False, "detail": str(exc)}


def _clean_value(key, value):
    if value is None:
        return FEATURE_DEFAULTS.get(key, 0.0)
    try:
        number = float(value)
    except (TypeError, ValueError):
        return FEATURE_DEFAULTS.get(key, 0.0)
    if np.isnan(number) or np.isinf(number):
        return FEATURE_DEFAULTS.get(key, 0.0)
    return number


def build_vector(features: dict, feature_names: list) -> np.ndarray:
    row = [_clean_value(name, (features or {}).get(name, FEATURE_DEFAULTS.get(name))) for name in feature_names]
    return np.asarray([row], dtype="float32")


def predict_citation(features: dict) -> dict:
    """Returns { probability, model_version, feature_importance, metrics }."""
    artifact = _load_artifact()
    model = artifact["model"]
    feature_names = artifact["feature_names"]
    vector = build_vector(features or {}, feature_names)

    booster = model.get_booster() if hasattr(model, "get_booster") else model
    try:
        import xgboost as xgb
        dmatrix = xgb.DMatrix(vector, feature_names=feature_names)
        prob = float(booster.predict(dmatrix)[0])
        contribs = booster.predict(dmatrix, pred_contribs=True)[0]
    except Exception:
        # Fallback for non-xgboost artifacts
        prob = float(model.predict_proba(vector)[0][1])
        contribs = np.zeros(len(feature_names) + 1, dtype=float)

    prob = max(0.0, min(1.0, prob))
    importance = []
    for name, value in zip(feature_names, contribs[:len(feature_names)]):
        importance.append({
            "key": name,
            "feature": FEATURE_LABELS.get(name, name),
            "contribution": round(float(value), 4),
        })
    importance.sort(key=lambda x: abs(x["contribution"]), reverse=True)

    return {
        "probability": round(prob, 4),
        "model_version": artifact.get("model_version"),
        "feature_importance": importance,
        "training_rows": artifact.get("training_rows"),
        "metrics": artifact.get("metrics", {}),
    }


def feature_vector_from_analysis(analysis: dict) -> dict:
    """Best-effort extraction of model features from a saved/analysis payload."""
    if isinstance(analysis, dict):
        if analysis.get("model_features"):
            return analysis["model_features"]
        metrics = analysis.get("metrics") or {}
        page = analysis.get("page") or {}
        signals = analysis.get("signals") or {}
        features = {
            "answer_relevance": metrics.get("answer_relevance", signals.get("answer_relevance", 0)),
            "passage_statistics": metrics.get("passage_statistics", 0),
            "passage_quotations": metrics.get("passage_quotations", 0),
            "passage_citations": metrics.get("passage_citations", 0),
            "passage_readability": metrics.get("passage_readability", signals.get("readability", 0)),
            "passage_words": metrics.get("passage_words", 0),
            "structure_score": metrics.get("structure_score", page.get("structure_score", 0)),
            "credibility": metrics.get("credibility", page.get("credibility", 0)),
            "ad_density_percent": metrics.get("ad_density_percent", page.get("ad_density_percent", 0)),
            "word_count": metrics.get("word_count", page.get("word_count", 0)),
            "has_author": int(bool(metrics.get("has_author", page.get("has_author")))),
            "has_structured_data": int(bool(metrics.get("has_structured_data", page.get("has_structured_data")))),
            "entity_density": metrics.get("entity_density", page.get("entity_density", 0)),
            "external_links": metrics.get("external_links", page.get("external_links", 0)),
            "authoritative_links": metrics.get("authoritative_links", page.get("authoritative_links", 0)),
        }
        return {k: features.get(k) for k in MODEL_FEATURES}
    return {}
