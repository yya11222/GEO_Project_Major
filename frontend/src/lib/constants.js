export const BRAND = { name: "CITELINE", tagline: "AI search visibility" };

/**
 * The five GEO v2 evidence signals, measured on the passage an answer engine
 * retrieves for the target query. `weight` mirrors DEFAULT_WEIGHTS in
 * backend/geo_score.py (developer note: keep both in sync). The weights were
 * fitted by non-negative logistic regression on 202 passage-level Gemini
 * citation labels (30 questions); statistics, quotations and source citations
 * received zero weight in that fit, so they are measured but do not move the
 * score. Labels and text are user-facing plain language. Order here drives the
 * colour order in lib/colors.js and every chart on the site.
 */
export const SIGNALS = [
  { key: "answer_relevance", label: "Answer relevance", short: "Relevance", weight: 0.7696,
    blurb: "How closely the page passage that best matches your topic actually relates to that topic (SBERT similarity between the query and the retrieved passage).",
    improve: "Add a short passage that answers the target question directly, using the question's own words, near the top of the page." },
  { key: "statistics", label: "Statistics", short: "Statistics", weight: 0,
    blurb: "Numbers, percentages and measured figures in that passage, per 100 words. Published GEO experiments support this signal, but it received zero weight in our 202-pair validation.",
    improve: "Add concrete figures, percentages, dates or research findings and say where each one comes from." },
  { key: "quotations", label: "Quotations", short: "Quotes", weight: 0,
    blurb: "Short quoted statements from named people, documents or studies in that passage, per 100 words. Published GEO experiments support this signal, but it received zero weight in our 202-pair validation.",
    improve: "Add short, clearly attributed quotes from named experts, documents or studies." },
  { key: "source_citations", label: "Source citations", short: "Citations", weight: 0,
    blurb: "Inline references to sources in that passage: named studies or reports, author-year citations, numbered references (per 100 words). Published GEO experiments support this signal, but it received zero weight in our 202-pair validation.",
    improve: "Attribute key claims inline: name the study, report or author and year next to the fact it supports." },
  { key: "readability", label: "Readability", short: "Readability", weight: 0.2304,
    blurb: "How easy the passage is to read (Flesch Reading Ease).",
    improve: "Use shorter sentences and common words." },
];

export const PRIORITIES = [
  { key: "high", label: "High priority" },
  { key: "medium", label: "Medium priority" },
  { key: "low", label: "Low priority" },
  { key: "other", label: "Unprioritized" },
];

export const HISTORY_KEY = "citeline.history.v1"; // unchanged so saved history survives the redesign
export const SETTINGS_KEY = "geo.settings.v1";
export const HISTORY_MAX = 50;
