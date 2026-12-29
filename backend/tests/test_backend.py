"""Offline backend tests. Run from backend/:  python -m unittest discover -s tests -v"""

import math
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
from fastapi.testclient import TestClient

import api
import predict
from feature_schema import FEATURE_DEFAULTS, MODEL_FEATURES
from geo_score import (
    DEFAULT_WEIGHTS,
    compute_geo_score,
    credibility_score,
    normalize_citation_quality,
    normalize_entity_density,
    normalize_factual_density,
    normalize_readability,
)
from pipeline import InvalidURLError, _build_model_features, validate_url


class GeoScoreTests(unittest.TestCase):
    def test_weights_sum_to_one(self):
        self.assertAlmostEqual(sum(DEFAULT_WEIGHTS.values()), 1.0, places=9)
        self.assertEqual(
            set(DEFAULT_WEIGHTS),
            {"structure", "semantic_relevance", "citation_quality", "factual_density",
             "entity_coverage", "credibility", "readability"},
        )

    def test_normalizers(self):
        self.assertEqual(normalize_entity_density(0), 0)
        self.assertEqual(normalize_entity_density(2.0), 50)
        self.assertEqual(normalize_entity_density(4.0), 100)
        self.assertEqual(normalize_entity_density(99), 100)
        self.assertEqual(normalize_entity_density(-1), 0)
        self.assertEqual(normalize_factual_density(2.5), 50)
        self.assertEqual(normalize_factual_density(5.0), 100)
        self.assertEqual(normalize_factual_density(None), 0)
        self.assertEqual(normalize_readability(-30), 0)
        self.assertEqual(normalize_readability(140), 100)
        self.assertEqual(normalize_readability("bad"), 0)

    def test_citation_quality(self):
        self.assertEqual(normalize_citation_quality(0, 0), 0)
        self.assertEqual(normalize_citation_quality(5, 0), 60)
        self.assertEqual(normalize_citation_quality(10, 10), 100)
        self.assertEqual(normalize_citation_quality(3, 5), 36 + 20)

    def test_credibility(self):
        self.assertEqual(credibility_score({
            "has_author_byline": True, "has_meta_description": True,
            "has_structured_data": True, "ad_density_percent": 1.0,
        }), 100)
        self.assertEqual(credibility_score({
            "has_author_byline": True, "has_meta_description": False,
            "has_structured_data": False, "ad_density_percent": 10.0,
        }), 45)
        self.assertEqual(credibility_score({"has_author_byline": False}), 0)

    def test_overall_score_math(self):
        geo = compute_geo_score(
            structure_score=80, readability_flesch=60, semantic_relevance=50,
            credibility=70, entity_density=2.0, factual_density=2.5,
            authoritative_links=5, external_links=10,
        )
        self.assertEqual(geo["signals"], {
            "structure": 80.0, "semantic_relevance": 50.0, "citation_quality": 100.0,
            "factual_density": 50.0, "entity_coverage": 50.0, "credibility": 70.0,
            "readability": 60.0,
        })
        self.assertAlmostEqual(geo["overall_geo_score"], 66.8, places=2)
        self.assertEqual(geo["weakest_signal"], "semantic_relevance")
        self.assertEqual(geo["raw_metrics"]["authoritative_links"], 5)
        self.assertEqual(geo["raw_metrics"]["entity_density"], 2.0)
        self.assertEqual(geo["raw_metrics"]["factual_density"], 2.5)
        self.assertIn("weights_used", geo)
        self.assertIn("weighted_contributions", geo)

    def test_overall_score_is_bounded(self):
        low = compute_geo_score(0, -50, 0, 0, 0, 0, 0, 0)
        high = compute_geo_score(100, 200, 100, 100, 50, 50, 99, 99)
        self.assertEqual(low["overall_geo_score"], 0.0)
        self.assertEqual(high["overall_geo_score"], 100.0)


class PipelineTests(unittest.TestCase):
    def test_model_feature_vector_matches_schema(self):
        metrics = {
            "structure_score": 75, "readability_flesch": 55, "semantic_relevance": 62,
            "credibility": 60, "ad_density_percent": 2, "word_count": 900,
            "has_author": True, "has_meta_description": False, "has_structured_data": True,
            "image_alt_coverage_percent": None, "entity_density": 2.2, "factual_density": 3.1,
            "external_links": 8, "authoritative_links": 3,
        }
        vector = _build_model_features(metrics)
        self.assertEqual(list(vector.keys()), MODEL_FEATURES)
        self.assertEqual(vector["has_author"], 1)
        self.assertEqual(vector["image_alt_coverage_percent"], 0.0)
        self.assertEqual(vector["entity_density"], 2.2)
        self.assertEqual(vector["authoritative_links"], 3)

    def test_validate_url_rejects_unsafe_schemes_and_private_hosts(self):
        for bad in ["ftp://example.com", "not a url", "http://127.0.0.1/", "http://localhost/"]:
            with self.assertRaises(InvalidURLError, msg=bad):
                validate_url(bad)


class RecommendTests(unittest.TestCase):
    GEO = {
        "url": "https://example.com/a", "target_query": "example topic", "overall_geo_score": 42.0,
        "weakest_signal": "factual_density",
        "signals": {"structure": 60, "semantic_relevance": 55, "citation_quality": 30,
                    "factual_density": 20, "entity_coverage": 40, "credibility": 45, "readability": 50},
        "raw_metrics": {"readability_flesch": 45.0, "semantic_relevance": 55.0, "entity_density": 1.2,
                        "factual_density": 1.0, "authoritative_links": 1, "external_links": 3, "credibility": 45},
    }

    def test_prompt_uses_measured_signals(self):
        import recommend
        prompt = recommend.build_prompt(self.GEO, "page excerpt")
        self.assertIn("Factual density: 20 / 100", prompt)
        self.assertIn("factual_density", prompt)
        self.assertIn("named entities per 100 words", prompt)
        self.assertIn("numbers/statistics per 100 words", prompt)
        self.assertIn("page excerpt", prompt)

    def test_fallback_prioritises_weakest_measured_signal(self):
        import recommend
        recs = recommend.fallback_recommendations(self.GEO)
        self.assertGreaterEqual(len(recs), 1)
        for rec in recs:
            self.assertEqual(set(rec), {"issue", "recommendation", "reason", "priority"})
        self.assertIn("1.0", recs[0]["issue"])
        self.assertEqual(recs[0]["priority"], "high")


class PredictTests(unittest.TestCase):
    def test_build_vector_fills_missing_and_bad_values(self):
        names = ["structure_score", "factual_density", "has_author"]
        vector = predict.build_vector({"structure_score": 55, "factual_density": float("nan")}, names)
        self.assertEqual(vector.shape, (1, 3))
        self.assertEqual(float(vector[0][0]), 55.0)
        self.assertEqual(float(vector[0][1]), FEATURE_DEFAULTS["factual_density"])
        self.assertEqual(float(vector[0][2]), 0.0)

    def test_build_vector_handles_none(self):
        vector = predict.build_vector(
            {name: None for name in MODEL_FEATURES}, MODEL_FEATURES
        )
        self.assertEqual(vector.shape, (1, len(MODEL_FEATURES)))
        self.assertTrue(np.isfinite(vector).all())

    def test_prediction_contract(self):
        status = predict.model_status()
        if not status.get("available"):
            self.skipTest(f"model artifact not available: {status.get('detail')}")
        result = predict.predict_citation({
            "structure_score": 80, "readability_flesch": 50, "semantic_relevance": 70,
            "credibility": 60, "ad_density_percent": 1, "word_count": 1200,
            "has_author": 1, "has_meta_description": 1, "has_structured_data": 1,
            "image_alt_coverage_percent": 80, "entity_density": 2.5, "factual_density": 3.0,
            "external_links": 10, "authoritative_links": 4,
        })
        self.assertGreaterEqual(result["probability"], 0.0)
        self.assertLessEqual(result["probability"], 1.0)
        self.assertTrue(result["model_version"])
        self.assertEqual(len(result["feature_importance"]), len(MODEL_FEATURES))
        contributions = [item["contribution"] for item in result["feature_importance"]]
        self.assertEqual(contributions, sorted(contributions, key=abs, reverse=True))
        self.assertTrue(all(math.isfinite(c) for c in contributions))
        # Every feature carries a human-readable label and the original key.
        self.assertTrue(all(item["key"] in MODEL_FEATURES and item["feature"] for item in result["feature_importance"]))


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.patcher = patch("api.db.connect", return_value=None)
        cls.patcher.start()
        cls.client_ctx = TestClient(api.app)
        cls.client = cls.client_ctx.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client_ctx.__exit__(None, None, None)
        cls.patcher.stop()

    def test_health_reports_components(self):
        res = self.client.get("/health")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["database"], "unavailable")
        self.assertIn("available", body["model"])

    def test_analyze_returns_result_without_db(self):
        fake = {
            "url": "https://example.com/a", "target_query": "example",
            "overall_geo_score": 50.0, "signals": {"structure": 50.0},
            "metrics": {}, "model_features": {}, "page": {"domain": "example.com"},
            "recommendations": [], "recommendations_error": None,
        }
        with patch("api.run_analysis", return_value=dict(fake)) as run:
            res = self.client.post("/analyze", json={"url": "https://example.com/a", "keyword": "example"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["overall_geo_score"], 50.0)
        self.assertNotIn("id", res.json())
        run.assert_called_once()

    def test_analyze_rejects_invalid_url(self):
        with patch("api.run_analysis", side_effect=InvalidURLError("bad url")):
            res = self.client.post("/analyze", json={"url": "ftp://x"})
        self.assertEqual(res.status_code, 400)
        self.assertIn("bad url", res.json()["detail"])

    def test_predict_uses_supplied_features(self):
        fake = {"probability": 0.61, "model_version": "test-v1", "feature_importance": []}
        with patch("api.predict_citation", return_value=fake) as predict_mock:
            res = self.client.post("/predict", json={"features": {"structure_score": 80}})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["probability"], 0.61)
        predict_mock.assert_called_once_with({"structure_score": 80})

    def test_predict_without_model_is_503(self):
        with patch("api.predict_citation", side_effect=predict.PredictorUnavailable("not trained")):
            res = self.client.post("/predict", json={"features": {"structure_score": 80}})
        self.assertEqual(res.status_code, 503)
        self.assertIn("not trained", res.json()["detail"])

    def test_analyses_list_unavailable_db_is_503(self):
        res = self.client.get("/analyses")
        self.assertEqual(res.status_code, 503)

    def test_delete_analysis_unavailable_db_is_503(self):
        res = self.client.delete("/analyses/1")
        self.assertEqual(res.status_code, 503)


class TrainTests(unittest.TestCase):
    def test_training_reports_cross_validation_metrics(self):
        import tempfile
        import train_model as tm
        rng = np.random.default_rng(7)
        rows = []
        for i in range(40):
            f = {k: float(rng.uniform(0, 100)) for k in MODEL_FEATURES}
            f.update({"has_author": int(i % 2), "has_meta_description": 1, "has_structured_data": 0})
            y = int(f["structure_score"] > 50)
            rows.append({
                "query": f"q{i % 5}", "url": f"https://example.com/{i}", **f,
                "runs": 3, "cited_runs": 3 * y, "cited_rate": y, "cited": y,
            })
        with tempfile.TemporaryDirectory() as tmp:
            old_model, old_metrics = tm.MODEL_PATH, tm.METRICS_PATH
            tm.MODEL_PATH = os.path.join(tmp, "model.joblib")
            tm.METRICS_PATH = os.path.join(tmp, "metrics.json")
            try:
                artifact = tm.train(rows, seed=1, n_splits=4)
            finally:
                tm.MODEL_PATH, tm.METRICS_PATH = old_model, old_metrics
        metrics = artifact["metrics"]
        self.assertEqual(metrics["rows"], 40)
        self.assertEqual(metrics["cv_folds"], 4)
        self.assertIn("stratified 4-fold", metrics["evaluation"])
        self.assertEqual(len(metrics["fold_roc_auc"]), 4)
        self.assertIsInstance(metrics["warnings"], list)
        self.assertEqual(artifact["feature_names"], MODEL_FEATURES)
        self.assertTrue(0.0 <= metrics["roc_auc"] <= 1.0)


class DatabaseIntegrationTests(unittest.TestCase):
    """Runs only when DATABASE_URL points to a reachable PostgreSQL database."""

    @classmethod
    def setUpClass(cls):
        import db
        cls.db = db
        try:
            conn = db.connect()
        except Exception as exc:
            raise unittest.SkipTest(f"PostgreSQL unavailable: {str(exc)[:100]}")
        if not conn:
            raise unittest.SkipTest("DATABASE_URL is not configured")
        cls.conn = conn
        try:
            db.init_schema(conn)
        except Exception as exc:
            conn.close()
            raise unittest.SkipTest(f"Could not initialise schema: {str(exc)[:100]}")

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()

    def test_analysis_round_trip(self):
        fake = {
            "url": "https://example.com/_unittest", "target_query": "unit test",
            "overall_geo_score": 42.5, "signals": {"structure": 40.0},
            "metrics": {"entity_density": 1.5}, "page": {"domain": "example.com", "title": "Test"},
            "recommendations": [],
        }
        analysis_id, created_at = self.db.save_analysis(self.conn, fake)
        self.assertIsNotNone(created_at)
        try:
            row = self.db.get_analysis(self.conn, analysis_id)
            self.assertIsNotNone(row)
            self.assertEqual(row["url"], fake["url"])
            self.assertEqual(row["result"]["overall_geo_score"], 42.5)
            listed = self.db.list_analyses(self.conn, limit=5, include_result=False)
            self.assertTrue(any(item["id"] == analysis_id for item in listed))
            self.assertNotIn("result", listed[0])
        finally:
            deleted = self.db.delete_analysis(self.conn, analysis_id)
        self.assertTrue(deleted)
        self.assertIsNone(self.db.get_analysis(self.conn, analysis_id))


if __name__ == "__main__":
    unittest.main()
