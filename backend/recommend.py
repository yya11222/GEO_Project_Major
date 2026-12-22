"""
GEO System - AI Recommendation Engine (Sprint 5)
----------------------------------------------------
Takes a GEO score breakdown (from geo_score.py) and generates
specific, actionable recommendations using an LLM (Gemini).

This corresponds to the "Generative AI Module" / "AI-Based
Recommendation Generation" functional requirement in the report --
it does NOT predict citation probability (that's XGBoost's job in
Sprint 4 part 2), it explains WHY the score is what it is and HOW
to improve it, in human-readable form.

Setup:
    pip install google-generativeai python-dotenv
    Create a .env file in the same folder with:
        GEMINI_API_KEY=your_key_here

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


def build_prompt(geo_result: dict, content_snippet: str) -> str:
    """
    Constructs a focused prompt: give the LLM the actual numbers and
    context, not just a vague "improve this" ask -- specific inputs
    produce specific, actionable outputs.
    """
    signals = geo_result["signals"]
    weakest = geo_result["weakest_signal"]

    return f"""You are a Generative Engine Optimization (GEO) expert. Your job is to help a website improve its likelihood of being cited by AI systems like ChatGPT, Gemini, and Perplexity in response to relevant user queries.

Here is the analysis of a webpage:

URL: {geo_result['url']}
Target query it's being evaluated against: "{geo_result['target_query']}"
Overall GEO Score: {geo_result['overall_geo_score']} / 100

Individual signal scores (0-100 scale):
- Structure (headings, lists, formatting): {signals['structure']}
- Readability (Flesch Reading Ease): {signals['readability']}
- Semantic relevance to the target query: {signals['semantic_relevance']}
- Credibility (author byline, meta description, low ad density): {signals['credibility']}

The weakest signal is: {weakest}

A short excerpt of the actual page content:
\"\"\"{content_snippet}\"\"\"

Based on this, provide exactly 4 specific, actionable recommendations to improve this page's GEO score, prioritized by impact. Focus especially on fixing the weakest signal ({weakest}) first. For each recommendation, give a one-sentence explanation of WHY it helps with AI citation specifically, not generic SEO advice.

Respond ONLY with a JSON array in this exact format, no other text:
[
  {{"recommendation": "...", "reason": "...", "priority": "high|medium|low"}},
  ...
]"""


def get_recommendations(geo_result: dict, content_snippet: str) -> list:
    if not API_KEY:
        raise RuntimeError(
            "GEMINI_API_KEY not found. Create a .env file with GEMINI_API_KEY=your_key_here"
        )

    import google.generativeai as genai
    genai.configure(api_key=API_KEY)
    model = genai.GenerativeModel("gemini-3.6-flash")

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
        return json.loads(raw_text)
    except json.JSONDecodeError:
        # Fallback: return the raw text so nothing silently fails
        return [{"recommendation": raw_text, "reason": "", "priority": "unknown"}]


def analyze_and_recommend(url: str, keyword: str = "") -> dict:
    geo_result = score_url(url, keyword)

    # need a content snippet for the prompt -- re-fetch via score_url's
    # underlying call is wasteful, so we recompute lightly here instead
    from content_collector import analyze_url
    full_result = analyze_url(url, keyword)
    snippet = full_result["full_text"][:800]

    recommendations = get_recommendations(geo_result, snippet)

    return {
        **geo_result,
        "recommendations": recommendations,
    }


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print('Usage: python recommend.py <url> ["optional target keyword"]')
        sys.exit(1)

    target_url = sys.argv[1]
    target_keyword = sys.argv[2] if len(sys.argv) > 2 else ""

    result = analyze_and_recommend(target_url, target_keyword)
    print(json.dumps(result, indent=2, ensure_ascii=False))
