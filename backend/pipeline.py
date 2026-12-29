"""
GEO System - Pipeline (shared by the CLI report and the web API)
Runs the full analysis once (single page fetch) and returns JSON-friendly data.
"""

import ipaddress
import socket
from urllib.parse import urlparse

from content_collector import analyze_url
from nlp_features import compute_tfidf_keywords, semantic_relevance_score, entity_density
from geo_score import compute_geo_score, credibility_score
from feature_schema import MODEL_FEATURES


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
    features = {
        "structure_score": metrics["structure_score"],
        "readability_flesch": metrics["readability_flesch"],
        "semantic_relevance": metrics["semantic_relevance"],
        "credibility": metrics["credibility"],
        "ad_density_percent": metrics["ad_density_percent"],
        "word_count": metrics["word_count"],
        "has_author": int(bool(metrics["has_author"])),
        "has_meta_description": int(bool(metrics["has_meta_description"])),
        "has_structured_data": int(bool(metrics["has_structured_data"])),
        "image_alt_coverage_percent": metrics["image_alt_coverage_percent"] or 0.0,
        "entity_density": metrics["entity_density"],
        "factual_density": metrics["factual_density"],
        "external_links": metrics["external_links"],
        "authoritative_links": metrics["authoritative_links"],
    }
    return {key: features[key] for key in MODEL_FEATURES}


def run_analysis(url: str, keyword: str = "", with_recommendations: bool = True,
                 check_url: bool = True) -> dict:
    if check_url:
        url = validate_url(url)

    result = analyze_url(url, keyword)          # one fetch only
    content = result["content"]
    features = result["geo_features"]
    full_text = result["full_text"]

    semantic = semantic_relevance_score(full_text, features["target_query"])
    credibility = credibility_score(features)
    entity_score = entity_density(full_text)

    metrics = {
        "structure_score": features["structure_score"],
        "readability_flesch": features["readability_flesch"],
        "semantic_relevance": semantic,
        "credibility": credibility,
        "entity_density": entity_score,
        "factual_density": features.get("factual_density", 0.0),
        "external_links": features.get("external_links", 0),
        "authoritative_links": features.get("authoritative_links", 0),
        "ad_density_percent": features["ad_density_percent"],
        "word_count": features["word_count"],
        "image_alt_coverage_percent": features.get("image_alt_coverage_percent"),
        "has_author": bool(features.get("has_author_byline")),
        "has_meta_description": bool(features.get("has_meta_description")),
        "has_structured_data": bool(features.get("has_structured_data")),
    }

    geo = compute_geo_score(
        structure_score=features["structure_score"],
        readability_flesch=features["readability_flesch"],
        semantic_relevance=semantic,
        credibility=credibility,
        entity_density=entity_score,
        factual_density=features.get("factual_density", 0.0),
        authoritative_links=features.get("authoritative_links", 0),
        external_links=features.get("external_links", 0),
    )
    geo_result = {"url": url, "target_query": features["target_query"], **geo}

    tfidf = compute_tfidf_keywords(full_text, reference_corpus=[])

    recommendations, rec_error, rec_source = None, None, None
    if with_recommendations:
        rec_source = "rule_based"
        try:
            from recommend import get_recommendations, fallback_recommendations
            try:
                recommendations = get_recommendations(geo_result, full_text[:800])
                rec_source = "gemini"
            except Exception as e:  # keep the report usable when the LLM is unavailable
                rec_error = str(e)
                recommendations = fallback_recommendations(geo_result)
        except Exception as e:
            rec_error = str(e)

    model_features = _build_model_features(metrics)

    return {
        "url": url,
        "target_query": geo_result["target_query"],
        "overall_geo_score": geo_result["overall_geo_score"],
        "signals": geo_result["signals"],
        "weighted_contributions": geo_result["weighted_contributions"],
        "weights_used": geo_result["weights_used"],
        "weakest_signal": geo_result["weakest_signal"],
        "metrics": geo_result["raw_metrics"] | {
            "ad_density_percent": metrics["ad_density_percent"],
            "word_count": metrics["word_count"],
            "image_alt_coverage_percent": metrics["image_alt_coverage_percent"],
            "has_author": metrics["has_author"],
            "has_meta_description": metrics["has_meta_description"],
            "has_structured_data": metrics["has_structured_data"],
        },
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
        },
        "top_keywords": [{"term": t, "score": s} for t, s in tfidf[:8]],
        "recommendations": recommendations,
        "recommendations_error": rec_error,
        "recommendations_source": rec_source,
    }
