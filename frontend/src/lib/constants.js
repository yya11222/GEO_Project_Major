export const BRAND = { name: "CITELINE", tagline: "AI search visibility" };

/**
 * The seven scoring dimensions. `weight` mirrors DEFAULT_WEIGHTS in backend/geo_score.py
 * (developer note: keep both in sync). Labels and text are user-facing plain language.
 * Order here drives the colour order in lib/colors.js and every chart on the site.
 */
export const SIGNALS = [
  { key: "structure", label: "Structure", short: "Structure", weight: 0.18,
    blurb: "How clearly the page is organized: headings, lists, short paragraphs, structured data and image descriptions.",
    improve: "Add clear headings, lists and short paragraphs so the page has an obvious outline." },
  { key: "semantic_relevance", label: "Semantic relevance", short: "Semantic", weight: 0.18,
    blurb: "How closely the page content matches the topic you want it to be found for (SBERT similarity).",
    improve: "Answer the topic directly in the opening paragraphs and stay focused on it." },
  { key: "factual_density", label: "Factual density", short: "Facts", weight: 0.14,
    blurb: "How many concrete numbers, statistics and percentages the page gives per 100 words.",
    improve: "Add concrete figures, dates, percentages or research findings and say where each one comes from." },
  { key: "entity_coverage", label: "Entity coverage", short: "Entities", weight: 0.12,
    blurb: "How many distinct named people, organisations, products and places the page mentions per 100 words.",
    improve: "Name the specific people, organisations, products and standards that are relevant to the topic." },
  { key: "citation_quality", label: "Citation quality", short: "Citations", weight: 0.16,
    blurb: "Links in the page body to authoritative sources (government, academic, standards, research) and other external references.",
    improve: "Link key claims to authoritative primary sources such as government, academic or recognised research sites." },
  { key: "credibility", label: "Credibility", short: "Credibility", weight: 0.12,
    blurb: "Trust signals: an author name, a page description, structured data and how few ads clutter the page.",
    improve: "Add an author name, meta description and schema.org structured data, and reduce ads and promotions." },
  { key: "readability", label: "Readability", short: "Readability", weight: 0.10,
    blurb: "How easy the text is to read (Flesch Reading Ease).",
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
