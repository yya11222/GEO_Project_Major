# CITELINE frontend

React + Vite + Recharts + Lucide. Talks to the FastAPI backend (`backend/api.py`).
No login or sign-up: the app is used directly. Reports can be downloaded from the Overview, GEO Analysis and History pages as a standalone HTML file (use Print > Save as PDF for a PDF). History has View, Download and Delete actions; Delete asks for confirmation first.

## Run

```bash
# terminal 1: backend
cd backend && source venv/Scripts/activate && uvicorn api:app --reload   # http://127.0.0.1:8000

# terminal 2: frontend
cd frontend
cp .env.example .env        # optional; default is http://127.0.0.1:8000
npm install                 # first time only
npm run dev                 # http://localhost:5173
```

## Two experiences

| Experience | Routes |
|---|---|
| Public landing page (navy hero, what every report measures, how it works, CTA, footer) | `/` |
| Application (dark navy sidebar + light workspace) | `/overview` `/report` (GEO Analysis) `/citation` `/competitors` `/recommendations` `/history` `/settings` |

## What is connected to the backend

| Page | Source |
|---|---|
| Overview, GEO Analysis, Recommendations | `POST /analyze` — 7 factual GEO signals, raw metrics, page facts, model features and AI recommendations |
| Competitor Analysis | `POST /analyze`, once per page, same topic for all |
| Citation Prediction | `POST /predict` with the saved feature vector; shows probability, SHAP feature contributions and model notes. If the model is unavailable (503) an honest "unavailable" state is shown. |
| Analysis History | `GET /analyses?include_result=true`, saved to the `analyses` table in Neon PostgreSQL; kept in `localStorage` as an offline fallback. Delete/clear call `DELETE /analyses/...`. |
| Server status | `GET /health` |

No numbers are hardcoded. Scores, evidence, probabilities and metrics all come from the API response.

### Signals

`src/lib/constants.js` defines the seven scoring areas shown throughout the UI. `weight` mirrors `DEFAULT_WEIGHTS` in `backend/geo_score.py` (keep both in sync):

| Key | Label | Weight |
|---|---|---|
| `structure` | Structure | 0.18 |
| `semantic_relevance` | Semantic relevance | 0.18 |
| `factual_density` | Factual density | 0.14 |
| `entity_coverage` | Entity coverage | 0.12 |
| `citation_quality` | Citation quality | 0.16 |
| `credibility` | Credibility | 0.12 |
| `readability` | Readability | 0.10 |

The backend also sends `weights_used` and `weighted_contributions`, which the UI uses when present.

### `/predict` contract

```
POST /predict   { "url": "...", "target_query": "...", "features": { ...14 model features... } }
                // "features" is optional; without it the server analyzes the URL once
200 OK          { "probability": 0.62,                    // 0..1
                  "model_version": "xgboost-20261229-180rows",
                  "feature_importance": [                 // signed SHAP contributions
                    { "key": "semantic_relevance", "feature": "Semantic relevance", "contribution": 0.18 } ],
                  "training_rows": 180,
                  "metrics": { "accuracy": 0.78, "f1": 0.74, "roc_auc": 0.84, "warnings": [] } }
503             { "detail": "Citation prediction model is not trained yet. Run: python train_model.py" }
```

## Structure

```
src/
  api/client.js            fetch wrapper and endpoint functions
  context/                 AnalysisContext (current analysis, server + local history, predictions, settings), ToastContext
  lib/                     constants (dimensions, weights, project info), colors, format, insights, report, storage
  components/              AppLayout, public, Charts, ScoreRing, SignalList, UrlForm, ui, Brand, ApiStatus, Dialog
  pages/                   Landing, Overview, GeoAnalysis, Citation, Competitors, Recommendations, History, Settings
  styles/                  tokens.css (design system) > base > components > app > landing
```

## Keep in sync with the backend

- `SIGNALS[].weight` in `src/lib/constants.js` mirrors `DEFAULT_WEIGHTS` in `backend/geo_score.py`.
- `SIGNALS[].key` values must match the keys in the API `signals` object.
- Set `FRONTEND_ORIGINS` on the backend in production instead of leaving CORS at `*`.
- Recommendations contain `issue`, `recommendation`, `reason`, `priority`; the UI shows all four when present.
