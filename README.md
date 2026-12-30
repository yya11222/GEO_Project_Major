# CITELINE — Generative Engine Optimization (GEO) Analyzer

CITELINE measures how likely a web page is to be found, understood and **cited by generative AI search engines**, explains the score from measured evidence, predicts citation probability with a trained XGBoost model, discovers real competitor pages and compares them with the same pipeline, generates AI improvement recommendations, saves every report to PostgreSQL and exports a standalone report.

The GEO score (v2) is built from published GEO research and validated on our own passage-level citation labels: it measures evidence on the passage an answer engine actually retrieves for the target query — answer relevance (SBERT), statistics, quotations, inline source citations and readability (Flesch) — with weights fitted by non-negative logistic regression. The full evidence base, fitted weights, validation numbers and limitations are in [`docs/EVIDENCE.md`](docs/EVIDENCE.md). The rest of the stack: TF-IDF keywords, spaCy named-entity recognition, an XGBoost citation-probability model, Gemini recommendations, a FastAPI backend, Neon PostgreSQL persistence and a React dashboard.

---

## 1. Features

| Area | What it does |
|---|---|
| **Evidence-based GEO score (v2)** | Five signals measured on the retrieved answer passage: answer relevance (`answer_relevance`, weight 0.7696), readability (`readability`, 0.2304) and the published-evidence diagnostics statistics, quotations and inline source citations (fitted weight 0 at present). Every signal returns raw measurement, normalized score, weight and weighted points, and the report shows the passage itself. Honest performance: in-sample ROC AUC 0.56; question-grouped CV 0.53–0.54 (random 0.50). |
| **Evidence, not guesses** | The dashboard, history and downloaded HTML report show the retrieved passage and the evidence behind each signal: SBERT similarity, statistics / quotations / inline citations per 100 words, passage Flesch score, plus page-level diagnostics (headings, structured data, author, meta description, ad density, named entities, link counts, word count). |
| **Citation prediction** | XGBoost model trained on 202 labelled `(query, page)` passage-level samples with 15 features, with per-feature SHAP contributions from the trained trees. It is always shown **separately** from the GEO score, together with the model's cross-validation metrics and a caveat that it is a weak research estimate. If no model artifact exists the API returns `503` and the UI shows an honest "unavailable" state — probabilities are never faked. |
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
| `/report` | GEO Report | One scrollable report: overall score and weighted breakdown, the five passage-evidence areas with raw evidence, the retrieved passage, page diagnostics, citation probability, competitor discovery + comparison, recommendations, export |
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
  evidence_features.py  Passage splitting, SBERT best-passage retrieval, statistics / quotation / citation counters
  geo_score.py          GEO v2 scoring (5 passage-evidence signals, fitted weights, saturation constants)
  feature_schema.py     Shared model feature schema (15 features, single source of truth)
  recommend.py          Gemini recommendation engine + factual fallback
  competitors.py        SearXNG competitor discovery, filtering and dedupe
  build_dataset_v2.py   Passage-level label builder (Gemini sees each page's SBERT-best passage)
  validate_geo_v2.py    GEO v2 validation, non-negative logistic weight fitting, builds dataset_v2_model.csv
  validate_geo_score.py Legacy v1 formula validation (kept for reproducibility of the retired score)
  train_model.py        XGBoost training and question-grouped cross-validation on the v2 dataset
  evaluate_grouped.py   Question-grouped CV evaluation of the citation model vs baselines
  build_dataset.py      v1 whole-snippet label builder (retired labels, kept for history)
  predict.py            Model loading, prediction, SHAP feature contributions
  db.py                 PostgreSQL schema (dataset tables, analyses + child tables) and queries
  models/               Trained artifact (citation_model.joblib) and metrics JSON
  data/                 seed/pools, dataset_v2*.csv, geo_v2_weights.json, scoring_validation_v2.json, caches (gitignored)
  tests/                Backend unit/API tests (38 tests)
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
| `dataset` (view) | legacy v1 joined table (kept for the old dataset schema; v2 training reads `data/dataset_v2_model.csv`) |
| `analyses` | saved reports: url, domain, target query, overall score, JSONB signals/metrics, full result JSONB, `citation_probability`, `recommendation_source`, created_at |
| `analysis_citations` | one row per analysis: predicted probability, model version, training rows, model metrics |
| `analysis_competitors` | discovered competitor candidates per analysis (position, title, url, domain, snippet, source instance); `UNIQUE (analysis_id, url)` |
| `analysis_recommendations` | recommendations per analysis (position, issue, recommendation, reason, priority, source) |

Child tables reference `analyses(id) ON DELETE CASCADE` and are written in the same transaction as the parent row (rolled back together on failure), so deleting or clearing analyses leaves no orphans. `analyses.result` still holds the complete payload for the report view and for legacy rows saved before the child tables existed.

The database hostname must resolve from the machine running the API. If DNS/network blocks Neon, tests and the API still work locally; history falls back to `localStorage`.

---

## 7. GEO scoring methodology

All five signals are measured on **the retrieved answer passage**: the page text (first 20,000 characters) is split into overlapping 110-word windows (stride 55), each is embedded with SBERT, and the window with the highest cosine similarity to the target query is selected. That is the unit a retrieval-augmented answer engine reads (`evidence_features.py`). Signals are normalized to 0–100 and combined with fitted weights, returned with every result as `weights_used` and `weighted_contributions`:

| Signal | Key | Fitted weight | How it is measured / normalized | Published basis |
|---|---|---|---|---|
| Answer relevance | `answer_relevance` | 0.7696 | SBERT cosine similarity between target query and the retrieved passage × 100 | Retrieval relevance (Google AI features guide; Karpukhin et al. 2020) |
| Readability | `readability` | 0.2304 | Flesch Reading Ease of the passage, clamped 0–100 | Flesch 1948; GEO paper (Aggarwal et al. 2024) fluency |
| Statistics | `statistics` | 0.0000 | Numbers / percentages / currencies / dates per 100 words; 5 per 100 words = 100 | Aggarwal et al. 2024 (KDD): Statistics Addition (+30–40 % visibility) |
| Quotations | `quotations` | 0.0000 | Quoted spans of ≥ 3 words per 100 words; 2 per 100 words = 100 | Aggarwal et al. 2024: Quotation Addition; Chen et al. 2025 (CC-GSEO-Bench): "More Quotes" |
| Source citations | `source_citations` | 0.0000 | Inline named sources, author-year citations, numbered references, "study by …" per 100 words; 2 per 100 words = 100 | Aggarwal et al. 2024: Cite Sources; Kumar & Palkhouski 2025 (GEO-16): Evidence & Citations r = 0.61 |

**How the weights were obtained.** `validate_geo_v2.py` fits non-negative logistic regression (L2 = 0.5) on 202 labelled page-question pairs (30 questions × 3 shuffled runs, 63 cited = 31.2 %) and normalises the coefficients to sum to 1. On that data only `answer_relevance` and `readability` received positive weight; `statistics`, `quotations` and `source_citations` were fitted to zero. They are still measured, displayed and used for recommendations because published GEO experiments support them, but they do not move the validated score until newer labels give them weight. See `docs/EVIDENCE.md` for the full tables.

**Page-level checks are diagnostics, not score inputs.** Structure (headings, lists, JSON-LD, alt coverage, paragraphs), credibility (author, meta description, structured data, ad density), entity density, link counts and word count are measured and shown (and remain XGBoost features), but the answer engine in the labelling experiment never saw them and in our data they were negatively associated with citation (AUC 0.42–0.49). Adding them to the score made cross-validated performance worse (AUC 0.504 vs 0.531).

Weights sum to 1.0. The response also includes `weakest_signal` (the lowest-scoring signal that carries positive weight), `signal_references`, `evidence_passage`, raw metrics, page facts, top TF-IDF keywords and the exact feature vector (`model_features`) sent to the citation model. `frontend/src/lib/constants.js` mirrors the weights; keep both in sync whenever `validate_geo_v2.py` produces a new fit.

The GEO score is an evidence summary built from published criteria and fitted weights. The citation probability is a separate statistical estimate from the XGBoost model; the two are never merged. Neither is a guarantee of citation — read the validation numbers before relying on them.

### Honest validation of the GEO v2 score

202 page-question pairs, 30 questions, 63 cited (31.2 %); labels from `build_dataset_v2.py` (Gemini shown each page's SBERT-best 110-word passage, at most 40 % of the pool cited, 3 shuffled runs, cited if cited in ≥ 2 runs). Gemini grounding was unavailable (quota), so this is a plain-LLM simulation, not live AI search traffic. Model mix: the first 7 runs used `gemini-3.6-flash`; after its free-tier quota hit 429, the remaining 83 runs used `gemini-3.5-flash-lite` (recorded per run in `labels_cache_v2.json`).

| Score / signal | ROC AUC | Avg precision | Pairwise (same question) | Precision@3 |
|---|---|---|---|---|
| **GEO v2 score, fitted weights (in-sample, optimistic)** | **0.560** | **0.340** | **0.595** | 0.381 |
| 5-signal procedure, question-grouped 5-fold CV × 10 repeats (fitted inside each fold) | 0.531 ± 0.01 | 0.319 ± 0.01 | 0.573 | 0.379 |
| Answer relevance only (same CV) | 0.541 ± 0.00 | 0.320 ± 0.00 | 0.601 | 0.429 |
| Random ranking | 0.500 | 0.312 | 0.500 | 0.349 |

Univariate AUC: answer relevance 0.546, readability 0.559, statistics 0.454, quotations 0.464, source citations 0.494 (AP: 0.326, 0.358, 0.291, 0.312, 0.306). The retired seven-signal v1 score scored 0.437 AUC (below chance) on its labels; its formula is reproduced in `validate_geo_score.py` with `formula: "legacy-v1"`.

Interpretation in one sentence: the score now beats chance but only modestly (CV AUC 0.53–0.54, pairwise 0.57–0.60), most of its skill comes from whether a page has a passage closely matching the question, and the statistics/quotations/citations signals are supported by published papers but were not confirmed by our own small experiment.

---

## 8. Dataset and citation model

### Labels (v2, passage-level)

`build_dataset_v2.py` simulates a retrieval-augmented answer engine:

1. `data/seed.csv` (built from `data/pools.txt`) lists 30 questions and candidate pages.
2. Each page is fetched and analyzed once (cached in `data/cache/`). `passages_v2.json` stores, for every (question, page), the SBERT-best 110-word passage and its similarity to the question.
3. For each question, Gemini is shown the question plus every page's title, domain and retrieved passage, and may cite at most 40 % of the pool (`cite_limit_for`). The order is shuffled; the question is repeated 3 times.
4. `cited_rate` = share of runs citing the page; `cited = 1` when `cited_rate ≥ 0.5`.

Progress is cached in `data/labels_cache_v2.json` after every successful run (`run_models` records which Gemini model produced each run), so a quota-limited run can be resumed. Current labels: 30/30 questions, 90/90 runs, 202 rows, 63 cited (31.2 %). Model mix: 7 runs with `gemini-3.6-flash`, 83 with `gemini-3.5-flash-lite` after the former hit free-tier 429 quota limits. Grounded Google Search citations returned 429 on every model and could not be used; this is a plain-LLM simulation.

```powershell
cd backend
python build_dataset_v2.py --runs 3 --model gemini-3.5-flash-lite --call-delay 5
# resume the same command after a quota error; completed runs are kept
```

The older v1 builder (`build_dataset.py` → `data/dataset.csv`, 192 rows, page snippets truncated to 1,500 characters) is kept only for the legacy validation in `validate_geo_score.py`.

### Build the model table, validate the score and train the citation model

```powershell
cd backend
..\venv\Scripts\python.exe validate_geo_v2.py --save-weights data/geo_v2_weights.json --json data/scoring_validation_v2.json
..\venv\Scripts\python.exe train_model.py
..\venv\Scripts\python.exe evaluate_grouped.py
```

- `validate_geo_v2.py` writes `data/dataset_v2_features.csv` (analysis table) and `data/dataset_v2_model.csv` (labels + the 15 `MODEL_FEATURES`), validates the GEO score and fits its weights.
- `train_model.py` reads `data/dataset_v2_model.csv` (not the older DB `dataset` view, whose schema is the retired v1 feature set). Features (15, defined in `feature_schema.py`): `answer_relevance`, `passage_statistics`, `passage_quotations`, `passage_citations`, `passage_readability`, `passage_words`, `structure_score`, `credibility`, `ad_density_percent`, `word_count`, `has_author`, `has_structured_data`, `entity_density`, `external_links`, `authoritative_links`.
- Model: `XGBClassifier` (200 trees, depth 3, lr 0.06, subsample/colsample 0.9, L2 = 2.0), balanced class weights only when the minority class is under 20 % (not the case now: 63/202).
- Evaluation: question-grouped stratified 5-fold cross-validation on pooled out-of-fold predictions (accuracy, precision, recall, F1, ROC AUC, average precision, precision@3, hit@3), because a single small holdout is too noisy and all pages of a question must stay in the same fold.
- Output: `models/citation_model.joblib` (model, feature names, version, metrics) and `models/model_metrics.json`. `/predict` refuses an artifact whose feature names do not match `MODEL_FEATURES` and asks for a retrain.
- `POST /predict` returns `{ probability, model_version, feature_importance, training_rows, metrics }`, where `feature_importance` holds signed SHAP contributions from the boosted trees sorted by absolute impact.

### Honest evaluation (current artifact: `xgboost-20261230-202rows`)

202 rows from 30 questions; 63 cited (31.2 %), 139 not cited.

| Evaluation | Result |
|---|---|
| Question-grouped stratified 5-fold CV, pooled out-of-fold (what the API reports) | accuracy **0.718** (majority baseline 0.688), F1 **0.436**, ROC AUC **0.656**, average precision **0.447** (base rate 0.312), precision@3 **0.464**, hit@3 **0.893** |
| Question-grouped 5-fold CV, 5 repeats (`evaluate_grouped.py`) — XGBoost, current features | ROC AUC **0.623 ± 0.02**, AP **0.411 ± 0.01**, precision@3 0.433, hit@3 0.857 |
| Answer-relevance-only logistic regression (grouped CV) | ROC AUC 0.541, AP 0.320, precision@3 0.429, hit@3 0.857 |
| XGBoost + domain features (`gov/edu/wikipedia/org/com`, URL depth) | ROC AUC 0.626, AP 0.413 — no meaningful improvement |
| Random ranking / base rate reference | ROC AUC 0.500, AP 0.312, precision@3 0.349, hit@3 0.758 |

Interpretation: on this dataset the tree model ranks really-cited pages better than chance and slightly better than any single signal (CV AUC 0.62–0.66 vs 0.50; AP 0.41–0.45 vs 0.31 base rate), but it rests on 202 rows from 30 simulated questions, where 7 runs came from a different Gemini model and labels are plain-LLM choices from a fixed pool. The citation probability is therefore surfaced in the UI as a **weak research estimate**, never as a confident score, and the report shows the metrics above. Improving it needs more labelled questions and live citation data, not a bigger model.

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
  "overall_geo_score": 58.88,
  "model_version": "geo-v2-passage-evidence",
  "signals": { "answer_relevance": 71.64, "statistics": 54.6, "quotations": 0.0,
               "source_citations": 100.0, "readability": 16.27 },
  "weighted_contributions": { "answer_relevance": 55.13, "statistics": 0.0, "quotations": 0.0,
                              "source_citations": 0.0, "readability": 3.75 },
  "weights_used": { "answer_relevance": 0.7696, "statistics": 0.0, "quotations": 0.0,
                    "source_citations": 0.0, "readability": 0.2304 },
  "weakest_signal": "readability",
  "evidence_passage": { "text": "…the SBERT-best 110-word passage…", "answer_relevance": 71.64, "n_passages": 50,
                        "mean_chunk_relevance": 48.1, "top3_relevance": 63.5 },
  "metrics": { "answer_relevance": 71.64, "passage_statistics": 2.73, "passage_quotations": 0.0,
               "passage_citations": 2.73, "passage_readability": 16.27, "passage_words": 110,
               "structure_score": 78.0, "credibility": 45, "entity_density": 2.01, "…": 0 },
  "model_features": { "answer_relevance": 71.64, "passage_statistics": 2.73, "…": 0 },
  "page": { "title": "…", "domain": "…", "word_count": 4200, "…": 0 },
  "top_keywords": [{ "term": "optimization", "score": 0.031 }],
  "citation_prediction": {
    "probability": 0.4599, "model_version": "xgboost-20261230-202rows",
    "training_rows": 202, "metrics": { "roc_auc": 0.6557, "f1": 0.4356, "majority_baseline_accuracy": 0.6881 },
    "feature_importance": [{ "key": "answer_relevance", "feature": "Answer relevance (best passage)", "contribution": 0.41 }]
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

38 tests cover scoring math, normalizers, passage-evidence counting/retrieval, feature schema consistency, prediction output, competitor discovery (filtering, dedupe, unavailable/empty statuses, env configuration, validation), API endpoints (`/health` services, enriched `/analyze`, prediction-failure fallback, `with_competitors=false`, `save=false`, `/competitors/discover` errors, `/compare`), and the database round trip (child rows, cascade delete, legacy payloads). Database-dependent tests skip automatically when PostgreSQL is unreachable. The frontend production build is verified with `npm run build` in `frontend/`.

---

## 11. Limitations and notes

- **GEO score quality (v2):** as shown in section 7 and `docs/EVIDENCE.md`, the fitted score is only a modest signal — in-sample ROC AUC 0.560, question-grouped CV 0.531 (relevance only 0.541) against 0.50 for random ranking, on 202 labelled pairs from 30 questions. Read the score as a directional evidence summary, not a guarantee of citation.
- **Zero-weight signals:** statistics, quotations and inline source citations are backed by published GEO experiments, but non-negative logistic regression gave them weight 0 on our 202 labels (AUC 0.454–0.494). They are measured, displayed and used for recommendations but do not move the validated score. Freshness and internal linking are not measured at all (no dates/raw HTML cached).
- **Simulated labels:** `cited` labels come from Gemini citation decisions when shown one short passage per page, not live AI-search traffic; they are noisy and small in number. Grounded Google Search citations were unavailable (429 quota). The first 7 runs used `gemini-3.6-flash`, the remaining 83 used `gemini-3.5-flash-lite`.
- **Citation model quality:** as shown in section 8, the model is a weak-to-modest signal (grouped-CV ROC AUC 0.62–0.66, AP 0.41–0.45 vs 0.31 base rate) on 202 rows from 30 simulated questions. Treat probabilities as illustrative. The UI and exported report label this explicitly.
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
