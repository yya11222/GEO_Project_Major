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

  const bootstrapped = useRef(false);

  useEffect(() => { saveHistory(history); }, [history]);
  useEffect(() => { saveSettings(settings); }, [settings]);

  // On a fresh page load there is no "current" report yet. Open the newest saved
  // analysis so /report, /competitors and the topbar show real data immediately.
  useEffect(() => {
    if (bootstrapped.current || current || history.length === 0) return;
    bootstrapped.current = true;
    setCurrent(history[0]);
  }, [history, current]);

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
      setComparison(null);
      if (data.citation_prediction && typeof data.citation_prediction.probability === "number") {
        requested.current.add(entry.id);
        setPredictions((p) => ({ ...p, [entry.id]: { status: "ok", result: data.citation_prediction, source: "analysis" } }));
      }
      setStatus("idle");
      toast.success(`Analysis complete for ${hostOf(data.url)}`);
      return entry;
    } catch (e) {
      setError(e.message); setStatus("error");
      toast.error("The analysis could not be completed.");
      return null;
    }
  }, [toast]);

  /**
   * New analyses already carry citation_prediction from POST /analyze. Older
   * saved reports fall back to POST /predict using their stored features.
   */
  const ensurePrediction = useCallback((entry, force = false) => {
    if (!entry || requested.current.has(entry.id)) return;
    const inline = entry.data?.citation_prediction;
    if (!force) {
      if (inline && typeof inline.probability === "number") {
        requested.current.add(entry.id);
        setPredictions((p) => ({ ...p, [entry.id]: { status: "ok", result: inline, source: "analysis" } }));
        return;
      }
      if (entry.data && Object.prototype.hasOwnProperty.call(entry.data, "citation_prediction") && inline === null) {
        requested.current.add(entry.id);
        setPredictions((p) => ({
          ...p,
          [entry.id]: {
            status: "unavailable",
            message: entry.data.citation_prediction_error || "The citation model was unavailable when this page was analyzed.",
          },
        }));
        return;
      }
    }
    requested.current.add(entry.id);
    setPredictions((p) => ({ ...p, [entry.id]: { status: "loading" } }));
    predictCitation(entry.data)
      .then((result) => setPredictions((p) => ({ ...p, [entry.id]: { status: "ok", result, source: "predict" } })))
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
    setPredictions((p) => {
      const next = { ...p };
      delete next[entry.id];
      return next;
    });
    ensurePrediction(entry, true);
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
    requested.current.clear();
    setPredictions({});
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
