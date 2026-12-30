# CITELINE frontend

React 18 + Vite + Recharts + Lucide. Talks to the FastAPI backend (`backend/api.py`).
No login or sign-up: the app is used directly. Reports can be downloaded from the Dashboard, GEO Report and History pages as a standalone HTML file (use Print > Save as PDF for a PDF). History has View, Download and Delete actions; Delete asks for confirmation first.

## Run

```bash
# terminal 1: backend
cd backend && source venv/Scripts/activate && uvicorn api:app --reload   # http://127.0.0.1:8000

# terminal 2: frontend
cd frontend
cp .env.example .env        # optional; default is http://127.0.0.1:8000
npm install                 # first time only
npm run dev                 # http://localhost:5173
npm run build               # production bundle in dist/
```

## Two experiences

| Experience | Routes |
|---|---|
| Public landing page (navy hero with URL form, GEO vs SEO comparison, features, how it works, CTA, footer) | `/` |
| Application (dark navy sidebar + light workspace) | `/dashboard` `/analyze` `/report` `/competitors` `/history` `/settings` |

Legacy aliases: `/overview` redirects to `/dashboard`; `/citation` and `/recommendations` render the stand-alone panels with the same data as the report sections.

| Page | What it shows |
|---|---|
| Dashboard | History statistics, latest analysis hero, average category profile, score trend, highlights, recent analyses table, empty state when there is no history |
| Website Analysis | URL + optional topic, recommendation and competitor-discovery switches, staged progress panel while the single `/analyze` request runs, explicit error state with retry, result summary with links to the report and competitor analysis |
| GEO Report (`/report`) | Sticky section nav, overall score + category breakdown, evidence for every area, citation probability (`#citation`), competitor discovery + live comparison (`#competitors`), recommendations (`#recommendations`), HTML export |
| Competitor Analysis (`/competitors`) | Discover real competitors for a topic, add discovered results (up to 4) or paste URLs, compare pages live with the same topic via `/compare` (`save: false` so history stays clean) |
| Analysis History | Server-backed table with open / download / delete and clear |
| Settings | Default analysis preferences (stored in `localStorage`) and live server capabilities from `/health` |

## What is connected to the backend

| Feature | Source |
|---|---|
| New analysis, GEO Report | `POST /analyze` - 5 passage-evidence GEO signals, the retrieved `evidence_passage`, raw metrics, page diagnostics, model features, recommendations, inline `citation_prediction` and `competitors` discovery result |
| Citation Prediction | Uses the inline `citation_prediction` from `/analyze`; for legacy saved reports without one it calls `POST /predict` with the saved feature vector. Shows probability, SHAP feature contributions, model metrics and the weak-signal caveat. If the model is unavailable (503) an honest "unavailable" state is shown. |
| Competitor discovery | Inline `competitors` from `/analyze` in the report; `POST /competitors/discover` on the Competitor Analysis page (with prefill from saved analyses) |
| Competitor comparison | `POST /compare` with the selected URLs and the same topic; see `components/CompetitorPanel.jsx` |
| Analysis History | `GET /analyses?include_result=true`, saved to PostgreSQL (`analyses` + child tables); kept in `localStorage` as an offline fallback. Delete/clear call `DELETE /analyses/...`. On a fresh page load the newest saved analysis becomes the current report. |
| Settings | `GET /health` → `services` (database, citation_model, recommendations, competitor_discovery) |

No numbers are hardcoded. Scores, evidence, probabilities, competitor candidates and metrics all come from the API response.

### Signals

`src/lib/constants.js` defines the five passage-evidence areas shown throughout the UI. `weight` mirrors `DEFAULT_WEIGHTS` in `backend/geo_score.py` (keep both in sync after every `validate_geo_v2.py` run):

| Key | Label | Weight | Note |
|---|---|---|---|
| `answer_relevance` | Answer relevance | 0.7696 | SBERT similarity, query vs retrieved passage |
| `readability` | Readability | 0.2304 | Flesch Reading Ease of the passage |
| `statistics` | Statistics | 0.0000 | Published evidence (GEO paper), zero weight in our 202-pair fit |
| `quotations` | Quotations | 0.0000 | Published evidence (GEO paper, CC-GSEO-Bench), zero weight in our 202-pair fit |
| `source_citations` | Source citations | 0.0000 | Published evidence (GEO paper, GEO-16), zero weight in our 202-pair fit |

The backend also sends `weights_used` and `weighted_contributions`, which the UI uses when present, plus `evidence_passage` (the retrieved passage text and its retrieval stats) and `signal_references`.

### API contracts the UI relies on

```
POST /analyze   { "url": "...", "keyword": "...", "with_recommendations": true,
                  "with_competitors": true, "save": true }
200 OK          { ...GEO analysis..., "id": 30, "created_at": "...",
                  "citation_prediction": { "probability": 0.02, "model_version": "...",
                    "feature_importance": [{ "key": "answer_relevance", "feature": "Answer relevance (best passage)", "contribution": 0.18 }],
                    "training_rows": 202, "metrics": { "accuracy": 0.718, "f1": 0.436, "roc_auc": 0.656, "warnings": [] } },
                  "citation_prediction_error": null,
                  "competitors": { "status": "ok|empty|unavailable", "topic": "...", "provider": "searxng",
                    "instance": "https://searxng.world", "candidates": [{ "position": 1, "title": "...", "url": "...", "domain": "...", "snippet": "..." }],
                    "errors": [], "message": null },
                  "competitors_skipped": false,
                  "recommendations_source": "gemini|rule_based", "persistence_error": null }

POST /predict   { "url": "...", "target_query": "...", "features": { ...15 model features... } }
                // "features" is optional; without it the server analyzes the URL once
503             { "detail": "Citation prediction model is not trained yet. Run: python train_model.py" }

POST /competitors/discover  { "keyword": "...", "url": "...", "limit": 5 }
200 OK          { "status": "ok|empty", "topic": "...", "candidates": [...], "errors": [], "message": null }
400 / 502       validation error / every SearXNG instance unreachable

POST /compare   { "urls": ["..."], "keyword": "..." }
200 OK          { "keyword": "...", "rows": [{ "url": "...", "ok": true, "data": { ...analysis... } },
                                             { "url": "...", "ok": false, "error": "..." }] }
```

## Structure

```
src/
  api/client.js            fetch wrapper and endpoint functions
  context/                 AnalysisContext (current report, server + local history, predictions, comparison, settings), ToastContext
  lib/                     constants (dimensions, weights, project info), colors, format, insights, report, storage
  components/              AppLayout, CompetitorPanel, public, Charts, ScoreRing, SignalList, UrlForm, ui, Brand, ApiStatus, Dialog
  pages/                   Landing, Dashboard, WebsiteAnalysis, GeoAnalysis, Citation, Competitors, Recommendations, History, Settings
  styles/                  tokens.css (design system) > base > components > app > landing > features
```

## Keep in sync with the backend

- `SIGNALS[].weight` in `src/lib/constants.js` mirrors `DEFAULT_WEIGHTS` in `backend/geo_score.py`.
- `SIGNALS[].key` values must match the keys in the API `signals` object.
- Set `FRONTEND_ORIGINS` on the backend in production instead of leaving CORS at `*`.
- Recommendations contain `issue`, `recommendation`, `reason`, `priority`; the UI shows all four when present.
- Competitor cap: 4 pages in the UI (`MAX_COMPETITORS` in `pages/Competitors.jsx`), the top 3 discovered competitors are auto-compared in the report (`AUTO_COMPARE_COUNT` in `components/CompetitorPanel.jsx`), and `/compare` accepts up to 6.
