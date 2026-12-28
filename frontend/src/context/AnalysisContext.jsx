import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { analyzeUrl, predictCitation } from "../api/client";
import { HISTORY_MAX } from "../lib/constants";
import { hostOf } from "../lib/format";
import { loadHistory, loadSettings, saveHistory, saveSettings } from "../lib/storage";
import { useToast } from "./ToastContext";

const Ctx = createContext(null);
const uid = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 8);

export function AnalysisProvider({ children }) {
  const toast = useToast();
  const [current, setCurrent] = useState(null);           // { id, analyzedAt, data }
  const [history, setHistory] = useState(loadHistory);
  const [status, setStatus] = useState("idle");           // idle | loading | error
  const [error, setError] = useState(null);
  const [lastRequest, setLastRequest] = useState(null);
  const [comparison, setComparison] = useState(null);     // competitor run, kept across pages
  const [settings, setSettings] = useState(loadSettings);
  const [predictions, setPredictions] = useState({});     // { [entryId]: { status, result?, message? } }
  const requested = useRef(new Set());

  useEffect(() => { saveHistory(history); }, [history]);
  useEffect(() => { saveSettings(settings); }, [settings]);

  const analyze = useCallback(async (req) => {
    setStatus("loading"); setError(null); setLastRequest(req);
    try {
      const data = await analyzeUrl(req);
      const entry = { id: uid(), analyzedAt: new Date().toISOString(), data };
      setCurrent(entry);
      setHistory((h) => [entry, ...h].slice(0, HISTORY_MAX));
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
        ...p, [entry.id]: e.status === 404 || e.status === 405 ? { status: "unavailable" } : { status: "error", message: e.message },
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
    setHistory((h) => h.filter((x) => x.id !== id));
    setCurrent((c) => (c && c.id === id ? null : c));
    toast.success("Report deleted");
  }, [toast]);

  const clearHistory = useCallback(() => {
    setHistory([]); setCurrent(null); toast.info("History cleared");
  }, [toast]);

  const updateSettings = useCallback((patch) => setSettings((s) => ({ ...s, ...patch })), []);

  const value = useMemo(() => ({
    current, history, status, error, lastRequest, comparison, settings, predictions,
    analyze, openEntry, removeEntry, clearHistory, setComparison, updateSettings, ensurePrediction, retryPrediction,
  }), [current, history, status, error, lastRequest, comparison, settings, predictions,
       analyze, openEntry, removeEntry, clearHistory, updateSettings, ensurePrediction, retryPrediction]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAnalysis() {
  const v = useContext(Ctx);
  if (!v) throw new Error("useAnalysis must be used inside <AnalysisProvider>");
  return v;
}
