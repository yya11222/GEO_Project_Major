"""
GEO System - Pipeline (shared by the CLI report and the web API)
Runs the full analysis once (single page fetch) and returns JSON-friendly data.
"""

import ipaddress
import socket
from urllib.parse import urlparse

from content_collector import analyze_url
from nlp_features import compute_tfidf_keywords, semantic_relevance_score
from geo_score import compute_geo_score, credibility_score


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
    geo = compute_geo_score(
        structure_score=features["structure_score"],
        readability_flesch=features["readability_flesch"],
        semantic_relevance=semantic,
        credibility=credibility,
    )
    geo_result = {"url": url, "target_query": features["target_query"], **geo}

    tfidf = compute_tfidf_keywords(full_text, reference_corpus=[])

    recommendations, rec_error = None, None
    if with_recommendations:
        try:
            from recommend import get_recommendations
            recommendations = get_recommendations(geo_result, full_text[:800])
        except Exception as e:  # never let the LLM call break the scores
            rec_error = str(e)

    return {
        "url": url,
        "target_query": geo_result["target_query"],
        "overall_geo_score": geo_result["overall_geo_score"],
        "signals": geo_result["signals"],
        "weakest_signal": geo_result["weakest_signal"],
        "page": {
            "title": content["title"],
            "domain": content["domain"],
            "word_count": content["word_count"],
            "has_author": bool(content.get("author")),
            "has_meta_description": bool(content.get("meta_description")),
            "has_structured_data": content["has_structured_data"],
            "ad_density_percent": content["ad_density_percent"],
            "headings": content["headings"]["h1"] + content["headings"]["h2"],
        },
        "top_keywords": [{"term": t, "score": s} for t, s in tfidf[:8]],
        "recommendations": recommendations,
        "recommendations_error": rec_error,
    }
