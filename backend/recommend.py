"""
GEO System - AI Recommendation Engine (Sprint 5)
----------------------------------------------------
Takes a GEO score breakdown (from geo_score.py) and generates
specific, actionable recommendations using an LLM (Gemini).

The LLM receives the documented GEO evaluation results: readability,
semantic relevance, entity coverage, factual density, content structure,
citation quality and credibility, plus the raw measurements behind them.
If the LLM is unavailable (missing key, quota, network error) a factual
rule-based fallback produces recommendations from the same measurements
so the report is never left without guidance.

Setup:
    pip install google-generativeai python-dotenv
    .env: GEMINI_API_KEY=your_key_here   (optional GEMINI_MODEL=...)

Usage:
    python recommend.py <url> ["optional target keyword"]
"""

import os
import sys
import json

from dotenv import load_dotenv
from geo_score import score_url

load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")
DEFAULT_MODEL = "gemini-3.6-flash"

SIGNAL_LABELS = {
    "structure": "Content structure",
    "semantic_relevance": "Semantic relevance",
    "citation_quality": "Citation quality",
    "factual_density": "Factual density",
    "entity_coverage": "Entity coverage",
    "credibility": "Credibility",
    "readability": "Readability",
}


def build_prompt(geo_result: dict, content_snippet: str) -> str:
    """Constructs a focused prompt with the actual numbers and page context."""
    signals = geo_result["signals"]
    weakest = geo_result["weakest_signal"]
    raw = geo_result.get("raw_metrics", {})

    signal_lines = "\n".join(
        f"- {SIGNAL_LABELS.get(key, key)}: {value} / 100"
        for key, value in signals.items()
    )

    return f"""You are a Generative Engine Optimization (GEO) expert. Your job is to help a website improve its likelihood of being cited by AI systems like ChatGPT, Gemini, and Perplexity in response to relevant user queries.

Here is the analysis of a webpage:

URL: {geo_result['url']}
Target query it's being evaluated against: "{geo_result['target_query']}"
Overall GEO Score: {geo_result['overall_geo_score']} / 100

Individual signal scores (0-100 scale):
{signal_lines}

Raw measurements behind those scores:
- Flesch Reading Ease: {raw.get('readability_flesch')}
- Semantic similarity (SBERT cosine x 100): {raw.get('semantic_relevance')}
- Entity density: {raw.get('entity_density')} named entities per 100 words
- Factual density: {raw.get('factual_density')} numbers/statistics per 100 words
- Authoritative links found: {raw.get('authoritative_links')}
- External links found: {raw.get('external_links')}
- Credibility score: {raw.get('credibility')} / 100

The weakest signal is: {weakest}

A short excerpt of the actual page content:
\"\"\"{content_snippet}\"\"\"

Based on this, provide exactly 4 specific, actionable recommendations to improve this page's GEO score, prioritized by impact. Focus especially on fixing the weakest signal ({weakest}) first. For each recommendation, give a one-sentence explanation of WHY it helps with AI citation specifically, not generic SEO advice. Also state the concrete issue you found on the page.

Respond ONLY with a JSON array in this exact format, no other text:
[
  {{"issue": "...", "recommendation": "...", "reason": "...", "priority": "high|medium|low"}},
  ...
]"""


def get_recommendations(geo_result: dict, content_snippet: str) -> list:
    if not API_KEY:
        raise RuntimeError(
            "GEMINI_API_KEY not found. Create a .env file with GEMINI_API_KEY=your_key_here"
        )

    import google.generativeai as genai
    genai.configure(api_key=API_KEY)
    model = genai.GenerativeModel(os.getenv("GEMINI_MODEL", DEFAULT_MODEL))

    prompt = build_prompt(geo_result, content_snippet)
    response = model.generate_content(prompt)

    raw_text = response.text.strip()
    # Strip markdown code fences if the model wraps its JSON in ```json ... ```
    if raw_text.startswith("```"):
        raw_text = raw_text.split("```")[1]
        if raw_text.startswith("json"):
            raw_text = raw_text[4:]
        raw_text = raw_text.strip()

    try:
        parsed = json.loads(raw_text)
        if isinstance(parsed, list):
            cleaned = []
            for item in parsed:
                if isinstance(item, dict) and str(item.get("recommendation", "")).strip():
                    cleaned.append({
                        "issue": str(item.get("issue", "") or ""),
                        "recommendation": str(item.get("recommendation", "")),
                        "reason": str(item.get("reason", "") or ""),
                        "priority": str(item.get("priority", "medium") or "medium").lower(),
                    })
                elif isinstance(item, str) and item.strip():
                    cleaned.append({"issue": "", "recommendation": item.strip(), "reason": "", "priority": "medium"})
            if cleaned:
                return cleaned
    except json.JSONDecodeError:
        pass
    # Fallback: return the raw text so nothing silently fails
    return [{"issue": "", "recommendation": raw_text, "reason": "", "priority": "unknown"}]


def fallback_recommendations(geo_result: dict) -> list:
    """
    Factual recommendations derived directly from the measured signals and
    raw metrics. Used when the LLM call is unavailable so the user still gets
    concrete, truthful guidance.
    """
    signals = geo_result.get("signals", {})
    raw = geo_result.get("raw_metrics", {})
    recs = []

    def add_if_low(key, issue, recommendation, reason):
        score = signals.get(key)
        if score is None:
            return
        if score < 70:
            priority = "high" if score < 45 else "medium"
            recs.append({
                "issue": issue,
                "recommendation": recommendation,
                "reason": reason,
                "priority": priority,
                "_score": score,
            })

    add_if_low(
        "factual_density",
        f"The page contains about {raw.get('factual_density', 0)} numbers or statistics per 100 words.",
        "Add concrete figures, percentages, dates or research findings that support the main claims, and cite where each number comes from.",
        "AI answer engines prefer passages with verifiable statistics because they are easier to quote accurately.",
    )
    add_if_low(
        "entity_coverage",
        f"The page mentions about {raw.get('entity_density', 0)} distinct named entities per 100 words.",
        "Name the specific people, organisations, products, places and standards relevant to the topic instead of using generic descriptions.",
        "Named entities help an LLM connect the page to the entities in a user's question and attribute facts correctly.",
    )
    add_if_low(
        "citation_quality",
        f"The page body has {raw.get('authoritative_links', 0)} authoritative and {raw.get('external_links', 0)} external links.",
        "Link claims to authoritative primary sources such as government, academic, standards or recognised research sites.",
        "Outbound citations make a page more trustworthy and give an answer engine an easy way to verify the source.",
    )
    add_if_low(
        "semantic_relevance",
        f"Semantic similarity between the page and the target query is {signals.get('semantic_relevance', 0)} / 100.",
        "Answer the target question directly in the opening paragraph and use the topic's natural terminology throughout the page.",
        "A close semantic match to the query increases the chance that the passage is retrieved and quoted.",
    )
    add_if_low(
        "credibility",
        f"The credibility score is {signals.get('credibility', 0)} / 100 based on author, description, structured data and ad density.",
        "Add an author byline, a clear meta description and schema.org structured data, and reduce promotional blocks.",
        "These trust signals help both readers and AI systems identify the page as an authoritative source.",
    )
    add_if_low(
        "structure",
        f"The content structure score is {signals.get('structure', 0)} / 100.",
        "Organise the page with a clear H1, descriptive H2/H3 headings, short paragraphs, lists and descriptive image alt text.",
        "Well-structured pages are easier for an LLM to split into passages and attribute to the right section.",
    )
    add_if_low(
        "readability",
        f"The Flesch Reading Ease score is {raw.get('readability_flesch', 0)}.",
        "Use shorter sentences and common words to make the key points easier to read and summarise.",
        "Clear, readable passages are easier for an answer engine to quote without losing meaning.",
    )

    recs.sort(key=lambda r: r["_score"])
    for r in recs:
        r.pop("_score", None)
    if not recs:
        return [{
            "issue": "All measured GEO signals are currently above 70 / 100.",
            "recommendation": "Maintain the current structure, freshness of statistics and source quality, and re-check the page after significant content changes.",
            "reason": "Consistent, well-cited content keeps the page citation-ready as AI answer engines update their indexes.",
            "priority": "low",
        }]
    return recs[:5]


def analyze_and_recommend(url: str, keyword: str = "") -> dict:
    from content_collector import analyze_url

    geo_result = score_url(url, keyword)
    full_result = analyze_url(url, keyword)
    snippet = full_result["full_text"][:800]

    try:
        recommendations = get_recommendations(geo_result, snippet)
        source = "gemini"
    except Exception:
        recommendations = fallback_recommendations(geo_result)
        source = "rule_based"

    return {
        **geo_result,
        "recommendations": recommendations,
        "recommendations_source": source,
    }


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print('Usage: python recommend.py <url> ["optional target keyword"]')
        sys.exit(1)

    target_url = sys.argv[1]
    target_keyword = sys.argv[2] if len(sys.argv) > 2 else ""

    result = analyze_and_recommend(target_url, target_keyword)
    print(json.dumps(result, indent=2, ensure_ascii=False))
