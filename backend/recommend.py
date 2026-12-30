"""
GEO System - AI Recommendation Engine (Sprint 5)
----------------------------------------------------
Takes a GEO v2 score breakdown (from geo_score.py) and generates specific,
actionable recommendations using an LLM (Gemini).

The GEO score is measured on the passage an answer engine retrieves for the
target query: answer relevance, statistics, quotations, inline source
citations and readability. The LLM receives those scores, the raw measurements
behind them and the retrieved passage. If the LLM is unavailable (missing key,
quota, network error) a factual rule-based fallback produces recommendations
from the same measurements so the report is never left without guidance.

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
    "answer_relevance": "Answer relevance (best passage)",
    "statistics": "Statistics in the passage",
    "quotations": "Quotations in the passage",
    "source_citations": "Inline source citations in the passage",
    "readability": "Readability (Flesch)",
}


def build_prompt(geo_result: dict, content_snippet: str) -> str:
    """Constructs a focused prompt with the actual numbers and the retrieved passage."""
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

Individual signal scores (0-100 scale), measured on the passage an answer engine retrieves for the query:
{signal_lines}

Raw measurements behind those scores:
- SBERT similarity between the query and the retrieved passage (x100): {raw.get('answer_relevance')}
- Numbers / statistics in the passage: {raw.get('passage_statistics')} per 100 words
- Quoted statements in the passage: {raw.get('passage_quotations')} per 100 words
- Inline source citations in the passage: {raw.get('passage_citations')} per 100 words
- Flesch Reading Ease of the passage: {raw.get('passage_readability')}

The weakest signal is: {weakest}

The passage the answer engine sees for this query:
\"\"\"{content_snippet}\"\"\"

Based on this, provide exactly 4 specific, actionable recommendations to improve this page's GEO score, prioritized by impact. Focus especially on fixing the weakest signal ({weakest}) first. For each recommendation, give a one-sentence explanation of WHY it helps with AI citation specifically, not generic SEO advice. Also state the concrete issue you found in the passage.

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
    Factual recommendations derived directly from the measured passage signals.
    Used when the LLM call is unavailable so the user still gets concrete,
    truthful guidance.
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
        "answer_relevance",
        f"The passage that best matches the query scores {signals.get('answer_relevance', 0)} / 100 for semantic relevance to the question.",
        "Add a short passage that answers the target question directly, using the question's own terms, and put it near the top of the page.",
        "Retrieval picks the passage an answer engine reads. In our passage-level test, relevance to the query was the signal most closely tied to being cited.",
    )
    add_if_low(
        "statistics",
        f"The passage contains {raw.get('passage_statistics', 0)} numbers or statistics per 100 words.",
        "Add concrete figures, percentages, dates or measured findings to the passage and say where each number comes from.",
        "Adding statistics raised AI visibility by 30-40% in the GEO benchmark (Aggarwal et al., KDD 2024) and gives answer engines verifiable facts to quote.",
    )
    add_if_low(
        "quotations",
        f"The passage contains {raw.get('passage_quotations', 0)} direct quotations per 100 words.",
        "Include short, clearly attributed quotes from named experts, documents or studies in the passage.",
        "Quotation addition was one of the highest-impact methods in the GEO benchmark (Aggarwal et al., KDD 2024), and 'More Quotes' was the strongest strategy in CC-GSEO-Bench (Chen et al., 2025).",
    )
    add_if_low(
        "source_citations",
        f"The passage contains {raw.get('passage_citations', 0)} inline source references per 100 words.",
        "Cite specific claims in the passage inline (named study, report, author-year or numbered reference) instead of leaving them unattributed.",
        "Citing sources was one of the top-performing GEO methods in the GEO benchmark (Aggarwal et al., KDD 2024) and is part of the Evidence & Citations pillar of GEO-16 (Kumar & Palkhouski, 2025).",
    )
    add_if_low(
        "readability",
        f"The Flesch Reading Ease score of the passage is {raw.get('passage_readability', 0)}.",
        "Shorten long sentences and replace rare words so the passage is easy to read and easy for a model to paraphrase.",
        "Fluency optimization improved AI visibility in the GEO benchmark, and clear passages are less likely to be misquoted when summarised.",
    )

    recs.sort(key=lambda r: r["_score"])
    for r in recs:
        r.pop("_score", None)
    if not recs:
        return [{
            "issue": "All measured passage signals are currently above 70 / 100.",
            "recommendation": "Keep the answering passage direct and up to date, refresh statistics and sources, and re-check the page after significant content changes.",
            "reason": "A relevant, well-evidenced passage keeps the page citation-ready as AI answer engines update their indexes.",
            "priority": "low",
        }]
    return recs[:5]


def analyze_and_recommend(url: str, keyword: str = "") -> dict:
    geo_result = score_url(url, keyword)
    snippet = (geo_result.get("evidence_passage") or {}).get("passage", "")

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
