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
from evidence_features import (
    analyze_passage_evidence,
    count_quotations,
    count_source_citations,
    count_statistics,
    passage_features,
    query_coverage,
    retrieve_passage,
    split_passages,
)
from geo_score import (
    DEFAULT_WEIGHTS,
    SIGNAL_KEYS,
    compute_geo_score,
    credibility_score,
    normalize_quotations,
    normalize_readability,
    normalize_source_citations,
    normalize_statistics,
)
from pipeline import InvalidURLError, _build_model_features, validate_url


class GeoScoreTests(unittest.TestCase):
    def test_weights_sum_to_one(self):
        self.assertAlmostEqual(sum(DEFAULT_WEIGHTS.values()), 1.0, places=9)
        self.assertEqual(
            set(DEFAULT_WEIGHTS),
            {"answer_relevance", "statistics", "quotations", "source_citations", "readability"},
        )
        self.assertEqual(set(SIGNAL_KEYS), set(DEFAULT_WEIGHTS))
        self.assertTrue(all(w >= 0 for w in DEFAULT_WEIGHTS.values()))

    def test_normalizers(self):
        self.assertEqual(normalize_statistics(0), 0)
        self.assertEqual(normalize_statistics(2.5), 50)
        self.assertEqual(normalize_statistics(5.0), 100)
        self.assertEqual(normalize_statistics(99), 100)
        self.assertEqual(normalize_statistics(-1), 0)
        self.assertEqual(normalize_statistics(None), 0)
        self.assertEqual(normalize_quotations(1.0), 50)
        self.assertEqual(normalize_quotations(2.0), 100)
        self.assertEqual(normalize_source_citations(1.0), 50)
        self.assertEqual(normalize_source_citations(2.0), 100)
        self.assertEqual(normalize_readability(-30), 0)
        self.assertEqual(normalize_readability(140), 100)
        self.assertEqual(normalize_readability("bad"), 0)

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
        weights = {"answer_relevance": 0.4, "statistics": 0.2, "quotations": 0.1,
                   "source_citations": 0.2, "readability": 0.1}
        geo = compute_geo_score(
            answer_relevance=50, passage_statistics=2.5, passage_quotations=1.0,
            passage_citations=1.0, passage_readability=60, weights=weights,
        )
        self.assertEqual(geo["signals"], {
            "answer_relevance": 50.0, "statistics": 50.0, "quotations": 50.0,
            "source_citations": 50.0, "readability": 60.0,
        })
        self.assertAlmostEqual(geo["overall_geo_score"], 51.0, places=2)
        self.assertEqual(geo["weakest_signal"], "answer_relevance")
        self.assertEqual(geo["raw_metrics"]["passage_statistics"], 2.5)
        self.assertEqual(geo["raw_metrics"]["passage_quotations"], 1.0)
        self.assertEqual(geo["raw_metrics"]["passage_citations"], 1.0)
        self.assertEqual(geo["raw_metrics"]["passage_readability"], 60.0)
        self.assertEqual(geo["weights_used"], weights)
        self.assertIn("weighted_contributions", geo)
        self.assertIn("signal_references", geo)

    def test_overall_score_is_bounded(self):
        low = compute_geo_score(0, 0, 0, 0, -50)
        high = compute_geo_score(200, 50, 50, 50, 200)
        self.assertEqual(low["overall_geo_score"], 0.0)
        self.assertEqual(high["overall_geo_score"], 100.0)


class EvidenceFeatureTests(unittest.TestCase):
    def test_split_passages_overlaps_and_handles_short_text(self):
        self.assertEqual(split_passages(""), [])
        self.assertEqual(split_passages("one two three"), ["one two three"])
        text = " ".join(str(i) for i in range(165))
        chunks = split_passages(text, size=110, stride=55)
        self.assertEqual(len(chunks), 2)
        self.assertEqual(len(chunks[0].split()), 110)
        self.assertTrue(chunks[0].endswith("109"))
        self.assertTrue(chunks[1].startswith("55"))

    def test_counts(self):
        self.assertEqual(count_statistics("Revenue grew 25% to $4.5 million in 2024."), 3)
        self.assertEqual(count_statistics("No numbers here."), 0)
        text = 'He said "the market grew sharply last year" and wrote "ok".'
        self.assertEqual(count_quotations(text), 1)  # "ok" is shorter than three words
        self.assertEqual(count_quotations("no quotes at all"), 0)
        # numbered reference + author-year + "study by" + "et al." each count once
        self.assertEqual(count_source_citations(
            "As shown in the study by Smith et al. (Smith, 2023) and earlier work [1]."), 4)
        self.assertEqual(count_source_citations("Plain sentence with no references."), 0)

    def test_passage_features_and_query_coverage(self):
        passage = (
            'A 2024 survey by Harvard found that 62% of teams use AI. '
            'The lead author said "adoption doubled in one year" in the report.'
        )
        feats = passage_features(passage, "how many teams use AI")
        self.assertGreater(feats["passage_statistics"], 0)
        self.assertEqual(feats["passage_quotations"], round(1 / len(passage.split()) * 100, 2))
        self.assertGreater(feats["passage_citations"], 0)
        self.assertEqual(feats["passage_words"], len(passage.split()))
        self.assertGreater(feats["passage_query_coverage"], 50)
        self.assertEqual(query_coverage("teams use ai", "the and of"), 0.0)
        self.assertEqual(passage_features("", "q")["passage_statistics"], 0.0)

    def test_retrieve_passage_picks_the_most_relevant_chunk(self):
        class FakeModel:
            def encode(self, texts, **kwargs):
                rows = []
                for t in texts:
                    rows.append([1.0, 0.0] if t == "what is geo" else
                                ([0.9, 0.1] if "answer" in t else [0.1, 0.9]))
                arr = np.asarray(rows, dtype=float)
                return arr / np.linalg.norm(arr, axis=1, keepdims=True)

        model = FakeModel()
        text = " ".join(["filler"] * 55 + ["answer"] + ["filler"] * 54 + ["filler"] * 65)
        out = retrieve_passage(text, "what is geo", model=model)
        self.assertIn("answer", out["passage"])
        self.assertEqual(out["n_passages"], len(split_passages(text)))
        self.assertGreater(out["similarity"], 0.9)
        evidence = analyze_passage_evidence(text, "what is geo", model=model)
        self.assertAlmostEqual(evidence["answer_relevance"], round(out["similarity"] * 100, 2), places=1)
        self.assertIn("passage_statistics", evidence)


class PipelineTests(unittest.TestCase):
    def test_model_feature_vector_matches_schema(self):
        metrics = {
            "answer_relevance": 62, "passage_statistics": 3.1, "passage_readability": 55,
            "passage_words": 108, "structure_score": 75, "credibility": 60,
            "ad_density_percent": 2, "word_count": 900, "has_author": True,
            "has_structured_data": True, "entity_density": 2.2, "external_links": 8,
            "authoritative_links": 3,
        }
        vector = _build_model_features(metrics)
        self.assertEqual(list(vector.keys()), MODEL_FEATURES)
        self.assertEqual(vector["has_author"], 1)
        self.assertEqual(vector["answer_relevance"], 62)
        self.assertEqual(vector["passage_statistics"], 3.1)
        self.assertEqual(vector["passage_quotations"], 0.0)
        self.assertEqual(vector["passage_citations"], 0.0)
        self.assertEqual(vector["passage_words"], 108)
        self.assertEqual(vector["entity_density"], 2.2)
        self.assertEqual(vector["authoritative_links"], 3)

    def test_validate_url_rejects_unsafe_schemes_and_private_hosts(self):
        for bad in ["ftp://example.com", "not a url", "http://127.0.0.1/", "http://localhost/"]:
            with self.assertRaises(InvalidURLError, msg=bad):
                validate_url(bad)


class RecommendTests(unittest.TestCase):
    GEO = {
        "url": "https://example.com/a", "target_query": "example topic", "overall_geo_score": 42.0,
        "weakest_signal": "statistics",
        "signals": {"answer_relevance": 55, "statistics": 20, "quotations": 40,
                    "source_citations": 30, "readability": 50},
        "raw_metrics": {"answer_relevance": 55.0, "passage_statistics": 1.0,
                        "passage_quotations": 0.8, "passage_citations": 0.6,
                        "passage_readability": 45.0},
    }

    def test_prompt_uses_measured_signals(self):
        import recommend
        prompt = recommend.build_prompt(self.GEO, "page excerpt")
        self.assertIn("Statistics in the passage: 20 / 100", prompt)
        self.assertIn("The weakest signal is: statistics", prompt)
        self.assertIn("1.0 per 100 words", prompt)
        self.assertIn("Quoted statements in the passage", prompt)
        self.assertIn("page excerpt", prompt)

    def test_fallback_prioritises_weakest_measured_signal(self):
        import recommend
        recs = recommend.fallback_recommendations(self.GEO)
        self.assertGreaterEqual(len(recs), 1)
        for rec in recs:
            self.assertEqual(set(rec), {"issue", "recommendation", "reason", "priority"})
        self.assertIn("1.0", recs[0]["issue"])
        self.assertEqual(recs[0]["priority"], "high")

    def test_fallback_returns_low_priority_when_all_signals_are_healthy(self):
        import recommend
        strong = dict(self.GEO, signals={k: 85 for k in self.GEO["signals"]})
        recs = recommend.fallback_recommendations(strong)
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0]["priority"], "low")


class PredictTests(unittest.TestCase):
    def test_build_vector_fills_missing_and_bad_values(self):
        names = ["answer_relevance", "passage_statistics", "has_author"]
        vector = predict.build_vector(
            {"answer_relevance": 55, "passage_statistics": float("nan")}, names
        )
        self.assertEqual(vector.shape, (1, 3))
        self.assertEqual(float(vector[0][0]), 55.0)
        self.assertEqual(float(vector[0][1]), FEATURE_DEFAULTS["passage_statistics"])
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
            "answer_relevance": 70, "passage_statistics": 3.0, "passage_quotations": 1.0,
            "passage_citations": 0.8, "passage_readability": 55, "passage_words": 110,
            "structure_score": 80, "credibility": 60, "ad_density_percent": 1,
            "word_count": 1200, "has_author": 1, "has_structured_data": 1,
            "entity_density": 2.5, "external_links": 10, "authoritative_links": 4,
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
            "overall_geo_score": 50.0, "signals": {"answer_relevance": 50.0},
            "metrics": {}, "model_features": {"answer_relevance": 50},
            "page": {"domain": "example.com"},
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
        self.assertEqual(predict_mock.call_args.args[0]["answer_relevance"], 50)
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
            f.update({"has_author": int(i % 2), "has_structured_data": 0})
            y = int(f["answer_relevance"] > 50)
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
        self.assertIn("question-grouped stratified 4-fold", metrics["evaluation"])
        self.assertEqual(len(metrics["fold_roc_auc"]), 4)
        self.assertIn("average_precision", metrics)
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
