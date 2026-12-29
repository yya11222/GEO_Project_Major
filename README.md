# CITELINE — Generative Engine Optimization (GEO) Analyzer

CITELINE measures how likely a web page is to be found, understood and **cited by generative AI search engines**, explains the score from measured evidence, predicts citation probability with a trained XGBoost model, compares pages against competitors, generates AI improvement recommendations, and exports a standalone report.

The project follows the methodology in the GEO project report: TF-IDF keywords, Flesch Reading Ease, SBERT semantic relevance, spaCy named-entity recognition, factual/statistical density, authoritative outbound citations, an XGBoost citation-probability model, Gemini recommendations, a FastAPI backend, Neon PostgreSQL persistence and a React dashboard.

---

## 1. Features

| Area | What it does |
|---|---|
| **Factual GEO score** | 7 measured signals combined into one 0–100 score: structure, semantic relevance, factual density, entity coverage, citation quality, credibility and readability. Every signal returns its raw measurement, normalized score, weight and weighted points. |
| **Evidence, not guesses** | The dashboard, history and downloaded HTML report show the measured facts behind each signal (headings, structured data, Flesch score, named entities per 100 words, statistics per 100 words, authoritative/external links, author, meta description, ad density). |
| **AI recommendations** | Gemini turns the score breakdown and page excerpt into prioritized issues, fixes and reasons. If Gemini is unavailable a factual rule-based fallback is used and labelled as such. |
| **Citation prediction** | XGBoost model trained on labelled `(query, page)` samples, with per-feature SHAP contributions from the trained trees. If no model artifact exists the API returns `503` and the UI shows an honest "unavailable" state — probabilities are never faked. |
| **Competitor analysis** | Several pages are analyzed with the identical pipeline and topic and compared dimension by dimension. |
| **History** | Every analysis is saved to PostgreSQL (`analyses` table) and exposed through `/analyses`; the browser keeps a local copy as an offline fallback. Delete and clear actions sync to the server. |
| **Downloadable report** | Standalone HTML report (print to PDF) with scores, factual profile, issues and recommendations. |

---

## 2. Tech stack

- **Backend:** Python, FastAPI, uvicorn
- **NLP / ML:** scikit-learn (TF-IDF), sentence-transformers (SBERT), spaCy (`en_core_web_sm`), XGBoost, joblib, NumPy
- **Content extraction:** requests, BeautifulSoup
- **LLM:** Google Gemini (`google-generativeai`)
- **Database:** Neon PostgreSQL via `psycopg`
- **Frontend:** React 18, Vite, React Router, Recharts, lucide-react

---

## 3. Repository layout

```
backend/
  api.py                FastAPI app and all endpoints
  pipeline.py           End-to-end analysis used by /analyze, /compare, /predict fallback
  content_collector.py  HTML fetch/parse, structure, ads, links, factual density, Flesch
  nlp_features.py       spaCy entity density, TF-IDF keywords, SBERT semantic relevance
  geo_score.py          Factual GEO scoring (signals, weights, saturation constants)
  feature_schema.py     Shared model feature schema (single source of truth)
  recommend.py          Gemini recommendation engine + factual fallback
  train_model.py        Dataset enrichment + XGBoost training and cross-validation
  build_dataset.py      Labelled dataset builder (simulated answer engine)
  predict.py            Model loading, prediction, SHAP feature contributions
  db.py                 PostgreSQL schema (dataset tables + analyses) and queries
  models/               Trained artifact (citation_model.joblib) and metrics JSON
  data/                 seed/pools, dataset.csv, caches (gitignored)
  tests/                Backend unit/API tests
frontend/
  src/                  React application (pages, components, contexts, lib)
  README.md             Frontend-specific notes
```

---

## 4. Environment variables

Create `backend/.env` from `backend/.env.example` (never commit the real `.env`):

```env
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-3.6-flash
DATABASE_URL=postgresql://USER:PASSWORD@HOST/DBNAME?sslmode=require
FRONTEND_ORIGINS=*
```

Frontend (optional, `frontend/.env`):

```env
VITE_API_URL=http://127.0.0.1:8000
```

> If real keys were ever shared in chat or committed, rotate them in Google AI Studio and Neon before deploying.

---

## 5. Local setup

### Backend

```powershell
cd D:\major\backend
..\venv\Scripts\Activate.ps1            # or create a fresh venv: python -m venv venv
pip install -r requirements.txt
python -m spacy download en_core_web_sm
copy .env.example .env                  # then fill in your keys
uvicorn api:app --reload                # http://127.0.0.1:8000  (docs at /docs)
```

On first start the API creates/updates all database tables (`init_schema`) if `DATABASE_URL` is reachable. If the database is down, the API still starts and analyses are still returned (saved to browser history only) with a `persistence_error` field.

The first analysis downloads the SBERT model (and spaCy model if not installed), so it can take up to a minute.

### Frontend

```powershell
cd D:\major\frontend
copy .env.example .env                  # optional; defaults to http://127.0.0.1:8000
npm install
npm run dev                             # http://localhost:5173
```

---

## 6. Database (Neon PostgreSQL)

Tables created by `db.init_schema`:

| Table / view | Purpose |
|---|---|
| `pages` | fetched pages (URL, domain, title, word count, timestamp) |
| `page_features` | query-independent features per page (structure, readability, credibility, ads, author/meta/schema, alt coverage, entity density, factual density, external and authoritative links) |
| `queries` | questions used for labelling |
| `samples` | per `(query, page)` semantic relevance, runs, cited runs/rate and `cited` label |
| `dataset` (view) | joined training table used by `train_model.py` |
| `analyses` | saved dashboard reports (url, domain, target query, overall score, signals, metrics, full result JSONB, created_at) |

The database hostname must resolve from the machine running the API. If DNS/network blocks Neon, tests and the API still work locally; history falls back to `localStorage`.

---

## 7. GEO scoring methodology

All signals are measured from the page, normalized to 0–100, and combined with explicit weights (returned with every result as `weights_used` and `weighted_contributions`):

| Signal | Key | Weight | How it is measured / normalized |
|---|---|---|---|
| Structure | `structure` | 0.18 | H1 (+20), H2 (+15), lists (+15), JSON-LD structured data (+15), ≥3 paragraphs (+15), ad density <5% (+10) / <15% (+5), image alt ratio ×10 |
| Semantic relevance | `semantic_relevance` | 0.18 | SBERT cosine similarity between page text and target query × 100, clamped 0–100 |
| Factual density | `factual_density` | 0.14 | Numbers/statistics/percentages per 100 words; 5 per 100 words = 100 (saturation) |
| Entity coverage | `entity_coverage` | 0.12 | Distinct spaCy named entities per 100 words; 4 per 100 words = 100 (saturation) |
| Citation quality | `citation_quality` | 0.16 | External and authoritative body links: up to 5 authoritative links = 60 points, up to 10 other external links = 40 points |
| Credibility | `credibility` | 0.12 | Author byline (35), meta description (25), structured data (20), ad cleanliness (20 / 10) |
| Readability | `readability` | 0.10 | Flesch Reading Ease clamped to 0–100 |

Weights sum to 1.0. The response also includes `weakest_signal`, raw metrics, page facts, top TF-IDF keywords and the exact feature vector (`model_features`) sent to the citation model. The frontend mirrors the weights in `frontend/src/lib/constants.js`; keep both in sync.

---

## 8. Dataset and citation model

### Labels

`build_dataset.py` simulates an answer engine:

1. `data/seed.csv` (built from `data/pools.txt`) lists 30 questions and candidate pages.
2. Each page is fetched and analyzed once (cached in `data/cache/`).
3. Gemini receives the question plus a pool of sources and may cite at most ~40% of them (repeated 3 times with shuffled order to remove position bias).
4. `cited_rate` = share of runs citing the page; `cited = 1` when `cited_rate ≥ 0.5`.

Progress is cached in `data/labels_cache.json` after every successful call, so a quota-limited run can be resumed. Completed runs are never discarded; each run records the model that produced it, so when one Gemini model's free daily quota (20 requests/day) is exhausted the same command can be finished with another `--model` (for example `gemini-3.5-flash-lite`). Rows are upserted into PostgreSQL when `DATABASE_URL` is configured and exported to `data/dataset.csv`, with a quality report in `data/quality_report.json` (including `fully_labelled_queries` and `label_models`).

```powershell
cd backend
python make_seed.py                              # rebuild data/seed.csv from pools.txt (optional)
python build_dataset.py --runs 3 --model gemini-3.6-flash
# if the daily quota is reached, finish with another model:
python build_dataset.py --runs 3 --model gemini-3.5-flash-lite
```

### Training

```powershell
python train_model.py                            # reads DB dataset view, falls back to CSV
python train_model.py --refresh-features         # ignore enrichment cache
```

- Features (14, defined in `feature_schema.py`): structure, Flesch, semantic relevance, credibility, ad density, word count, author, meta description, structured data, image alt coverage, entity density, factual density, external links, authoritative links.
- Model: `XGBClassifier` (200 trees, depth 3, lr 0.06, subsample/colsample 0.9, L2 = 2.0).
- Evaluation: stratified k-fold cross-validation on out-of-fold predictions (accuracy, precision, recall, F1, ROC AUC), because a single small holdout can contain one class only. When the minority class is below 20% the model uses balanced class weights and the metrics report that probabilities are approximate.
- Output: `models/citation_model.joblib` (model, feature names, version, metrics) and `models/model_metrics.json`.
- `POST /predict` returns `{ probability, model_version, feature_importance, training_rows, metrics }`, where `feature_importance` holds signed SHAP contributions from the boosted trees sorted by absolute impact.
- Training data is small and comes from a simulated answer engine; warnings are surfaced in `model_metrics.json`, the API response and the Citation Prediction page. Re-run `build_dataset.py` with more queries to improve it.

---

## 9. API reference

| Method | Path | Description |
|---|---|---|
| GET | `/health` | service, database and model status |
| GET | `/model` | model availability, version, metrics |
| POST | `/analyze` | `{ url, keyword?, with_recommendations? }` → full fact-based analysis; saved to `analyses` when DB is available |
| POST | `/predict` | `{ features }` or `{ url, target_query }` → citation probability + SHAP contributions; `503` if no model artifact |
| POST | `/compare` | `{ urls[], keyword? }` → analyze up to 6 pages with the same topic |
| GET | `/analyses?limit=50&include_result=false` | saved reports newest first (`503` if DB unavailable) |
| GET | `/analyses/{id}` | one saved report including full result |
| DELETE | `/analyses/{id}` | delete one saved report |
| DELETE | `/analyses` | clear saved reports |

`/analyze` result (abridged):

```json
{
  "id": 12, "created_at": "2026-…",
  "url": "https://…", "target_query": "…",
  "overall_geo_score": 63.7,
  "signals": { "structure": 79.0, "semantic_relevance": 74.7, "factual_density": 73.2,
               "entity_coverage": 50.3, "citation_quality": 100.0, "credibility": 40.0, "readability": 13.9 },
  "weighted_contributions": { "structure": 14.2, "…": 0 },
  "weights_used": { "structure": 0.18, "…": 0 },
  "weakest_signal": "readability",
  "metrics": { "entity_density": 2.01, "factual_density": 3.66, "authoritative_links": 301, "external_links": 565, "…": 0 },
  "model_features": { "structure_score": 79.0, "…": 0 },
  "page": { "title": "…", "domain": "…", "word_count": 8135, "…": 0 },
  "top_keywords": [{ "term": "learning", "score": 0.031 }],
  "recommendations": [{ "issue": "…", "recommendation": "…", "reason": "…", "priority": "high" }],
  "recommendations_source": "gemini"
}
```

---

## 10. Tests

```powershell
cd backend
..\venv\Scripts\python.exe -m unittest discover -s tests -v
```

Tests cover scoring math, feature schema consistency, prediction output, and API endpoints. Database-dependent tests skip automatically when PostgreSQL is unreachable.

---

## 11. Deployment checklist

- Set `GEMINI_API_KEY`, `GEMINI_MODEL`, `DATABASE_URL` and `FRONTEND_ORIGINS` (comma-separated origins) as platform secrets — never commit `.env`.
- Commit or build `backend/models/citation_model.joblib` so `/predict` is available; the artifact is loaded lazily and cached.
- Install the spaCy model as part of the build: `python -m spacy download en_core_web_sm`.
- Build the frontend with `npm run build` and set `VITE_API_URL` to the public API URL.
- Serve the API behind HTTPS; the API validates submitted URLs and blocks private/loopback addresses (SSRF protection).
- Rotate any API keys or database credentials that were shared outside the deployment secrets.
