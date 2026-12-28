import { Link } from "react-router-dom";
import { AlertTriangle, Lightbulb, ListChecks, RefreshCw, Sparkles } from "lucide-react";
import { useAnalysis } from "../context/AnalysisContext";
import { PRIORITIES } from "../lib/constants";
import { fmtScore, hostOf } from "../lib/format";
import { buildObservations, groupByPriority, signalMeta } from "../lib/insights";
import { Badge, Callout, Card, EmptyState, LoadingReport, PageHeader, Pill } from "../components/ui";

const PRI_BADGE = { high: "error", medium: "warning", low: "success", other: "neutral" };

export default function Recommendations() {
  const { current, status, analyze } = useAnalysis();
  const head = (d) => <PageHeader title="AI Recommendations" description={d ? `${hostOf(d.url)} · prioritized changes to improve AI visibility` : "Prioritized changes to improve AI visibility."} />;

  if (status === "loading") return <>{head()}<LoadingReport /></>;
  if (!current)
    return <>{head()}<Card><EmptyState icon={ListChecks} title="Analyze a page first" actions={<Link className="btn" to="/overview">Go to overview</Link>}>Recommendations are generated from a page’s score breakdown and an excerpt of its text.</EmptyState></Card></>;

  const d = current.data;
  const weak = signalMeta(d.weakest_signal);
  const groups = groupByPriority(d.recommendations);
  const obs = buildObservations(d);
  const rerun = () => analyze({ url: d.url, keyword: d.target_query, withRecommendations: true });
  const count = (d.recommendations || []).length;

  return (
    <>
      {head(d)}

      <div className="row-1-1">
        <Card title="Biggest opportunity" className="tint-amber">
          {weak ? (
            <div className="opp">
              <span className="opp-ico"><AlertTriangle size={20} aria-hidden="true" /></span>
              <div>
                <h3>{weak.label} is your weakest area</h3>
                <p className="opp-score">{fmtScore(d.signals[weak.key])}<small> / 100</small></p>
                <p className="muted">{weak.blurb}</p>
              </div>
            </div>
          ) : <p className="muted">No weakest area was reported.</p>}
        </Card>
        <Card title="Identified issues" description="What we found on the page">
          {obs.length === 0 ? <p className="muted">No structural problems were flagged from the extracted fields.</p> : (
            <ul className="obs">{obs.map((o, i) => <li key={i}><Pill tone={o.tone}>{o.tone === "bad" ? "Issue" : "Check"}</Pill><span>{o.text}</span></li>)}</ul>
          )}
        </Card>
      </div>

      {d.recommendations === null && (
        <div className="mt">
          {d.recommendations_error ? (
            <Callout tone="bad">
              <strong>AI recommendations couldn’t be generated.</strong> {d.recommendations_error}
              <div style={{ marginTop: 12 }}><button className="btn btn-secondary btn-sm" onClick={rerun}><RefreshCw size={14} /> Try again</button></div>
            </Callout>
          ) : (
            <Callout tone="info">
              Recommendations were switched off for this analysis.
              <div style={{ marginTop: 12 }}><button className="btn btn-sm" onClick={rerun}><Sparkles size={14} /> Generate recommendations</button></div>
            </Callout>
          )}
        </div>
      )}

      {count > 0 && <p className="rec-summary">{count} suggested {count === 1 ? "change" : "changes"}, ordered by priority.</p>}

      {PRIORITIES.map((g) => groups[g.key].length > 0 && (
        <section className="rec-group" key={g.key} aria-labelledby={`g-${g.key}`}>
          <h2 id={`g-${g.key}`} className="rec-group-title"><Badge variant={PRI_BADGE[g.key]}>{g.label}</Badge><span className="muted">{groups[g.key].length}</span></h2>
          <div className="rec-grid">
            {groups[g.key].map((r, i) => (
              <article className={`rec-card ${g.key}`} key={i}>
                {r.issue && <div className="rec-field"><p className="rec-label">Identified issue</p><p>{r.issue}</p></div>}
                <div className="rec-field main"><p className="rec-label"><Lightbulb size={14} aria-hidden="true" /> Suggested improvement</p><p className="rec-text">{r.recommendation}</p></div>
                {r.reason && <div className="rec-field"><p className="rec-label">Why it matters for AI citation</p><p>{r.reason}</p></div>}
              </article>
            ))}
          </div>
        </section>
      ))}
    </>
  );
}
