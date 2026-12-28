import { Link } from "react-router-dom";
import { Boxes, Check, Download, FileSearch, Info, Lightbulb, Minus, RefreshCw } from "lucide-react";
import { useAnalysis } from "../context/AnalysisContext";
import { useToast } from "../context/ToastContext";
import { downloadReport } from "../lib/report";
import { SIGNALS } from "../lib/constants";
import { C } from "../lib/colors";
import { fmtScore, hostOf, scoreTone } from "../lib/format";
import { buildObservations, buildSummary, looksNonEnglish } from "../lib/insights";
import { Badge, Callout, Card, EmptyState, ErrorState, LoadingReport, PageHeader, Pill, ScorePill } from "../components/ui";
import ScoreRing from "../components/ScoreRing";
import UrlForm from "../components/UrlForm";
import { ContributionBar, RadarProfile, TermsChart } from "../components/Charts";

function evidence(key, d) {
  const p = d.page, ads = p.ad_density_percent;
  if (key === "structure") return [
    { ok: p.headings.length > 0, label: p.headings.length ? `${p.headings.length} headings found` : "No main headings found" },
    { ok: p.has_structured_data, label: p.has_structured_data ? "Structured data detected" : "No structured data detected" },
  ];
  if (key === "readability") return [{ ok: p.word_count >= 300, label: `${p.word_count.toLocaleString()} words of text` }];
  if (key === "semantic_relevance") return [{ ok: null, label: `Topic: “${d.target_query || "—"}”` }];
  return [
    { ok: p.has_author, label: p.has_author ? "Author byline detected" : "No author byline" },
    { ok: p.has_meta_description, label: p.has_meta_description ? "Meta description present" : "No meta description" },
    { ok: ads < 5, label: `Ads and promotions: ${ads}%` },
  ];
}

export default function GeoAnalysis() {
  const { current, status, error, lastRequest, analyze } = useAnalysis();
  const toast = useToast();
  const header = (actions) => <PageHeader title="GEO Analysis" description="The full breakdown of how this page scores, and why." actions={actions} />;

  if (status === "loading") return <>{header()}<LoadingReport /></>;
  if (status === "error")
    return <>{header()}<Card><ErrorState title="The analysis could not be completed" message={error}
      actions={lastRequest && <button className="btn" onClick={() => analyze(lastRequest)}><RefreshCw size={16} /> Try again</button>} /></Card></>;
  if (!current)
    return <>{header()}<Card><div className="empty-split">
      <EmptyState icon={FileSearch} title="No report yet">Enter a page address to see its GEO score and the detail behind it.</EmptyState>
      <div className="empty-form"><UrlForm variant="inline" /></div></div></Card></>;

  const d = current.data, p = d.page;
  const total = SIGNALS.reduce((a, s) => a + (d.signals[s.key] ?? 0) * s.weight, 0);
  const obs = buildObservations(d);

  return (
    <>
      {header(<>
        <button className="btn btn-secondary" onClick={() => { downloadReport(current); toast.success("Report downloaded"); }}><Download size={16} /> Download report</button>
        <button className="btn btn-secondary" onClick={() => analyze({ url: d.url, keyword: d.target_query, withRecommendations: !!d.recommendations })}><RefreshCw size={16} /> Re-run analysis</button>
      </>)}
      {looksNonEnglish(d) && <div className="mb"><Callout tone="warn">This page appears to be mostly non-English. Readability, semantic relevance and main topics are built for English text, so these results may not be reliable.</Callout></div>}

      <div className="row-1-2">
        <Card title="Overall GEO score">
          <div className="score-card">
            <ScoreRing value={d.overall_geo_score} size={180} stroke={13} />
            <Pill tone={scoreTone(d.overall_geo_score)}>{scoreTone(d.overall_geo_score) === "good" ? "Well optimized" : scoreTone(d.overall_geo_score) === "warn" ? "Partly optimized" : "Needs work"}</Pill>
            <p className="score-sum">{buildSummary(d)}</p>
          </div>
        </Card>
        <Card title="What makes up your score" description="Each area is scored 0–100, then weighted">
          <ContributionBar signals={d.signals} />
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th>Area</th><th className="num">Score</th><th className="num">Counts for</th><th className="num">Points</th></tr></thead>
              <tbody>
                {SIGNALS.map((s, i) => (
                  <tr key={s.key}>
                    <td><span className="dim-dot" style={{ background: C.dims[i], marginRight: 10 }} />{s.label}</td>
                    <td className="num">{fmtScore(d.signals[s.key])}</td>
                    <td className="num">{Math.round(s.weight * 100)}%</td>
                    <td className="num">{fmtScore(d.signals[s.key] * s.weight)}</td>
                  </tr>
                ))}
              </tbody>
              <tfoot><tr><td colSpan={3}><strong>Overall score</strong></td><td className="num"><strong>{fmtScore(total)}</strong></td></tr></tfoot>
            </table>
          </div>
        </Card>
      </div>

      <h2 className="section-title">The four scoring areas</h2>
      <div className="row-2">
        {SIGNALS.map((s, i) => {
          const v = d.signals[s.key];
          return (
            <article className="dim-card" key={s.key}>
              <header>
                <span className="dim-dot lg" style={{ background: C.dims[i] }} />
                <h3>{s.label}</h3>
                <ScorePill value={v} />
                {d.weakest_signal === s.key && <span className="tag-weak">Weakest</span>}
                <span className="dim-card-value">{fmtScore(v)}</span>
              </header>
              <div className="bar"><i className={scoreTone(v)} style={{ width: `${Math.max(0, Math.min(100, v))}%` }} /></div>
              <p className="dim-card-blurb">{s.blurb}</p>
              <ul className="evidence">
                {evidence(s.key, d).map((e, j) => (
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

      <div className="row-2 mt">
        <Card title="Keyword relevance" description="The main topics and terms on the page">
          {d.top_keywords?.length ? <TermsChart terms={d.top_keywords} /> : <p className="muted">There wasn’t enough text to pick out main topics.</p>}
        </Card>
        <div className="stack">
          <Card title="Performance profile"><RadarProfile series={[{ name: hostOf(d.url), signals: d.signals, color: C.teal }]} height={230} /></Card>
          <Card title="Entity coverage" aside={<Badge variant="planned">Planned</Badge>}>
            <div className="planned-note"><Boxes size={20} aria-hidden="true" /><p>Entity coverage will show how many of the people, places and organizations around your topic the page mentions. It is not part of this version yet.</p></div>
          </Card>
        </div>
      </div>

      <div className="row-2 mt">
        <Card title="Identified weaknesses">
          {obs.length === 0 ? <p className="muted">No structural problems were flagged from the extracted fields.</p> : (
            <ul className="obs">{obs.map((o, i) => <li key={i}><Pill tone={o.tone}>{o.tone === "bad" ? "Issue" : "Check"}</Pill><span>{o.text}</span></li>)}</ul>
          )}
          <p className="small muted" style={{ marginTop: 16 }}>See <Link to="/recommendations">AI Recommendations</Link> for how to fix them.</p>
        </Card>
        <Card title="Page profile" flush>
          <table className="table kv">
            <tbody>
              <tr><td>Website</td><td>{p.domain}</td></tr>
              <tr><td>Words of text</td><td>{p.word_count.toLocaleString()}</td></tr>
              <tr><td>Author byline</td><td>{p.has_author ? "Detected" : "Not detected"}</td></tr>
              <tr><td>Meta description</td><td>{p.has_meta_description ? "Present" : "Missing"}</td></tr>
              <tr><td>Structured data</td><td>{p.has_structured_data ? "Detected" : "Not detected"}</td></tr>
              <tr><td>Ads and promotions</td><td>{p.ad_density_percent}%</td></tr>
            </tbody>
          </table>
        </Card>
      </div>

      {p.headings.length > 0 && (
        <Card title="Headings on the page" description={`${p.headings.length} main headings found`} className="mt">
          <ol className="headings">{p.headings.slice(0, 12).map((h, i) => <li key={i}>{h}</li>)}</ol>
          {p.headings.length > 12 && <p className="small muted" style={{ marginTop: 10 }}>and {p.headings.length - 12} more</p>}
        </Card>
      )}
    </>
  );
}
