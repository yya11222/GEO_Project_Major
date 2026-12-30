"""
GEO System - Passage-level evidence features
--------------------------------------------
A generative engine does not read a whole page: retrieval selects the
passage(s) that best match the query and the answer model cites the sources
whose passage answers best. These helpers reproduce that first step and
measure the content signals that the GEO literature found to matter:

  answer_relevance    SBERT cosine between the query and the page's most
                      relevant passage (retrieval relevance; the only signal
                      that already predicted citations in the v1 dataset)
  passage_statistics  numbers / percentages per 100 words in that passage
                      (Aggarwal et al. 2024, "Statistics Addition")
  passage_quotations  quoted statements per 100 words (Aggarwal et al. 2024,
                      "Quotation Addition")
  passage_citations   inline source references - numbered citations,
                      author-year citations, "according to ...", named
                      studies/reports (Aggarwal et al. 2024, "Cite Sources")
  passage_readability Flesch Reading Ease of the passage (Flesch 1948;
                      Aggarwal et al. 2024, "Easy-to-Understand")

Every function is deterministic and only reads text the caller already has,
so the same numbers are produced during dataset building, evaluation and a
live /analyze request.
"""

import re

import numpy as np

from content_collector import flesch_reading_ease
from nlp_features import get_sbert_model

PASSAGE_WORDS = 110
PASSAGE_STRIDE = 55
MAX_TEXT_CHARS = 20000

# Saturation points for converting densities to a 0-100 scale.
STATISTICS_SATURATION = 5.0   # numbers/percentages per 100 words
QUOTATIONS_SATURATION = 2.0   # quoted spans per 100 words
CITATIONS_SATURATION = 2.0    # inline source references per 30 words? per 100 words

NUMBER_RE = re.compile(r"\b\d+(?:[.,]\d+)*%?")
QUOTE_RE = re.compile(r"[\u201c\"]([^\u201d\"]{15,400})[\u201d\"]")
CITATION_PATTERNS = [
    re.compile(r"\[\d{1,3}\]"),                                            # [1]
    re.compile(r"\([A-Z][A-Za-z\-']+(?:\s+et al\.?|\s+and\s+[A-Z][A-Za-z\-']+|"
               r"\s*&\s*[A-Z][A-Za-z\-']+)?,?\s+(?:19|20)\d{2}[a-z]?\)"),   # (Smith, 2023)
    re.compile(r"\baccording to\b", re.I),
    re.compile(r"\b(?:study|research|report|survey|analysis|paper|review|data)\b"
               r"[^.]{0,40}\b(?:by|from|published|shows|found|suggests|finds)\b", re.I),
    re.compile(r"\bet al\.", re.I),
    re.compile(r"https?://\S+"),
    re.compile(r"\b(?:source|sources|reference|references)\s*:", re.I),
]

STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "is", "are",
    "was", "were", "with", "as", "by", "this", "that", "it", "be", "at", "from",
    "what", "how", "does", "do", "why", "when", "where", "which", "who", "you",
    "your", "can", "could", "should", "would", "will", "about", "into", "than",
    "then", "there", "their", "they", "them", "its", "has", "have", "had",
}


def clamp(value, low=0.0, high=100.0):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return low
    if high is None:
        return max(low, value)
    return max(low, min(high, value))


def split_passages(text: str, size: int = PASSAGE_WORDS, stride: int = PASSAGE_STRIDE):
    """Overlapping word windows. A short text stays a single passage."""
    words = (text or "").split()
    if not words:
        return []
    if len(words) <= size:
        return [" ".join(words)]
    return [" ".join(words[i:i + size]) for i in range(0, len(words) - size + 1, stride)]


def count_statistics(text: str) -> int:
    """Numbers, percentages and quantities (same rule as content_collector.factual_density)."""
    return len(NUMBER_RE.findall(text or ""))


def count_quotations(text: str) -> int:
    """Quoted spans of at least three words, straight or curly double quotes."""
    return sum(1 for span in QUOTE_RE.findall(text or "") if len(span.split()) >= 3)


def count_source_citations(text: str) -> int:
    """Inline references to external sources inside a passage."""
    text = text or ""
    total = 0
    for pattern in CITATION_PATTERNS:
        total += len(pattern.findall(text))
    return total


def query_terms(query: str) -> list:
    return [w for w in re.findall(r"[a-z0-9]+", (query or "").lower())
            if len(w) > 2 and w not in STOPWORDS]


def query_coverage(text: str, query: str) -> float:
    """Share of meaningful query terms that appear in the text (0..1)."""
    terms = query_terms(query)
    if not terms:
        return 0.0
    low = (text or "").lower()
    return sum(1 for t in terms if t in low) / len(terms)


def _per_100_words(count: int, words: int) -> float:
    return round(count / words * 100, 2) if words else 0.0


def passage_features(passage: str, query: str = "") -> dict:
    """Measure every evidence signal on one passage."""
    words = max(len((passage or "").split()), 1)
    return {
        "passage_statistics": _per_100_words(count_statistics(passage), words),
        "passage_quotations": _per_100_words(count_quotations(passage), words),
        "passage_citations": _per_100_words(count_source_citations(passage), words),
        "passage_readability": round(flesch_reading_ease(passage), 2),
        "passage_query_coverage": round(query_coverage(passage, query) * 100, 2),
        "passage_words": len((passage or "").split()),
    }


def _encode(texts, model):
    return model.encode(texts, normalize_embeddings=True, batch_size=64,
                        show_progress_bar=False)


def retrieve_passage(text: str, query: str, model=None, query_vec=None):
    """
    Pick the passage of `text` that is most similar to `query` (SBERT cosine).
    Returns the passage, its similarity (0..1), the mean similarity of all
    passages, and the number of passages considered.
    """
    text = (text or "")[:MAX_TEXT_CHARS]
    chunks = split_passages(text)
    if not chunks or not (query or "").strip():
        return {"passage": text[:900], "similarity": 0.0, "mean_similarity": 0.0,
                "top3_similarity": 0.0, "n_passages": len(chunks)}
    model = model or get_sbert_model()
    if query_vec is None:
        query_vec = _encode([query], model)[0]
    emb = _encode(chunks, model)
    sims = emb @ query_vec
    best = int(np.argmax(sims))
    top3 = float(np.mean(np.sort(sims)[-3:]))
    return {
        "passage": chunks[best],
        "similarity": float(sims[best]),
        "mean_similarity": float(np.mean(sims)),
        "top3_similarity": top3,
        "n_passages": len(chunks),
    }


def normalize_density(value, saturation):
    return round(clamp(clamp(value, 0, None) / saturation * 100), 2)


def analyze_passage_evidence(text: str, query: str, model=None):
    """
    Retrieval + evidence features in one call (used by the evaluation script
    and, through score_from_metrics, by the live pipeline).
    """
    retrieved = retrieve_passage(text, query, model=model)
    feats = passage_features(retrieved["passage"], query)
    return {
        "passage": retrieved["passage"],
        "answer_relevance": round(clamp(retrieved["similarity"] * 100), 2),
        "mean_chunk_relevance": round(clamp(retrieved["mean_similarity"] * 100), 2),
        "passage_top3_relevance": round(clamp(retrieved["top3_similarity"] * 100), 2),
        "n_passages": retrieved["n_passages"],
        **feats,
    }
