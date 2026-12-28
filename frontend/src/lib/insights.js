import { SIGNALS } from "./constants";

export function signalMeta(key) {
  return SIGNALS.find((s) => s.key === key);
}

/**
 * Plain-language observations derived ONLY from fields the API returned.
 * Thresholds are presentation heuristics, not model outputs.
 */
export function buildObservations(d) {
  const p = d.page || {};
  const out = [];
  if (!p.headings || p.headings.length === 0)
    out.push({ tone: "bad", text: "The page has no main headings, so there is no clear outline." });
  if (!p.has_author)
    out.push({ tone: "warn", text: "No author byline was detected." });
  if (!p.has_meta_description)
    out.push({ tone: "warn", text: "The page has no meta description." });
  if (p.ad_density_percent >= 15)
    out.push({ tone: "bad", text: `About ${p.ad_density_percent}% of the page looks like ads or promotions.` });
  else if (p.ad_density_percent >= 5)
    out.push({ tone: "warn", text: `About ${p.ad_density_percent}% of the page looks like ads or promotions.` });
  if (p.word_count < 300)
    out.push({ tone: "warn", text: `The page has only ${p.word_count} words of text.` });
  return out;
}

export function buildSummary(d) {
  const entries = SIGNALS.map((s) => ({ ...s, value: d.signals?.[s.key] })).filter((s) => typeof s.value === "number");
  if (!entries.length) return "";
  const best = entries.reduce((a, b) => (b.value > a.value ? b : a));
  const worst = signalMeta(d.weakest_signal) ? { ...signalMeta(d.weakest_signal), value: d.signals[d.weakest_signal] } : entries.reduce((a, b) => (b.value < a.value ? b : a));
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
