"""
GEO System - GEO Scoring Module, evidence-based (v2)
-----------------------------------------------------
The score is computed from the passage a generative engine would actually
read, not from whole-page averages. See docs/EVIDENCE.md for the references
and the validation results behind every signal.

Signals (0-100)
    answer_relevance    SBERT cosine between the query and the page's most
                        relevant passage ("answer relevance" / retrieval)
    statistics          numbers and percentages per 100 words in that passage
                        (Aggarwal et al. 2024: Statistics Addition)
    quotations          quoted statements per 100 words in that passage
                        (Aggarwal et al. 2024: Quotation Addition;
                        Chen et al. 2025: CC-GSEO-Bench "More Quotes")
    source_citations    inline source references per 100 words in that passage
                        (Aggarwal et al. 2024: Cite Sources)
    readability         Flesch Reading Ease of that passage (Flesch 1948;
                        Aggarwal et al. 2024: Fluency / Easy-to-Understand)

Weights are fitted with non-negative logistic regression on passage-level
Gemini citation labels and validated with question-grouped cross-validation
(backend/validate_geo_v2.py; 202 page-question pairs, 30 questions, 3 shuffled
runs). On that data only answer_relevance and readability kept a positive
weight; statistics, quotations and source_citations were fitted to zero.
That is an honest, modest result: with these weights the score's in-sample ROC
AUC is 0.56, and the honest question-grouped cross-validation of the 5-signal
procedure is 0.53 (relevance only 0.54), where 0.50 is chance. The three
zero-weight signals still have strong support in published GEO experiments
(see docs/EVIDENCE.md). They are kept as measured, displayed
signals and drive the recommendations, but they do not move the validated
score until newer data gives them weight.

Page-level checks (structure, author/authority, structured data, links, ads)
are reported separately by credibility_score()/structure_score() as
literature-based diagnostics; the answer model never saw them, so they are
not part of this score.

Usage:
    python geo_score.py <url> ["optional target keyword"]
"""

import sys

from content_collector import analyze_url
from evidence_features import (
    CITATIONS_SATURATION, QUOTATIONS_SATURATION, STATISTICS_SATURATION,
    analyze_passage_evidence, clamp, normalize_density,
)

MODEL_VERSION = "geo-v2-passage-evidence"

# Fitted by validate_geo_v2.py on data/dataset_v2.csv (passage-level Gemini
# citations, 202 page-question pairs, 30 questions x 3 shuffled runs; output
# saved in data/geo_v2_weights.json). Non-negative logistic regression gives
# statistics, quotations and source_citations zero weight on this data. Replace
# through a new validation run, never by hand. They sum to 1.0.
DEFAULT_WEIGHTS = {
    "answer_relevance": 0.7696,
    "statistics": 0.0,
    "quotations": 0.0,
    "source_citations": 0.0,
    "readability": 0.2304,
}

SIGNAL_KEYS = list(DEFAULT_WEIGHTS)

# Short pointer to the published evidence behind each signal (full references
# are in docs/EVIDENCE.md).
SIGNAL_REFERENCES = {
    "answer_relevance": "Retrieval relevance (Google AI features guide; Karpukhin et al. 2020)",
    "statistics": "Aggarwal et al. 2024 (KDD): Statistics Addition",
    "quotations": "Aggarwal et al. 2024 (KDD): Quotation Addition; Chen et al. 2025: CC-GSEO-Bench",
    "source_citations": "Aggarwal et al. 2024 (KDD): Cite Sources; Kumar & Palkhouski 2025: GEO-16",
    "readability": "Flesch 1948; Aggarwal et al. 2024 (KDD): Fluency Optimization",
}


def _clamp(value, low=0.0, high=100.0):
    return clamp(value, low, high)


def normalize_readability(flesch_score) -> float:
    """Flesch scores can range roughly -inf..121; clamp to a comparable 0-100."""
    return round(_clamp(flesch_score), 2)


def normalize_statistics(density) -> float:
    return normalize_density(density, STATISTICS_SATURATION)


def normalize_quotations(density) -> float:
    return normalize_density(density, QUOTATIONS_SATURATION)


def normalize_source_citations(density) -> float:
    return normalize_density(density, CITATIONS_SATURATION)


def normalize_factual_density(density) -> float:
    """Backward-compatible name: full-page numbers per 100 words -> 0-100."""
    return normalize_statistics(density)


def credibility_score(features: dict) -> float:
    """
    Page-level trust check, 0-100: author byline (35), meta description (25),
    schema.org structured data (20) and ad cleanliness (20, or 10 when ads are
    moderate). Kept as a literature-based diagnostic (GEO-16 Authority & Trust,
    Google E-E-A-T); it is NOT part of the validated passage evidence score.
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
    answer_relevance: float = 0.0,
    passage_statistics: float = 0.0,
    passage_quotations: float = 0.0,
    passage_citations: float = 0.0,
    passage_readability: float = 0.0,
    weights: dict = None,
) -> dict:
    """
    Combine the measured passage evidence into the overall GEO score.
    Raw measurements are densities (per 100 words) or a 0-100 relevance /
    Flesch value; `signals` holds the normalized 0-100 values.
    """
    weights = weights or DEFAULT_WEIGHTS

    raw_signals = {
        "answer_relevance": round(_clamp(answer_relevance), 2),
        "statistics": normalize_statistics(passage_statistics),
        "quotations": normalize_quotations(passage_quotations),
        "source_citations": normalize_source_citations(passage_citations),
        "readability": normalize_readability(passage_readability),
    }
    contributions = {key: raw_signals[key] * weights.get(key, 0.0) for key in raw_signals}
    total_weight = sum(weights.get(key, 0.0) for key in raw_signals) or 1.0
    overall = round(sum(contributions.values()) / total_weight, 2)
    # Only signals that actually carry weight can be the weakest part of the
    # score; zero-weight signals are reported separately as diagnostics.
    weighted_keys = [k for k in raw_signals if weights.get(k, 0.0) > 0] or list(raw_signals)
    weakest_signal = min(weighted_keys, key=raw_signals.get)

    return {
        "model_version": MODEL_VERSION,
        "overall_geo_score": overall,
        "signals": raw_signals,
        "weighted_contributions": {k: round(v, 2) for k, v in contributions.items()},
        "weakest_signal": weakest_signal,
        "weights_used": {k: weights.get(k, 0.0) for k in raw_signals},
        "scoring_constants": {
            "statistics_saturation": STATISTICS_SATURATION,
            "quotations_saturation": QUOTATIONS_SATURATION,
            "source_citations_saturation": CITATIONS_SATURATION,
        },
        "raw_metrics": {
            "answer_relevance": round(_clamp(answer_relevance), 2),
            "passage_statistics": round(float(passage_statistics or 0.0), 2),
            "passage_quotations": round(float(passage_quotations or 0.0), 2),
            "passage_citations": round(float(passage_citations or 0.0), 2),
            "passage_readability": round(float(passage_readability or 0.0), 2),
        },
        "signal_references": SIGNAL_REFERENCES,
    }


def score_url(url: str, keyword: str = "") -> dict:
    """End-to-end: fetch a URL, retrieve its answer passage and score it."""
    result = analyze_url(url, keyword)
    features = result["geo_features"]
    full_text = result["full_text"]
    query = features["target_query"]

    evidence = analyze_passage_evidence(full_text, query)
    geo_result = compute_geo_score(
        answer_relevance=evidence["answer_relevance"],
        passage_statistics=evidence["passage_statistics"],
        passage_quotations=evidence["passage_quotations"],
        passage_citations=evidence["passage_citations"],
        passage_readability=evidence["passage_readability"],
    )

    return {
        "url": url,
        "target_query": query,
        **geo_result,
        "evidence_passage": evidence,
    }


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print('Usage: python geo_score.py <url> ["optional target keyword"]')
        sys.exit(1)

    target_url = sys.argv[1]
    target_keyword = sys.argv[2] if len(sys.argv) > 2 else ""

    import json
    print(json.dumps(score_url(target_url, target_keyword), indent=2, ensure_ascii=False))
