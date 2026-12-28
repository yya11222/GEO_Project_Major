const BASE = (import.meta.env.VITE_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
export const API_BASE = BASE;

export class ApiError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request(path, { method = "GET", body, timeout = 180000 } = {}) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeout);
  try {
    const res = await fetch(BASE + path, {
      method,
      headers: body ? { "Content-Type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
      signal: ctrl.signal,
    });
    if (!res.ok) {
      let detail = `Request failed (${res.status})`;
      try {
        const j = await res.json();
        if (j.detail) detail = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
      } catch { /* not JSON */ }
      throw new ApiError(detail, res.status);
    }
    return await res.json();
  } catch (e) {
    if (e instanceof ApiError) throw e;
    if (e.name === "AbortError")
      throw new ApiError("The request timed out. The first analysis loads the language model and can be slow; try again.");
    throw new ApiError(`Cannot reach the API at ${BASE}. Check that the backend is running (uvicorn api:app --reload).`);
  } finally {
    clearTimeout(timer);
  }
}

/** GET /health */
export const getHealth = () => request("/health", { timeout: 5000 });

/** POST /analyze — implemented in backend/api.py */
export const analyzeUrl = ({ url, keyword = "", withRecommendations = true }) =>
  request("/analyze", { method: "POST", body: { url, keyword, with_recommendations: withRecommendations } });

/**
 * POST /predict — NOT in the backend yet (XGBoost step).
 * Expected response: { probability: 0..1, model_version?: string,
 *   feature_importance?: [{ feature: string, contribution: number }] }
 */
export const predictCitation = (analysis) =>
  request("/predict", { method: "POST", body: { url: analysis.url, target_query: analysis.target_query } });
