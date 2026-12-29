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

  const entities = p.entity_density ?? m.entity_density;
  if (typeof entities === "number" && entities < 1.5)
    out.push({ tone: entities < 0.5 ? "bad" : "warn", text: `Few named entities were found: about ${entities.toFixed(2)} distinct names per 100 words.` });

  const facts = p.factual_density ?? m.factual_density;
  if (typeof facts === "number" && facts < 2)
    out.push({ tone: facts < 1 ? "bad" : "warn", text: `Few concrete facts were found: about ${facts.toFixed(2)} numbers or statistics per 100 words.` });

  const auth = p.authoritative_links ?? m.authoritative_links;
  const ext = p.external_links ?? m.external_links;
  if (typeof auth === "number") {
    if (auth === 0)
      out.push({ tone: "warn", text: `No authoritative sources are linked from the page body (${ext ?? 0} external links in total).` });
    else if (auth < 3)
      out.push({ tone: "warn", text: `Only ${auth} authoritative source${auth === 1 ? " is" : "s are"} linked from the page body.` });
  }

  const flesch = p.readability_flesch ?? m.readability_flesch;
  if (typeof flesch === "number" && flesch < 30)
    out.push({ tone: "warn", text: `The text is difficult to read (Flesch Reading Ease ${flesch.toFixed(1)}).` });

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
