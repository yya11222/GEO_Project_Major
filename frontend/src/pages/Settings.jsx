import { useState } from "react";
import { API_BASE } from "../api/client";
import { useAnalysis } from "../context/AnalysisContext";
import { Badge, Card, PageHeader } from "../components/ui";
import ApiStatus from "../components/ApiStatus";

export default function Settings() {
  const { settings, updateSettings, history, clearHistory } = useAnalysis();
  const [confirm, setConfirm] = useState(false);
  return (
    <>
      <PageHeader title="Settings" description="Preferences for this browser." />
      <div className="row-2">
        <Card title="Analysis defaults">
          <label className="switch-row">
            <span><strong>Include AI recommendations</strong><span className="hint block">New analyses generate AI recommendations by default. This adds a few seconds and needs the AI service to be set up on the server.</span></span>
            <input type="checkbox" role="switch" checked={settings.includeRecommendations} onChange={(e) => updateSettings({ includeRecommendations: e.target.checked })} />
          </label>
        </Card>
        <Card title="Server connection">
          <table className="table kv"><tbody>
            <tr><td>Status</td><td><ApiStatus showWhenUp /></td></tr>
            <tr><td>Address</td><td className="break">{API_BASE}</td></tr>
          </tbody></table>
          <p className="hint" style={{ marginTop: 12 }}>To change the address, set <code>VITE_API_URL</code> in <code>frontend/.env</code> and restart the frontend.</p>
        </Card>
      </div>
      <Card title="Data" className="mt" aside={<Badge variant="neutral">{history.length} saved</Badge>}>
        <p className="muted" style={{ marginBottom: 16 }}>Analysis history is saved in the server database when it is available and copied to this browser. Clearing your history reflects the same change in both places and cannot be undone.</p>
        {confirm
          ? <div className="btn-row"><button className="btn btn-danger" onClick={async () => { await clearHistory(); setConfirm(false); }}>Yes, delete {history.length} analyses</button><button className="btn btn-ghost" onClick={() => setConfirm(false)}>Cancel</button></div>
          : <button className="btn btn-secondary" disabled={history.length === 0} onClick={() => setConfirm(true)}>Clear analysis history</button>}
      </Card>
    </>
  );
}
