"""
GEO System - Shared model feature schema
----------------------------------------
Single source of truth for the features used by the XGBoost citation
probability model and returned by the analysis pipeline. Keeping the
names in one place stops the training script, database view and API
from silently drifting apart.
"""

MODEL_FEATURES = [
    "structure_score",
    "readability_flesch",
    "semantic_relevance",
    "credibility",
    "ad_density_percent",
    "word_count",
    "has_author",
    "has_meta_description",
    "has_structured_data",
    "image_alt_coverage_percent",
    "entity_density",
    "factual_density",
    "external_links",
    "authoritative_links",
]

FEATURE_LABELS = {
    "structure_score": "Content structure",
    "readability_flesch": "Readability (Flesch)",
    "semantic_relevance": "Semantic relevance",
    "credibility": "Credibility",
    "ad_density_percent": "Ad density",
    "word_count": "Word count",
    "has_author": "Author byline",
    "has_meta_description": "Meta description",
    "has_structured_data": "Structured data",
    "image_alt_coverage_percent": "Image alt coverage",
    "entity_density": "Entity density",
    "factual_density": "Factual density",
    "external_links": "External links",
    "authoritative_links": "Authoritative links",
}

# Values used when a feature is unavailable for a page. Missing image-alt
# coverage means the page had no images, which contributes nothing.
FEATURE_DEFAULTS = {
    "structure_score": 0.0,
    "readability_flesch": 0.0,
    "semantic_relevance": 0.0,
    "credibility": 0.0,
    "ad_density_percent": 0.0,
    "word_count": 0,
    "has_author": 0,
    "has_meta_description": 0,
    "has_structured_data": 0,
    "image_alt_coverage_percent": 0.0,
    "entity_density": 0.0,
    "factual_density": 0.0,
    "external_links": 0,
    "authoritative_links": 0,
}
