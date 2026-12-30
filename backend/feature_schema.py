"""
GEO System - Shared model feature schema
----------------------------------------
Single source of truth for the features used by the XGBoost citation
probability model and returned by the analysis pipeline. Keeping the
names in one place stops the training script, database view and API
from silently drifting apart.

The first six features describe the retrieved answer passage (what a
generative engine actually reads); the rest are page-level context used
by the literature on AI citations (GEO-16: Semantic HTML, Authority &
Trust, Evidence & Citations).
"""

MODEL_FEATURES = [
    "answer_relevance",
    "passage_statistics",
    "passage_quotations",
    "passage_citations",
    "passage_readability",
    "passage_words",
    "structure_score",
    "credibility",
    "ad_density_percent",
    "word_count",
    "has_author",
    "has_structured_data",
    "entity_density",
    "external_links",
    "authoritative_links",
]

FEATURE_LABELS = {
    "answer_relevance": "Answer relevance (best passage)",
    "passage_statistics": "Passage statistics",
    "passage_quotations": "Passage quotations",
    "passage_citations": "Passage source citations",
    "passage_readability": "Passage readability (Flesch)",
    "passage_words": "Passage length (words)",
    "structure_score": "Page structure",
    "credibility": "Page trust signals",
    "ad_density_percent": "Ad density",
    "word_count": "Page word count",
    "has_author": "Author byline",
    "has_structured_data": "Structured data",
    "entity_density": "Entity density (page)",
    "external_links": "External links (page)",
    "authoritative_links": "Authoritative links (page)",
}

# Values used when a feature is unavailable for a page.
FEATURE_DEFAULTS = {
    "answer_relevance": 0.0,
    "passage_statistics": 0.0,
    "passage_quotations": 0.0,
    "passage_citations": 0.0,
    "passage_readability": 0.0,
    "passage_words": 0,
    "structure_score": 0.0,
    "credibility": 0.0,
    "ad_density_percent": 0.0,
    "word_count": 0,
    "has_author": 0,
    "has_structured_data": 0,
    "entity_density": 0.0,
    "external_links": 0,
    "authoritative_links": 0,
}
