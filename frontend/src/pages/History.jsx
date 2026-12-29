import { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Download, History as HistoryIcon, Search, Trash2 } from "lucide-react";
import { useAnalysis } from "../context/AnalysisContext";
import { useToast } from "../context/ToastContext";
import { fmtDate, fmtScore, hostOf, scoreTone } from "../lib/format";
import { downloadReport } from "../lib/report";
import { Callout, Card, EmptyState, PageHeader, Pill } from "../components/ui";
import Dialog from "../components/Dialog";
import { TrendChart } from "../components/Charts";

export default function History() {
  const { history, serverHistory, openEntry, removeEntry, clearHistory } = useAnalysis();
  const navigate = useNavigate();
  const toast = useToast();
  const [q, setQ] = useState("");
  const [sort, setSort] = useState("newest");
  const [confirmClear, setConfirmClear] = useState(false);
  const [toDelete, setToDelete] = useState(null);   // the entry waiting for delete confirmation
  const [domain, setDomain] = useState("");

  const domains = useMemo(() => {
    const m = {};
    history.forEach((h) => { const k = hostOf(h.data.url); m[k] = (m[k] || 0) + 1; });
    return Object.entries(m).filter(([, n]) => n >= 2).sort((a, b) => b[1] - a[1]).map(([k]) => k);
  }, [history]);
  const activeDomain = domains.includes(domain) ? domain : domains[0];

  const points = useMemo(() => history
    .filter((h) => hostOf(h.data.url) === activeDomain)
    .sort((a, b) => new Date(a.analyzedAt) - new Date(b.analyzedAt))
    .map((h) => {
      const t = new Date(h.analyzedAt);
      return { label: `${t.toLocaleDateString(undefined, { day: "numeric", month: "short" })} ${t.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })}`, score: h.data.overall_geo_score };
    }), [history, activeDomain]);

  const rows = useMemo(() => {
    const needle = q.trim().toLowerCase();
    const list = history.filter((h) => !needle || h.data.url.toLowerCase().includes(needle) || (h.data.page?.title || "").toLowerCase().includes(needle) || (h.data.target_query || "").toLowerCase().includes(needle));
    const by = { newest: (a, b) => new Date(b.analyzedAt) - new Date(a.analyzedAt), highest: (a, b) => b.data.overall_geo_score - a.data.overall_geo_score, lowest: (a, b) => a.data.overall_geo_score - b.data.overall_geo_score };
    return [...list].sort(by[sort]);
  }, [history, q, sort]);

  function confirmDelete() {
    if (!toDelete) return;
    removeEntry(toDelete.id);   // updates the list and shows a notification
    setToDelete(null);
  }

  if (history.length === 0)
    return (
      <>
        <PageHeader title="Analysis History" description="Every website you analyze is saved here." />
        <Card><EmptyState icon={HistoryIcon} title="Nothing analyzed yet" actions={<Link className="btn" to="/overview">Analyze a website</Link>}>Every analysis you run is saved here so you can reopen the report or watch a page’s score change over time.</EmptyState></Card>
      </>
    );

  return (
    <>
      <PageHeader title="Analysis History" description={`${history.length} saved ${history.length === 1 ? "analysis" : "analyses"}`}
        actions={confirmClear ? (
          <><button className="btn btn-danger btn-sm" onClick={async () => { await clearHistory(); setConfirmClear(false); }}>Delete all {history.length}</button>
            <button className="btn btn-ghost btn-sm" onClick={() => setConfirmClear(false)}>Cancel</button></>
        ) : <button className="btn btn-secondary btn-sm" onClick={() => setConfirmClear(true)}>Clear history</button>} />

      <Card title="Score over time" aside={domains.length > 1 && (
        <select className="select compact" aria-label="Website" value={activeDomain} onChange={(e) => setDomain(e.target.value)}>
          {domains.map((d) => <option key={d}>{d}</option>)}
        </select>)}>
        {domains.length ? <TrendChart points={points} /> : <p className="muted">Analyze the same website more than once and its score trend appears here.</p>}
      </Card>

      <div className="toolbar">
        <div className="search"><Search size={16} aria-hidden="true" /><input type="search" aria-label="Search history" placeholder="Search by website, title or topic" value={q} onChange={(e) => setQ(e.target.value)} /></div>
        <select className="select compact" aria-label="Sort" value={sort} onChange={(e) => setSort(e.target.value)}>
          <option value="newest">Newest first</option><option value="highest">Highest score</option><option value="lowest">Lowest score</option>
        </select>
      </div>

      <Card flush>
        <div className="table-wrap">
          <table className="table">
            <caption className="sr-only">Previously analyzed websites</caption>
            <thead><tr><th>Website</th><th className="num">GEO score</th><th>Analyzed</th><th><span className="sr-only">Actions</span></th></tr></thead>
            <tbody>
              {rows.map((h) => (
                <tr key={h.id}>
                  <td><div className="cell-site"><strong>{h.data.page?.title || hostOf(h.data.url)}</strong><a className="site-url" href={h.data.url} target="_blank" rel="noreferrer">{h.data.url}</a></div></td>
                  <td className="num"><Pill tone={scoreTone(h.data.overall_geo_score)}>{fmtScore(h.data.overall_geo_score)}</Pill></td>
                  <td className="nowrap">{fmtDate(h.analyzedAt)}</td>
                  <td className="nowrap actions-cell">
                    <button className="btn btn-secondary btn-sm" onClick={() => { openEntry(h.id); navigate("/overview"); }}>View Report</button>
                    <button className="btn btn-secondary btn-sm" onClick={() => { downloadReport(h); toast.success("Report downloaded"); }}><Download size={14} aria-hidden="true" /> Download Report</button>
                    <button className="btn btn-danger btn-sm" onClick={() => setToDelete(h)}><Trash2 size={14} aria-hidden="true" /> Delete Report</button>
                  </td>
                </tr>
              ))}
              {rows.length === 0 && <tr><td colSpan={4} className="muted">No analyses match “{q}”.</td></tr>}
            </tbody>
          </table>
        </div>
      </Card>
      <div className="mt"><Callout tone={serverHistory ? "info" : "warn"}>
        {serverHistory
          ? "Saved reports are stored in the server database and copied to this browser, so they stay available across devices that use this server."
          : "The server database is not reachable right now, so new reports are kept in this browser only until the connection is restored."}
      </Callout></div>

      <Dialog open={!!toDelete} onClose={() => setToDelete(null)} title="Delete report" className="confirm">
        <p className="confirm-text">Are you sure you want to permanently delete this analysis report?</p>
        {toDelete && <p className="confirm-sub">{hostOf(toDelete.data.url)} · {fmtDate(toDelete.analyzedAt)}</p>}
        <div className="dialog-actions">
          <button className="btn btn-secondary" onClick={() => setToDelete(null)} autoFocus>Cancel</button>
          <button className="btn btn-danger-solid" onClick={confirmDelete}>Yes, Delete</button>
        </div>
      </Dialog>
    </>
  );
}
