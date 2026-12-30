import { useMemo } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  Activity, ArrowRight, BarChart3, CheckCircle2, FileSearch, Globe2, ScanSearch, Sparkles, Target, TrendingUp,
} from "lucide-react";
import { useAnalysis } from "../context/AnalysisContext";
import { SIGNALS } from "../lib/constants";
import { C } from "../lib/colors";
import { fmtDate, fmtScore, hostOf, scoreTone } from "../lib/format";
import { buildSummary } from "../lib/insights";
import { Badge, Card, EmptyState, PageHeader, Pill } from "../components/ui";
import ScoreRing from "../components/ScoreRing";
import SignalList from "../components/SignalList";
import UrlForm from "../components/UrlForm";
import { TrendChart } from "../components/Charts";

function RecentTable({ items, onOpen }) {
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
              <td className="num"><button className="btn btn-secondary btn-sm" onClick={() => onOpen(h.id)}>Open report</button></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function StatCard({ icon: Icon, label, value, sub, tone = "" }) {
  return (
    <article className="stat-card">
      <div className="stat-top"><span className={`stat-ico ${tone}`}><Icon size={18} aria-hidden="true" /></span><span className="stat-label">{label}</span></div>
      <div className="stat-value">{value}</div>
      <p className="stat-sub">{sub}</p>
    </article>
  );
}

const START_STEPS = [
  { icon: ScanSearch, title: "Analyze a page", text: "Enter a public URL and optional topic. CITELINE retrieves the passage an answer engine would read and scores five evidence signals with visible evidence." },
  { icon: Target, title: "Read the full report", text: "Review citation probability, discovered competitors, category breakdowns and prioritized recommendations in one place." },
  { icon: Activity, title: "Track progress", text: "Every analysis is saved. Re-run pages over time and watch scores, category averages and trends move." },
];

export default function Dashboard() {
  const { history, openEntry, current } = useAnalysis();
  const navigate = useNavigate();

  const stats = useMemo(() => {
    const n = history.length;
    if (!n) return null;
    const domains = new Set(history.map((h) => hostOf(h.data.url)));
    const scoreEntries = history.filter((h) => typeof h.data.overall_geo_score === "number");
    const avgScore = scoreEntries.length ? scoreEntries.reduce((a, h) => a + h.data.overall_geo_score, 0) / scoreEntries.length : null;
    const citations = history.map((h) => h.data.citation_prediction?.probability).filter((v) => typeof v === "number");
    const avgCitation = citations.length ? citations.reduce((a, b) => a + b, 0) / citations.length : null;

    const avgSignals = {};
    SIGNALS.forEach((s) => {
      const values = history.map((h) => h.data.signals?.[s.key]).filter((v) => typeof v === "number");
      avgSignals[s.key] = values.length ? values.reduce((a, b) => a + b, 0) / values.length : null;
    });
    const measurable = SIGNALS.filter((s) => typeof avgSignals[s.key] === "number");
    const weakest = measurable.length ? measurable.reduce((a, b) => (avgSignals[b.key] < avgSignals[a.key] ? b : a)) : null;
    const strongest = measurable.length ? measurable.reduce((a, b) => (avgSignals[b.key] > avgSignals[a.key] ? b : a)) : null;

    const trend = [...scoreEntries]
      .sort((a, b) => new Date(a.analyzedAt) - new Date(b.analyzedAt))
      .slice(-10)
      .map((h) => {
        const t = new Date(h.analyzedAt);
        return {
          label: `${t.toLocaleDateString(undefined, { day: "numeric", month: "short" })} ${t.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })}`,
          score: h.data.overall_geo_score,
        };
      });

    return { n, domains: domains.size, avgScore, avgCitation, citationCount: citations.length, avgSignals, weakest, strongest, trend };
  }, [history]);

  const header = (
    <PageHeader
      title="Dashboard"
      description="History statistics, score trends and your latest analysis at a glance."
      actions={<Link className="btn" to="/analyze"><ScanSearch size={16} /> New analysis</Link>}
    />
  );

  if (!stats) {
    return (
      <>
        {header}
        <Card>
          <div className="empty-split">
            <EmptyState icon={FileSearch} title="Your GEO workspace starts with one URL" actions={<Link className="btn" to="/analyze">Analyze a website</Link>}>
              Enter a page address to build your first report. Saved analyses, aggregate statistics and score trends will appear here automatically.
            </EmptyState>
            <div className="empty-form"><UrlForm variant="inline" redirectTo="/report" /></div>
          </div>
        </Card>
        <div className="dash-steps">
          {START_STEPS.map(({ icon: Icon, title, text }, i) => (
            <article key={title} className="dash-step">
              <span className="dash-step-n">{i + 1}</span>
              <span className="stat-ico"><Icon size={18} aria-hidden="true" /></span>
              <h2>{title}</h2>
              <p>{text}</p>
            </article>
          ))}
        </div>
      </>
    );
  }

  const latest = history[0];
  const d = latest.data;
  const p = d.page || {};
  const tone = scoreTone(d.overall_geo_score);
  const latestPred = d.citation_prediction;
  const latestRecs = d.recommendations?.length || 0;
  const latestCompetitors = d.competitors?.candidates?.length || 0;

  return (
    <>
      {header}

      <div className="stat-grid">
        <StatCard icon={BarChart3} label="Analyses run" value={stats.n} sub={`Latest ${fmtDate(latest.analyzedAt)}`} />
        <StatCard icon={Globe2} label="Sites tracked" value={stats.domains} sub={stats.domains === 1 ? "One website in your history" : "Unique websites in your history"} />
        <StatCard icon={Activity} label="Average GEO score" value={stats.avgScore === null ? "—" : fmtScore(stats.avgScore)} sub={stats.strongest ? `Strongest area: ${stats.strongest.label}` : "Across saved reports"} tone={scoreTone(stats.avgScore)} />
        <StatCard icon={Target} label="Average citation estimate" value={stats.avgCitation === null ? "—" : `${Math.round(stats.avgCitation * 100)}%`} sub={stats.citationCount ? `Across ${stats.citationCount} of ${stats.n} saved report${stats.n === 1 ? "" : "s"}` : "No saved report has a prediction yet"} tone="violet" />
      </div>

      <div className="row-2-1">
        <section className="score-hero" aria-label="Latest analysis">
          <div className="sh-info">
            <div className="sh-badges"><Badge variant="success"><CheckCircle2 size={13} aria-hidden="true" /> Latest analysis</Badge><span>{fmtDate(latest.analyzedAt)}</span></div>
            <h2>{p.title || hostOf(d.url)}</h2>
            <a className="sh-url" href={d.url} target="_blank" rel="noreferrer">{d.url}</a>
            <p className="sh-summary">{buildSummary(d)}</p>
            <p className="sh-topic">Checked against “{d.target_query || "—"}”{latestPred && typeof latestPred.probability === "number" ? ` · citation estimate ${Math.round(latestPred.probability * 100)}%` : ""}</p>
            <div className="sh-actions">
              <button className="btn" onClick={() => { openEntry(latest.id); navigate("/report"); }}>Open full GEO report <ArrowRight size={16} aria-hidden="true" /></button>
              <Link className="btn btn-outline-light" to="/competitors">Compare competitors</Link>
            </div>
          </div>
          <div className="sh-gauge">
            <ScoreRing value={d.overall_geo_score} size={196} stroke={14} onDark />
            <Pill tone={tone}>{tone === "good" ? "Well optimized" : tone === "warn" ? "Partly optimized" : "Needs work"}</Pill>
          </div>
        </section>

        <Card title="Average category profile" description={`Mean signal scores across ${stats.n} saved report${stats.n === 1 ? "" : "s"}`} aside={stats.weakest && <Badge variant="warning">Weakest: {stats.weakest.label}</Badge>}>
          <SignalList signals={stats.avgSignals} weakest={stats.weakest?.key} compact />
        </Card>
      </div>

      <div className="row-2">
        <Card title="Score over time" description="Overall GEO score for your saved analyses, oldest to newest" aside={<span className="small muted">Last {stats.trend.length}</span>}>
          {stats.trend.length > 0
            ? <TrendChart points={stats.trend} />
            : <p className="muted">No scored reports to plot yet.</p>}
        </Card>
        <Card title="Latest report highlights" description={`Coverage for ${hostOf(d.url)}`}>
          <div className="status-list">
            <div className="status-row">
              <span className="status-ico ai"><Target size={18} aria-hidden="true" /></span>
              <div><strong>Citation estimate</strong><p>{latestPred && typeof latestPred.probability === "number" ? "Predicted chance of being cited by AI search engines." : "No citation prediction is stored for this report."}</p></div>
              {latestPred && typeof latestPred.probability === "number" ? <Badge variant="violet">{Math.round(latestPred.probability * 100)}%</Badge> : <Badge variant="neutral">None</Badge>}
            </div>
            <div className="status-row">
              <span className="status-ico ok"><Sparkles size={18} aria-hidden="true" /></span>
              <div><strong>Recommendations</strong><p>{latestRecs ? `${latestRecs} prioritized suggestion${latestRecs === 1 ? "" : "s"} ready to review.` : d.recommendations === null ? (d.recommendations_error ? "Generation failed for this analysis." : "Turned off for this analysis.") : "No recommendations were returned."}</p></div>
              {latestRecs ? <Badge variant="success">{latestRecs} ready</Badge> : <Badge variant="neutral">None</Badge>}
            </div>
            <div className="status-row">
              <span className="status-ico ok"><TrendingUp size={18} aria-hidden="true" /></span>
              <div><strong>Discovered competitors</strong><p>{latestCompetitors ? `Top-ranking pages found for “${d.competitors?.topic || d.target_query || "this topic"}”.` : d.competitors_skipped ? "Competitor discovery was turned off." : "No competitor pages were discovered for this analysis."}</p></div>
              {latestCompetitors ? <Badge variant="success">{latestCompetitors} found</Badge> : <Badge variant="neutral">None</Badge>}
            </div>
          </div>
          <div style={{ marginTop: 18 }}>
            <Link className="btn btn-secondary btn-sm" to="/report" onClick={() => openEntry(latest.id)}>Open GEO report <ArrowRight size={14} /></Link>
            {current && current.id !== latest.id && <span className="small muted" style={{ marginLeft: 12 }}>A different report is currently open.</span>}
          </div>
        </Card>
      </div>

      <Card title="Recent analyses" description="Newest first" aside={<Link className="card-link" to="/history">View all history</Link>} flush>
        <RecentTable items={history.slice(0, 5)} onOpen={(id) => { openEntry(id); navigate("/report"); }} />
      </Card>
    </>
  );
}
