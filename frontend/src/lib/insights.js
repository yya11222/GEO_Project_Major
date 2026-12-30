import { SIGNALS } from "./constants";

export function signalMeta(key) {
  return SIGNALS.find((s) => s.key === key);
}

/** Weight used by the backend for a signal, falling back to the local mirror. */
export function weightOf(d, signal) {
  const w = d?.weights_used?.[signal.key];
  return typeof w === "number" ? w : signal.weight;
}

/** Sum of weighted signal points (matches overall_geo_score up to rounding). */
export function totalPoints(d) {
  return SIGNALS.reduce((a, s) => a + (d?.signals?.[s.key] ?? 0) * weightOf(d, s), 0);
}

/**
 * Plain-language observations derived ONLY from fields the API returned.
 * Thresholds are presentation heuristics, not model outputs.
 */
export function buildObservations(d) {
  const p = d.page || {};
  const m = d.metrics || {};
  const out = [];
  const hasTopic = Boolean((d.target_query || "").trim());

  // Passage-level evidence: what the answer engine actually reads.
  if (typeof m.answer_relevance === "number" && hasTopic && m.answer_relevance < 45)
    out.push({ tone: m.answer_relevance < 30 ? "bad" : "warn", text: `The closest passage is only loosely related to the topic (similarity ${m.answer_relevance.toFixed(0)} / 100).` });
  if (typeof m.passage_statistics === "number" && m.passage_statistics < 1)
    out.push({ tone: m.passage_statistics === 0 ? "bad" : "warn", text: `The retrieved passage has almost no concrete numbers or statistics (${m.passage_statistics.toFixed(2)} per 100 words).` });
  if (typeof m.passage_quotations === "number" && m.passage_quotations === 0)
    out.push({ tone: "warn", text: "The retrieved passage contains no direct quotations." });
  if (typeof m.passage_citations === "number" && m.passage_citations < 0.5)
    out.push({ tone: m.passage_citations === 0 ? "bad" : "warn", text: `The retrieved passage cites almost no sources inline (${m.passage_citations.toFixed(2)} per 100 words).` });
  if (typeof m.passage_readability === "number" && m.passage_readability < 30)
    out.push({ tone: "warn", text: `The retrieved passage is difficult to read (Flesch Reading Ease ${m.passage_readability.toFixed(1)}).` });

  // Page-level diagnostics (not part of the score).
  if (p.word_count < 300)
    out.push({ tone: "warn", text: `The page has only ${p.word_count} words of text.` });
  if (!p.has_author)
    out.push({ tone: "warn", text: "No author byline was detected on the page." });
  if (p.ad_density_percent >= 15)
    out.push({ tone: "bad", text: `About ${p.ad_density_percent}% of the page looks like ads or promotions.` });
  else if (p.ad_density_percent >= 5)
    out.push({ tone: "warn", text: `About ${p.ad_density_percent}% of the page looks like ads or promotions.` });

  return out;
}

export function buildSummary(d) {
  const entries = SIGNALS.map((s) => ({ ...s, value: d.signals?.[s.key] })).filter((s) => typeof s.value === "number");
  if (!entries.length) return "";
  const best = entries.reduce((a, b) => (b.value > a.value ? b : a));
  const worst = signalMeta(d.weakest_signal) && typeof d.signals?.[d.weakest_signal] === "number"
    ? { ...signalMeta(d.weakest_signal), value: d.signals[d.weakest_signal] }
    : entries.reduce((a, b) => (b.value < a.value ? b : a));
  return `${best.label} is your strongest area (${best.value.toFixed(1)}). ${worst.label} is the weakest (${worst.value.toFixed(1)}) and the best place to improve first.`;
}

export function groupByPriority(recs) {
  const groups = { high: [], medium: [], low: [], other: [] };
  (recs || []).forEach((r) => {
    const k = String(r.priority || "").toLowerCase();
    (groups[k] || groups.other).push(r);
  });
  return groups;
}

/** True when the page title/headings are mostly non-Latin script (e.g. Nepali, Hindi). Frontend-only heuristic. */
export function looksNonEnglish(d) {
  const text = [d.page?.title || "", ...(d.page?.headings || [])].join(" ");
  const letters = (text.match(/\p{L}/gu) || []).length;
  const latin = (text.match(/[A-Za-z]/g) || []).length;
  return letters >= 8 && latin / letters < 0.5;
}
