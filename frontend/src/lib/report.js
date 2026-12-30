import { BRAND, PRIORITIES, SIGNALS } from "./constants";
import { fmtDate, fmtScore, hostOf, scoreTone } from "./format";
import { buildObservations, buildSummary, groupByPriority, totalPoints, weightOf } from "./insights";

/**
 * Report download. Builds a standalone HTML report from a saved analysis entry
 * ({ id, analyzedAt, data }) using ONLY the values the API returned. Open the file in any
 * browser; use Print > Save as PDF for a PDF copy.
 */

const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const TONE = { good: "#0E7A4F", warn: "#8A5A07", bad: "#B3363F", none: "#667085" };
const VERDICT = { good: "Well optimized", warn: "Partly optimized", bad: "Needs work", none: "No score" };

const CSS = `
*{box-sizing:border-box}
body{margin:0;background:#F8F7FB;color:#1E2235;font:15px/1.6 Inter,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
.wrap{max-width:860px;margin:0 auto;padding:40px 24px 56px}
.brand{font-weight:800;letter-spacing:.14em;font-size:14px;color:#5446B8}
h1{font-size:26px;line-height:1.25;margin:8px 0 4px;overflow-wrap:anywhere}
h2{font-size:17px;margin:36px 0 12px}
a{color:#5446B8}
.meta{color:#667085;font-size:14px;overflow-wrap:anywhere}
.score{display:flex;gap:28px;align-items:center;margin-top:24px;padding:24px;background:#fff;border:1px solid #E8E6F0;border-radius:14px}
.num{font-size:56px;font-weight:800;line-height:1;letter-spacing:-.02em}
.num small{font-size:16px;color:#667085;font-weight:500}
.verdict{display:inline-block;margin-top:8px;font-weight:600;font-size:14px}
table{width:100%;border-collapse:collapse;background:#fff;border:1px solid #E8E6F0;border-radius:12px;overflow:hidden}
th,td{text-align:left;padding:11px 14px;border-bottom:1px solid #E8E6F0;font-size:14px;vertical-align:top}
th{background:#FAF9FD;color:#667085;font-weight:600;font-size:12px}
td.n,th.n{text-align:right}
tr:last-child td{border-bottom:0}
ul.plain{margin:0;padding-left:20px}
.rec{background:#fff;border:1px solid #E8E6F0;border-left:4px solid #D9D6E7;border-radius:10px;padding:14px 16px;margin-bottom:10px;break-inside:avoid}
.rec.high{border-left-color:#E15B64}.rec.medium{border-left-color:#E9A23B}.rec.low{border-left-color:#16A36A}
.lbl{font-size:12px;font-weight:600;color:#667085;margin:0 0 2px}
.rec p{margin:0 0 10px}.rec p:last-child{margin-bottom:0}
.note{color:#667085;font-size:14px}
footer{margin-top:44px;padding-top:16px;border-top:1px solid #E8E6F0;color:#667085;font-size:13px}
@media print{body{background:#fff}.wrap{padding:0}}
`;

export function buildReportHtml(entry) {
  const d = entry.data;
  const p = d.page || {};
  const tone = scoreTone(d.overall_geo_score);
  const obs = buildObservations(d);
  const groups = groupByPriority(d.recommendations);
  const recCount = (d.recommendations || []).length;
  const total = totalPoints(d);

  const areaRows = SIGNALS.map((s) => {
    const w = weightOf(d, s);
    return `
      <tr><td>${esc(s.label)}</td><td class="n">${fmtScore(d.signals?.[s.key])}</td>
      <td class="n">${Math.round(w * 100)}%</td><td class="n">${fmtScore((d.signals?.[s.key] ?? 0) * w)}</td></tr>`;
  }).join("");

  const issues = obs.length
    ? `<ul class="plain">${obs.map((o) => `<li>${esc(o.text)}</li>`).join("")}</ul>`
    : `<p class="note">No structural problems were flagged from the extracted fields.</p>`;

  const topics = d.top_keywords?.length
    ? `<table><thead><tr><th>Topic</th><th class="n">Importance</th></tr></thead><tbody>${d.top_keywords
        .map((k) => `<tr><td>${esc(k.term)}</td><td class="n">${Number(k.score).toFixed(3)}</td></tr>`).join("")}</tbody></table>`
    : `<p class="note">There wasn’t enough text to pick out main topics.</p>`;

  const m = d.metrics || {};
  const ep = d.evidence_passage || {};
  const epText = ep.text || "";
  const hasPassage = epText.length > 0;
  const passageDetails = [
    ["Answer relevance (best passage)", typeof m.answer_relevance === "number" ? `${fmtScore(m.answer_relevance)} / 100` : "Not measured"],
    ["Numbers / statistics per 100 words", typeof m.passage_statistics === "number" ? fmtScore(m.passage_statistics, 2) : "Not measured"],
    ["Quotations per 100 words", typeof m.passage_quotations === "number" ? fmtScore(m.passage_quotations, 2) : "Not measured"],
    ["Inline source citations per 100 words", typeof m.passage_citations === "number" ? fmtScore(m.passage_citations, 2) : "Not measured"],
    ["Passage readability (Flesch)", typeof m.passage_readability === "number" ? fmtScore(m.passage_readability) : "Not measured"],
    ["Passage length", typeof m.passage_words === "number" ? `${m.passage_words} words` : "Not measured"],
  ].map(([k, v]) => `<tr><td>${esc(k)}</td><td>${esc(v)}</td></tr>`).join("");
  const authLinks = p.authoritative_links ?? m.authoritative_links;
  const extLinks = p.external_links ?? m.external_links;
  const flesch = p.readability_flesch ?? m.readability_flesch;
  const profile = [
    ["Website", p.domain || hostOf(d.url)],
    ["Words of text", typeof p.word_count === "number" ? p.word_count.toLocaleString() : "—"],
    ["Author byline", p.has_author ? "Detected" : "Not detected"],
    ["Structured data", p.has_structured_data ? "Detected" : "Not detected"],
    ["Ads and promotions", `${p.ad_density_percent ?? 0}%`],
    ["Whole-page Flesch Reading Ease", typeof flesch === "number" ? fmtScore(flesch) : "Not measured"],
    ["Authoritative links", typeof authLinks === "number" ? String(authLinks) : "Not measured"],
    ["External links", typeof extLinks === "number" ? String(extLinks) : "Not measured"],
  ].map(([k, v]) => `<tr><td>${esc(k)}</td><td>${esc(v)}</td></tr>`).join("");
  const passageBlock = hasPassage
    ? `<p class="note">The passage below is the part of the page an answer engine is most likely to retrieve for the topic. Statistics, quotations, source citations and readability are measured on it.</p>
       <p style="background:#fff;border:1px solid #E8E6F0;border-radius:10px;padding:14px 16px">${esc(epText)}</p>`
    : `<p class="note">No retrieved passage is stored for this report.</p>`;

  // Citation probability (from the XGBoost model captured with the analysis)
  const cit = d.citation_prediction;
  let citation;
  if (cit && typeof cit.probability === "number") {
    const pct = Math.round(Math.max(0, Math.min(1, cit.probability)) * 100);
    const cm = cit.metrics || {};
    const metaBits = [
      cit.model_version ? `Model ${esc(cit.model_version)}` : "",
      typeof cit.training_rows === "number" ? `trained on ${cit.training_rows} labelled pages` : "",
      typeof cm.accuracy === "number" ? `accuracy ${(cm.accuracy * 100).toFixed(1)}%` : "",
      typeof cm.f1 === "number" ? `F1 ${cm.f1.toFixed(2)}` : "",
      typeof cm.roc_auc === "number" ? `ROC AUC ${cm.roc_auc.toFixed(2)}` : "",
    ].filter(Boolean);
    const impacts = (cit.feature_importance || []).slice(0, 6);
    const weak = typeof cm.roc_auc === "number" && cm.roc_auc < 0.7;
    citation = `
      <p><strong style="font-size:32px">${pct}%</strong> <span class="note">estimated chance that AI search engines cite this page for its topic. This is separate from the GEO score.</span></p>
      ${metaBits.length ? `<p class="note">${metaBits.join(" · ")}</p>` : ""}
      ${weak ? `<p class="note"><strong>Limited model signal:</strong> accuracy is not better than a majority baseline and the training set is small. Treat this probability as one directional clue, not a guarantee.</p>` : ""}
      ${impacts.length ? `<table><thead><tr><th>Feature that influenced the prediction</th><th class="n">Contribution (SHAP)</th></tr></thead><tbody>${impacts
        .map((f) => `<tr><td>${esc(f.feature || f.key)}</td><td class="n">${Number(f.contribution) > 0 ? "+" : ""}${Number(f.contribution).toFixed(3)}</td></tr>`)
        .join("")}</tbody></table>` : ""}`;
  } else {
    citation = `<p class="note">${esc(d.citation_prediction_error || "No citation prediction is stored for this report.")}</p>`;
  }

  // Discovered competitor pages (real search results captured with the analysis)
  const comp = d.competitors;
  let competitors;
  if (!comp) {
    competitors = `<p class="note">${d.competitors_skipped ? "Competitor discovery was switched off for this analysis." : "This report was saved before automatic competitor discovery, so no competitor pages are stored with it."}</p>`;
  } else if (comp.status === "ok" && (comp.candidates || []).length) {
    competitors = `
      <p class="note">Top-ranking pages for “${esc(comp.topic || d.target_query || "")}”${comp.provider ? ` (source: ${esc(comp.provider)})` : ""}. Open this report in the app to run the live side-by-side comparison against these pages.</p>
      <table><thead><tr><th>#</th><th>Page</th><th>Website</th></tr></thead><tbody>${comp.candidates
        .map((c, i) => `<tr><td>${i + 1}</td><td>${c.url ? `<a href="${esc(c.url)}">${esc(c.title || c.domain || c.url)}</a>` : "—"}</td><td>${esc(c.domain || "")}</td></tr>`)
        .join("")}</tbody></table>`;
  } else {
    competitors = `<p class="note">${esc(comp.message || "No usable competitor pages were discovered for this topic.")}</p>`;
  }

  let recs;
  if (!recCount) {
    recs = `<p class="note">${d.recommendations_error ? "AI recommendations could not be generated for this analysis." : "AI recommendations were not generated for this analysis."}</p>`;
  } else {
    recs = PRIORITIES.filter((g) => groups[g.key].length).map((g) => `
      <h3 style="font-size:14px;margin:18px 0 8px;color:#1E2235">${g.key === "other" ? "Other recommendations" : esc(g.label)} (${groups[g.key].length})</h3>
      ${groups[g.key].map((r) => `
      <div class="rec ${g.key}">
        ${r.issue ? `<p class="lbl">Identified issue</p><p>${esc(r.issue)}</p>` : ""}
        ${r.reason ? `<p class="lbl">Why it matters</p><p>${esc(r.reason)}</p>` : ""}
        <p class="lbl">Suggested improvement</p><p><strong>${esc(r.recommendation)}</strong></p>
      </div>`).join("")}`).join("");
  }

  return `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>${esc(BRAND.name)} report — ${esc(hostOf(d.url))}</title><style>${CSS}</style></head>
<body><div class="wrap">
  <div class="brand">${esc(BRAND.name)}</div>
  <h1>${esc(p.title || hostOf(d.url))}</h1>
  <div class="meta"><a href="${esc(d.url)}">${esc(d.url)}</a></div>
  <div class="meta">Topic: ${esc(d.target_query || "—")} · Analyzed ${esc(fmtDate(entry.analyzedAt))}</div>

  <div class="score">
    <div class="num">${fmtScore(d.overall_geo_score)}<small> / 100</small></div>
    <div><div class="verdict" style="color:${TONE[tone]}">${VERDICT[tone]}</div><div class="note">${esc(buildSummary(d))}</div></div>
  </div>

  <h2>Score by area</h2>
  <table><thead><tr><th>Area</th><th class="n">Score</th><th class="n">Counts for</th><th class="n">Points</th></tr></thead>
  <tbody>${areaRows}<tr><td colspan="3"><strong>Overall score</strong></td><td class="n"><strong>${fmtScore(d.overall_geo_score ?? total)}</strong></td></tr></tbody></table>

  <h2>Citation probability</h2>${citation}

  <h2>Identified issues</h2>${issues}
  <h2>Main topics</h2>${topics}
  <h2>Evidence in the retrieved passage</h2>${passageBlock}
  <table style="margin-top:12px"><tbody>${passageDetails}</tbody></table>
  <h2>Page profile</h2><table><tbody>${profile}</tbody></table>

  <h2>Competitor landscape</h2>${competitors}

  <h2>Recommendations</h2>${recs}

  <footer>Generated by ${esc(BRAND.name)} on ${esc(fmtDate(new Date().toISOString()))}. Scores reflect the page at the time it was analyzed.</footer>
</div></body></html>`;
}

const slug = (s) => String(s).toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "report";

/** Downloads the report for a saved analysis entry. Returns the file name. */
export function downloadReport(entry) {
  const html = buildReportHtml(entry);
  const day = new Date(entry.analyzedAt).toISOString().slice(0, 10);
  const name = `${slug(BRAND.name)}-report-${slug(hostOf(entry.data.url))}-${day}.html`;
  const url = URL.createObjectURL(new Blob([html], { type: "text/html;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
  return name;
}
