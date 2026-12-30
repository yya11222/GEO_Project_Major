# Scoring criteria: evidence base, validation and limitations

This document records where the CITELINE scoring criteria come from, what the research actually shows, and how well our score separates pages that an LLM cites from pages it does not. A score that is not traceable to published work is just an opinion, and a score that has never been tested against real citation decisions is just a guess. Both are covered here.

**Status in one paragraph.** The production score (v2, `MODEL_VERSION = "geo-v2-passage-evidence"`) measures five signals on the passage an answer engine actually retrieves for the target query: **answer relevance** (SBERT similarity), **statistics**, **quotations**, **inline source citations** and **readability** (Flesch). The signals come from published GEO experiments (Section 1). Their weights are **fitted, not chosen**: non-negative logistic regression on 202 passage-level Gemini citation labels (30 questions × 3 shuffled runs) gave `answer_relevance` 0.7696 and `readability` 0.2304, and **fitted `statistics`, `quotations` and `source_citations` to zero**. That is an honest, modest result. With those weights the score's in-sample ROC AUC is 0.56, its question-grouped cross-validated AUC is 0.53 (relevance only 0.54, random 0.50), and pairwise accuracy within a question is 0.60 (relevance only; 0.57 for all five signals, random 0.50). So the score has **some** positive signal, mostly from whether the page has a passage that actually matches the question, but it is far from a reliable citation predictor. The previous seven-signal score had AUC 0.437 (below chance) and was retired.

---

## 1. References

1. **Aggarwal, P., Murahari, V., Rajpurohit, T., Kalyan, A., Narasimhan, K., & Deshpande, A. (2024). GEO: Generative Engine Optimization.** *Proceedings of the 30th ACM SIGKDD Conference (KDD '24)*. arXiv:2311.09735 — https://arxiv.org/abs/2311.09735
   - The paper that introduced "Generative Engine Optimization". Benchmarked 9 content methods on GEO-bench (10,000 queries) with GPT-3.5-turbo as the answer engine and validated on Perplexity.ai.
   - **Top-performing methods:** Cite Sources, Quotation Addition and Statistics Addition — about **+30–40 % relative improvement in position-adjusted word count and +15–30 % in subjective impression**. Fluent / easy-to-understand rewriting gave a similar +15–30 %. Authoritative style and technical terms helped moderately. **Keyword stuffing and unique words did not help.**
2. **Chen, Q., Chen, J., Huang, H., Shao, Q., Chen, J., Hua, R., Xu, H., Wu, R., Chuan, R., & Wu, J. (2025). CC-GSEO-Bench: A Content-Centric Benchmark for Measuring Source Influence in Generative Search Engines.** arXiv:2509.05607 (v2, 26 Dec 2025) — https://arxiv.org/abs/2509.05607
   - Content-centric benchmark of source influence in generative search engines (1,000+ articles, 5,000+ query-article pairs, measures Exposure, Faithful Credit, Causal Impact, Readability & Structure, Trustworthiness & Safety). In their strategy tests "More Quotes" was the most robust content strategy, with adding statistics and citing credible sources among the tested methods. Supports quoting and source citation as measured signals.
3. **Kumar, A., & Palkhouski, L. (2025). AI Answer Engine Citation Behavior: An Empirical Analysis of the GEO16 Framework.** arXiv:2509.10762 — https://arxiv.org/abs/2509.10762
   - Audited 1,100 URLs cited across 70 prompts in Brave Summary, Google AI Overviews and Perplexity (1,702 citations) against 16 on-page quality pillars.
   - Strongest associations with being cited: **Metadata & Freshness (r = 0.68), Semantic HTML (r = 0.65), Structured Data (r = 0.63), Evidence & Citations (r = 0.61), Authority & Trust (r = 0.59), Internal Linking (r = 0.57)** (all p < 0.001). Pages scoring G ≥ 0.70 with ≥ 12 pillar hits had a 78 % cross-engine citation rate.
   - Observational, English-language B2B SaaS pages, single point in time; the authors explicitly say it is not causal. Treat as supporting evidence, not proof.
4. **Liu, N. F., Zhang, T., & Liang, P. (2023). Evaluating Verifiability in Generative Search Engines.** *Findings of EMNLP 2023*. arXiv:2304.09848 — https://arxiv.org/abs/2304.09848
   - Human audit of four generative search engines: only **51.5 % of generated sentences were fully supported by their citations** and 74.5 % of citations supported the sentence they were attached to. Motivates inline source attribution and verifiability as criteria.
5. **Google Search Central — Optimizing your website for generative AI features on Google Search.** https://developers.google.com/search/docs/appearance/ai-features
   - Google's official position: AI Overviews and AI Mode are built on the **core Search ranking and quality systems** (retrieval-augmented generation plus query fan-out); the standard SEO best practices still apply; "from Google Search's perspective, optimizing for generative AI search is optimizing for the search experience, and thus still SEO."
   - It recommends clear organisation with headings, accurate and up-to-date information, unique non-commodity content; says structured data is **not required** for AI features (keep it for rich results) and that `llms.txt`/special AI markup is **not used** by Google Search. Retrieval-augmented generation is why the score is measured on the **retrieved passage** rather than whole-page averages.
6. **Google Search Central — Creating helpful, reliable, people-first content (E-E-A-T).** https://developers.google.com/search/docs/fundamentals/creating-helpful-content and the **Search Quality Rater Guidelines** — https://guidelines.raterhub.com/searchqualityevaluatorguidelines.pdf
   - Experience, Expertise, Authoritativeness and Trustworthiness is a quality framework for human raters and reviewers; it is not a score in the ranking system and Google does not publish ranking weights.
7. **Flesch, R. (1948). A New Readability Yardstick.** *Journal of Applied Psychology*, 32(3), 221–233.
   - The validated readability formula used by our readability signal.
8. **Karpukhin, V. et al. (2020). Dense Passage Retrieval for Open-Domain Question Answering.** *EMNLP 2020*. arXiv:2004.04906 — https://arxiv.org/abs/2004.04906
   - Established dense-embedding passage retrieval (dense bi-encoder retrieval of the passage most likely to answer a question — the basis of our passage-level retrieval, implemented for this project with SBERT Sentence-BERT embeddings).
9. **Ahrefs (2025-07-21), Linehan, L. — 76 % of AI Overview Citations Pull From the Top 10.** https://ahrefs.com/blog/search-rankings-ai-citations
   - 1.9 M citations from 1 M Google AI Overviews: **76.10 %** of AI-cited pages also ranked in the top 10 for the same query, 86 % in the top 100; median ranking of cited URLs was position 3.
10. **Search Engine Journal (2026-03-02) — Google AI Overview Citations From Top-Ranking Pages Drop Sharply** (reporting an updated Ahrefs study). https://searchenginejournal.com/google-ai-overview-citations-from-top-ranking-pages-drop-sharply/568637
    - 863,000 keywords and 4 M AI Overview URLs: **38 %** of cited pages also appeared in the top 10 (31.2 % positions 11–100, 31.0 % beyond 100). Ahrefs says its parsing improved, so the two studies are not directly comparable, and points to Google's query fan-out as a reason lower-ranked pages get cited.
11. **Schema.org** — https://schema.org — the shared vocabulary for structured data used by our page diagnostics.

> Why "SEO has fixed criteria" is only half true: Google publishes best-practice guidelines, not its ranking formula or weights. E-E-A-T, structured data, headings, etc. are documented signals and quality guidelines, not a fixed checklist that guarantees a ranking. The same is true for GEO, only more so: it is a young field and the published GEO experiments are the closest thing to "proven criteria". Any weights remain a synthesis and have to be validated on our own data — which is what Section 3 does.

---

## 2. The current scoring formula (v2) and its evidence

All five signals are measured on **the passage the answer engine sees**: the page is split into overlapping 110-word windows (stride 55, first 20,000 characters), each window is embedded with SBERT (all-MiniLM-L6-v2), and the window with the highest cosine similarity to the target query is selected. Statistics, quotations, source citations and readability are then counted in that single passage, not across the whole page (`backend/evidence_features.py`).

```
GEO score = 0.7696 * answer_relevance
          + 0.2304 * readability
          + 0      * statistics
          + 0      * quotations
          + 0      * source_citations        (weights fitted by validate_geo_v2.py)
```

| # | Signal (fitted weight) | What we measure | Published evidence | Local validation (v2 labels) |
|---|---|---|---|---|
| 1 | `answer_relevance` (0.7696) | SBERT cosine similarity between the query and the retrieved passage, ×100 | Generative engines retrieve by query relevance before generating (Google AI features guide; Karpukhin et al. 2020) | **Best signal**: AUC 0.546, pairwise 0.601, P@3 0.429 (random 0.349). Caveat: circular — the same passage was selected by SBERT and shown to the answer engine |
| 2 | `statistics` (0.00) | Numbers, percentages, currencies, dates per 100 words; 5 per 100 words = 100 points | GEO paper: **Statistics Addition** is a top-3 method (+30–40 % visibility) | **No positive signal here**: AUC 0.454, pairwise 0.408, AP 0.291 (< 0.312 base rate). Kept as a measured diagnostic and recommendation target |
| 3 | `quotations` (0.00) | Quoted spans of ≥ 3 words per 100 words; 2 per 100 words = 100 points | GEO paper: **Quotation Addition** is a top-3 method; CC-GSEO-Bench: "More Quotes" most robust strategy | **No positive signal here**: AUC 0.464, pairwise 0.458, AP 0.312. Kept as a measured diagnostic and recommendation target |
| 4 | `source_citations` (0.00) | Inline named sources, author-year citations, numbered references `[1]`, "study by …" per 100 words; 2 per 100 words = 100 points | GEO paper: **Cite Sources** top-3 method; GEO-16: Evidence & Citations r = 0.61; Liu et al. 2023 on attribution | **Neutral here**: AUC 0.494, pairwise 0.494, AP 0.306. Kept as a measured diagnostic and recommendation target |
| 5 | `readability` (0.2304) | Flesch Reading Ease of the retrieved passage, clamped 0–100 | Flesch 1948; GEO paper: Fluent / Easy-to-Understand rewriting (+15–30 %) | **Weak positive overall**: AUC 0.559, AP 0.358 (best univariate AP), but pairwise 0.469 (slightly below chance within a question) |

**Weights and thresholds.** The weights are not hand-picked: `validate_geo_v2.py` fits non-negative logistic regression (L2 = 0.5, no negative weights allowed, so a weak signal can only get less weight, never a reversed sign) on the labelled passage-level data and normalises the coefficients to sum to 1. The saturation points (5 statistics and 2 quotations/citations per 100 words = full marks) are fixed design choices; they do not come from a paper. The fitted weights and raw coefficients are stored in `backend/data/geo_v2_weights.json`.

**Page-level checks are diagnostics, not score inputs.** Structure (headings, lists, JSON-LD, alt coverage, paragraphs), credibility (author, meta description, structured data, ad density), entity density, link counts and word count are still measured and shown, and they remain features of the XGBoost citation model. They are **not** part of the GEO score because in the v2 experiment the answer model never saw them, and in the data they point the wrong way (AUC: structure 0.419, credibility 0.442, entity density 0.418, authoritative links 0.429, ad density 0.490). Adding them to the five passage signals in cross-validation made the score worse (AUC 0.504 vs 0.531; page-only 0.464).

### What changed from the v1 seven-signal score

| v1 signal (weight) | What happened in v2 | Why |
|---|---|---|
| `structure` (0.18) | Removed from score; kept as `structure_score` diagnostic | Not seen by the answer model in this experiment; AUC 0.419 |
| `semantic_relevance` (0.18, whole page) | Replaced by passage-level `answer_relevance` (0.7696) | Retrieval works on passages, not whole pages |
| `citation_quality` (0.16, outbound links) | Replaced by inline `source_citations` in the retrieved passage | GEO paper's Cite Sources method adds inline attributions; link counts were not predictive (AUC 0.429 for authoritative links) |
| `factual_density` (0.14, whole page) | Replaced by passage-level `statistics` | Numbers must be in the passage the engine reads |
| `entity_coverage` (0.12) | Removed from score; kept as diagnostic | No study validates entities per 100 words; AUC 0.418 |
| `credibility` (0.12) | Removed from score; kept as diagnostic | Meta description is unsupported; author/structured data were not seen by the answer model; AUC 0.442 |
| `readability` (0.10, whole page) | Passage-level Flesch (0.2304) | Measured where the engine reads; AUC 0.559, AP 0.358 |
| — (missing) | **Added** passage-level `quotations` and `source_citations` | Both are the strongest published GEO methods; they were missing in v1 |
| — (missing) | Freshness / dates, internal links still not measured | Not extractable from the cached text (no raw HTML / datePublished stored) |

### Things we deliberately do **not** reward

- Keyword density / keyword stuffing — the GEO paper found it does not help (and may hurt).
- `llms.txt` or special AI-only markup — Google states its Search AI features do not use it.
- Unique-word ratio — no effect in the GEO paper.
- Meta description, image alt coverage, entity density as score points — no citation evidence or no positive local validation.

### Missing criteria the evidence supports (not yet scored)

| Supported criterion | Evidence | Status |
|---|---|---|
| **Metadata & Freshness** (visible dates, `datePublished` / `dateModified` in JSON-LD) | GEO-16: strongest pillar (r = 0.68); Ahrefs also reports assistants prefer fresher content | Not measured (cached pages did not keep dates / raw HTML) |
| **Internal linking** | GEO-16: r = 0.57 | Not measured |
| **Semantic HTML / structured data** as ranking quality | GEO-16: r = 0.65 / 0.63; Google: helpful, not required for AI features | Kept as page diagnostics, not in the validated score |
| **Verifiability of claims** | Liu et al. (2023): half of generated sentences are not fully supported by citations | Partly: inline citations are counted in passages; whether a claim is actually supported is not checked |

---

## 3. Validation on passage-level labels (v2, current)

### How the labels were made (`backend/build_dataset_v2.py`)

For each of 30 questions there is a pool of real candidate pages (202 page-question pairs in total, from the same seed used for v1). For every page the script retrieves the SBERT-best 110-word passage, then asks Gemini, with title, domain and that passage for each page, to answer the question using only the supplied material and cite only the most useful sources — at most 40 % of the pool (`cite_limit_for`). Order is shuffled; each question is repeated **3 times**; a page is labelled `cited = 1` when it was cited in at least half of the runs (≥ 2 of 3).

**Model mix (disclosed honestly).** The first 7 runs (questions "how does search engine optimization work", "what is machine learning" fully, and run 1 of "how to learn python programming") used `gemini-3.6-flash`. After its free-tier quota hit 429 errors, the remaining 83 runs used `gemini-3.5-flash-lite`; the label file records the model of every run (`run_models`). Grounded Google Search citations were unavailable on this API key (429 on all models), so this is a plain-LLM simulation of an answer engine reading one retrieved passage per page per question — not live AI Overviews / Perplexity traffic.

Result: **202 labelled pairs, 30 questions, 63 cited (31.2 %)**.

### Results (`backend/validate_geo_v2.py`)

Univariate separation of cited vs non-cited pages (202 pairs; random ranking shown for reference):

| Signal | ROC AUC | Avg precision | Spearman vs citation rate | Pairwise (same question) | Precision@3 | Hit@3 |
|---|---|---|---|---|---|---|
| `answer_relevance` | 0.546 | 0.326 | 0.117 | **0.601** | 0.429 | 0.857 |
| `readability` | **0.559** | **0.358** | **0.169** | 0.469 | 0.309 | 0.714 |
| `statistics` | 0.454 | 0.291 | −0.029 | 0.408 | 0.309 | 0.679 |
| `quotations` | 0.464 | 0.312 | −0.067 | 0.458 | 0.309 | 0.714 |
| `source_citations` | 0.494 | 0.306 | −0.028 | 0.494 | 0.321 | 0.750 |
| *passage words (context)* | 0.536 | 0.328 | 0.213 | 0.544 | 0.345 | 0.786 |
| *whole-page semantic v1 (context)* | 0.559 | 0.333 | 0.147 | 0.599 | 0.417 | 0.893 |
| *random ranking* | 0.500 | 0.312 | 0.000 | 0.500 | 0.349 | 0.758 |

Page-level diagnostics (not in the score; shown to justify excluding them):

| Diagnostic | ROC AUC | Avg precision | Pairwise | Precision@3 |
|---|---|---|---|---|
| `structure_score` | 0.419 | 0.273 | 0.443 | 0.286 |
| `credibility` | 0.442 | 0.288 | 0.443 | 0.286 |
| `entity_density` | 0.418 | 0.271 | 0.424 | 0.309 |
| `word_count` | 0.545 | 0.338 | 0.557 | 0.393 |
| `ad_density_percent` | 0.490 | 0.306 | 0.485 | 0.357 |
| `external_links` | 0.459 | 0.283 | 0.494 | 0.333 |
| `authoritative_links` | 0.429 | 0.285 | 0.460 | 0.357 |

Question-grouped 5-fold cross-validation, 10 repeats. Weights are fitted with non-negative logistic regression **inside each training fold**; the test questions are never used to fit the weights. Mean ± std across repeats:

| Candidate | ROC AUC | Avg precision | Spearman | Pairwise | Precision@3 | Hit@3 |
|---|---|---|---|---|---|---|
| Answer relevance only | 0.541 ± 0.00 | 0.320 ± 0.00 | 0.107 | 0.601 | 0.429 | 0.857 |
| **Passage evidence (all 5 signals)** | **0.531 ± 0.01** | **0.319 ± 0.01** | 0.114 | 0.573 | 0.379 | 0.800 |
| Relevance + statistics + quotations | 0.541 ± 0.00 | 0.320 ± 0.00 | 0.107 | 0.601 | 0.429 | 0.857 |
| Relevance + source citations | 0.533 ± 0.01 | 0.316 ± 0.01 | 0.097 | 0.588 | 0.414 | 0.818 |
| Relevance + readability | 0.540 ± 0.01 | 0.324 ± 0.01 | 0.123 | 0.589 | 0.389 | 0.825 |
| Passage evidence + page context | 0.504 ± 0.02 | 0.304 ± 0.01 | 0.081 | 0.541 | 0.363 | 0.789 |
| Page context only (never seen by engine) | 0.464 ± 0.02 | 0.286 ± 0.01 | −0.004 | 0.480 | 0.313 | 0.686 |

Final fit on all 202 labelled pairs (the weights shipped in `geo_score.DEFAULT_WEIGHTS`):

| Signal | Raw coefficient | Normalised weight |
|---|---|---|
| `answer_relevance` | 0.0254 | **0.7696** |
| `readability` | 0.0076 | **0.2304** |
| `statistics` | 0.0000 | 0.0000 |
| `quotations` | 0.0000 | 0.0000 |
| `source_citations` | 0.0000 | 0.0000 |

GEO v2 score with those exact weights on the same rows (**in-sample, optimistic**): ROC AUC 0.560, AP 0.340, Spearman 0.152, pairwise 0.595, P@3 0.381, Hit@3 0.821. The honest estimate is the grouped CV row above (AUC 0.531 for the 5-signal procedure; a relevance-only score gets 0.541).

**What this says — plainly**

- The score is **better than a coin flip, but only modestly**. In-sample AUC 0.56, cross-validated 0.53–0.54 (random 0.50); AP 0.32–0.34 vs a 0.312 base rate; pairwise within-question 0.57–0.60 vs 0.50 random. It cannot be sold as a reliable predictor yet.
- **Only two signals survived fitting**: whether a page contains a passage closely matching the question (`answer_relevance`), and, with a small weight, how readable that passage is. The three published GEO methods — statistics, quotations and source citations — received **zero weight** because in these 202 labels they did not separate cited from uncited pages. That does not disprove the GEO paper: our sample is tiny, passages are short (110 words) so most contain zero statistics or quotes (little variance), the answer engine was shown **one** pre-selected passage per page, and two different Gemini models produced the labels. It does mean our own data cannot claim to validate those three signals yet, and the UI/docstrings say so.
- **Five signals do not beat relevance alone** in this experiment (CV AUC 0.531 vs 0.541). Adding the three zero-weight signals dilutes nothing in the shipped score (their weight is 0) but the 5-signal *fitting procedure* is slightly worse than a single-feature score.
- **Page-level diagnostics point the wrong way** in this data (structure 0.42, credibility 0.44, entity density 0.42, authoritative links 0.43), which is why they were removed from the score and remain diagnostics/model features only.
- **Circularity caveat.** The passage was chosen by SBERT similarity to the query and then shown to the answer engine, so `answer_relevance` is partly built into what the engine saw. It measures "does this page have a passage that matches the question", which is close to a necessary condition for being cited, not a full explanation of why one page beats another. The honest test — live AI Overviews / Perplexity citations for pages retrieved by a real search engine — was not possible with the available API access.
- Precision@3 and Hit@3 look relatively good (0.43 vs 0.35, 0.86 vs 0.76 for relevance) but they are dominated by questions that have many cited pages in a small pool; the AUC and AP numbers are the fairer summary.

Reproduce with:

```powershell
cd D:\major\backend
..\venv\Scripts\python.exe validate_geo_v2.py --save-weights data/geo_v2_weights.json --json data/scoring_validation_v2.json
```

### XGBoost citation model on the v2 features (separate from the GEO score)

`train_model.py` trains on `data/dataset_v2_model.csv` (same 202 labelled pairs; 15 features = the 6 passage measurements plus 9 page-level features). Question-grouped stratified 5-fold cross-validation, pooled out-of-fold predictions:

| Metric | Value | Baseline |
|---|---|---|
| ROC AUC | 0.656 | 0.500 |
| Average precision | 0.447 | 0.312 (cited share) |
| Accuracy | 0.718 | 0.688 (majority) |
| Precision@3 / Hit@3 | 0.464 / 0.893 | 0.349 / 0.758 |
| F1 | 0.436 | — |

Repeated grouped CV (5 repeats, `evaluate_grouped.py`): XGBoost 0.623 ± 0.02 AUC, AP 0.411 ± 0.01; answer relevance only 0.541 / 0.320; XGBoost + URL/domain features 0.626 / 0.413; random 0.500 / 0.312. The tree model finds a little more than any single signal (probably interactions), but the dataset is 202 rows from 30 questions; treat the probability as a directional clue, not a calibrated guarantee.

```powershell
..\venv\Scripts\python.exe validate_geo_v2.py        # writes data/dataset_v2_model.csv
..\venv\Scripts\python.exe train_model.py            # writes models/citation_model.joblib + model_metrics.json
..\venv\Scripts\python.exe evaluate_grouped.py
```

---

## 4. Legacy validation of the retired v1 score (kept for the record)

The v1 formula (7 signals, weights 0.18/0.18/0.16/0.14/0.12/0.12/0.10) was tested against v1 labels where Gemini saw only the first 1,500 characters of each page (192 pages, 43 cited = 22.4 %). `backend/validate_geo_score.py` now reproduces that formula locally (marked `legacy-v1`) so the numbers below remain reproducible.

| Signal | ROC AUC | Avg precision | Spearman vs citation rate | Pairwise (same question) | Precision@3 | Hit@3 |
|---|---|---|---|---|---|---|
| **Overall v1 GEO score** | **0.437** | **0.198** | **−0.099** | **0.509** | 0.333 | 0.833 |
| Semantic relevance (whole page) | 0.600 | 0.258 | 0.211 | 0.613 | 0.375 | 0.750 |
| Readability (whole page) | 0.530 | 0.257 | 0.109 | 0.549 | 0.333 | 0.750 |
| Credibility | 0.511 | 0.237 | −0.103 | 0.532 | 0.347 | 0.667 |
| Structure | 0.492 | 0.225 | −0.075 | 0.561 | 0.361 | 0.833 |
| Factual density | 0.426 | 0.204 | −0.103 | 0.413 | 0.264 | 0.625 |
| Entity coverage | 0.419 | 0.209 | −0.159 | 0.460 | 0.292 | 0.750 |
| Citation quality | 0.408 | 0.184 | −0.112 | 0.431 | 0.250 | 0.708 |
| *Random ranking* | *0.500* | *0.224* | *0.000* | *0.500* | *0.301* | *0.701* |

The v1 composite was not better than chance at telling which pages Gemini cited (AUC 0.437, pairwise 0.509, AP below the cited share). Only whole-page semantic relevance had a clear positive relationship. That result, plus the fact that v1 labelled pages from only their first 1,500 characters, motivated the v2 redesign.

---

## 5. Limitations and what would strengthen the validation

- **Small sample**: 30 questions, 202 page-question pairs, 63 cited. Confidence intervals on AUC/AP are wide; a 0.03–0.05 AUC difference is within noise.
- **Simulated answer engine, not live AI search**: labels come from a plain Gemini prompt that saw one 110-word passage per page. Real AI Overviews, ChatGPT Search and Perplexity combine retrieval ranking, query fan-out, page freshness, domain authority and multi-passage reading. Grounded Google Search citations were unavailable (free-tier quota 429 on every model tried).
- **Two label models**: 7 of 90 runs used `gemini-3.6-flash`, 83 used `gemini-3.5-flash-lite`. Three questions mix models across runs. The label log records this per run.
- **Short passages compress the evidence signals**: a 110-word window rarely contains many statistics, quotes or citations, so those signals have little variance to correlate with citation. A real answer engine may read more of the page (or several passages), which this experiment does not test.
- **Circularity for `answer_relevance`**: the engine was shown the SBERT-selected passage, so relevance is favoured by design. It is a retrieval-quality measure, not an independent content-quality measure.
- **No freshness or internal-link features**: the page cache stores extracted text, not raw HTML or publication dates, so the two remaining GEO-16 pillars could not be measured. Re-collecting pages with HTML + JSON-LD dates would allow testing them.
- **Observational literature**: the GEO paper measures changes in a synthetic benchmark; GEO-16 and Ahrefs are observational. None of them proves a causal weight for a given site.
- **What would change our mind**: more questions (hundreds), multiple answer engines, page-level (multi-passage) context, and live citation labels; fitting on that data and repeating the grouped CV. If statistics/quotations/source citations then show positive out-of-fold contribution, they earn weight; if not, they stay diagnostics.
