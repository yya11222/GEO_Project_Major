// Chart colours. Keep in sync with src/styles/tokens.css.
export const C = {
  navy: "#101B35",
  teal: "#16B8A6",
  violet: "#8B7CF6",
  amber: "#F4B860",
  text: "#17233B",
  text2: "#64748B",
  line: "#E4E8F1",
  success: "#16A36A",
  warning: "#E9A23B",
  error: "#E15B64",
  // One colour per scoring dimension, in SIGNALS order:
  // structure, semantic relevance, factual density, entity coverage,
  // citation quality, credibility, readability
  dims: ["#16B8A6", "#8B7CF6", "#F4B860", "#3B82F6", "#16A36A", "#64748B", "#E8739B"],
  // Series for comparing several websites
  series: ["#16B8A6", "#8B7CF6", "#F4B860", "#3B82F6", "#E8739B", "#16A36A"],
};
