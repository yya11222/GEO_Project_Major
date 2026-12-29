import { useEffect } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowRight, Boxes, CheckCircle2, Download, FileSearch, RefreshCw, Sparkles, Target } from "lucide-react";
import { useAnalysis } from "../context/AnalysisContext";
import { useToast } from "../context/ToastContext";
import { downloadReport } from "../lib/report";
import { C } from "../lib/colors";
import { fmtDate, fmtScore, hostOf, scoreTone } from "../lib/format";
import { buildObservations, buildSummary } from "../lib/insights";
import { Badge, Card, EmptyState, ErrorState, LoadingReport, PageHeader, Pill, ScorePill } from "../components/ui";
import ScoreRing from "../components/ScoreRing";
import SignalList from "../components/SignalList";
import UrlForm from "../components/UrlForm";
import { RadarProfile, TermsChart } from "../components/Charts";

function StatusRow({ icon: Icon, title, badge, sub, accent }) {
  return (
    <div className="status-row">
      <span className={`status-ico ${accent || ""}`}><Icon size={18} aria-hidden="true" /></span>
      <div><strong>{title}</strong><p>{sub}</p></div>
      {badge}
    </div>
  );
}

export function RecentTable({ items, onOpen }) {
  return (
    <div className="table-wrap">
      <table className="table">
        <thead><tr><th>Website</th><th>Topic</th><th>Analyzed</th><th className="num">GEO score</th><th><span className="sr-only">Open</span></th></tr></thead>
        <tbody>
          {items.map((h) => (
            <tr key={h.id}>
              <td><div className="cell-site"><strong>{h.data.page?.title || hostOf(h.data.url)}</strong><span>{hostOf(h.data.url)}</span></div></td>
              <td className="cell-clip">{h.data.target_query || "—"}</td>
              <td className="nowrap">{fmtDate(h.analyzedAt)}</td>
              <td className="num"><Pill tone={scoreTone(h.data.overall_geo_score)}>{fmtScore(h.data.overall_geo_score)}</Pill></td>
              <td className="num"><button className="btn btn-secondary btn-sm" onClick={() => onOpen(h.id)}>Open</button></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function Overview() {
  const { current, status, error, lastRequest, analyze, history, openEntry, predictions, ensurePrediction } = useAnalysis();
  const navigate = useNavigate();
  const toast = useToast();
  useEffect(() => { ensurePrediction(current); }, [current, ensurePrediction]);
  const header = <PageHeader title="Overview" description="Your GEO score, performance profile and top improvements at a glance." />;

  if (status === "loading") return <>{header}<LoadingReport /></>;
  if (status === "error")
    return <>{header}<Card><ErrorState title="The analysis could not be completed" message={error}
      actions={lastRequest && <button className="btn" onClick={() => analyze(lastRequest)}><RefreshCw size={16} /> Try again</button>} /></Card></>;

  if (!current) {
    return (
      <>
        {header}
        <Card>
          <div className="empty-split">
            <EmptyState icon={FileSearch} title="Analyze a website to get started">Enter a page address to see its GEO score, how it performs in each area, and what to improve first.</EmptyState>
            <div className="empty-form"><UrlForm variant="inline" /></div>
          </div>
        </Card>
        {history.length > 0 && (
          <Card title="Recent analysis" className="mt">
            <RecentTable items={history.slice(0, 5)} onOpen={(id) => openEntry(id)} />
          </Card>
        )}
      </>
    );
  }

  const d = current.data, p = d.page;
  const tone = scoreTone(d.overall_geo_score);
  const pred = predictions[current.id];
  const recs = d.recommendations || [];
  const high = recs.filter((r) => String(r.priority).toLowerCase() === "high");
  const improvements = (high.length ? high : recs).slice(0, 3).map((r) => ({ text: r.recommendation, tone: high.length ? "bad" : "warn" }));
  const fallback = buildObservations(d).slice(0, 3);
  const items = improvements.length ? improvements : fallback;

  const entityScore = d.signals?.entity_coverage;
  const factScore = d.signals?.factual_density;
  const factualTone = Math.min(entityScore ?? 0, factScore ?? 0) >= 70 ? "success" : Math.min(entityScore ?? 0, factScore ?? 0) >= 40 ? "warning" : "error";

  let predBadge = <Badge variant="planned">Unavailable</Badge>, predSub = "No citation prediction is available for this page.";
  if (pred?.status === "loading") { predBadge = <Badge variant="neutral">Checking</Badge>; predSub = "Asking the server for a prediction…"; }
  if (pred?.status === "ok" && typeof pred.result.probability === "number") {
    predBadge = <Badge variant="violet">{Math.round(pred.result.probability * 100)}%</Badge>; predSub = "Predicted chance of being cited.";
  }
  if (pred?.status === "error") { predBadge = <Badge variant="error">Error</Badge>; predSub = pred.message; }

  return (
    <>
      <PageHeader title="Overview" description="Your GEO score, performance profile and top improvements at a glance."
        actions={<>
          <button className="btn btn-secondary" onClick={() => { downloadReport(current); toast.success("Report downloaded"); }}><Download size={16} /> Download report</button>
          <button className="btn btn-secondary" onClick={() => analyze({ url: d.url, keyword: d.target_query, withRecommendations: !!d.recommendations })}><RefreshCw size={16} /> Re-run analysis</button>
        </>} />

      <div className="row-2-1">
        <section className="score-hero" aria-label="Overall result">
          <div className="sh-info">
            <div className="sh-badges"><Badge variant="success"><CheckCircle2 size={13} aria-hidden="true" /> Analysis complete</Badge><span>{fmtDate(current.analyzedAt)}</span></div>
            <h2>{p.title || hostOf(d.url)}</h2>
            <a className="sh-url" href={d.url} target="_blank" rel="noreferrer">{d.url}</a>
            <p className="sh-summary">{buildSummary(d)}</p>
            <p className="sh-topic">Checked against the topic “{d.target_query || "—"}”</p>
            <div className="sh-actions">
              <Link className="btn" to="/report">View full analysis <ArrowRight size={16} aria-hidden="true" /></Link>
              <Link className="btn btn-outline-light" to="/recommendations">See what to fix</Link>
            </div>
          </div>
          <div className="sh-gauge">
            <ScoreRing value={d.overall_geo_score} size={196} stroke={14} onDark />
            <Pill tone={tone}>{tone === "good" ? "Well optimized" : tone === "warn" ? "Partly optimized" : "Needs work"}</Pill>
          </div>
        </section>

        <Card title="Status">
          <div className="status-list">
            <StatusRow icon={CheckCircle2} title="Website analysis" accent="ok" badge={<Badge variant="success">Complete</Badge>} sub={hostOf(d.url)} />
            <StatusRow icon={Target} title="Citation prediction" accent="ai" badge={predBadge} sub={predSub} />
            <StatusRow icon={Sparkles} title="AI recommendations" accent="ai"
              badge={recs.length ? <Badge variant="success">{recs.length} ready</Badge> : <Badge variant="neutral">Not generated</Badge>}
              sub={recs.length ? "Prioritized suggestions are available." : d.recommendations_error ? "Generation failed. Open the recommendations page to retry." : "Turned off for this analysis."} />
            <StatusRow icon={Boxes} title="Factual evidence" accent="ok"
              badge={typeof entityScore === "number" ? <Badge variant={factualTone}>{fmtScore(Math.min(entityScore, factScore ?? entityScore), 0)} / 100</Badge> : <Badge variant="neutral">Not measured</Badge>}
              sub={typeof entityScore === "number" ? `${fmtScore(p.entity_density ?? d.metrics?.entity_density ?? 0, 2)} entities and ${fmtScore(p.factual_density ?? d.metrics?.factual_density ?? 0, 2)} statistics per 100 words.` : "Re-run the analysis to measure factual signals."} />
          </div>
        </Card>
      </div>

      <div className="row-1-2">
        <Card title="Performance profile" description="Shape of the score across the seven areas">
          <RadarProfile series={[{ name: "This page", signals: d.signals, color: C.teal }]} />
        </Card>
        <Card title="Score breakdown" aside={<Link className="card-link" to="/report">Details</Link>}>
          <SignalList signals={d.signals} weakest={d.weakest_signal} compact />
        </Card>
      </div>

      <div className="row-2">
        <Card title="Top improvements" description={improvements.length ? "From your AI recommendations" : "Found on the page"} aside={<Link className="card-link" to="/recommendations">All recommendations</Link>}>
          {items.length === 0 ? <p className="muted">No structural problems were flagged from the extracted fields.</p> : (
            <ol className="improve-list">
              {items.map((it, i) => <li key={i}><span className={`imp-n ${it.tone}`}>{i + 1}</span><span>{it.text}</span></li>)}
            </ol>
          )}
        </Card>
        <Card title="Main topics" description="Keywords that define the page">
          {d.top_keywords?.length ? <TermsChart terms={d.top_keywords.slice(0, 6)} /> : <p className="muted">There wasn’t enough text to pick out main topics.</p>}
        </Card>
      </div>

      <Card title="Recent analysis" aside={<Link className="card-link" to="/history">View history</Link>} flush>
        <RecentTable items={history.slice(0, 5)} onOpen={(id) => { openEntry(id); navigate("/overview"); }} />
      </Card>
    </>
  );
}
