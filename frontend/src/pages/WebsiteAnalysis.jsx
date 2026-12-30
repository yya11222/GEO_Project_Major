import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, CheckCircle2, Clock3, RefreshCw, ScanSearch, Target, Users, Sparkles, FileSearch } from "lucide-react";
import { useAnalysis } from "../context/AnalysisContext";
import { fmtDate, fmtScore, hostOf, scoreTone } from "../lib/format";
import { Badge, Callout, Card, ErrorState, PageHeader, Pill, Spinner } from "../components/ui";
import ScoreRing from "../components/ScoreRing";
import UrlForm from "../components/UrlForm";

const STAGES = [
  { title: "Fetching and reading the page", detail: "Validating the public URL, downloading the HTML and extracting the main text.", at: 0 },
  { title: "Retrieving the answer passage and measuring evidence", detail: "Finding the passage that best matches the topic and counting its statistics, quotations, inline source citations and readability.", at: 2 },
  { title: "Scoring GEO and citation likelihood", detail: "Combining the five weighted passage-evidence signals and running the XGBoost citation model.", at: 6 },
  { title: "Finding competitors and recommendations", detail: "Searching for top-ranking pages on the same topic and generating prioritized advice.", at: 11 },
];

const INCLUDED = [
  { icon: Target, text: "Weighted GEO score with the raw evidence behind all five passage signals and the retrieved passage itself" },
  { icon: Sparkles, text: "Citation probability estimate, SHAP-style feature contributions and model quality notes" },
  { icon: Users, text: "Real competitor discovery and a side-by-side comparison on the same topic" },
  { icon: FileSearch, text: "Prioritized recommendations, saved report history and a downloadable summary" },
];

function AnalysisProgress({ request }) {
  const [elapsed, setElapsed] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => setElapsed((n) => n + 1), 1000);
    return () => clearInterval(timer);
  }, []);
  const active = STAGES.reduce((acc, s, i) => (elapsed >= s.at ? i : acc), 0);
  const host = request?.url ? hostOf(request.url) : "the page";

  return (
    <Card className="progress-card">
      <div className="progress-head" role="status" aria-live="polite">
        <span className="progress-spin"><Spinner size={22} /></span>
        <div>
          <h2>Analyzing {host}</h2>
          <p className="muted">One request runs the whole pipeline. The first analysis can take up to a minute while language models load.</p>
        </div>
        <span className="progress-time"><Clock3 size={14} aria-hidden="true" /> {elapsed}s</span>
      </div>

      <ol className="stage-list" aria-label="Analysis stages">
        {STAGES.map((s, i) => {
          const state = i < active ? "done" : i === active ? "active" : "pending";
          return (
            <li key={s.title} className={state}>
              <span className="stage-dot" aria-hidden="true">{state === "done" ? <CheckCircle2 size={16} /> : i + 1}</span>
              <div>
                <strong>{s.title}</strong>
                <p>{s.detail}</p>
              </div>
              <span className="stage-state">{state === "done" ? "Done" : state === "active" ? "In progress" : "Waiting"}</span>
            </li>
          );
        })}
      </ol>

      <p className="small muted progress-foot">
        {request?.keyword ? `Topic: “${request.keyword}” · ` : ""}
        {request?.withRecommendations === false ? "AI recommendations off · " : "AI recommendations on · "}
        {request?.withCompetitors === false ? "Competitor discovery off" : "Competitor discovery on"}
      </p>
    </Card>
  );
}

export default function WebsiteAnalysis() {
  const { current, status, error, lastRequest, analyze } = useAnalysis();
  const resultRef = useRef(null);
  const prevStatus = useRef(status);

  useEffect(() => {
    if (prevStatus.current === "loading" && status !== "loading") {
      const t = setTimeout(() => resultRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" }), 80);
      prevStatus.current = status;
      return () => clearTimeout(t);
    }
    prevStatus.current = status;
  }, [status]);

  const d = current?.data;
  const tone = d ? scoreTone(d.overall_geo_score) : "none";
  const pred = d?.citation_prediction;
  const recs = d?.recommendations?.length || 0;
  const comps = d?.competitors?.candidates?.length || 0;

  return (
    <>
      <PageHeader
        title="Website Analysis"
        description="Enter a page URL to run the full GEO pipeline: score, citation estimate, competitors and recommendations."
        actions={current && status !== "loading" ? <Link className="btn btn-secondary" to="/report">Open current report <ArrowRight size={16} /></Link> : null}
      />

      <div className="analyze-layout">
        <div className="stack">
          <Card title="Analyze a page" description="Public http(s) pages only. Private and local network addresses are rejected.">
            <UrlForm variant="inline" redirectTo="/analyze" autoFocus />
          </Card>

          {status === "loading" && <AnalysisProgress request={lastRequest} />}

          {status === "error" && (
            <div ref={resultRef}>
              <Card>
                <ErrorState
                  title="The analysis could not be completed"
                  message={<>{error}{lastRequest?.url ? <><br /><span className="small">Page: {lastRequest.url}</span></> : null}</>}
                  actions={lastRequest && <button className="btn" onClick={() => analyze(lastRequest)}><RefreshCw size={16} /> Try again</button>}
                />
              </Card>
            </div>
          )}

          {status === "idle" && current && d && (
            <div ref={resultRef}>
              <section className="analysis-result" aria-label="Latest analysis result">
                <div className="ar-main">
                  <div className="ar-badges">
                    <Badge variant="success"><CheckCircle2 size={13} aria-hidden="true" /> Analysis complete</Badge>
                    <span>{fmtDate(current.analyzedAt)}</span>
                  </div>
                  <h2>{d.page?.title || hostOf(d.url)}</h2>
                  <a className="ar-url" href={d.url} target="_blank" rel="noreferrer">{d.url}</a>
                  <p className="ar-topic">Topic: “{d.target_query || "—"}”</p>
                  <div className="ar-facts">
                    <div><span>Citation estimate</span><strong>{pred && typeof pred.probability === "number" ? `${Math.round(pred.probability * 100)}%` : "Unavailable"}</strong></div>
                    <div><span>Recommendations</span><strong>{recs || "None"}</strong></div>
                    <div><span>Competitors found</span><strong>{comps || "None"}</strong></div>
                  </div>
                  {d.persistence_error && <p className="small ar-warn">Saved in this browser only — database persistence failed: {String(d.persistence_error).slice(0, 140)}</p>}
                  <div className="sh-actions">
                    <Link className="btn" to="/report">Open full GEO report <ArrowRight size={16} aria-hidden="true" /></Link>
                    <Link className="btn btn-outline-light" to="/competitors">Competitor analysis</Link>
                  </div>
                </div>
                <div className="sh-gauge">
                  <ScoreRing value={d.overall_geo_score} size={188} stroke={14} onDark />
                  <Pill tone={tone}>{tone === "good" ? "Well optimized" : tone === "warn" ? "Partly optimized" : "Needs work"}</Pill>
                </div>
              </section>
            </div>
          )}
        </div>

        <aside className="stack">
          <Card title="What you get" description="Every completed analysis includes">
            <ul className="included-list">
              {INCLUDED.map(({ icon: Icon, text }) => (
                <li key={text}><span className="included-ico"><Icon size={16} aria-hidden="true" /></span><span>{text}</span></li>
              ))}
            </ul>
          </Card>
          <Card title="Good to know">
            <ul className="tips-list">
              <li><strong>Topic matters.</strong> Passage retrieval (answer relevance), competitor discovery and comparison all use the topic you enter. Leave it blank and CITELINE uses the page’s main heading.</li>
              <li><strong>Some pages block bots.</strong> If a site refuses automated requests you will get a clear fetch error instead of a partial or invented report.</li>
              <li><strong>Honest AI fallback.</strong> If Gemini is unavailable, recommendations come from measured rules and are labelled as rule-based.</li>
            </ul>
          </Card>
          {current && status === "idle" && (
            <Callout tone="info">
              Looking for a previous page? Open <Link to="/history">Analysis History</Link> to reopen any saved report.
            </Callout>
          )}
        </aside>
      </div>
    </>
  );
}
