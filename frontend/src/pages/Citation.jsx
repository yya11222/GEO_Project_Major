import { useEffect } from "react";
import { Link } from "react-router-dom";
import { RefreshCw, Target } from "lucide-react";
import { useAnalysis } from "../context/AnalysisContext";
import { SIGNALS } from "../lib/constants";
import { fmtScore, hostOf } from "../lib/format";
import { Badge, Callout, Card, EmptyState, PageHeader, Spinner } from "../components/ui";
import { FeatureImportanceChart } from "../components/Charts";

const FEATURE_LABELS = {
  answer_relevance: "Answer relevance (best passage)",
  passage_statistics: "Passage statistics",
  passage_quotations: "Passage quotations",
  passage_citations: "Passage source citations",
  passage_readability: "Passage readability (Flesch)",
  passage_words: "Passage length (words)",
  structure_score: "Page structure",
  credibility: "Page trust signals",
  ad_density_percent: "Ad density",
  word_count: "Page word count",
  has_author: "Author byline",
  has_structured_data: "Structured data",
  entity_density: "Entity density (page)",
  external_links: "External links (page)",
  authoritative_links: "Authoritative links (page)",
};

const FEATURE_FORMAT = {
  answer_relevance: (v) => `${fmtScore(v)} / 100`,
  passage_statistics: (v) => `${fmtScore(v, 2)} per 100 words`,
  passage_quotations: (v) => `${fmtScore(v, 2)} per 100 words`,
  passage_citations: (v) => `${fmtScore(v, 2)} per 100 words`,
  passage_readability: (v) => fmtScore(v),
  passage_words: (v) => Number(v).toLocaleString(),
  structure_score: (v) => fmtScore(v),
  credibility: (v) => fmtScore(v),
  ad_density_percent: (v) => `${fmtScore(v, 2)}%`,
  word_count: (v) => Number(v).toLocaleString(),
  has_author: (v) => (v ? "Yes" : "No"),
  has_structured_data: (v) => (v ? "Yes" : "No"),
  entity_density: (v) => `${fmtScore(v, 2)} per 100 words`,
  external_links: (v) => Number(v).toLocaleString(),
  authoritative_links: (v) => Number(v).toLocaleString(),
};

export function Probability({ p }) {
  const pct = Math.max(0, Math.min(1, p)) * 100;
  const band = pct >= 70 ? "success" : pct >= 40 ? "warning" : "error";
  const word = band === "success" ? "Higher" : band === "warning" ? "Moderate" : "Lower";
  return (
    <div>
      <div className="prob-num"><span>{pct.toFixed(0)}</span><small>%</small></div>
      <p className="muted">Model estimate that AI search engines cite this page for your topic. This is separate from the GEO score.</p>
      <div className="prob-track" role="img" aria-label={`${pct.toFixed(0)} percent, ${word} estimated citation likelihood`}>
        <i className="b-error" /><i className="b-warning" /><i className="b-success" />
        <b style={{ left: `${pct}%` }} />
      </div>
      <div className="prob-scale small muted"><span>0%</span><span>40%</span><span>70%</span><span>100%</span></div>
      <p style={{ marginTop: 14 }}><Badge variant={band}>{word} estimated likelihood</Badge></p>
    </div>
  );
}

export function ModelNotes({ result }) {
  const m = result.metrics || {};
  const metrics = [];
  if (typeof m.accuracy === "number") metrics.push(`accuracy ${(m.accuracy * 100).toFixed(1)}%`);
  if (typeof m.f1 === "number") metrics.push(`F1 ${m.f1.toFixed(2)}`);
  if (typeof m.roc_auc === "number") metrics.push(`ROC AUC ${m.roc_auc.toFixed(2)}`);
  const weakSignal = typeof m.roc_auc === "number" && m.roc_auc < 0.7;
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
      {weakSignal && (
        <div style={{ marginTop: 12 }}>
          <Callout tone="warn">
            <strong>Limited model signal.</strong>{" "}
            {typeof m.majority_baseline_accuracy === "number"
              ? `Accuracy (${(m.accuracy * 100).toFixed(1)}%) is below the majority baseline (${(m.majority_baseline_accuracy * 100).toFixed(1)}%), and `
              : ""}
            the training set is small. Treat this probability as one directional clue alongside the measured GEO score, not as a guarantee of citation.
          </Callout>
        </div>
      )}
    </div>
  );
}

function ModelInputs({ data }) {
  const features = data.model_features || {};
  const keys = Object.keys(FEATURE_LABELS).filter((k) => features[k] !== undefined && features[k] !== null);
  if (keys.length) {
    return (
      <table className="table kv model-inputs">
        <tbody>
          {keys.map((key) => (
            <tr key={key}>
              <td>{FEATURE_LABELS[key]}</td>
              <td className="num">{(FEATURE_FORMAT[key] || ((v) => fmtScore(v, 2)))(features[key])}</td>
            </tr>
          ))}
        </tbody>
      </table>
    );
  }
  return (
    <table className="table kv model-inputs">
      <tbody>
        {SIGNALS.map((s) => (
          <tr key={s.key}><td>{s.label}</td><td className="num">{fmtScore(data.signals?.[s.key])}</td></tr>
        ))}
      </tbody>
    </table>
  );
}

/** Citation probability, model influence and inputs. Used in the report and on /citation. */
export function CitationPanel({ entry = null }) {
  const { current, predictions, ensurePrediction, retryPrediction } = useAnalysis();
  const active = entry || current;
  useEffect(() => { ensurePrediction(active); }, [active, ensurePrediction]);

  if (!active) {
    return (
      <Card>
        <EmptyState icon={Target} title="Analyze a page first" actions={<Link className="btn" to="/analyze">Analyze a website</Link>}>
          Citation prediction works on a page you have already analyzed.
        </EmptyState>
      </Card>
    );
  }

  const d = active.data;
  const pred = predictions[active.id] || { status: "loading" };
  const retry = (
    <button className="btn btn-secondary btn-sm" onClick={() => retryPrediction(active)}>
      <RefreshCw size={14} /> Check again
    </button>
  );

  if (pred.status === "loading") {
    return <Card><p className="loading-note" role="status"><Spinner /> Computing citation probability…</p></Card>;
  }

  if (pred.status === "error") {
    return (
      <Callout tone="bad">
        <strong>The prediction failed.</strong> {pred.message}
        <div style={{ marginTop: 12 }}>{retry}</div>
      </Callout>
    );
  }

  if (pred.status === "unavailable") {
    return (
      <>
        <div className="row-1-1">
          <Card title="Prediction status" aside={<Badge variant="planned">Unavailable</Badge>}>
            <div className="unavail">
              <div className="state-icon ai"><Target size={26} aria-hidden="true" /></div>
              <h3>Prediction model unavailable</h3>
              <p>The server did not return a citation probability, so no number is shown. Nothing here is estimated or filled in.</p>
              {pred.message && <p className="muted">{pred.message}</p>}
              <div style={{ marginTop: 16 }}>{retry}</div>
            </div>
          </Card>
          <Card title="How it works" description="Trained on labelled pages">
            <ol className="plan-steps">
              <li><b>1</b><div><strong>Features from your analysis</strong><p>Signals measured on the passage an answer engine retrieves (answer relevance, statistics, quotations, source citations, readability, length) plus page context (structure, trust signals, ad density, word count, author, structured data, entity density, links) are used as inputs.</p></div></li>
              <li><b>2</b><div><strong>An XGBoost model scores the page</strong><p>The model is trained on labelled question-page pairs where an answer engine saw the retrieved passage and chose which pages to cite.</p></div></li>
              <li><b>3</b><div><strong>Probability and explanation</strong><p>You see a probability and the features that pushed it up or down.</p></div></li>
            </ol>
          </Card>
        </div>
        <Card title="Inputs ready for the model" description="Taken from this analysis" className="mt" flush>
          <ModelInputs data={d} />
        </Card>
      </>
    );
  }

  const result = pred.result || {};
  return (
    <>
      <div className="row-1-1">
        <Card title="Predicted citation probability" aside={result.model_version && <Badge variant="violet">{result.model_version}</Badge>}>
          {typeof result.probability === "number"
            ? <Probability p={result.probability} />
            : <Callout tone="warn">The prediction came back without a probability value.</Callout>}
          <ModelNotes result={result} />
          <div style={{ marginTop: 16 }}>{retry}</div>
        </Card>
        <Card title="What influenced the prediction" description="Features that pushed the probability up or down (SHAP contributions)">
          {result.feature_importance?.length
            ? <FeatureImportanceChart items={result.feature_importance} />
            : <p className="muted">No breakdown of influencing factors was provided.</p>}
        </Card>
      </div>
      <Card title="Model inputs" description="Feature values from this analysis that were passed to the citation model" className="mt" flush>
        <ModelInputs data={d} />
      </Card>
    </>
  );
}

export default function Citation() {
  const { current } = useAnalysis();
  const d = current?.data;
  return (
    <>
      <PageHeader
        title="Citation Prediction"
        description={d ? `${hostOf(d.url)} · ${d.target_query || "no topic"}` : "How likely AI search engines are to cite this page."}
      />
      <CitationPanel />
    </>
  );
}
