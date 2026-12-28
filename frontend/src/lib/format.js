export function scoreTone(v) {
  if (v === null || v === undefined || Number.isNaN(v)) return "none";
  if (v >= 70) return "good";
  if (v >= 40) return "warn";
  return "bad";
}

export const toneLabel = { good: "Strong", warn: "Partial", bad: "Weak", none: "No data" };

export function fmtScore(v, digits = 1) {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return Number(v).toFixed(digits);
}

export function fmtDate(iso) {
  try {
    return new Date(iso).toLocaleString(undefined, {
      day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit",
    });
  } catch { return iso; }
}

export function fmtShortDate(iso) {
  try {
    return new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short" });
  } catch { return iso; }
}

export function hostOf(url) {
  try { return new URL(url).hostname.replace(/^www\./, ""); } catch { return url; }
}

export function pathOf(url) {
  try { const u = new URL(url); const p = u.pathname + u.search; return p === "/" ? "" : p; } catch { return ""; }
}

/** Adds https:// when missing and returns a normalized URL, or "" when invalid. */
export function normalizeUrl(input) {
  const raw = (input || "").trim();
  if (!raw) return "";
  const withScheme = /^[a-z][a-z0-9+.-]*:\/\//i.test(raw) ? raw : `https://${raw}`;
  try {
    const u = new URL(withScheme);
    if (!["http:", "https:"].includes(u.protocol)) return "";
    if (!u.hostname.includes(".")) return "";
    return u.href;
  } catch { return ""; }
}
