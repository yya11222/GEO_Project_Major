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
import competitors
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


class CompetitorDiscoveryTests(unittest.TestCase):
    RAW_RESULTS = [
        {"url": "https://example.com/own", "title": "Own page", "content": "ours"},
        {"url": "https://www.youtube.com/watch?v=1", "title": "Video", "content": "skip"},
        {"url": "https://competitor-a.com/guide?utm=1#part", "title": "Guide A", "content": "Useful guide"},
        {"url": "https://competitor-a.com/other", "title": "Same site", "content": "skip duplicate domain"},
        {"url": "https://competitor-b.org/page/", "title": " Guide   B ", "content": "Line one\nline two"},
        {"url": "http://127.0.0.1/admin", "title": "Private", "content": "skip private host"},
        {"url": "ftp://competitor-c.com/file", "title": "Bad scheme", "content": "skip"},
    ]

    def test_normalize_candidates_filters_and_deduplicates(self):
        rows = competitors.normalize_candidates(
            self.RAW_RESULTS, own_url="https://www.example.com/page", limit=5, host_filter=lambda url: True
        )
        self.assertEqual([r["domain"] for r in rows], ["competitor-a.com", "competitor-b.org"])
        self.assertEqual(rows[0]["url"], "https://competitor-a.com/guide?utm=1")
        self.assertEqual(rows[1]["title"], "Guide   B")
        self.assertEqual(rows[1]["snippet"], "Line one line two")
        self.assertEqual([r["position"] for r in rows], [1, 2])

    def test_normalize_candidates_rejects_private_host_even_if_filter_allows(self):
        rows = competitors.normalize_candidates(
            [{"url": "http://127.0.0.1/admin", "title": "Private"}],
            host_filter=lambda url: True,
        )
        self.assertEqual(rows, [])

    def test_discover_competitors_uses_real_provider_payload(self):
        raw_results = self.RAW_RESULTS

        class FakeResponse:
            def raise_for_status(self):
                return None

            def json(self):
                return {"results": raw_results}

        with patch("competitors.requests.get", return_value=FakeResponse()) as get:
            result = competitors.discover_competitors(
                "example topic", own_url="https://example.com/x", limit=3,
                instances=["https://search.test"], host_filter=lambda url: True,
            )
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["instance"], "https://search.test")
        self.assertEqual(len(result["candidates"]), 2)
        self.assertEqual(result["errors"], [])
        called = get.call_args
        self.assertEqual(called.args[0], "https://search.test/search")
        self.assertEqual(called.kwargs["params"]["q"], "example topic")
        self.assertEqual(called.kwargs["params"]["format"], "json")

    def test_discover_competitors_reports_unavailable_when_all_instances_fail(self):
        with patch("competitors.requests.get", side_effect=OSError("connection refused")):
            result = competitors.discover_competitors(
                "example topic", instances=["https://a.test", "https://b.test"], host_filter=lambda url: True
            )
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(result["candidates"], [])
        self.assertEqual(len(result["errors"]), 2)
        self.assertIn("temporarily unavailable", result["message"])

    def test_discover_competitors_reports_empty_when_results_are_unusable(self):
        class FakeResponse:
            def raise_for_status(self):
                return None

            def json(self):
                return {"results": [{"url": "https://www.youtube.com/watch?v=1", "title": "Video"}]}

        with patch("competitors.requests.get", return_value=FakeResponse()):
            result = competitors.discover_competitors(
                "example topic", instances=["https://search.test"], host_filter=lambda url: True
            )
        self.assertEqual(result["status"], "empty")
        self.assertEqual(result["candidates"], [])

    def test_discover_competitors_requires_topic_and_handles_non_json(self):
        self.assertEqual(competitors.discover_competitors("  ")["status"], "empty")
        class HtmlResponse:
            def raise_for_status(self):
                return None

            def json(self):
                raise ValueError("not json")

        with patch("competitors.requests.get", return_value=HtmlResponse()):
            result = competitors.discover_competitors("topic", instances=["https://search.test"])
        self.assertEqual(result["status"], "unavailable")
        self.assertIn("did not return JSON", result["errors"][0])

    def test_instances_can_be_configured_from_environment(self):
        with patch.dict(os.environ, {"SEARXNG_INSTANCES": "https://one.test/, https://two.test"}, clear=False):
            self.assertEqual(competitors.get_searxng_instances(), ["https://one.test", "https://two.test"])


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
        self.assertEqual(set(body["services"]), {"database", "citation_model", "recommendations", "competitor_discovery"})
        self.assertEqual(body["services"]["database"]["connected"], False)
        self.assertIn("configured", body["services"]["recommendations"])
        self.assertNotIn("API_KEY", res.text)
        self.assertNotIn("DATABASE_URL", res.text)

    def test_analyze_returns_result_without_db(self):
        fake = {
            "url": "https://example.com/a", "target_query": "example",
            "overall_geo_score": 50.0, "signals": {"structure": 50.0},
            "metrics": {}, "model_features": {}, "page": {"domain": "example.com"},
            "recommendations": [], "recommendations_error": None,
        }
        prediction = {"probability": 0.42, "model_version": "test-v1", "feature_importance": []}
        discovery = {"status": "ok", "topic": "example", "provider": "searxng", "candidates": []}
        with patch("api.run_analysis", return_value=dict(fake)) as run, \
                patch("api.predict_citation", return_value=prediction) as predict_mock, \
                patch("api.discover_competitors", return_value=discovery) as discover:
            res = self.client.post("/analyze", json={"url": "https://example.com/a", "keyword": "example"})
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["overall_geo_score"], 50.0)
        self.assertEqual(body["citation_prediction"]["probability"], 0.42)
        self.assertEqual(body["competitors"]["status"], "ok")
        self.assertNotIn("id", body)
        self.assertNotIn("persistence_error", body)
        run.assert_called_once()
        predict_mock.assert_called_once()
        self.assertEqual(predict_mock.call_args.args[0]["structure_score"], 50.0)
        discover.assert_called_once_with("example", own_url="https://example.com/a", limit=5)

    def test_analyze_can_skip_competitors_and_survives_prediction_failure(self):
        fake = {
            "url": "https://example.com/a", "target_query": "example",
            "overall_geo_score": 50.0, "signals": {}, "metrics": {}, "model_features": {},
            "page": {"domain": "example.com"}, "recommendations": [],
        }
        with patch("api.run_analysis", return_value=dict(fake)), \
                patch("api.predict_citation", side_effect=predict.PredictorUnavailable("not trained")), \
                patch("api.discover_competitors") as discover:
            res = self.client.post("/analyze", json={"url": "https://example.com/a", "with_competitors": False})
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertIsNone(body["citation_prediction"])
        self.assertIn("not trained", body["citation_prediction_error"])
        self.assertIsNone(body["competitors"])
        self.assertTrue(body["competitors_skipped"])
        discover.assert_not_called()

    def test_analyze_can_run_without_saving_to_history(self):
        fake = {
            "url": "https://example.com/a", "target_query": "example",
            "overall_geo_score": 50.0, "signals": {}, "metrics": {}, "model_features": {},
            "page": {"domain": "example.com"}, "recommendations": [],
        }
        prediction = {"probability": 0.42, "model_version": "test-v1", "feature_importance": []}
        with patch("api.run_analysis", return_value=dict(fake)), \
                patch("api.predict_citation", return_value=prediction), \
                patch("api.db.connect") as connect:
            res = self.client.post("/analyze", json={"url": "https://example.com/a", "save": False, "with_competitors": False})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["citation_prediction"]["probability"], 0.42)
        self.assertNotIn("id", res.json())
        connect.assert_not_called()

    def test_analyze_rejects_invalid_url(self):
        with patch("api.run_analysis", side_effect=InvalidURLError("bad url")):
            res = self.client.post("/analyze", json={"url": "ftp://x"})
        self.assertEqual(res.status_code, 400)
        self.assertIn("bad url", res.json()["detail"])

    def test_discover_endpoint_returns_candidates(self):
        fake = {"status": "ok", "candidates": [{"url": "https://a.com", "domain": "a.com"}]}
        with patch("api.discover_competitors", return_value=fake) as discover:
            res = self.client.post("/competitors/discover", json={"keyword": "seo guide", "url": "https://example.com", "limit": 20})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["candidates"][0]["domain"], "a.com")
        self.assertEqual(discover.call_args.kwargs["limit"], 8)

    def test_discover_endpoint_validates_input_and_reports_provider_failure(self):
        res = self.client.post("/competitors/discover", json={"keyword": " "})
        self.assertEqual(res.status_code, 400)
        with patch("api.validate_url", side_effect=InvalidURLError("Private or local addresses are not allowed")):
            res = self.client.post("/competitors/discover", json={"keyword": "seo", "url": "http://127.0.0.1"})
        self.assertEqual(res.status_code, 400)
        fake = {"status": "unavailable", "message": "Competitor discovery is temporarily unavailable.", "errors": ["https://x: timeout"]}
        with patch("api.discover_competitors", return_value=fake):
            res = self.client.post("/competitors/discover", json={"keyword": "seo"})
        self.assertEqual(res.status_code, 502)
        self.assertIn("temporarily unavailable", res.json()["detail"])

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

    def _fake_result(self, tag):
        return {
            "url": f"https://example.com/_{tag}", "target_query": "unit test",
            "overall_geo_score": 42.5, "signals": {"structure": 40.0},
            "metrics": {"entity_density": 1.5}, "page": {"domain": "example.com", "title": "Test"},
            "recommendations": [
                {"issue": "Few facts", "recommendation": "Add statistics", "reason": "Quotable", "priority": "high"},
                {"issue": "", "recommendation": "Add sources", "reason": "Verifiable", "priority": "medium"},
            ],
            "recommendations_source": "gemini",
            "citation_prediction": {"probability": 0.37, "model_version": "test-v1", "feature_importance": []},
            "competitors": {
                "status": "ok", "provider": "searxng", "topic": "unit test",
                "candidates": [
                    {"url": "https://competitor-a.com/a", "domain": "competitor-a.com", "title": "A", "snippet": "s1"},
                    {"url": "https://competitor-b.org/b", "domain": "competitor-b.org", "title": "B", "snippet": "s2"},
                    {"url": "https://competitor-a.com/a", "domain": "competitor-a.com", "title": "duplicate", "snippet": ""},
                ],
            },
        }

    def test_analysis_round_trip(self):
        fake = self._fake_result("unittest")
        analysis_id, created_at = self.db.save_analysis(self.conn, fake)
        self.assertIsNotNone(created_at)
        try:
            row = self.db.get_analysis(self.conn, analysis_id)
            self.assertIsNotNone(row)
            self.assertEqual(row["url"], fake["url"])
            self.assertEqual(row["result"]["overall_geo_score"], 42.5)
            self.assertAlmostEqual(row["citation_probability"], 0.37, places=5)
            self.assertEqual(row["recommendation_source"], "gemini")
            listed = self.db.list_analyses(self.conn, limit=5, include_result=False)
            self.assertTrue(any(item["id"] == analysis_id for item in listed))
            self.assertNotIn("result", listed[0])

            with self.conn.cursor() as cur:
                cur.execute("SELECT probability, model_version FROM analysis_citations WHERE analysis_id = %s", (analysis_id,))
                self.assertEqual(cur.fetchone(), (0.37, "test-v1"))
                cur.execute("SELECT url FROM analysis_competitors WHERE analysis_id = %s ORDER BY position", (analysis_id,))
                self.assertEqual([r[0] for r in cur.fetchall()], ["https://competitor-a.com/a", "https://competitor-b.org/b"])
                cur.execute("SELECT recommendation, source FROM analysis_recommendations WHERE analysis_id = %s ORDER BY position", (analysis_id,))
                self.assertEqual(cur.fetchall(), [("Add statistics", "gemini"), ("Add sources", "gemini")])
        finally:
            deleted = self.db.delete_analysis(self.conn, analysis_id)
        self.assertTrue(deleted)
        self.assertIsNone(self.db.get_analysis(self.conn, analysis_id))
        with self.conn.cursor() as cur:
            for table in ("analysis_citations", "analysis_competitors", "analysis_recommendations"):
                cur.execute(f"SELECT count(*) FROM {table} WHERE analysis_id = %s", (analysis_id,))
                self.assertEqual(cur.fetchone()[0], 0, table)

    def test_legacy_result_without_new_fields_still_saves(self):
        fake = {
            "url": "https://example.com/_legacy_unittest", "target_query": "legacy",
            "overall_geo_score": 30.0, "signals": {}, "metrics": {},
            "page": {"domain": "example.com"}, "recommendations": None,
        }
        analysis_id, _ = self.db.save_analysis(self.conn, fake)
        try:
            row = self.db.get_analysis(self.conn, analysis_id)
            self.assertIsNotNone(row)
            self.assertIsNone(row["citation_probability"])
            with self.conn.cursor() as cur:
                cur.execute("SELECT count(*) FROM analysis_citations WHERE analysis_id = %s", (analysis_id,))
                self.assertEqual(cur.fetchone()[0], 0)
        finally:
            self.db.delete_analysis(self.conn, analysis_id)


if __name__ == "__main__":
    unittest.main()
