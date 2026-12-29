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

/** POST /analyze — full GEO analysis (score + citation prediction + competitors + recommendations). */
export const analyzeUrl = ({ url, keyword = "", withRecommendations = true, withCompetitors = true, save = true }) =>
  request("/analyze", {
    method: "POST",
    body: {
      url,
      keyword,
      with_recommendations: withRecommendations,
      with_competitors: withCompetitors,
      save,
    },
  });

/** POST /competitors/discover — real top-ranking pages for a topic. */
export const discoverCompetitors = ({ keyword, url = "", limit = 5 }) =>
  request("/competitors/discover", {
    method: "POST",
    body: { keyword, url, limit },
    timeout: 30000,
  });

/** POST /compare — analyze several competitor pages against one shared topic. */
export const comparePages = ({ urls, keyword = "" }) =>
  request("/compare", { method: "POST", body: { urls, keyword }, timeout: 240000 });

/**
 * POST /predict — XGBoost citation probability.
 * Sends the feature vector captured with the analysis when available, so the page
 * does not have to be fetched again; older reports fall back to url + target_query.
 * Response: { probability: 0..1, model_version?: string, feature_importance?: [{ key, feature, contribution }],
 *             training_rows?, metrics? }
 */
export const predictCitation = (analysis) =>
  request("/predict", {
    method: "POST",
    body: {
      url: analysis.url,
      target_query: analysis.target_query || "",
      features: analysis.model_features || undefined,
    },
  });

/** GET /analyses — saved analysis reports (history), newest first. */
export const listAnalyses = (limit = 50) =>
  request(`/analyses?include_result=true&limit=${limit}`, { timeout: 15000 });

/** GET /analyses/{id} */
export const getAnalysis = (id) => request(`/analyses/${id}`, { timeout: 15000 });

/** DELETE /analyses/{id} */
export const deleteAnalysis = (id) => request(`/analyses/${id}`, { method: "DELETE", timeout: 15000 });

/** DELETE /analyses — clears the saved history on the server. */
export const clearAnalyses = () => request("/analyses", { method: "DELETE", timeout: 15000 });
