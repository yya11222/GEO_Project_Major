import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Globe } from "lucide-react";
import { useAnalysis } from "../context/AnalysisContext";
import { normalizeUrl } from "../lib/format";
import { Spinner } from "./ui";

/**
 * variant: "hero" (dark background, collapsed options) | "inline" (light, options always visible)
 * redirectTo: where to go while the analysis runs. Use the current page ("/analyze")
 * to keep the visitor on the Website Analysis screen and show progress there.
 */
export default function UrlForm({ variant = "inline", onDone, autoFocus = false, redirectTo = "/report" }) {
  const { analyze, status, settings } = useAnalysis();
  const navigate = useNavigate();
  const [url, setUrl] = useState("");
  const [keyword, setKeyword] = useState("");
  const [withRecs, setWithRecs] = useState(settings.includeRecommendations);
  const [withCompetitors, setWithCompetitors] = useState(settings.includeCompetitors);
  const [err, setErr] = useState("");
  const [more, setMore] = useState(variant !== "hero");
  const loading = status === "loading";
  const id = `url-${variant}`;

  async function submit(e) {
    e.preventDefault();
    const clean = normalizeUrl(url);
    if (!clean) { setErr("Enter a full web address, for example example.com/blog/post."); return; }
    setErr("");
    if (redirectTo) navigate(redirectTo);
    onDone?.();
    await analyze({ url: clean, keyword: keyword.trim(), withRecommendations: withRecs, withCompetitors });
  }

  return (
    <form className={`url-form ${variant}`} onSubmit={submit} noValidate>
      <div className="uf-main">
        <div className="uf-input">
          <Globe size={18} aria-hidden="true" />
          <label className="sr-only" htmlFor={id}>Website URL</label>
          <input id={id} type="text" inputMode="url" autoComplete="url" autoFocus={autoFocus}
                 placeholder="https://example.com/your-article" value={url}
                 onChange={(e) => setUrl(e.target.value)} aria-invalid={!!err}
                 aria-describedby={err ? `${id}-err` : undefined} />
        </div>
        <button className="btn btn-lg" type="submit" disabled={loading}>
          {loading ? <><Spinner /> Analyzing</> : "Analyze Website"}
        </button>
      </div>
      {err && <p id={`${id}-err`} className="field-error" role="alert">{err}</p>}

      {variant === "hero" && !more && (
        <button type="button" className="link-btn" onClick={() => setMore(true)}>Add a topic or options</button>
      )}
      {more && (
        <div className="uf-more">
          <div className="field">
            <label htmlFor={`${id}-kw`}>What should this page be found for? <span className="opt">optional</span></label>
            <input id={`${id}-kw`} className="input" type="text" placeholder="e.g. how to apply for a passport in Nepal"
                   value={keyword} onChange={(e) => setKeyword(e.target.value)} />
            <span className="hint">If you leave this empty, the page’s main heading is used.</span>
          </div>
          <label className="check">
            <input type="checkbox" checked={withRecs} onChange={(e) => setWithRecs(e.target.checked)} />
            <span>Include AI recommendations<br /><span className="hint">Takes a few extra seconds; falls back to measured rules if the AI service is unavailable.</span></span>
          </label>
          <label className="check">
            <input type="checkbox" checked={withCompetitors} onChange={(e) => setWithCompetitors(e.target.checked)} />
            <span>Discover top-ranking competitors<br /><span className="hint">Searches for real pages about the same topic so you can benchmark against them.</span></span>
          </label>
        </div>
      )}
    </form>
  );
}
