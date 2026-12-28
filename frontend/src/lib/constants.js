export const BRAND = { name: "CITELINE", tagline: "AI search visibility" };

/**
 * The four scoring dimensions. `weight` mirrors DEFAULT_WEIGHTS in backend/geo_score.py
 * (developer note: keep both in sync). Labels and text are user-facing plain language.
 */
export const SIGNALS = [
  { key: "structure", label: "Structure", weight: 0.3,
    blurb: "How clearly the page is organized: headings, lists, short paragraphs and image descriptions.",
    improve: "Add clear headings, lists and short paragraphs so the page has an obvious outline." },
  { key: "readability", label: "Readability", weight: 0.15,
    blurb: "How easy the text is to read.",
    improve: "Use shorter sentences and common words." },
  { key: "semantic_relevance", label: "Semantic relevance", weight: 0.4,
    blurb: "How closely the page content matches the topic you want it to be found for.",
    improve: "Answer the topic directly in the opening paragraphs and stay focused on it." },
  { key: "credibility", label: "Credibility", weight: 0.15,
    blurb: "Trust signals: an author name, a page description, and how few ads clutter the page.",
    improve: "Add an author name and a meta description, and reduce ads and promotions." },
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
