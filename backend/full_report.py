"""
GEO System - Unified Dashboard (Demo Entry Point)
-----------------------------------------------------
Combines everything built so far into ONE visual report:
  - geo_score.py       -> overall weighted GEO score + signal breakdown
  - recommend.py       -> AI-generated recommendations (Gemini)
  - content_collector  -> page metadata, headings
  - nlp_features        -> TF-IDF keywords

This is the main script to run for the Tuesday demo.

If the Gemini API key/call fails for any reason (no internet during
the demo, quota issue, etc.), the report still renders fully with
scores -- recommendations gracefully show an explanatory message
instead of crashing the whole demo.

Usage:
    python full_report.py <url> ["optional target keyword"]
"""

import sys
from geo_score import score_url
from content_collector import analyze_url
from nlp_features import compute_tfidf_keywords


def score_color(score: float) -> str:
    if score >= 70:
        return "#2e7d32"
    if score >= 40:
        return "#f9a825"
    return "#c62828"


SIGNAL_LABELS = {
    "answer_relevance": "Answer Relevance (SBERT)",
    "statistics": "Statistics in passage",
    "quotations": "Quotations in passage",
    "source_citations": "Source citations in passage",
    "readability": "Readability",
}


def get_recommendations_safe(geo_result: dict, content_snippet: str):
    """
    Attempts to get LLM recommendations. Never lets a failure crash
    the whole report -- returns a graceful fallback message instead.
    """
    try:
        from recommend import get_recommendations
        return get_recommendations(geo_result, content_snippet), None
    except Exception as e:
        return None, str(e)


def build_html(geo_result: dict, content: dict, tfidf_terms: list,
                recommendations, recommendations_error) -> str:

    overall = geo_result["overall_geo_score"]
    signals = geo_result["signals"]
    weakest = geo_result["weakest_signal"]

    metrics_html = "".join(
        f"""<div class="metric">
              <div class="value" style="color:{score_color(v)}">{round(v, 1)}</div>
              <div class="name">{SIGNAL_LABELS.get(k, k)}{'  ⚠' if k == weakest else ''}</div>
            </div>"""
        for k, v in signals.items()
    )

    tfidf_html = "".join(
        f"<span class='chip'>{term} <b>{s}</b></span>" for term, s in tfidf_terms[:8]
    ) or "<span class='chip'><i>Not enough text to score</i></span>"

    headings_html = "".join(
        f"<li>{h}</li>" for h in content["headings"]["h1"] + content["headings"]["h2"]
    ) or "<li><i>No headings found</i></li>"

    if recommendations:
        priority_color = {"high": "#c62828", "medium": "#f9a825", "low": "#2e7d32"}
        rec_html = "".join(
            f"""<div class="rec">
                  <span class="priority" style="background:{priority_color.get(r.get('priority','medium'), '#999')}">{r.get('priority','—').upper()}</span>
                  <div class="rec-body">
                    <div class="rec-title">{r.get('recommendation', '')}</div>
                    <div class="rec-reason">{r.get('reason', '')}</div>
                  </div>
                </div>"""
            for r in recommendations
        )
    else:
        rec_html = f"""<div class="rec-error">
            Recommendations unavailable right now ({recommendations_error or 'unknown error'}).
            Scores above are computed independently and are unaffected.
        </div>"""

    return f"""
<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<title>GEO Report - {content['domain']}</title>
<style>
  body {{ font-family: 'Segoe UI', Arial, sans-serif; background: #f4f6f8; margin: 0; padding: 40px; color: #1a1a1a; }}
  .container {{ max-width: 820px; margin: 0 auto; }}
  .header {{ background: #1f3864; color: white; padding: 24px 32px; border-radius: 10px 10px 0 0; }}
  .header h1 {{ margin: 0 0 6px 0; font-size: 22px; }}
  .header p {{ margin: 0; opacity: 0.85; font-size: 14px; word-break: break-all; }}
  .card {{ background: white; padding: 28px 32px; border-radius: 0 0 10px 10px; box-shadow: 0 2px 8px rgba(0,0,0,0.08); }}
  .overall {{ text-align: center; padding: 20px 0 30px 0; }}
  .overall .score {{ font-size: 56px; font-weight: 700; color: {score_color(overall)}; }}
  .overall .label {{ font-size: 14px; color: #666; text-transform: uppercase; letter-spacing: 1px; }}
  .metrics {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 14px; margin-bottom: 28px; }}
  .metric {{ background: #fafafa; border: 1px solid #eee; border-radius: 8px; padding: 14px; text-align: center; }}
  .metric .value {{ font-size: 24px; font-weight: 700; }}
  .metric .name {{ font-size: 11px; color: #666; margin-top: 4px; }}
  .section {{ margin-top: 24px; }}
  .section h3 {{ font-size: 14px; text-transform: uppercase; letter-spacing: 0.5px; color: #1f3864; border-bottom: 2px solid #eee; padding-bottom: 6px; }}
  .chip {{ display: inline-block; background: #e8eef7; color: #1f3864; padding: 4px 10px; border-radius: 14px; font-size: 13px; margin: 3px; }}
  .meta-row {{ display: flex; justify-content: space-between; font-size: 14px; padding: 6px 0; border-bottom: 1px solid #f0f0f0; }}
  .meta-row span:first-child {{ color: #666; }}
  ul {{ margin: 8px 0; padding-left: 20px; }}
  .badge-yes {{ color: #2e7d32; font-weight: 600; }}
  .badge-no {{ color: #c62828; font-weight: 600; }}
  .rec {{ display: flex; gap: 12px; padding: 12px 0; border-bottom: 1px solid #f0f0f0; }}
  .priority {{ color: white; font-size: 10px; font-weight: 700; padding: 3px 8px; border-radius: 10px; height: fit-content; white-space: nowrap; }}
  .rec-title {{ font-weight: 600; font-size: 14px; }}
  .rec-reason {{ font-size: 13px; color: #666; margin-top: 3px; }}
  .rec-error {{ font-size: 13px; color: #999; font-style: italic; padding: 12px 0; }}
</style>
</head>
<body>
<div class="container">
  <div class="header">
    <h1>GEO Visibility Report</h1>
    <p>{content['url']}</p>
  </div>
  <div class="card">
    <div class="overall">
      <div class="score">{overall}</div>
      <div class="label">Overall GEO Score (0-100)</div>
    </div>

    <div class="metrics">{metrics_html}</div>

    <div class="section">
      <h3>Target Query</h3>
      <p><b>"{geo_result['target_query']}"</b></p>
    </div>

    <div class="section">
      <h3>Retrieved Passage (evidence measured here)</h3>
      <p>{(geo_result.get('evidence_passage') or {}).get('passage', '') or 'No passage retrieved.'}</p>
    </div>

    <div class="section">
      <h3>AI-Generated Recommendations</h3>
      {rec_html}
    </div>

    <div class="section">
      <h3>Page Info</h3>
      <div class="meta-row"><span>Title</span><span>{content['title'] or '-'}</span></div>
      <div class="meta-row"><span>Author byline</span><span class="{'badge-yes' if content.get('author') else 'badge-no'}">{'Yes' if content.get('author') else 'No'}</span></div>
      <div class="meta-row"><span>Meta description</span><span class="{'badge-yes' if content.get('meta_description') else 'badge-no'}">{'Yes' if content.get('meta_description') else 'No'}</span></div>
      <div class="meta-row"><span>Structured data (schema.org)</span><span class="{'badge-yes' if content['has_structured_data'] else 'badge-no'}">{'Yes' if content['has_structured_data'] else 'No'}</span></div>
      <div class="meta-row"><span>Ad density</span><span>{content['ad_density_percent']}%</span></div>
      <div class="meta-row"><span>Word count</span><span>{content['word_count']}</span></div>
    </div>

    <div class="section">
      <h3>Headings Found</h3>
      <ul>{headings_html}</ul>
    </div>

    <div class="section">
      <h3>Top Keywords (TF-IDF)</h3>
      <div>{tfidf_html}</div>
    </div>
  </div>
</div>
</body>
</html>
"""


def generate_full_report(url: str, keyword: str = "") -> str:
    geo_result = score_url(url, keyword)
    full_result = analyze_url(url, keyword)
    content = full_result["content"]
    full_text = full_result["full_text"]

    tfidf_terms = compute_tfidf_keywords(full_text, reference_corpus=[])
    snippet = (geo_result.get("evidence_passage") or {}).get("passage", "") or full_text[:800]

    recommendations, rec_error = get_recommendations_safe(geo_result, snippet)

    html = build_html(geo_result, content, tfidf_terms, recommendations, rec_error)

    with open("geo_report.html", "w", encoding="utf-8") as f:
        f.write(html)

    return "geo_report.html"


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print('Usage: python full_report.py <url> ["optional target keyword"]')
        sys.exit(1)

    target_url = sys.argv[1]
    target_keyword = sys.argv[2] if len(sys.argv) > 2 else ""

    path = generate_full_report(target_url, target_keyword)
    print(f"Report saved to {path} -- open it in your browser.")
