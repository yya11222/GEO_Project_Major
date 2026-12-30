"""
GEO System - Pipeline (shared by the CLI report and the web API)
Runs the full analysis once (single page fetch) and returns JSON-friendly data.

Scoring happens on the passage a generative engine would retrieve for the
target query (evidence_features.analyze_passage_evidence), so statistics,
quotations, source citations and readability are measured where they matter.
"""

import ipaddress
import socket
from urllib.parse import urlparse

from content_collector import analyze_url
from evidence_features import analyze_passage_evidence
from feature_schema import MODEL_FEATURES, FEATURE_DEFAULTS
from geo_score import compute_geo_score, credibility_score
from nlp_features import compute_tfidf_keywords, entity_density, semantic_relevance_score


class InvalidURLError(ValueError):
    pass


def validate_url(url: str) -> str:
    """
    Only allow public http(s) URLs. Because the server fetches whatever URL
    a visitor submits, we block localhost / private network addresses so the
    public API cannot be used to probe internal services (SSRF protection).
    """
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise InvalidURLError("URL must start with http:// or https://")

    try:
        infos = socket.getaddrinfo(parsed.hostname, None)
    except socket.gaierror:
        raise InvalidURLError("Could not resolve that hostname")

    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            raise InvalidURLError("Private or local addresses are not allowed")

    return url.strip()


def _build_model_features(metrics: dict) -> dict:
    """Build the exact numeric feature vector the citation model was trained on."""
    vector = {}
    for key in MODEL_FEATURES:
        value = metrics.get(key, FEATURE_DEFAULTS[key])
        if value is None:
            value = FEATURE_DEFAULTS[key]
        if key in ("has_author", "has_structured_data"):
            value = int(bool(value))
        vector[key] = value
    return vector


def run_analysis(url: str, keyword: str = "", with_recommendations: bool = True,
                 check_url: bool = True) -> dict:
    if check_url:
        url = validate_url(url)

    result = analyze_url(url, keyword)          # one fetch only
    content = result["content"]
    features = result["geo_features"]
    full_text = result["full_text"]
    query = features["target_query"]

    # Retrieval + evidence measurements on the passage an answer engine reads.
    evidence = analyze_passage_evidence(full_text, query)
    credibility = credibility_score(features)
    entity_score = entity_density(full_text)
    semantic_doc = semantic_relevance_score(full_text, query)

    geo = compute_geo_score(
        answer_relevance=evidence["answer_relevance"],
        passage_statistics=evidence["passage_statistics"],
        passage_quotations=evidence["passage_quotations"],
        passage_citations=evidence["passage_citations"],
        passage_readability=evidence["passage_readability"],
    )
    geo_result = {"url": url, "target_query": query, **geo}

    # Raw measurements: the first block is the citation model's feature schema.
    metrics = {
        "answer_relevance": evidence["answer_relevance"],
        "passage_statistics": evidence["passage_statistics"],
        "passage_quotations": evidence["passage_quotations"],
        "passage_citations": evidence["passage_citations"],
        "passage_readability": evidence["passage_readability"],
        "passage_words": evidence["passage_words"],
        "structure_score": features["structure_score"],
        "credibility": credibility,
        "ad_density_percent": features["ad_density_percent"],
        "word_count": features["word_count"],
        "has_author": bool(features.get("has_author_byline")),
        "has_structured_data": bool(features.get("has_structured_data")),
        "entity_density": entity_score,
        "external_links": int(features.get("external_links", 0) or 0),
        "authoritative_links": int(features.get("authoritative_links", 0) or 0),
        # Extra page-level measurements (diagnostics, not model inputs).
        "readability_flesch": features["readability_flesch"],
        "semantic_relevance": semantic_doc,
        "factual_density": features.get("factual_density", 0.0),
        "has_meta_description": bool(features.get("has_meta_description")),
        "image_alt_coverage_percent": features.get("image_alt_coverage_percent"),
        "passage_query_coverage": evidence["passage_query_coverage"],
        "mean_chunk_relevance": evidence["mean_chunk_relevance"],
        "passage_top3_relevance": evidence["passage_top3_relevance"],
        "n_passages": evidence["n_passages"],
    }

    tfidf = compute_tfidf_keywords(full_text, reference_corpus=[])

    rec_input = {**geo_result, "raw_metrics": {**geo["raw_metrics"], "evidence_passage": evidence["passage"]}}

    recommendations, rec_error, rec_source = None, None, None
    if with_recommendations:
        rec_source = "rule_based"
        try:
            from recommend import get_recommendations, fallback_recommendations
            try:
                recommendations = get_recommendations(rec_input, evidence["passage"])
                rec_source = "gemini"
            except Exception as e:  # keep the report usable when the LLM is unavailable
                rec_error = str(e)
                recommendations = fallback_recommendations(rec_input)
        except Exception as e:
            rec_error = str(e)

    model_features = _build_model_features(metrics)

    return {
        "url": url,
        "target_query": query,
        "model_version": geo["model_version"],
        "overall_geo_score": geo["overall_geo_score"],
        "signals": geo["signals"],
        "weighted_contributions": geo["weighted_contributions"],
        "weights_used": geo["weights_used"],
        "weakest_signal": geo["weakest_signal"],
        "scoring_constants": geo["scoring_constants"],
        "signal_references": geo["signal_references"],
        "evidence_passage": {
            "text": evidence["passage"],
            "answer_relevance": evidence["answer_relevance"],
            "n_passages": evidence["n_passages"],
            "mean_chunk_relevance": evidence["mean_chunk_relevance"],
            "top3_relevance": evidence["passage_top3_relevance"],
        },
        "metrics": geo["raw_metrics"] | metrics,
        "model_features": model_features,
        "page": {
            "title": content["title"],
            "domain": content["domain"],
            "word_count": content["word_count"],
            "has_author": bool(content.get("author")),
            "has_meta_description": bool(content.get("meta_description")),
            "has_structured_data": content["has_structured_data"],
            "ad_density_percent": content["ad_density_percent"],
            "headings": content["headings"]["h1"] + content["headings"]["h2"],
            "entity_density": entity_score,
            "factual_density": features.get("factual_density", 0.0),
            "external_links": features.get("external_links", 0),
            "authoritative_links": features.get("authoritative_links", 0),
            "readability_flesch": features["readability_flesch"],
            "structure_score": features["structure_score"],
            "credibility": credibility,
        },
        "top_keywords": [{"term": t, "score": s} for t, s in tfidf[:8]],
        "recommendations": recommendations,
        "recommendations_error": rec_error,
        "recommendations_source": rec_source,
    }
