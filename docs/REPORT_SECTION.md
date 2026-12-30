# Report-ready material: GEO v2 scoring, validation and citation model

Paste-ready text for the mid-term progress report
*Generative Engine Optimization (GEO) for Enhancing Website Visibility and Citation Probability in Large Language Models* (Himalaya College of Engineering, December 2026).

All numbers below come from the repository (`backend/data/scoring_validation_v2.json`, `backend/data/geo_v2_weights.json`, `backend/models/model_metrics.json`) and are reproducible with the commands in Section 10. Full references and caveats are in `docs/EVIDENCE.md`.

---

## 0. Where each piece goes

| Report location | Action |
|---|---|
| Abstract (p. iii) | Replace the feature-list sentence with the updated paragraph in Section 1. |
| Chapter 2 (Literature Review) | Add 4 short paragraphs + references [11]–[16] (Section 2). |
| Section 4.1 (Basic System Architecture) | Replace the description of the GEO Feature Extraction and GEO Scoring modules (Section 3.1). |
| Section 4.2 intro | Replace the feature-list paragraph (Section 3.2). |
| Sections 4.2.2, 4.2.3, 4.2.4, 4.2.5 | Small edits so Flesch/SBERT/XGBoost/LLM text matches the passage-level design (Section 3.3). |
| New Section 4.2.6 | Add "Passage-Level Evidence Extraction and Weighted GEO Scoring" with Equations (4.3)–(4.8) (Section 3.4). |
| Section 4.4 (Tools Used) | Correct item 9 (Gemini, not Llama 3/GPT) and add scientific Python libraries (Section 3.5). |
| Chapter 5 | Replace the opening paragraph, add work-accomplished bullets, and insert a new Section 5.2 "GEO Score Validation and Citation Model Results" with Tables 5.1–5.4 (Section 4). Renumber Remaining Tasks to 5.3 with updated bullets. |
| Chapter 6 (Conclusion) | Replace the first two paragraphs (Section 5). |
| Front matter | Update List of Equations, List of Figures, List of Abbreviations, References (Sections 6–7). |
| Existing inconsistencies | Fix the conflicting Sprint status statements and old feature names listed in Section 8. |

---

## 1. Abstract (suggested wording)

> The rise of Large Language Models (LLMs) such as ChatGPT, Google Gemini, Claude, and Perplexity has transformed how users access information by generating direct answers and selectively citing sources instead of ranking webpages like traditional search engines. This shift has created a growing need for Generative Engine Optimization (GEO), which focuses on improving website visibility and citation probability in AI-generated responses. This project develops an AI-powered GEO framework that analyzes website content, predicts its likelihood of being referenced by LLMs, and provides optimization recommendations. Because generative search engines retrieve and read passages rather than whole pages, the system splits a page into overlapping 110-word passages, retrieves the passage most similar to the target query using Sentence-BERT (SBERT), and measures five evidence signals on that passage: answer relevance, statistical density, quotation density, inline source citation density, and readability. The weights of these signals are not hand-picked; they are fitted using non-negative logistic regression on 202 passage-level citation labels collected from Gemini across 30 questions, and evaluated with question-grouped cross-validation. The fitted score achieves an in-sample ROC AUC of 0.560 (cross-validated 0.531), a modest but positive signal that mainly reflects answer relevance and readability; three published-evidence signals (statistics, quotations and source citations) received zero weight in this dataset and are retained as measured diagnostics and recommendation targets. XGBoost is used as a separate prediction model for estimating the probability of citation, reaching a grouped cross-validated ROC AUC of 0.656 and average precision of 0.447, while a Large Language Model (LLM) is integrated to generate optimization recommendations from the retrieved passage and the measured evidence. The system assists content creators and companies in improving website visibility and probability of citations in AI-driven search environments.
>
> **Keywords:** Generative Engine Optimization, LLM Visibility, Citation Prediction, Passage Retrieval, XGBoost, NLP

---

## 2. Chapter 2 (Literature Review) — paragraphs to add

Add these before the closing paragraph of Chapter 2. Citation numbers assume the new references in Section 7 continue from [10].

> **GEO-16 (Kumar and Palkhouski, 2025)** audited 1,100 URLs cited across 70 product-intent prompts in Brave Summary, Google AI Overviews and Perplexity against 16 on-page quality pillars. Metadata and freshness (r = 0.68), semantic HTML (r = 0.65), structured data (r = 0.63), evidence and citations (r = 0.61), authority and trust (r = 0.59) and internal linking (r = 0.57) showed the strongest associations with citation, and pages with high overall pillar scores were cited at substantially higher rates. The study is observational and limited to English B2B SaaS pages, but it provides the clearest empirical ranking of on-page citation criteria. Our system adopts its evidence-and-citation pillar as a measured passage-level signal and keeps structure, authority and freshness as page-level diagnostics. [11]
>
> **CC-GSEO-Bench (Chen et al., 2025)** introduced a content-centric benchmark of source influence in generative search engines, measuring exposure, faithful credit and causal impact over more than 1,000 articles and 5,000 query-article pairs. In their strategy comparison, adding quotations ("More Quotes") was the most robust content strategy, with statistics and citing credible sources also showing positive effects. While the benchmark evaluates strategies rather than providing a deployable website analyzer, it supports our decision to measure quotation density and inline source attribution directly in the delivered passage. [12]
>
> **Google Search Central's guidance for generative AI features** states that AI Overviews and AI Mode are built on the core Search ranking and quality systems, using retrieval-augmented generation and query fan-out, and that standard SEO best practices still apply. It also clarifies that structured data is not required for AI features and that special AI-only markup such as llms.txt is not used by Google Search. The key architectural implication for our system is that an answer engine reads retrieved passages rather than whole pages, which motivates passage-level retrieval and scoring. [13]
>
> **Dense Passage Retrieval (Karpukhin et al., 2020)** demonstrated that dense bi-encoder embeddings can retrieve the passage most likely to answer a question with high accuracy, and it is the approach we implement with SBERT embeddings. **Flesch (1948)** provides the validated readability formula used to score the retrieved passage, and **Liu et al. (2023)** showed that only 51.5% of sentences generated by four search engines were fully supported by their citations, motivating the measurement of inline source attribution. [14]–[16]

---

## 3. Chapter 4 (Methodology) — edits and new subsection

### 3.1 Section 4.1 Basic System Architecture — replacement text

Replace the paragraphs about the GEO Feature Extraction Module and GEO Scoring Module (the ones listing readability, entity coverage, citation quality, content structure, answerability and semantic relevance) with:

> The Content Collection Module retrieves the webpage through web scraping, content extraction, metadata extraction and structured-data parsing. The extracted content passes to the NLP Processing Module, which performs text cleaning, tokenization, keyword analysis (TF-IDF), named-entity extraction (spaCy) and embedding generation (SBERT). Processed data is organised by the Data Management Module, which handles storage, cleaning and preprocessing before forwarding the text to the GEO Feature Extraction Module.
>
> The GEO Feature Extraction Module first performs passage retrieval: the page text is split into overlapping 110-word passages (stride 55 words) and each passage is embedded with SBERT, so that the passage with the highest cosine similarity to the target query is selected. Five passage-evidence signals are then measured on that single retrieved passage: answer relevance, statistical density, quotation density, inline source citation density and readability. Page-level diagnostics (content structure, credibility signals, entity density, ad density and outbound link counts) are also collected for the report and for the citation prediction model, but they are not inputs to the validated GEO score.
>
> These features feed into the GEO Scoring Module, which normalises the passage signals to a 0–100 scale and combines them with weights fitted by non-negative logistic regression on passage-level citation labels. The score and features are then passed to the Machine Learning Module, where XGBoost predicts the citation probability as a separate estimate, and subsequently to the Generative AI Module, where an LLM analyses the score breakdown, raw measurements and retrieved passage to generate content evaluation feedback and improvement recommendations. Results are presented by the Dashboard Module and exported by the Reporting Module as standalone HTML/printable reports together with competitor analysis.

### 3.2 Section 4.2 intro — replacement paragraph

> The Generative Engine Optimization (GEO) system combines Natural Language Processing, machine learning and generative AI. TF-IDF extracts representative keywords, SBERT embeds the query and candidate passages for retrieval and answer relevance, and the Flesch Reading Ease formula measures the readability of the retrieved passage. Two further passage-level signals — statistical density and inline source citation density — together with quotation density, are computed from the retrieved passage, while content structure, entity coverage and credibility are retained as page-level diagnostics and as features of the citation prediction model. The extracted feature vector is supplied to the XGBoost model to predict citation probability, and a Large Language Model generates personalised recommendations from the same evidence. Passage-level labels are collected from Gemini through a simulated retrieval-augmented answer engine and are used to fit and validate the GEO scoring weights.

### 3.3 Edits to existing algorithm subsections

- **4.2.2 Flesch Reading Ease Algorithm** — append one sentence: "In the v2 scoring model, the formula is applied to the retrieved answer passage (about 110 words) rather than to the entire page, because that is the text an answer engine reads for the query."
- **4.2.3 Sentence-BERT (SBERT)** — replace the last sentence with: "In the current system, SBERT serves two roles: it retrieves the passage most similar to the target query (answer relevance = 100 × cosine similarity between the query embedding and the selected passage embedding), and whole-page semantic similarity is retained as a diagnostic. Both use the pre-trained all-MiniLM-L6-v2 sentence transformer with normalised embeddings."
- **4.2.4 XGBoost Algorithm** — replace the first paragraph after the heading with: "The GEO system uses XGBoost to predict the citation probability of a webpage in LLMs. After the six passage measurements (answer relevance, statistics, quotations, inline source citations, readability and passage length) and nine page-level features (structure score, credibility score, ad density, word count, author byline, structured data, entity density, external links and authoritative links) are extracted, they form a 15-dimensional feature vector. The trained model estimates the probability that the page is cited for the topic, and the result is shown on the dashboard separately from the GEO score." Add: "Training uses 200 boosted trees with maximum depth 3, learning rate 0.06, subsampling and column sampling of 0.9, and L2 regularisation λ = 2.0. Performance is evaluated with question-grouped stratified 5-fold cross-validation so that all pages of one question stay in the same fold."
- **4.2.5 Large Language Model (LLM) Recommendation Engine** — replace the feature list sentence with: "The LLM (Google Gemini API) receives the five passage-evidence signal scores, the raw measurements behind them (SBERT similarity, statistics, quotations and inline source citations per 100 words, Flesch score), the weakest weighted signal, and the retrieved passage itself. It identifies concrete weaknesses in that passage and generates prioritized recommendations to improve citation readiness. When the API is unavailable or its quota is exhausted, a deterministic rule-based generator produces recommendations from the same measurements and the response is labelled as rule-based."

### 3.4 New Section 4.2.6 — Passage-Level Evidence Extraction and Weighted GEO Scoring

> A generative search engine does not read a full webpage; it retrieves the passages that best match the user query and generates an answer from them. The GEO v2 scoring model therefore measures evidence on the retrieved passage instead of whole-page averages.
>
> **Passage retrieval.** The cleaned page text (first 20,000 characters) is split into overlapping word windows of 110 words with a stride of 55 words; a page shorter than 110 words is treated as a single passage. Each passage p_k and the target query q are embedded with SBERT, and the passage with maximum cosine similarity is selected:
>
> **Equation (4.3) — Answer relevance**
>
> p* = argmax_{p_k ∈ P(d)} cos(e(q), e(p_k)),  where cos(a, b) = (a · b) / (‖a‖ ‖b‖)
> A = 100 · cos(e(q), e(p*))
>
> **Density signals.** On the selected passage p*, three evidence densities are counted per 100 words:
>
> **Equation (4.4) — Passage evidence densities**
>
> D_m(p*) = 100 · c_m(p*) / |p*|,  m ∈ {stat, quote, cite}
>
> c_stat counts numeric tokens (integers, decimals, percentages and currency-like figures matching `\b\d+(?:[.,]\d+)*%?`); c_quote counts quoted spans of at least three words inside double quotation marks; c_cite counts inline source references including numbered citations [1], author–year citations (Smith, 2023), "according to …", "study/report/survey … by/from …", "et al.", URLs and "Source:" markers. |p*| is the number of words in the passage.
>
> **Normalisation.** Each density is converted to a 0–100 score with a fixed saturation point τ, and readability is clamped to 0–100:
>
> **Equation (4.5) — Normalisation of passage signals**
>
> s_m = 100 · min(1, D_m(p*) / τ_m),  τ_stat = 5, τ_quote = 2, τ_cite = 2
> R = min(100, max(0, RE(p*)))
>
> A passage containing five statistics, two quotations and two inline citations per 100 words therefore earns full marks on those signals.
>
> **Weighted GEO score.** The overall score is the weighted average of the five normalised signals:
>
> **Equation (4.6) — GEO v2 score**
>
> GEO(d, q) = Σ_j w_j · s_j(d, q) / Σ_j w_j,  s = {A, s_stat, s_quote, s_cite, R}
>
> where w_j ≥ 0 and Σ w_j = 1 for the fitted weights. With the weights fitted in this study:
>
> GEO = 0.7696 · answer_relevance + 0.2304 · readability + 0 · statistics + 0 · quotations + 0 · source_citations
>
> **Weight fitting.** The weights are estimated by non-negative logistic regression on labelled (question, page) pairs. A page is labelled y_i = 1 when Gemini cited it in at least two of three shuffled runs after seeing the page's retrieved passage. Negative weights are disallowed so that a signal that is not supported by the data can only receive zero weight, never a reversed sign:
>
> **Equation (4.7) — Non-negative logistic weight fitting**
>
> min_{b, w ≥ 0} L(b, w) = −(1/n) Σ_i γ_i [ y_i ln σ(b + w·x_i) + (1 − y_i) ln(1 − σ(b + w·x_i)) ] + (λ/n) Σ_j w_j²
>
> where σ(z) = 1 / (1 + e^{−z}), x_i is the vector of the five normalised signals, γ_i = n_neg / n_pos for cited pages and 1 otherwise (mild class balancing), and λ = 0.5. The fitted raw coefficients are b = −2.0747, w = (0.0254, 0, 0, 0, 0.0076); the reported weights are the normalised coefficients w_j / Σ w_k.
>
> **Validation.** The score and each individual signal are evaluated with ROC AUC, average precision (AP), Spearman rank correlation with the continuous citation rate, pairwise within-question accuracy (the share of cited–uncited page pairs from the same question where the cited page scores higher), precision@3 and hit@3. For the fitted procedure, weights are re-fitted inside each fold of a question-grouped repeated 5-fold cross-validation (10 repeats, StratifiedGroupKFold on the question identifier), so test questions are never used to fit the weights.
>
> **Word equation-editor notes.** Use Equation (4.3) as `p* = argmax cos(e(q), e(p_k))` with a subscript for p_k, Equation (4.4) with subscripts D_m and c_m, Equation (4.5) with τ_stat, τ_quote, τ_cite, Equation (4.6) as a sum with index j, and Equation (4.7) with σ and Σ. LaTeX if you prefer to convert: `p^* = \arg\max_{p_k \in P(d)} \cos(e(q), e(p_k))`, `D_m(p^*) = 100\, c_m(p^*) / |p^*|`, `s_m = 100 \min(1, D_m/\tau_m)`, `\mathrm{GEO} = \sum_j w_j s_j / \sum_j w_j`, and the logistic loss in (4.7).

### 3.5 Section 4.4 Tools Used — edits

- Item 9 currently reads "Llama 3 / GPT API". The implemented system uses the **Google Gemini API** (`google-generativeai`) with a rule-based fallback. Replace with: "Google Gemini API — used for generating AI-based recommendations and for the simulated answer engine that produces passage-level citation labels."
- Add after item 9 (or merge where appropriate): **SciPy and pandas** — non-negative logistic weight fitting and data processing; **Neon PostgreSQL with psycopg** — cloud persistence of analyses, citation predictions, competitors and recommendations; **React, Vite and Recharts** — interactive dashboard and charts.

---

## 4. Chapter 5 (Results and Analysis) — replacements and new section

### 4.1 Chapter 5 opening paragraph — replacement

> This chapter presents the progress achieved in the development of the Generative Engine Optimization (GEO) System for Enhancing Website Visibility and Citation Probability in Large Language Models. The system now implements content collection and preprocessing, TF-IDF keyword extraction, SBERT-based passage retrieval, GEO feature extraction, the passage-level GEO scoring model, the XGBoost citation probability model, the Gemini-based recommendation engine with a rule-based fallback, the React dashboard, competitor discovery and comparison, and downloadable reporting. The scoring weights were fitted and validated on a new passage-level citation dataset collected from Gemini. The results show that the fitted GEO score has a modest positive relationship with citation decisions and that the XGBoost model ranks cited pages better than random; the details and limitations are reported in Section 5.2. Remaining work concerns larger-scale validation, live search citation labels, additional freshness and internal-linking signals, and final documentation.

### 4.2 Section 5.1 Work Accomplished — bullets to add / keep

Replace the existing list or append these bullets (they describe what is actually implemented):

- Collected a passage-level citation dataset (`dataset_v2.csv`): 30 questions, 202 candidate page–question pairs, three shuffled citation runs per question (90 runs), of which 63 pairs (31.2%) were cited in at least two runs.
- Implemented SBERT passage retrieval with overlapping 110-word windows (stride 55) and evidence extraction: statistics per 100 words, quotations per 100 words, inline source citations per 100 words, and passage Flesch Reading Ease.
- Implemented the GEO v2 scoring model on the retrieved passage. The weights were fitted with non-negative logistic regression: answer relevance 0.7696, readability 0.2304; statistics, quotations and source citations received zero weight on this dataset.
- Validated the GEO score with ROC AUC, average precision, Spearman correlation, within-question pairwise accuracy, precision@3 and hit@3, and with question-grouped repeated 5-fold cross-validation (10 repeats, weights re-fitted inside each fold).
- Replaced the earlier seven-signal whole-page score, which did not predict citations (ROC AUC 0.437), with the passage-evidence score (in-sample ROC AUC 0.560; cross-validated 0.531). Page-level structure, credibility, entity density and link metrics are retained as diagnostics and as XGBoost features.
- Retrained the XGBoost citation model on 202 labelled pairs with 15 features (six passage measurements and nine page-level measurements). Question-grouped stratified 5-fold cross-validation gives accuracy 0.718, F1 0.436, ROC AUC 0.656, average precision 0.447, precision@3 0.464 and hit@3 0.893.
- Updated the dashboard, downloaded report and recommendations to show the retrieved passage, its evidence counts, the per-signal weights and the model validation metrics.
- Completed Sprint 1, Sprint 2, Sprint 3, Sprint 4 and Sprint 6, and partially completed Sprint 5 (Gemini recommendations with a deterministic fallback when the free-tier quota is exhausted) according to the Agile Scrum plan.

Also delete the duplicated/contradictory sentence "Successfully completed Sprint 1, Sprint 2, and Sprint 3, Sprint 4, Sprint 6 and partially completed Sprint 5" and keep one consistent statement as above.

### 4.3 New Section 5.2 — GEO Score Validation and Citation Model Results

> **Dataset.** For each of 30 questions, the pool of real candidate pages was processed with SBERT passage retrieval. The simulated answer engine (Gemini) was shown the question, and for every page its title, domain and retrieved 110-word passage, and was allowed to cite at most 40% of the pool. Source order was shuffled and each question was answered three times; a page was labelled cited when it was cited in at least two of the three runs. This produced 202 labelled page–question pairs, of which 63 (31.2%) were cited. The first 7 runs used gemini-3.6-flash; after its free-tier quota was exhausted, the remaining 83 runs used gemini-3.5-flash-lite. Grounded Google Search citations were unavailable on the API key used (quota error 429), so the labels are a plain-LLM simulation rather than live AI Overviews or Perplexity citations.
>
> **Table 5.1 — Passage-level citation dataset**
>
> | Item | Value |
> |---|---|
> | Questions | 30 |
> | Candidate page–question pairs | 202 |
> | Citation runs (3 shuffled per question) | 90 |
> | Cited pairs (cited in ≥ 2 of 3 runs) | 63 (31.2%) |
> | Uncited pairs | 139 (68.8%) |
> | Passages given to the answer engine | SBERT-best 110-word passage per page and question |
> | Label model runs | gemini-3.6-flash: 7 runs (3 questions); gemini-3.5-flash-lite: 83 runs |
>
> **Table 5.2 — Signals, fitted weights, evidence and univariate validation on 202 pairs**
>
> | Signal | Measurement on retrieved passage | Saturation | Literature basis | Fitted weight | ROC AUC | AP | Pairwise |
> |---|---|---|---|---|---|---|---|
> | Answer relevance | SBERT cosine (query, passage) × 100 | 0–100 | Retrieval relevance [13], [15] | 0.7696 | 0.546 | 0.326 | 0.601 |
> | Statistics | Numbers per 100 words | 5 / 100 words | GEO Statistics Addition [1], [2] | 0.0000 | 0.454 | 0.291 | 0.408 |
> | Quotations | Quoted spans (≥ 3 words) per 100 words | 2 / 100 words | GEO Quotation Addition [1], [2]; CC-GSEO-Bench [12] | 0.0000 | 0.464 | 0.312 | 0.458 |
> | Source citations | Inline references per 100 words | 2 / 100 words | GEO Cite Sources [1], [2]; GEO-16 [11]; Liu et al. [16] | 0.0000 | 0.494 | 0.306 | 0.494 |
> | Readability | Flesch Reading Ease | 0–100 | Flesch [14]; GEO fluency [1] | 0.2304 | 0.559 | 0.358 | 0.469 |
> | *Random ranking (reference)* | — | — | — | — | *0.500* | *0.312* | *0.500* |
>
> AP = average precision; pairwise = share of cited–uncited pairs from the same question where the cited page scores higher (0.5 = chance); the random AP equals the cited share (0.312).
>
> **Page-level diagnostics.** Structure (AUC 0.419), credibility (0.442), entity density (0.418), external links (0.459) and authoritative links (0.429) were all below chance in this dataset. Because the answer engine never saw the full page, they were excluded from the scored formula and kept as diagnostics and XGBoost features.
>
> **Table 5.3 — GEO score validation (question-grouped repeated 5-fold CV, 10 repeats; weights fitted inside each fold)**
>
> | Score / candidate | ROC AUC | Average precision | Pairwise | Precision@3 | Hit@3 |
> |---|---|---|---|---|---|
> | **GEO v2 score, final weights (in-sample, optimistic)** | **0.560** | **0.340** | **0.595** | **0.381** | **0.821** |
> | Passage evidence, 5 signals (cross-validated) | 0.531 ± 0.01 | 0.319 ± 0.01 | 0.573 | 0.379 | 0.800 |
> | Answer relevance only | 0.541 ± 0.00 | 0.320 ± 0.00 | 0.601 | 0.429 | 0.857 |
> | Relevance + readability | 0.540 ± 0.01 | 0.324 ± 0.01 | 0.589 | 0.389 | 0.825 |
> | Passage evidence + page context | 0.504 ± 0.02 | 0.304 ± 0.01 | 0.541 | 0.363 | 0.789 |
> | Page context only (never seen by engine) | 0.464 ± 0.02 | 0.286 ± 0.01 | 0.480 | 0.313 | 0.686 |
> | Random ranking (reference) | 0.500 | 0.312 | 0.500 | 0.349 | 0.758 |
>
> **Table 5.4 — XGBoost citation model on the 15 v2 features**
>
> | Evaluation | ROC AUC | Average precision | Accuracy | F1 | Precision@3 | Hit@3 |
> |---|---|---|---|---|---|---|
> | Question-grouped stratified 5-fold CV, pooled out-of-fold (what the app reports) | 0.656 | 0.447 | 0.718 | 0.436 | 0.464 | 0.893 |
> | Question-grouped 5-fold CV, 5 repeats (evaluate_grouped.py) | 0.623 ± 0.02 | 0.411 ± 0.01 | — | — | 0.433 | 0.857 |
> | Answer-relevance-only logistic regression (same repeated CV) | 0.541 | 0.320 | — | — | 0.429 | 0.857 |
> | XGBoost + URL/domain features | 0.626 ± 0.02 | 0.413 ± 0.01 | — | — | 0.433 | 0.879 |
> | Random ranking / base rate | 0.500 | 0.312 | 0.688 (majority class) | — | 0.349 | 0.758 |
>
> The 15 model features are: answer relevance, statistics, quotations, source citations, passage readability, passage length (six passage measurements); structure score, credibility score, ad density, word count, author byline, structured data, entity density, external links and authoritative links (nine page-level measurements). For the first row, precision is 0.579, recall is 0.349 and the per-fold ROC AUC values are 0.611, 0.631, 0.707, 0.735 and 0.653.
>
> **Discussion.** The fitted GEO score separates cited from uncited pages better than chance, but only modestly: the honest cross-validated ROC AUC is 0.531–0.541 against 0.50 for random ranking, average precision is 0.319–0.324 against a 0.312 base rate, and within-question pairwise accuracy is 0.573–0.601 against 0.50. The main reason is the circularity of retrieval relevance: the passage was selected by SBERT similarity and then shown to the answer engine, so a page with a passage closely matching the question is structurally more likely to be cited. The three GEO literature signals (statistics, quotations and source citations) did not separate cited from uncited pages in this dataset and were fitted to zero weight. This does not disprove the published GEO experiments; the sample is small (202 pairs from 30 questions), passages are short (about 110 words) so most contain no quotation or citation (low variance), and a single pre-selected passage may omit evidence located elsewhere on the page. It does mean the system must not claim that these signals are locally validated yet; they remain measured, displayed and recommended because of the published evidence. The XGBoost citation model performs noticeably better (AUC 0.62–0.66, AP 0.41–0.45) because it combines the passage measurements with page-level context and non-linear interactions, but it is still trained on simulated labels from a single LLM family. Both outputs are therefore presented in the dashboard as directional estimates with their validation metrics, not as guarantees. The old seven-signal whole-page score was retired after validation showed ROC AUC 0.437, below chance.
>
> **Suggested figures.**
>
> - *Figure 5.1:* screenshot of the GEO Report page showing the overall score, weighted breakdown, five evidence cards and the "Retrieved passage" card (caption: "GEO v2 report showing weighted passage-evidence score and the retrieved passage").
> - *Figure 5.2:* bar chart comparing ROC AUC of the five signals, the fitted GEO score and the XGBoost model against the 0.50 random baseline, generated from `backend/data/scoring_validation_v2.json` (caption: "Validation of GEO v2 signals, composite score and citation model").

### 4.4 Section 5.2 Remaining Tasks (renumbered 5.3) — replacement bullets

- Expand the labelled dataset beyond 30 questions and 202 page–question pairs, and collect labels at the multi-passage or full-page level rather than a single 110-word passage.
- Collect labels from additional answer engines (for example Perplexity, ChatGPT Search and Google AI Overviews with grounding enabled) and, where possible, live search citation outcomes instead of only plain-LLM pool choices.
- Add the remaining literature-backed signals that could not be extracted from the current cache: content freshness (visible dates and JSON-LD datePublished/dateModified) and internal linking. Re-collect pages with raw HTML to support them.
- Re-fit the weights on the larger dataset and check whether statistics, quotations and source citations earn positive out-of-fold weight; if they do, update `DEFAULT_WEIGHTS` and the frontend mirror through the validation script.
- Evaluate the system on multiple real-world websites and compare GEO scores before and after content optimisation.
- Complete final documentation, the user manual and the project presentation.

---

## 5. Chapter 6 (Conclusion) — replacement for the first two paragraphs

> The development of the Generative Engine Optimization (GEO) System for Enhancing Website Visibility and Citation Probability in Large Language Models has progressed through content collection and preprocessing, TF-IDF keyword extraction, SBERT-based passage retrieval, passage-level evidence extraction, GEO scoring, XGBoost citation probability prediction, Gemini-based recommendation generation with a rule-based fallback, competitor analysis and the interactive dashboard.
>
> The project contributed a research-grounded GEO scoring model that measures evidence on the passage an answer engine actually retrieves. Its five signals are derived from published GEO studies, and its weights were fitted with non-negative logistic regression on 202 passage-level citation labels collected from Gemini across 30 questions. The validation showed a modest positive relationship between the score and citation decisions (in-sample ROC AUC 0.560; question-grouped cross-validated 0.531 against 0.50 for random ranking), with answer relevance and readability carrying the fitted weight and statistics, quotations and source citations retained as evidence-backed diagnostics. The retrained XGBoost model achieved a grouped cross-validated ROC AUC of 0.656 and average precision of 0.447, improving on the earlier model while remaining a small-data estimate. The work demonstrates that an integrated, explainable GEO analysis system is technically feasible, while making clear that larger datasets, multi-engine labels and live citation data are required before the scores can be treated as reliable predictors. The remaining work concerns that larger-scale validation, additional freshness and internal-linking signals, and final documentation and testing.

---

## 6. Front-matter updates

**List of Equations** — add:

- 4.3 Answer relevance (passage retrieval) . . . 24
- 4.4 Passage evidence densities . . . 24
- 4.5 Normalisation of passage signals . . . 24
- 4.6 GEO v2 score . . . 24
- 4.7 Non-negative logistic weight fitting . . . 25

(page numbers to be set after insertion)

**List of Figures** — add Figure 5.1 and Figure 5.2 as described above.

**List of Abbreviations** — add:

- AP — Average Precision
- AUC — Area Under the Receiver Operating Characteristic Curve
- CV — Cross-Validation
- DPR — Dense Passage Retrieval
- GEO-16 — Sixteen-pillar Generative Engine Optimization auditing framework
- JSON-LD — JavaScript Object Notation for Linked Data
- SBERT — Sentence-Bidirectional Encoder Representations from Transformers
- XGBoost — eXtreme Gradient Boosting

---

## 7. References to add (IEEE style, continuing from [10])

[11] A. Kumar and L. Palkhouski, "AI answer engine citation behavior: An empirical analysis of the GEO16 framework," arXiv:2509.10762, 2025. [Online]. Available: https://arxiv.org/abs/2509.10762

[12] Q. Chen, J. Chen, H. Huang, Q. Shao, J. Chen, R. Hua, H. Xu, R. Wu, R. Chuan, and J. Wu, "CC-GSEO-Bench: A content-centric benchmark for measuring source influence in generative search engines," arXiv:2509.05607, 2025. [Online]. Available: https://arxiv.org/abs/2509.05607

[13] Google Search Central, "Optimizing your website for generative AI features on Google Search," Google Search Central Documentation. [Online]. Available: https://developers.google.com/search/docs/appearance/ai-features (accessed Dec. 2026).

[14] R. Flesch, "A new readability yardstick," Journal of Applied Psychology, vol. 32, no. 3, pp. 221–233, 1948.

[15] V. Karpukhin, B. Oğuz, S. Min, P. Lewis, L. Wu, S. Edunov, D. Chen, and W. Yih, "Dense passage retrieval for open-domain question answering," in Proceedings of the 2020 Conference on Empirical Methods in Natural Language Processing (EMNLP), 2020, pp. 6769–6781. [Online]. Available: https://arxiv.org/abs/2004.04906

[16] N. F. Liu, T. Zhang, and P. Liang, "Evaluating verifiability in generative search engines," in Findings of the Association for Computational Linguistics: EMNLP 2023, 2023. [Online]. Available: https://arxiv.org/abs/2304.09848

---

## 8. Consistency fixes in the existing report text

1. **Abstract (p. iii):** currently lists "readability, semantic relevance, entity coverage, factual density, content structure, and citation quality". Replace with the Section 1 abstract (passage-level signals + page diagnostics).
2. **Section 3.2.1 Technical Feasibility** and **Section 3.3.2 System Flow Diagram (p. 16):** mention "Structure Analysis, Entity Analysis, Readability Analysis, Semantic Analysis" and "readability, semantic relevance, entity coverage, factual density, content structure, citation quality". Update to "passage retrieval (SBERT) and passage-evidence analysis (answer relevance, statistics, quotations, inline citations, readability)" to match Chapter 4.
3. **Section 4.1** mentions an "answerability score" that is not a separate scored signal in the implementation; replace with "statistics, quotation and inline source citation densities" (Section 3.1 text above).
4. **Section 4.2.4 / 5.1** describe XGBoost features as the old set; replace with the 15-feature list (Section 4.3 above).
5. **Section 4.4 item 9** says "Llama 3 / GPT API"; the system uses Google Gemini. Change as in Section 3.5.
6. **Chapter 5 opening** says "successfully completed up to Sprint 3" while Section 5.1 says Sprint 4 and Sprint 6 are complete and Sprint 5 partly complete. Use the Section 4.1 opening paragraph above and keep one consistent Sprint statement.
7. **Chapter 2 (Random Forest paragraph [9])** says the system uses Random Forest alongside XGBoost; only XGBoost is implemented. Reword to "Random Forest was reviewed as a comparative ensemble baseline; the implemented prediction model uses XGBoost."
8. **Chapter 5.1 bullet** "weighted GEO score, using weights derived from the literature review findings" is now outdated: weights are fitted on the passage-level labels; replace with the bullet in Section 4.2.
9. **Section 5.2 Remaining Tasks** mentions "compare the GEO score before and after optimization" — keep it, and add the dataset/feature tasks listed in Section 4.4.

---

## 9. One-line summary for the supervisor

The score is no longer seven hand-weighted whole-page signals; it is five literature-grounded signals measured on the passage an answer engine retrieves, with weights fitted on 202 passage-level Gemini labels (30 questions) and validated with question-grouped cross-validation: in-sample ROC AUC 0.560, cross-validated 0.531 (random 0.50), with answer relevance (0.7696) and readability (0.2304) carrying the weight, and the retrained XGBoost citation model reaching grouped-CV AUC 0.656 / AP 0.447 against 0.50 / 0.312 random.

---

## 10. Reproducibility

```powershell
cd D:\major\backend
..\venv\Scripts\python.exe validate_geo_v2.py --save-weights data/geo_v2_weights.json --json data/scoring_validation_v2.json
..\venv\Scripts\python.exe train_model.py
..\venv\Scripts\python.exe evaluate_grouped.py
..\venv\Scripts\python.exe validate_geo_score.py      # legacy v1 formula (AUC 0.437) for comparison
```

Source of numbers: `backend/data/scoring_validation_v2.json`, `backend/data/geo_v2_weights.json`, `backend/models/model_metrics.json`, `docs/EVIDENCE.md`.
