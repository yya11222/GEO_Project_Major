# CITELINE frontend

React + Vite + Recharts + Lucide. Talks to the existing FastAPI backend (`backend/api.py`).
No login or sign-up: the app is used directly. Reports can be downloaded from the Overview, GEO Analysis and History pages (a standalone HTML file built from the saved analysis; use Print > Save as PDF for a PDF). History has View, Download and Delete actions; Delete asks for confirmation first.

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
| Public landing page (navy hero, features, how it works, why GEO, product preview, about, CTA, footer) | `/` |
| Application (dark navy sidebar + light workspace) | `/overview` `/report` (GEO Analysis) `/citation` `/competitors` `/recommendations` `/history` `/settings` |

## What is connected to the backend

| Page | Source |
|---|---|
| Overview, GEO Analysis, Recommendations | `POST /analyze` |
| Competitor Analysis | `POST /analyze`, once per page, same topic for all |
| Analysis History | real `/analyze` results saved in the browser (`localStorage`) |
| Server status | `GET /health` |
| Citation Prediction | `POST /predict` is **not in the backend yet**. The UI shows an honest "Planned / not available" state and switches to real results when the endpoint exists. |

Planned and not implemented (shown as "Planned" in the UI): citation probability model, entity coverage, user accounts.
No numbers are hardcoded. The landing previews show your own latest analysis or an empty layout.

### `/predict` contract

```
POST /predict   { "url": "...", "target_query": "..." }
200 OK          { "probability": 0.62,                    // 0..1, required
                  "model_version": "xgb-2026-01",         // optional
                  "feature_importance": [                 // optional, signed
                    { "feature": "semantic_relevance", "contribution": 0.18 } ] }
```

## Structure

```
src/
  api/client.js            fetch wrapper and endpoint functions
  context/                 AnalysisContext (current analysis, history, predictions, settings), ToastContext
  lib/                     constants (dimensions, weights, project info), colors, format, insights, storage
  components/              AppLayout (sidebar, topbar, dialog), public (landing nav, footer, previews),
                           Charts, ScoreRing, SignalList, UrlForm, ui (Card, Badge, states), Brand, ApiStatus
  pages/                   Landing, Overview, GeoAnalysis, Citation, Competitors, Recommendations, History, Settings
  styles/                  tokens.css (design system) > base > components > app (dashboard) > landing
```

## Keep in sync with the backend

- `SIGNALS[].weight` in `src/lib/constants.js` mirrors `DEFAULT_WEIGHTS` in `geo_score.py`.
- `has_structured_data` is always `false` until the JSON-LD bug in `content_collector.py` is fixed.
- Replace `allow_origins=["*"]` in `api.py` with your frontend address before deploying.
- Recommendations from the backend contain `recommendation`, `reason`, `priority`. If an `issue` field is ever added, the UI shows it automatically.
