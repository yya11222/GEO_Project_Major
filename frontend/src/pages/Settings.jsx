import { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { API_BASE, getHealth } from "../api/client";
import { useAnalysis } from "../context/AnalysisContext";
import { Badge, Callout, Card, PageHeader, Spinner } from "../components/ui";
import ApiStatus from "../components/ApiStatus";

function Capability({ label, ok, state, detail, note, readyLabel = "Ready", missingLabel = "Unavailable", warnOnMissing = true }) {
  const variant = state === "checking" ? "neutral" : ok ? "success" : warnOnMissing ? "warning" : "neutral";
  const text = state === "checking" ? "Checking…" : ok ? readyLabel : missingLabel;
  return (
    <div className="status-row capability-row">
      <div>
        <strong>{label}</strong>
        <p>{detail}</p>
        {note && <p className="cap-note">{note}</p>}
      </div>
      <Badge variant={variant}>{text}</Badge>
    </div>
  );
}

function ServerCapabilities() {
  const [state, setState] = useState({ status: "checking", health: null, error: "" });

  function load() {
    setState({ status: "checking", health: null, error: "" });
    getHealth()
      .then((health) => setState({ status: "ok", health, error: "" }))
      .catch((e) => setState({ status: "error", health: null, error: e.message }));
  }
  useEffect(() => { load(); }, []);

  if (state.status === "checking") {
    return <p className="loading-note" role="status"><Spinner /> Checking server capabilities…</p>;
  }
  if (state.status === "error") {
    return (
      <Callout tone="warn">
        <strong>Could not read server capabilities.</strong> {state.error}
        <div style={{ marginTop: 12 }}><button className="btn btn-secondary btn-sm" onClick={load}><RefreshCw size={14} /> Check again</button></div>
      </Callout>
    );
  }

  const h = state.health || {};
  const s = h.services || {};
  const db = s.database || {};
  const model = s.citation_model || {};
  const recs = s.recommendations || {};
  const disc = s.competitor_discovery || {};

  return (
    <>
      <div className="status-list">
        <Capability
          label="Database"
          ok={!!db.connected}
          missingLabel={db.configured ? "Unavailable" : "Not configured"}
          detail={db.connected ? "Saved reports, history and trends are stored on the server." : db.configured ? "Configured, but the server cannot reach the database right now. Reports are kept in this browser only." : "No database is configured on the server. Reports are kept in this browser only."}
        />
        <Capability
          label="Citation model"
          ok={!!model.available}
          detail={model.available ? `XGBoost model available${model.model_version ? ` (${model.model_version})` : ""}.` : (model.detail || "The citation model file is not available on the server.")}
          note="Probabilities are research estimates; open a report to see the model quality metrics."
        />
        <Capability
          label="AI recommendations"
          ok={!!recs.configured}
          readyLabel="AI configured"
          missingLabel="Rule-based fallback"
          warnOnMissing={false}
          detail={recs.configured ? `${recs.provider || "Gemini"}${recs.model ? ` · ${recs.model}` : ""} configured.` : "No AI provider key is configured; recommendations come from the built-in measured rules."}
          note={recs.fallback ? `Fallback: ${recs.fallback}.` : undefined}
        />
        <Capability
          label="Competitor discovery"
          ok={!!disc.configured}
          missingLabel="Not configured"
          detail={disc.configured ? `${disc.provider || "SearXNG"} search with ${disc.instances} configured instance${disc.instances === 1 ? "" : "s"}.` : "No search instance is configured for competitor discovery."}
          note="Finds real top-ranking pages for your topic; comparison still runs through the normal scoring pipeline."
        />
      </div>
      <p className="hint" style={{ marginTop: 12 }}>
        Server API v{h.version || "—"} · credentials are never shown in the browser.
      </p>
    </>
  );
}

export default function Settings() {
  const { settings, updateSettings, history, clearHistory } = useAnalysis();
  const [confirm, setConfirm] = useState(false);
  return (
    <>
      <PageHeader title="Settings" description="Preferences for this browser and the status of the connected server." />
      <div className="row-2">
        <Card title="Analysis defaults">
          <label className="switch-row">
            <span><strong>Include AI recommendations</strong><span className="hint block">New analyses generate AI recommendations by default. This adds a few seconds; measured rule-based advice is used when the AI service is unavailable.</span></span>
            <input type="checkbox" role="switch" checked={settings.includeRecommendations} onChange={(e) => updateSettings({ includeRecommendations: e.target.checked })} />
          </label>
          <label className="switch-row">
            <span><strong>Discover competitors</strong><span className="hint block">Search for top-ranking pages about the same topic and pre-select them for comparison in the GEO report. You can turn this off per analysis or here.</span></span>
            <input type="checkbox" role="switch" checked={settings.includeCompetitors} onChange={(e) => updateSettings({ includeCompetitors: e.target.checked })} />
          </label>
        </Card>
        <Card title="Server connection">
          <table className="table kv"><tbody>
            <tr><td>Status</td><td><ApiStatus showWhenUp /></td></tr>
            <tr><td>Address</td><td className="break">{API_BASE}</td></tr>
          </tbody></table>
          <p className="hint" style={{ marginTop: 12 }}>To change the address, set <code>VITE_API_URL</code> in <code>frontend/.env</code> and restart the frontend. Server API keys and database credentials are configured only in <code>backend/.env</code>.</p>
        </Card>
      </div>
      <Card title="Server capabilities" description="What the connected backend can do right now" className="mt">
        <ServerCapabilities />
      </Card>
      <Card title="Data" className="mt" aside={<Badge variant="neutral">{history.length} saved</Badge>}>
        <p className="muted" style={{ marginBottom: 16 }}>Analysis history is saved in the server database when it is available and copied to this browser. Clearing your history reflects the same change in both places and cannot be undone.</p>
        {confirm
          ? <div className="btn-row"><button className="btn btn-danger" onClick={async () => { await clearHistory(); setConfirm(false); }}>Yes, delete {history.length} analyses</button><button className="btn btn-ghost" onClick={() => setConfirm(false)}>Cancel</button></div>
          : <button className="btn btn-secondary" disabled={history.length === 0} onClick={() => setConfirm(true)}>Clear analysis history</button>}
      </Card>
    </>
  );
}
