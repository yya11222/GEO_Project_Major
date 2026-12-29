import { useEffect } from "react";
import { Link } from "react-router-dom";
import { RefreshCw, Target } from "lucide-react";
import { useAnalysis } from "../context/AnalysisContext";
import { SIGNALS } from "../lib/constants";
import { fmtScore, hostOf } from "../lib/format";
import { Badge, Callout, Card, EmptyState, PageHeader, Spinner } from "../components/ui";
import { FeatureImportanceChart } from "../components/Charts";

function Probability({ p }) {
  const pct = Math.max(0, Math.min(1, p)) * 100;
  const band = pct >= 70 ? "success" : pct >= 40 ? "warning" : "error";
  const word = band === "success" ? "High" : band === "warning" ? "Moderate" : "Low";
  return (
    <div>
      <div className="prob-num"><span>{pct.toFixed(0)}</span><small>%</small></div>
      <p className="muted">Estimated probability that AI search engines cite this page for your topic</p>
      <div className="prob-track" role="img" aria-label={`${pct.toFixed(0)} percent, ${word} likelihood`}>
        <i className="b-error" /><i className="b-warning" /><i className="b-success" />
        <b style={{ left: `${pct}%` }} />
      </div>
      <div className="prob-scale small muted"><span>0%</span><span>40%</span><span>70%</span><span>100%</span></div>
      <p style={{ marginTop: 14 }}><Badge variant={band}>{word} likelihood</Badge></p>
    </div>
  );
}

function ModelNotes({ result }) {
  const m = result.metrics || {};
  const metrics = [];
  if (typeof m.accuracy === "number") metrics.push(`accuracy ${(m.accuracy * 100).toFixed(0)}%`);
  if (typeof m.f1 === "number") metrics.push(`F1 ${m.f1.toFixed(2)}`);
  if (typeof m.roc_auc === "number") metrics.push(`ROC AUC ${m.roc_auc.toFixed(2)}`);
  return (
    <div style={{ marginTop: 20 }}>
      <p className="small muted">
        Model {result.model_version || "unknown"}
        {typeof result.training_rows === "number" ? ` · trained on ${result.training_rows} labelled pages` : ""}
        {metrics.length ? ` · cross-validation ${metrics.join(", ")}` : ""}
      </p>
      {Array.isArray(m.warnings) && m.warnings.length > 0 && (
        <div style={{ marginTop: 12 }}>
          <Callout tone="warn">
            <strong>Model quality note.</strong> {m.warnings.join("; ")}.
          </Callout>
        </div>
      )}
    </div>
  );
}

export default function Citation() {
  const { current, predictions, ensurePrediction, retryPrediction } = useAnalysis();
  useEffect(() => { ensurePrediction(current); }, [current, ensurePrediction]);

  if (!current)
    return <><PageHeader title="Citation Prediction" description="How likely AI search engines are to cite this page." />
      <Card><EmptyState icon={Target} title="Analyze a page first" actions={<Link className="btn" to="/overview">Go to overview</Link>}>Citation prediction works on a page you have already analyzed.</EmptyState></Card></>;

  const d = current.data;
  const pred = predictions[current.id] || { status: "loading" };
  const recheck = <button className="btn btn-secondary" onClick={() => retryPrediction(current)}><RefreshCw size={16} /> Check again</button>;

  return (
    <>
      <PageHeader title="Citation Prediction" description={`${hostOf(d.url)} · ${d.target_query || "no topic"}`}
        actions={pred.status !== "loading" && recheck} />

      {pred.status === "loading" && <p className="loading-note" role="status"><Spinner /> Requesting prediction…</p>}

      {pred.status === "error" && <Callout tone="bad"><strong>The prediction failed.</strong> {pred.message}</Callout>}

      {pred.status === "ok" && (
        <>
          <div className="row-1-1">
            <Card title="Predicted citation probability" aside={pred.result.model_version && <Badge variant="violet">{pred.result.model_version}</Badge>}>
              {typeof pred.result.probability === "number" ? <Probability p={pred.result.probability} />
                : <Callout tone="warn">The prediction came back without a probability value.</Callout>}
              <ModelNotes result={pred.result} />
            </Card>
            <Card title="What influenced the prediction" description="Features that pushed the probability up or down">
              {pred.result.feature_importance?.length ? <FeatureImportanceChart items={pred.result.feature_importance} />
                : <p className="muted">No breakdown of influencing factors was provided.</p>}
            </Card>
          </div>
          <Card title="Model inputs" description="Feature values taken from this analysis and passed to the model" className="mt" flush>
            <table className="table kv">
              <tbody>
                {SIGNALS.map((s) => (
                  <tr key={s.key}><td>{s.label}</td><td className="num">{fmtScore(d.signals?.[s.key])}</td></tr>
                ))}
                {[
                  ["Word count", d.model_features?.word_count, (v) => Number(v).toLocaleString()],
                  ["Ad density", d.model_features?.ad_density_percent, (v) => `${Number(v).toFixed(2)}%`],
                  ["Image alt coverage", d.model_features?.image_alt_coverage_percent, (v) => `${Number(v).toFixed(0)}%`],
                  ["Author byline", d.model_features?.has_author, (v) => (v ? "Yes" : "No")],
                  ["Meta description", d.model_features?.has_meta_description, (v) => (v ? "Yes" : "No")],
                  ["Structured data", d.model_features?.has_structured_data, (v) => (v ? "Yes" : "No")],
                ].filter(([, v]) => v !== undefined && v !== null).map(([label, v, show]) => (
                  <tr key={label}><td>{label}</td><td className="num">{show(v)}</td></tr>
                ))}
              </tbody>
            </table>
          </Card>
        </>
      )}

      {pred.status === "unavailable" && (
        <>
          <div className="row-1-1">
            <Card title="Prediction status" aside={<Badge variant="planned">Unavailable</Badge>}>
              <div className="unavail">
                <div className="state-icon ai"><Target size={26} aria-hidden="true" /></div>
                <h3>Prediction model unavailable</h3>
                <p>The server did not return a citation probability, so no number is shown. Nothing on this page is estimated or filled in.</p>
                {pred.message && <p className="muted">{pred.message}</p>}
              </div>
            </Card>
            <Card title="How it works" description="Trained on labelled pages">
              <ol className="plan-steps">
                <li><b>1</b><div><strong>Features from your analysis</strong><p>Structure, readability, semantic relevance, credibility and the raw page measurements (named entities, statistics, links, word count, ads, author, description, structured data, alt text) are used as inputs.</p></div></li>
                <li><b>2</b><div><strong>An XGBoost model scores the page</strong><p>The model is trained on pages that were and were not cited by an answer engine for a set of questions.</p></div></li>
                <li><b>3</b><div><strong>Probability and explanation</strong><p>You see a probability and the features that pushed it up or down.</p></div></li>
              </ol>
            </Card>
          </div>
          <Card title="Inputs ready for the model" description="Taken from your current analysis" className="mt" flush>
            <table className="table kv">
              <tbody>
                {SIGNALS.map((s) => <tr key={s.key}><td>{s.label}</td><td className="num">{fmtScore(d.signals[s.key])}</td></tr>)}
              </tbody>
            </table>
          </Card>
        </>
      )}
    </>
  );
}
