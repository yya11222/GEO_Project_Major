"""
GEO System - GEO Scoring Module (Sprint 4, part 1)
------------------------------------------------------
Implements the GEO Scoring Module described in the project report:
the extracted factual signals are converted to a common 0-100 scale,
weighted, and combined into one overall GEO score.

Signals (all 0-100, derived only from measured page features)
    structure          headings, lists, paragraphs, schema.org data, alt text, ads
    semantic_relevance SBERT cosine similarity between page text and target query
    citation_quality   authoritative + external citations found on the page
    factual_density    numbers / statistics / percentages per 100 words
    entity_coverage    distinct named entities per 100 words (spaCy NER)
    credibility        author byline, meta description, structured data, ad cleanliness
    readability        Flesch Reading Ease, clamped to 0-100

Weights sum to 1.0. They are deliberately explicit and returned with
every result so the score is transparent and explainable.

Usage:
    python geo_score.py <url> ["optional target keyword"]
"""

import sys

from content_collector import analyze_url
from nlp_features import semantic_relevance_score, entity_density


# Weights reflect the relative importance of the documented citation signals.
# Structure and semantic relevance remain the strongest signals; the factual
# and citation signals added in the progress report carry most of the rest.
DEFAULT_WEIGHTS = {
    "structure": 0.18,
    "semantic_relevance": 0.18,
    "citation_quality": 0.16,
    "factual_density": 0.14,
    "entity_coverage": 0.12,
    "credibility": 0.12,
    "readability": 0.10,
}

# Saturation points for the density metrics. A page at or above these values
# earns the full 100 points for that signal. The targets are intentionally
# modest so ordinary reference-style pages can reach a strong score.
ENTITY_DENSITY_SATURATION = 4.0   # distinct named entities per 100 words
FACTUAL_DENSITY_SATURATION = 5.0  # numbers / statistics per 100 words
AUTHORITATIVE_LINK_SATURATION = 5
EXTERNAL_LINK_SATURATION = 10


def _clamp(value, low=0.0, high=100.0):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return low
    if high is None:
        return max(low, value)
    return max(low, min(high, value))


def normalize_readability(flesch_score: float) -> float:
    """Flesch scores can range roughly -inf..121; clamp to a comparable 0-100."""
    return round(_clamp(flesch_score), 2)


def normalize_entity_density(density: float) -> float:
    """Distinct named entities per 100 words, scaled to 0-100."""
    return round(_clamp(_clamp(density, 0, None) / ENTITY_DENSITY_SATURATION * 100), 2)


def normalize_factual_density(density: float) -> float:
    """Numbers / statistics per 100 words, scaled to 0-100."""
    return round(_clamp(_clamp(density, 0, None) / FACTUAL_DENSITY_SATURATION * 100), 2)


def normalize_citation_quality(authoritative_links, external_links) -> float:
    """
    Citation quality from the links actually present in the page body:
      60% weight for links to authoritative sources (gov/edu/reference/research),
      40% weight for other external links.
    """
    auth = _clamp(authoritative_links, 0, None)
    ext = _clamp(external_links, 0, None)
    auth_part = min(auth, AUTHORITATIVE_LINK_SATURATION) / AUTHORITATIVE_LINK_SATURATION * 60
    ext_part = min(ext, EXTERNAL_LINK_SATURATION) / EXTERNAL_LINK_SATURATION * 40
    return round(_clamp(auth_part + ext_part), 2)


def credibility_score(features: dict) -> float:
    """
    0-100 trust score based on measured citation-readiness signals:
    author byline (35), meta description (25), schema.org structured data (20),
    and ad cleanliness (20, or 10 when ads are moderate).
    """
    score = 0
    if features.get("has_author_byline") or features.get("author"):
        score += 35
    if features.get("has_meta_description"):
        score += 25
    if features.get("has_structured_data"):
        score += 20
    ad_density = features.get("ad_density_percent")
    if ad_density is not None:
        if ad_density < 5:
            score += 20
        elif ad_density < 15:
            score += 10
    return min(score, 100)


def compute_geo_score(
    structure_score: float,
    readability_flesch: float,
    semantic_relevance: float,
    credibility: float,
    entity_density: float = 0.0,
    factual_density: float = 0.0,
    authoritative_links: int = 0,
    external_links: int = 0,
    weights: dict = None,
) -> dict:
    """
    Returns the overall GEO score, every normalized signal, weighted
    contributions, the weakest signal, and the raw metrics used. The
    breakdown is what the recommendation engine and dashboard display.
    """
    weights = weights or DEFAULT_WEIGHTS

    raw_signals = {
        "structure": round(_clamp(structure_score), 2),
        "semantic_relevance": round(_clamp(semantic_relevance), 2),
        "citation_quality": normalize_citation_quality(authoritative_links, external_links),
        "factual_density": normalize_factual_density(factual_density),
        "entity_coverage": normalize_entity_density(entity_density),
        "credibility": round(_clamp(credibility), 2),
        "readability": normalize_readability(readability_flesch),
    }

    contributions = {key: raw_signals[key] * weights.get(key, 0.0) for key in raw_signals}
    overall = round(sum(contributions.values()), 2)
    weakest_signal = min(raw_signals, key=raw_signals.get)

    return {
        "overall_geo_score": overall,
        "signals": raw_signals,
        "weighted_contributions": {k: round(v, 2) for k, v in contributions.items()},
        "weakest_signal": weakest_signal,
        "weights_used": weights,
        "scoring_constants": {
            "entity_density_saturation": ENTITY_DENSITY_SATURATION,
            "factual_density_saturation": FACTUAL_DENSITY_SATURATION,
            "authoritative_link_saturation": AUTHORITATIVE_LINK_SATURATION,
            "external_link_saturation": EXTERNAL_LINK_SATURATION,
        },
        "raw_metrics": {
            "structure_score": round(_clamp(structure_score), 2),
            "readability_flesch": round(float(readability_flesch or 0.0), 2),
            "semantic_relevance": round(_clamp(semantic_relevance), 2),
            "credibility": round(_clamp(credibility), 2),
            "entity_density": round(float(entity_density or 0.0), 2),
            "factual_density": round(float(factual_density or 0.0), 2),
            "authoritative_links": int(authoritative_links or 0),
            "external_links": int(external_links or 0),
        },
    }


def score_url(url: str, keyword: str = "") -> dict:
    """End-to-end: analyze a URL and return its full GEO score breakdown."""
    result = analyze_url(url, keyword)
    features = result["geo_features"]
    full_text = result["full_text"]

    semantic = semantic_relevance_score(full_text, features["target_query"])
    credibility = credibility_score(features)
    entity_score = entity_density(full_text)

    geo_result = compute_geo_score(
        structure_score=features["structure_score"],
        readability_flesch=features["readability_flesch"],
        semantic_relevance=semantic,
        credibility=credibility,
        entity_density=entity_score,
        factual_density=features.get("factual_density", 0.0),
        authoritative_links=features.get("authoritative_links", 0),
        external_links=features.get("external_links", 0),
    )

    return {
        "url": url,
        "target_query": features["target_query"],
        **geo_result,
    }


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print('Usage: python geo_score.py <url> ["optional target keyword"]')
        sys.exit(1)

    target_url = sys.argv[1]
    target_keyword = sys.argv[2] if len(sys.argv) > 2 else ""

    import json
    print(json.dumps(score_url(target_url, target_keyword), indent=2, ensure_ascii=False))
