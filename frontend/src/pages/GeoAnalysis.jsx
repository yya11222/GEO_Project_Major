import { Link } from "react-router-dom";
import { Boxes, Check, Download, FileSearch, Info, Lightbulb, Minus, RefreshCw } from "lucide-react";
import { useAnalysis } from "../context/AnalysisContext";
import { useToast } from "../context/ToastContext";
import { downloadReport } from "../lib/report";
import { SIGNALS } from "../lib/constants";
import { C } from "../lib/colors";
import { fmtScore, hostOf, scoreTone } from "../lib/format";
import { buildObservations, buildSummary, looksNonEnglish, totalPoints, weightOf } from "../lib/insights";
import { Callout, Card, EmptyState, ErrorState, LoadingReport, PageHeader, Pill, ScorePill } from "../components/ui";
import ScoreRing from "../components/ScoreRing";
import UrlForm from "../components/UrlForm";
import CompetitorPanel from "../components/CompetitorPanel";
import { CitationPanel } from "./Citation";
import { RecommendationsPanel } from "./Recommendations";
import { ContributionBar, RadarProfile, TermsChart } from "../components/Charts";

const REPORT_NAV = [
  { id: "score", label: "GEO score" },
  { id: "areas", label: "Scoring areas" },
  { id: "citation", label: "Citation probability" },
  { id: "competitors", label: "Competitors" },
  { id: "recommendations", label: "Recommendations" },
];

/** Measured evidence behind each passage signal. Thresholds are presentation heuristics only. */
function evidence(key, d) {
  const m = d.metrics || {};
  const ep = d.evidence_passage || {};
  const stats = m.passage_statistics ?? 0;
  const quotes = m.passage_quotations ?? 0;
  const cites = m.passage_citations ?? 0;
  const flesch = m.passage_readability ?? 0;
  const words = m.passage_words ?? ep.n_passages ?? 0;
  const sim = m.answer_relevance ?? d.signals?.answer_relevance ?? 0;
  if (key === "answer_relevance") return [
    { ok: null, label: `Topic: "${d.target_query || "not specified"}"` },
    { ok: sim >= 50, label: `SBERT similarity, query vs retrieved passage: ${fmtScore(sim)} / 100` },
    { ok: null, label: `${ep.n_passages ?? m.n_passages ?? 1} overlapping passages considered` },
  ];
  if (key === "statistics") return [
    { ok: stats >= 3, label: `${fmtScore(stats, 2)} numbers or statistics per 100 words` },
    { ok: stats > 0, label: stats > 0 ? "Concrete figures are present in the passage" : "No concrete figures found in the passage" },
  ];
  if (key === "quotations") return [
    { ok: quotes >= 1, label: `${fmtScore(quotes, 2)} direct quotations per 100 words` },
    { ok: quotes > 0, label: quotes > 0 ? "Quoted statements found in the passage" : "No quoted statements found in the passage" },
  ];
  if (key === "source_citations") return [
    { ok: cites >= 1, label: `${fmtScore(cites, 2)} inline source references per 100 words` },
    { ok: cites > 0, label: cites > 0 ? "Named sources, studies or references found inline" : "No inline source references found" },
  ];
  return [
    { ok: flesch >= 30, label: `Flesch Reading Ease of the passage: ${fmtScore(flesch)}` },
    { ok: words >= 40, label: `${words} words in the retrieved passage` },
  ];
}

export default function GeoAnalysis() {
  const { current, status, error, lastRequest, analyze } = useAnalysis();
  const toast = useToast();
  const header = (actions) => <PageHeader title="GEO Report" description="The full breakdown: GEO score, citation probability, competitor comparison and recommendations." actions={actions} />;

  if (status === "loading") return <>{header()}<LoadingReport /></>;
  if (status === "error")
    return <>{header()}<Card><ErrorState title="The analysis could not be completed" message={error}
      actions={lastRequest && <button className="btn" onClick={() => analyze(lastRequest)}><RefreshCw size={16} /> Try again</button>} /></Card></>;
  if (!current)
    return <>{header()}<Card><div className="empty-split">
      <EmptyState icon={FileSearch} title="No report yet">Enter a page address to see its GEO score and the detail behind it.</EmptyState>
      <div className="empty-form"><UrlForm variant="inline" /></div></div></Card></>;

  const d = current.data, p = d.page || {};
  const m = d.metrics || {};
  const total = totalPoints(d);
  const obs = buildObservations(d);
  const ep = d.evidence_passage || {};
  const hasPassage = typeof ep.text === "string" && ep.text.length > 0;
  const entities = p.entity_density ?? m.entity_density;
  const authLinks = p.authoritative_links ?? m.authoritative_links;
  const extLinks = p.external_links ?? m.external_links;

  return (
    <>
      {header(<>
        <button className="btn" onClick={() => { downloadReport(current); toast.success("Report downloaded"); }}><Download size={16} /> Download report</button>
        <button className="btn btn-secondary" onClick={() => analyze({
          url: d.url,
          keyword: d.target_query,
          withRecommendations: !(d.recommendations === null && !d.recommendations_error),
          withCompetitors: !d.competitors_skipped,
        })}><RefreshCw size={16} /> Re-run analysis</button>
      </>)}
      {looksNonEnglish(d) && <div className="mb"><Callout tone="warn">This page appears to be mostly non-English. Readability, semantic relevance and main topics are built for English text, so these results may not be reliable.</Callout></div>}

      <nav className="report-nav" aria-label="Report sections">
        {REPORT_NAV.map((item) => (
          <a key={item.id} href={`#${item.id}`} onClick={(e) => { e.preventDefault(); document.getElementById(item.id)?.scrollIntoView({ behavior: "smooth", block: "start" }); }}>{item.label}</a>
        ))}
      </nav>

      <div className="row-1-2" id="score">
        <Card title="Overall GEO score">
          <div className="score-card">
            <ScoreRing value={d.overall_geo_score} size={180} stroke={13} />
            <Pill tone={scoreTone(d.overall_geo_score)}>{scoreTone(d.overall_geo_score) === "good" ? "Well optimized" : scoreTone(d.overall_geo_score) === "warn" ? "Partly optimized" : "Needs work"}</Pill>
            <p className="score-sum">{buildSummary(d)}</p>
          </div>
        </Card>
        <Card title="What makes up your score" description="Each measured area is scored 0–100, then weighted by the fitted model">
          <ContributionBar signals={d.signals} weights={d.weights_used} />
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th>Area</th><th className="num">Score</th><th className="num">Counts for</th><th className="num">Points</th></tr></thead>
              <tbody>
                {SIGNALS.map((s, i) => {
                  const w = weightOf(d, s);
                  const v = d.signals?.[s.key];
                  return (
                    <tr key={s.key}>
                      <td><span className="dim-dot" style={{ background: C.dims[i], marginRight: 10 }} />{s.label}</td>
                      <td className="num">{fmtScore(v)}</td>
                      <td className="num">{Math.round(w * 100)}%</td>
                      <td className="num">{fmtScore((v ?? 0) * w)}</td>
                    </tr>
                  );
                })}
              </tbody>
              <tfoot><tr><td colSpan={3}><strong>Overall score</strong></td><td className="num"><strong>{fmtScore(d.overall_geo_score ?? total)}</strong></td></tr></tfoot>
            </table>
          </div>
        </Card>
      </div>

      <h2 className="section-title" id="areas">The five scoring areas</h2>
      <div className="row-2">
        {SIGNALS.map((s, i) => {
          const v = d.signals?.[s.key];
          const ev = evidence(s.key, d);
          return (
            <article className="dim-card" key={s.key}>
              <header>
                <span className="dim-dot lg" style={{ background: C.dims[i] }} />
                <h3>{s.label}</h3>
                {typeof v === "number" && <ScorePill value={v} />}
                {d.weakest_signal === s.key && <span className="tag-weak">Weakest</span>}
                <span className="dim-card-value">{fmtScore(v)}</span>
              </header>
              <div className="bar"><i className={scoreTone(v)} style={{ width: `${typeof v === "number" ? Math.max(0, Math.min(100, v)) : 0}%` }} /></div>
              <p className="dim-card-blurb">{s.blurb}</p>
              <ul className="evidence">
                {ev.map((e, j) => (
                  <li key={j} className={e.ok === true ? "ok" : e.ok === false ? "no" : "na"}>
                    <span className="ev-mark">{e.ok === true ? <Check size={13} /> : e.ok === false ? <Minus size={13} /> : <Info size={13} />}</span>{e.label}
                  </li>
                ))}
              </ul>
              <div className="tip"><Lightbulb size={15} aria-hidden="true" /><span>{s.improve}</span></div>
            </article>
          );
        })}
      </div>

      {typeof d.weights_used?.statistics === "number" && (
        <p className="small muted" style={{ marginTop: 10 }}>
          All five signals are measured on the passage an answer engine would retrieve for the topic. Densities are converted to 0–100 with fixed saturation points (5 statistics, 2 quotations and 2 inline source references per 100 words earn full marks). The weights were fitted by non-negative logistic regression on 202 passage-level Gemini citation labels (30 questions) and validated with question-grouped cross-validation. Only answer relevance and readability kept a positive weight; statistics, quotations and source citations were fitted to zero — published GEO experiments support them, but in our own data they did not separate cited from uncited pages, so they are shown as evidence and still drive recommendations without moving the score. Even with the fitted weights the score is a modest signal (in-sample ROC AUC 0.56; honest cross-validated 0.53–0.54, where 0.50 is chance), not a guarantee of citation. Full method and numbers: docs/EVIDENCE.md.
        </p>
      )}

      <div className="row-2 mt">
        <Card title="Keyword relevance" description="The main topics and terms on the page">
          {d.top_keywords?.length ? <TermsChart terms={d.top_keywords} /> : <p className="muted">There wasn’t enough text to pick out main topics.</p>}
        </Card>
        <div className="stack">
          <Card title="Performance profile"><RadarProfile series={[{ name: hostOf(d.url), signals: d.signals, color: C.teal }]} height={250} /></Card>
          <Card title="Evidence in the retrieved passage" description="What the five scored signals measured on the passage">
            {hasPassage ? (
              <table className="table kv">
                <tbody>
                  <tr><td>Answer similarity</td><td className="num">{fmtScore(m.answer_relevance)} / 100</td></tr>
                  <tr><td>Numbers &amp; statistics</td><td className="num">{fmtScore(m.passage_statistics, 2)} per 100 words</td></tr>
                  <tr><td>Quotations</td><td className="num">{fmtScore(m.passage_quotations, 2)} per 100 words</td></tr>
                  <tr><td>Inline source citations</td><td className="num">{fmtScore(m.passage_citations, 2)} per 100 words</td></tr>
                  <tr><td>Passage readability (Flesch)</td><td className="num">{fmtScore(m.passage_readability)}</td></tr>
                  <tr><td>Passage length</td><td className="num">{m.passage_words ?? 0} words</td></tr>
                </tbody>
              </table>
            ) : (
              <div className="planned-note"><Boxes size={20} aria-hidden="true" /><p>This report was created before passage evidence was measured, so those values are not available for it. Re-run the analysis to collect them.</p></div>
            )}
          </Card>
        </div>
      </div>

      {hasPassage && (
        <Card title="Retrieved passage" description="The part of the page an answer engine is most likely to read for this topic" className="mt">
          <blockquote style={{ margin: 0, padding: "12px 16px", borderLeft: "3px solid var(--line, #E4E8F1)", background: "rgba(127,127,127,0.04)", overflowWrap: "anywhere" }}>{ep.text}</blockquote>
          <p className="small muted" style={{ marginTop: 10 }}>
            {ep.n_passages ?? 1} overlapping passages were compared with the topic using SBERT. Statistics, quotations, source citations and readability are measured on this passage, not on the whole page.
          </p>
        </Card>
      )}

      <div className="row-2 mt">
        <Card title="Identified weaknesses">
          {obs.length === 0 ? <p className="muted">No structural problems were flagged from the extracted fields.</p> : (
            <ul className="obs">{obs.map((o, i) => <li key={i}><Pill tone={o.tone}>{o.tone === "bad" ? "Issue" : "Check"}</Pill><span>{o.text}</span></li>)}</ul>
          )}
          <p className="small muted" style={{ marginTop: 16 }}>See <a href="#recommendations" onClick={(e) => { e.preventDefault(); document.getElementById("recommendations")?.scrollIntoView({ behavior: "smooth" }); }}>Recommendations</a> below for how to fix them.</p>
        </Card>
        <Card title="Page profile" flush>
          <table className="table kv">
            <tbody>
              <tr><td>Website</td><td>{p.domain}</td></tr>
              <tr><td>Words of text</td><td>{(p.word_count ?? 0).toLocaleString()}</td></tr>
              <tr><td>Author byline</td><td>{p.has_author ? "Detected" : "Not detected"}</td></tr>
              <tr><td>Meta description</td><td>{p.has_meta_description ? "Present" : "Missing"}</td></tr>
              <tr><td>Structured data</td><td>{p.has_structured_data ? "Detected" : "Not detected"}</td></tr>
              <tr><td>Ads and promotions</td><td>{p.ad_density_percent ?? 0}%</td></tr>
              <tr><td>Whole-page Flesch Reading Ease</td><td>{fmtScore(p.readability_flesch ?? m.readability_flesch)}</td></tr>
              <tr><td>Named entities / 100 words</td><td>{typeof entities === "number" ? fmtScore(entities, 2) : "Not measured"}</td></tr>
              <tr><td>Authoritative / external links</td><td>{typeof authLinks === "number" ? `${authLinks} / ${extLinks ?? 0}` : "Not measured"}</td></tr>
              <tr><td>Page trust diagnostics</td><td>{[p.has_author && "author", p.has_structured_data && "structured data", (p.ad_density_percent ?? 0) < 5 && "low ads"].filter(Boolean).join(", ") || "None detected"}</td></tr>
            </tbody>
          </table>
        </Card>
      </div>

      {p.headings?.length > 0 && (
        <Card title="Headings on the page" description={`${p.headings.length} main headings found`} className="mt">
          <ol className="headings">{p.headings.slice(0, 12).map((h, i) => <li key={i}>{h}</li>)}</ol>
          {p.headings.length > 12 && <p className="small muted" style={{ marginTop: 10 }}>and {p.headings.length - 12} more</p>}
        </Card>
      )}

      <section className="report-section" id="citation" aria-labelledby="citation-title">
        <div className="report-section-head">
          <span className="eyebrow">Machine learning</span>
          <h2 id="citation-title">Citation probability</h2>
          <p>How likely an AI search engine is to cite this page for its topic, estimated by a model trained on labelled pages — separate from the GEO score.</p>
        </div>
        <CitationPanel entry={current} />
      </section>

      <section className="report-section" id="competitors" aria-labelledby="competitors-title">
        <div className="report-section-head">
          <span className="eyebrow">Competitive landscape</span>
          <h2 id="competitors-title">Competitor comparison</h2>
          <p>Top-ranking pages for “{d.target_query || "this topic"}” discovered from the web, then analyzed with the same pipeline and the same topic.</p>
        </div>
        <CompetitorPanel entry={current} />
      </section>

      <section className="report-section" id="recommendations" aria-labelledby="recommendations-title">
        <div className="report-section-head">
          <span className="eyebrow">Action plan</span>
          <h2 id="recommendations-title">Recommendations</h2>
          <p>Prioritized changes tied to the measured weaknesses of this page.</p>
        </div>
        <RecommendationsPanel entry={current} />
      </section>

      <p className="small muted report-foot">
        Prefer a focused view? Open <Link to="/citation">Citation Prediction</Link>, <Link to="/competitors">Competitor Analysis</Link> or <Link to="/recommendations">AI Recommendations</Link> directly.
      </p>
    </>
  );
}
