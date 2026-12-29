import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { analyzeUrl, clearAnalyses, deleteAnalysis, listAnalyses, predictCitation } from "../api/client";
import { HISTORY_MAX } from "../lib/constants";
import { hostOf } from "../lib/format";
import { loadHistory, loadSettings, saveHistory, saveSettings } from "../lib/storage";
import { useToast } from "./ToastContext";

const Ctx = createContext(null);
const uid = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 8);

/** Convert a row from GET /analyses into the entry shape used across the UI. */
function fromServer(row) {
  return {
    id: `db-${row.id}`,
    dbId: row.id,
    analyzedAt: row.created_at || new Date().toISOString(),
    data: row.result || {},
  };
}

const newestFirst = (a, b) => new Date(b.analyzedAt) - new Date(a.analyzedAt);

export function AnalysisProvider({ children }) {
  const toast = useToast();
  const [current, setCurrent] = useState(null);           // { id, dbId?, analyzedAt, data }
  const [history, setHistory] = useState(loadHistory);
  const [serverHistory, setServerHistory] = useState(false); // true once the database list loaded
  const [status, setStatus] = useState("idle");           // idle | loading | error
  const [error, setError] = useState(null);
  const [lastRequest, setLastRequest] = useState(null);
  const [comparison, setComparison] = useState(null);     // competitor run, kept across pages
  const [settings, setSettings] = useState(loadSettings);
  const [predictions, setPredictions] = useState({});     // { [entryId]: { status, result?, message? } }
  const requested = useRef(new Set());

  useEffect(() => { saveHistory(history); }, [history]);
  useEffect(() => { saveSettings(settings); }, [settings]);

  // Load saved reports from the server database. If the database is not reachable,
  // the local browser history stays in place so recent reports still open.
  useEffect(() => {
    let alive = true;
    listAnalyses(HISTORY_MAX)
      .then((rows) => {
        if (!alive || !Array.isArray(rows)) return;
        setServerHistory(true);
        const remote = rows.map(fromServer).filter((e) => e.data && e.data.url);
        setHistory((prev) => {
          // Keep analyses made while the database was unavailable; they have no dbId.
          const localOnly = prev.filter((h) => !h.dbId);
          return [...remote, ...localOnly].sort(newestFirst).slice(0, HISTORY_MAX);
        });
      })
      .catch(() => { /* offline or database not configured: use local history */ });
    return () => { alive = false; };
  }, []);

  const analyze = useCallback(async (req) => {
    setStatus("loading"); setError(null); setLastRequest(req);
    try {
      const data = await analyzeUrl(req);
      const entry = {
        id: data.id ? `db-${data.id}` : uid(),
        dbId: data.id || null,
        analyzedAt: data.created_at || new Date().toISOString(),
        data,
      };
      setCurrent(entry);
      setHistory((h) => [entry, ...h.filter((x) => x.id !== entry.id)].sort(newestFirst).slice(0, HISTORY_MAX));
      setStatus("idle");
      toast.success(`Analysis complete for ${hostOf(data.url)}`);
      return entry;
    } catch (e) {
      setError(e.message); setStatus("error");
      toast.error("The analysis could not be completed.");
      return null;
    }
  }, [toast]);

  const ensurePrediction = useCallback((entry) => {
    if (!entry || requested.current.has(entry.id)) return;
    requested.current.add(entry.id);
    setPredictions((p) => ({ ...p, [entry.id]: { status: "loading" } }));
    predictCitation(entry.data)
      .then((result) => setPredictions((p) => ({ ...p, [entry.id]: { status: "ok", result } })))
      .catch((e) => setPredictions((p) => ({
        ...p,
        [entry.id]: e.status === 404 || e.status === 405 || e.status === 503
          ? { status: "unavailable", message: e.message }
          : { status: "error", message: e.message },
      })));
  }, []);

  const retryPrediction = useCallback((entry) => {
    if (!entry) return;
    requested.current.delete(entry.id);
    ensurePrediction(entry);
  }, [ensurePrediction]);

  const openEntry = useCallback((id) => {
    const found = history.find((h) => h.id === id);
    if (found) { setCurrent(found); setStatus("idle"); setError(null); }
    return found;
  }, [history]);

  const removeEntry = useCallback((id) => {
    const entry = history.find((h) => h.id === id);
    setHistory((h) => h.filter((x) => x.id !== id));
    setCurrent((c) => (c && c.id === id ? null : c));
    toast.success("Report deleted");
    if (entry?.dbId) {
      deleteAnalysis(entry.dbId).catch(() => {
        toast.error("The report was removed here, but the server copy could not be deleted.");
      });
    }
  }, [history, toast]);

  const clearHistory = useCallback(async () => {
    const hasRemote = history.some((h) => h.dbId);
    if (hasRemote) {
      try {
        await clearAnalyses();
      } catch {
        toast.error("Could not clear the saved reports on the server. Nothing was deleted.");
        return false;
      }
    }
    setHistory([]); setCurrent(null); toast.info("History cleared");
    return true;
  }, [history, toast]);

  const updateSettings = useCallback((patch) => setSettings((s) => ({ ...s, ...patch })), []);

  const value = useMemo(() => ({
    current, history, serverHistory, status, error, lastRequest, comparison, settings, predictions,
    analyze, openEntry, removeEntry, clearHistory, setComparison, updateSettings, ensurePrediction, retryPrediction,
  }), [current, history, serverHistory, status, error, lastRequest, comparison, settings, predictions,
       analyze, openEntry, removeEntry, clearHistory, updateSettings, ensurePrediction, retryPrediction]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAnalysis() {
  const v = useContext(Ctx);
  if (!v) throw new Error("useAnalysis must be used inside <AnalysisProvider>");
  return v;
}
