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

/** Measured evidence behind each signal. Thresholds are presentation heuristics only. */
function evidence(key, d) {
  const p = d.page || {};
  const m = d.metrics || {};
  const ads = p.ad_density_percent ?? 0;
  const entities = p.entity_density ?? m.entity_density ?? 0;
  const facts = p.factual_density ?? m.factual_density ?? 0;
  const auth = p.authoritative_links ?? m.authoritative_links ?? 0;
  const ext = p.external_links ?? m.external_links ?? 0;
  const flesch = p.readability_flesch ?? m.readability_flesch ?? 0;
  if (key === "structure") return [
    { ok: (p.headings || []).length > 0, label: p.headings?.length ? `${p.headings.length} headings found` : "No main headings found" },
    { ok: p.has_structured_data, label: p.has_structured_data ? "Structured data detected" : "No structured data detected" },
    { ok: (p.ad_density_percent ?? 0) < 5, label: `Ads and promotions: ${ads}%` },
  ];
  if (key === "semantic_relevance") return [
    { ok: null, label: `Topic: "${d.target_query || "not specified"}"` },
    { ok: (d.signals.semantic_relevance ?? 0) >= 50, label: `SBERT similarity: ${fmtScore(m.semantic_relevance ?? d.signals.semantic_relevance)} / 100` },
  ];
  if (key === "factual_density") return [
    { ok: facts >= 2.5, label: `${fmtScore(facts, 2)} numbers or statistics per 100 words` },
    { ok: facts > 0, label: facts > 0 ? "Concrete figures are present" : "No concrete figures found" },
  ];
  if (key === "entity_coverage") return [
    { ok: entities >= 2, label: `${fmtScore(entities, 2)} distinct named entities per 100 words` },
    { ok: entities > 0, label: entities > 0 ? "Named people, places or organisations found" : "No named entities found" },
  ];
  if (key === "citation_quality") return [
    { ok: auth >= 3, label: `${auth} authoritative source${auth === 1 ? "" : "s"} linked` },
    { ok: ext >= 5, label: `${ext} external link${ext === 1 ? "" : "s"} in the body` },
  ];
  if (key === "readability") return [
    { ok: flesch >= 30, label: `Flesch Reading Ease ${fmtScore(flesch)}` },
    { ok: (p.word_count ?? 0) >= 300, label: `${(p.word_count ?? 0).toLocaleString()} words of text` },
  ];
  return [
    { ok: p.has_author, label: p.has_author ? "Author byline detected" : "No author byline" },
    { ok: p.has_meta_description, label: p.has_meta_description ? "Meta description present" : "No meta description" },
    { ok: p.has_structured_data, label: p.has_structured_data ? "Structured data detected" : "No structured data detected" },
    { ok: ads < 5, label: `Ads and promotions: ${ads}%` },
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
  const hasFactual = typeof (p.entity_density ?? m.entity_density) === "number";
  const entities = p.entity_density ?? m.entity_density;
  const facts = p.factual_density ?? m.factual_density;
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
        <Card title="What makes up your score" description="Each measured area is scored 0–100, then weighted">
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

      <h2 className="section-title" id="areas">The seven scoring areas</h2>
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

      {typeof d.weights_used?.factual_density === "number" && (
        <p className="small muted" style={{ marginTop: 10 }}>
          The measured signals are normalized to 0–100 using fixed saturation points (for example 4 named entities per 100 words and 5 statistics per 100 words earn full marks), then combined with the weights shown above.
        </p>
      )}

      <div className="row-2 mt">
        <Card title="Keyword relevance" description="The main topics and terms on the page">
          {d.top_keywords?.length ? <TermsChart terms={d.top_keywords} /> : <p className="muted">There wasn’t enough text to pick out main topics.</p>}
        </Card>
        <div className="stack">
          <Card title="Performance profile"><RadarProfile series={[{ name: hostOf(d.url), signals: d.signals, color: C.teal }]} height={250} /></Card>
          <Card title="Factual evidence" description="What the factual signals measured on this page">
            {hasFactual ? (
              <table className="table kv">
                <tbody>
                  <tr><td>Named entities</td><td className="num">{fmtScore(entities, 2)} per 100 words</td></tr>
                  <tr><td>Numbers &amp; statistics</td><td className="num">{fmtScore(facts, 2)} per 100 words</td></tr>
                  <tr><td>Authoritative links</td><td className="num">{authLinks ?? 0}</td></tr>
                  <tr><td>Other external links</td><td className="num">{extLinks ?? 0}</td></tr>
                </tbody>
              </table>
            ) : (
              <div className="planned-note"><Boxes size={20} aria-hidden="true" /><p>This report was created before factual evidence was measured, so those values are not available for it. Re-run the analysis to collect them.</p></div>
            )}
          </Card>
        </div>
      </div>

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
              <tr><td>Flesch Reading Ease</td><td>{fmtScore(p.readability_flesch ?? m.readability_flesch)}</td></tr>
              <tr><td>Named entities / 100 words</td><td>{typeof entities === "number" ? fmtScore(entities, 2) : "Not measured"}</td></tr>
              <tr><td>Statistics / 100 words</td><td>{typeof facts === "number" ? fmtScore(facts, 2) : "Not measured"}</td></tr>
              <tr><td>Authoritative / external links</td><td>{typeof authLinks === "number" ? `${authLinks} / ${extLinks ?? 0}` : "Not measured"}</td></tr>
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
