# CITELINE — Generative Engine Optimization (GEO) Analyzer

CITELINE measures how likely a web page is to be found, understood and **cited by generative AI search engines**, explains the score from measured evidence, predicts citation probability with a trained XGBoost model, discovers real competitor pages and compares them with the same pipeline, generates AI improvement recommendations, saves every report to PostgreSQL and exports a standalone report.

The project follows the methodology in the GEO project report: TF-IDF keywords, Flesch Reading Ease, SBERT semantic relevance, spaCy named-entity recognition, factual/statistical density, authoritative outbound citations, an XGBoost citation-probability model, Gemini recommendations, a FastAPI backend, Neon PostgreSQL persistence and a React dashboard.

---

## 1. Features

| Area | What it does |
|---|---|
| **Factual GEO score** | 7 measured signals combined into one 0–100 score: structure, semantic relevance, factual density, entity coverage, citation quality, credibility and readability. Every signal returns its raw measurement, normalized score, weight and weighted points. |
| **Evidence, not guesses** | The dashboard, history and downloaded HTML report show the measured facts behind each signal (headings, structured data, Flesch score, named entities per 100 words, statistics per 100 words, authoritative/external links, author, meta description, ad density). |
| **Citation prediction** | XGBoost model trained on labelled `(query, page)` samples, with per-feature SHAP contributions from the trained trees. It is always shown **separately** from the GEO score, together with the model's cross-validation metrics and a caveat that it is a weak research estimate. If no model artifact exists the API returns `503` and the UI shows an honest "unavailable" state — probabilities are never faked. |
| **Real competitor discovery** | `/analyze` (and the Competitor Analysis page) queries a SearXNG JSON endpoint for the analysis topic, filters out the page's own domain, social/video/search hosts and private addresses, dedupes to one result per domain and returns real candidate pages with their source instance. Nothing is fabricated: when no instance answers, the status is `unavailable` with the provider errors and the report stays usable. |
| **Competitor comparison** | Selected competitor pages are fetched and scored live with the identical pipeline and the same topic, then shown as ranking table, grouped bar chart, strengths/weaknesses cards and a "gap to the best competitor" view. |
| **AI recommendations** | Gemini turns the score breakdown and page excerpt into prioritized issues, fixes and reasons. If Gemini is unavailable or its quota is exhausted, a factual rule-based fallback is used and labelled `rule_based` in both the API and the UI. |
| **History** | Every analysis is saved to PostgreSQL (`analyses` plus normalized child tables) and exposed through `/analyses`; the browser keeps a local copy as an offline fallback. Delete and clear actions sync to the server. |
| **Downloadable report** | Standalone HTML report (print to PDF) with the overall score, factual profile, issues, citation probability (with model metrics and SHAP contributions) and the competitor landscape. |

### Frontend pages

| Route | Page | Purpose |
|---|---|---|
| `/` | Landing | GEO vs SEO comparison, features, how it works, URL form and CTA |
| `/dashboard` | Dashboard | History statistics, latest analysis hero, average category profile, trend chart, highlights, recent analyses |
| `/analyze` | Website Analysis | URL + optional topic, recommendation / competitor-discovery switches, staged progress panel, clear error state with retry, result summary with links to the report and competitor analysis |
| `/report` | GEO Report | One scrollable report: overall score and category breakdown, content/entity/factual/semantic/structure/readability/authority evidence, citation probability, competitor discovery + comparison, recommendations, export |
| `/competitors` | Competitor Analysis | Discover competitors for a topic, prefill from the saved analysis chips, add results or paste URLs, compare up to 4 pages live without polluting history |
| `/history` | Analysis History | Server-backed table of saved reports with open / download / delete and clear |
| `/settings` | Settings | Default analysis preferences (client-side) and live server capabilities from `/health` (database, citation model, AI recommendations, competitor discovery) |

Legacy aliases `/overview` (→ `/dashboard`), `/citation` and `/recommendations` (stand-alone panels) are kept.

---

## 2. Tech stack

- **Backend:** Python, FastAPI, uvicorn
- **NLP / ML:** scikit-learn (TF-IDF), sentence-transformers (SBERT), spaCy (`en_core_web_sm`), XGBoost, joblib, NumPy, pandas
- **Content extraction:** requests, BeautifulSoup
- **LLM:** Google Gemini (`google-generativeai`)
- **Competitor discovery:** SearXNG JSON API (`requests`)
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
  competitors.py        SearXNG competitor discovery, filtering and dedupe
  train_model.py        Dataset enrichment + XGBoost training and cross-validation
  evaluate_grouped.py   Question-grouped CV evaluation of the citation model vs baselines
  build_dataset.py      Labelled dataset builder (simulated answer engine)
  predict.py            Model loading, prediction, SHAP feature contributions
  db.py                 PostgreSQL schema (dataset tables, analyses + child tables) and queries
  models/               Trained artifact (citation_model.joblib) and metrics JSON
  data/                 seed/pools, dataset.csv, caches (gitignored)
  tests/                Backend unit/API tests (34 tests)
frontend/
  src/
    pages/              Landing, Dashboard, WebsiteAnalysis, GeoAnalysis (report), Competitors,
                        History, Settings, Citation, Recommendations
    components/         AppLayout, UrlForm, CompetitorPanel, ui, public, …
    context/            AnalysisContext (history, current report, predictions, comparison)
    lib/                API client, formatting helpers, report export, storage, constants
    styles/             tokens, base, components, app, landing, features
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
# Optional: comma-separated SearXNG JSON instances for competitor discovery.
# The first working instance wins. Defaults to https://searxng.world
SEARXNG_INSTANCES=https://searxng.world
```

- `SEARXNG_URL` is accepted as a single-instance shorthand.
- `DATABASE_URL` and `GEMINI_API_KEY` are optional for running locally: without a database reports are kept in browser storage only; without a Gemini key recommendations fall back to the labelled rule-based engine.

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
npm run build                           # production bundle in dist/
```

### Quick verification

```powershell
# API health and capabilities (no secrets are returned)
Invoke-RestMethod http://127.0.0.1:8000/health

# Discover real competitors for a topic
Invoke-RestMethod http://127.0.0.1:8000/competitors/discover -Method Post `
  -ContentType application/json `
  -Body '{"keyword":"how does search engine optimization work","limit":5}'

# Run the backend test suite
cd D:\major\backend
..\venv\Scripts\python.exe -m unittest discover -s tests -v
```

---

## 6. Database (Neon PostgreSQL)

Tables created/updated by `db.init_schema` (additive migrations, safe to re-run):

| Table / view | Purpose |
|---|---|
| `pages` | fetched pages (URL, domain, title, word count, timestamp) |
| `page_features` | query-independent features per page (structure, readability, credibility, ads, author/meta/schema, alt coverage, entity density, factual density, external and authoritative links) |
| `queries` | questions used for labelling |
| `samples` | per `(query, page)` semantic relevance, runs, cited runs/rate and `cited` label |
| `dataset` (view) | joined training table used by `train_model.py` |
| `analyses` | saved reports: url, domain, target query, overall score, JSONB signals/metrics, full result JSONB, `citation_probability`, `recommendation_source`, created_at |
| `analysis_citations` | one row per analysis: predicted probability, model version, training rows, model metrics |
| `analysis_competitors` | discovered competitor candidates per analysis (position, title, url, domain, snippet, source instance); `UNIQUE (analysis_id, url)` |
| `analysis_recommendations` | recommendations per analysis (position, issue, recommendation, reason, priority, source) |

Child tables reference `analyses(id) ON DELETE CASCADE` and are written in the same transaction as the parent row (rolled back together on failure), so deleting or clearing analyses leaves no orphans. `analyses.result` still holds the complete payload for the report view and for legacy rows saved before the child tables existed.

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

The GEO score is a rule-based description of on-page evidence. The citation probability is a separate statistical estimate from the XGBoost model; the two are never merged.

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
- Evaluation: stratified k-fold cross-validation on out-of-fold predictions (accuracy, precision, recall, F1, ROC AUC), because a single small holdout can contain one class only.
- Output: `models/citation_model.joblib` (model, feature names, version, metrics) and `models/model_metrics.json`.
- `POST /predict` returns `{ probability, model_version, feature_importance, training_rows, metrics }`, where `feature_importance` holds signed SHAP contributions from the boosted trees sorted by absolute impact.

### Honest evaluation (current artifact: `xgboost-20261229-192rows`)

192 rows from 30 questions; 43 cited (22.4%), 149 not cited.

| Evaluation | Result |
|---|---|
| Stratified 5-fold CV (what the API reports) | accuracy **0.745**, precision 0.35, recall 0.16, F1 **0.222**, ROC AUC **0.601** — majority-class accuracy is **0.776**, so accuracy is *below* the trivial baseline |
| Question-grouped 5-fold CV (`evaluate_grouped.py`, 5 repeats, test questions never in training) — XGBoost, current features | ROC AUC **0.599**, average precision **0.309**, precision@3 0.344, hit@3 0.708 |
| Semantic-relevance-only logistic regression (grouped CV) | ROC AUC 0.580, average precision 0.247, precision@3 0.375, hit@3 0.750 |
| XGBoost + domain features (`gov/edu/wikipedia/org/com`, URL depth) | ROC AUC 0.595, AP 0.309 — no improvement |
| Random ranking / base rate reference | ROC AUC 0.500, AP 0.224, precision@3 0.301, hit@3 0.701 |

```powershell
cd backend
..\venv\Scripts\python.exe evaluate_grouped.py
```

Interpretation: with 30 questions the model ranks cited pages only modestly better than random (AP 0.31 vs 0.22 base rate; ROC AUC ≈ 0.60) and its per-question top-3 ranking is barely different from random. The citation probability is therefore surfaced in the UI as a **weak research estimate**, never as a confident score, and the report shows the metrics above. Improving it needs more labelled questions, not a bigger model.

---

## 9. API reference

| Method | Path | Description |
|---|---|---|
| GET | `/health` | service status plus `services` (database connectivity, citation model, recommendations provider, competitor discovery configuration) — no secrets |
| GET | `/model` | model availability, version, metrics |
| POST | `/analyze` | `{ url, keyword?, with_recommendations? = true, with_competitors? = true, save? = true }` → full fact-based analysis with `citation_prediction`, `competitors` and (if saved) `id`/`created_at`. `save=false` skips persistence (used for competitor benchmarking). `400` invalid/private URL, `502` page fetch failed |
| POST | `/competitors/discover` | `{ keyword, url?, limit? = 5 }` → `{ status: "ok" \| "empty", topic, provider: "searxng", instance, candidates: [{ position, title, url, domain, snippet }], errors, message }`. `keyword` 2–300 chars, `limit` clamped 1–8, `url` validated as public; `400` validation error, `502` when every SearXNG instance is unreachable |
| POST | `/predict` | `{ features }` or `{ url, target_query }` → citation probability + SHAP contributions; `503` if no model artifact |
| POST | `/compare` | `{ urls[], keyword? }` → analyze up to 6 pages with the same topic; per-row `ok`/`error` so one bad URL does not fail the rest |
| GET | `/analyses?limit=50&include_result=false` | saved reports newest first (`503` if DB unavailable) |
| GET | `/analyses/{id}` | one saved report including full result, `citation_probability`, `recommendation_source` |
| DELETE | `/analyses/{id}` | delete one saved report (child rows cascade) |
| DELETE | `/analyses` | clear saved reports |

`/analyze` result (abridged):

```json
{
  "id": 30, "created_at": "2026-…",
  "url": "https://…", "target_query": "…",
  "overall_geo_score": 76.7,
  "signals": { "structure": 95.0, "semantic_relevance": 72.8, "factual_density": 91.2,
               "entity_coverage": 77.0, "citation_quality": 100.0, "credibility": 40.0, "readability": 36.9 },
  "weighted_contributions": { "structure": 17.1, "…": 0 },
  "weights_used": { "structure": 0.18, "…": 0 },
  "weakest_signal": "readability",
  "metrics": { "entity_density": 2.01, "factual_density": 3.66, "authoritative_links": 12, "external_links": 40, "…": 0 },
  "model_features": { "structure_score": 95.0, "…": 0 },
  "page": { "title": "…", "domain": "…", "word_count": 4200, "…": 0 },
  "top_keywords": [{ "term": "optimization", "score": 0.031 }],
  "citation_prediction": {
    "probability": 0.0238, "model_version": "xgboost-20261229-192rows",
    "training_rows": 192, "metrics": { "roc_auc": 0.6009, "f1": 0.2222, "majority_baseline_accuracy": 0.776 },
    "feature_importance": [{ "key": "word_count", "feature": "Word count", "contribution": 0.41 }]
  },
  "citation_prediction_error": null,
  "competitors": {
    "status": "ok", "topic": "…", "provider": "searxng", "instance": "https://searxng.world",
    "candidates": [{ "position": 1, "title": "…", "url": "https://…", "domain": "…", "snippet": "…" }],
    "errors": [], "message": null
  },
  "competitors_skipped": false,
  "recommendations": [{ "issue": "…", "recommendation": "…", "reason": "…", "priority": "high" }],
  "recommendations_source": "gemini"
}
```

`citation_prediction` is `null` with `citation_prediction_error` set if the model is missing; `competitors` is `null` when `with_competitors=false`; either failure never discards the GEO analysis.

---

## 10. Tests

```powershell
cd backend
..\venv\Scripts\python.exe -m unittest discover -s tests -v
```

34 tests cover scoring math, feature schema consistency, prediction output, competitor discovery (filtering, dedupe, unavailable/empty statuses, env configuration, validation), API endpoints (`/health` services, enriched `/analyze`, prediction-failure fallback, `with_competitors=false`, `save=false`, `/competitors/discover` errors, `/compare`), and the database round trip (child rows, cascade delete, legacy payloads). Database-dependent tests skip automatically when PostgreSQL is unreachable. The frontend production build is verified with `npm run build` in `frontend/`.

---

## 11. Limitations and notes

- **Citation model quality:** as shown in section 8, the model is a weak signal (ROC AUC ≈ 0.60, AP 0.31 vs 0.22 base rate) on 192 rows from 30 simulated questions. Treat probabilities as illustrative. The UI and exported report label this explicitly.
- **Simulated labels:** `cited` labels come from Gemini citation decisions, not real AI-search traffic; they are noisy and small in number.
- **Gemini quota:** the free tier is limited per day. When it is exhausted or the key is missing, recommendations are produced by the rule-based fallback and marked `recommendations_source = "rule_based"`. Some `/analyze` calls with Gemini take 30–70 s; the Website Analysis page shows a staged progress panel while waiting.
- **Competitor discovery:** depends on a public SearXNG instance (default `searxng.world`), which can be slow or rate-limited. Configure your own instances with `SEARXNG_INSTANCES` for reliability. Social networks, video sites and search engines (including `google.com`, so `developers.google.com` is also excluded) are filtered out; results are one per domain.
- **Competitor comparison is live:** `/compare` fetches and scores pages on demand (a few seconds per page), with a 4-page cap in the UI and 6 in the API. Saved analyses persist the discovered candidates (`analysis_competitors`) but not the full compared competitor reports; the GEO Report re-runs the top 3 comparisons when it is opened.
- **Scraping limits:** the pipeline downloads server-rendered HTML; heavily JavaScript-rendered pages, paywalls or bot protection may yield little text and low confidence scores. Only http/https public addresses are fetched (SSRF protection).
- **English-only signals:** Flesch readability and spaCy NER use English models; other languages score unreliably on those two signals.
- **No authentication or multi-user isolation:** all saved analyses share one workspace; anyone with the API URL can read or delete them. Add auth before exposing it publicly.
- **Stored data:** `analyses.result` keeps the full JSON payload for the report view while normalized child tables hold citation, competitor and recommendation rows; both are written atomically.

---

## 12. Deployment checklist

- Set `GEMINI_API_KEY`, `GEMINI_MODEL`, `DATABASE_URL`, `FRONTEND_ORIGINS` (comma-separated origins) and optionally `SEARXNG_INSTANCES` as platform secrets — never commit `.env`.
- Commit or build `backend/models/citation_model.joblib` so `/predict` is available; the artifact is loaded lazily and cached.
- Install the spaCy model as part of the build: `python -m spacy download en_core_web_sm`.
- Build the frontend with `npm run build` and set `VITE_API_URL` to the public API URL.
- Serve the API behind HTTPS; the API validates submitted URLs and blocks private/loopback addresses (SSRF protection).
- Rotate any API keys or database credentials that were shared outside the deployment secrets.
