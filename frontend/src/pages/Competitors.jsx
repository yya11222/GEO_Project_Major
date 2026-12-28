import { useState } from "react";
import { Link } from "react-router-dom";
import { Minus, Plus, TrendingUp, Users } from "lucide-react";
import { analyzeUrl } from "../api/client";
import { useAnalysis } from "../context/AnalysisContext";
import { useToast } from "../context/ToastContext";
import { SIGNALS } from "../lib/constants";
import { C } from "../lib/colors";
import { fmtScore, hostOf, normalizeUrl, pathOf, scoreTone } from "../lib/format";
import { Badge, Callout, Card, PageHeader, Pill, Spinner } from "../components/ui";
import ScoreRing from "../components/ScoreRing";
import { ComparisonChart, RadarProfile } from "../components/Charts";

const MAX_COMPETITORS = 4;
const signed = (n) => (n > 0 ? `+${n.toFixed(1)}` : n < 0 ? `−${Math.abs(n).toFixed(1)}` : "0.0");

export default function Competitors() {
  const { current, comparison, setComparison } = useAnalysis();
  const toast = useToast();
  const [own, setOwn] = useState(current?.data.url || "");
  const [others, setOthers] = useState(["", ""]);
  const [keyword, setKeyword] = useState(current?.data.target_query || "");
  const [err, setErr] = useState("");
  const running = !!comparison?.running;

  async function run(e) {
    e.preventDefault();
    const ownUrl = normalizeUrl(own);
    const comps = others.map((o) => normalizeUrl(o)).filter(Boolean);
    if (!ownUrl) return setErr("Enter the address of your page.");
    if (!comps.length) return setErr("Add at least one competitor page.");
    setErr("");

    let rows = [{ url: ownUrl, isYou: true, status: "queued" }, ...comps.map((url) => ({ url, isYou: false, status: "queued" }))];
    let shared = keyword.trim();
    const push = (r) => setComparison({ running: r, keyword: shared, rows });
    push(true);

    for (let i = 0; i < rows.length; i++) {
      rows = rows.map((r, j) => (j === i ? { ...r, status: "running" } : r));
      push(true);
      try {
        const reuse = i === 0 && current && current.data.url === rows[0].url && (!shared || shared === current.data.target_query);
        const data = reuse ? current.data : await analyzeUrl({ url: rows[i].url, keyword: shared, withRecommendations: false });
        if (i === 0 && !shared) shared = data.target_query; // competitors are scored against the same topic
        rows = rows.map((r, j) => (j === i ? { ...r, status: "done", data } : r));
      } catch (ex) {
        rows = rows.map((r, j) => (j === i ? { ...r, status: "error", error: ex.message } : r));
      }
      push(i < rows.length - 1);
    }
    const ok = rows.filter((r) => r.status === "done").length;
    ok === rows.length ? toast.success("Comparison complete") : toast.error(`${rows.length - ok} page(s) could not be analyzed`);
  }

  const rows = comparison?.rows || [];
  const done = rows.filter((r) => r.status === "done").sort((a, b) => b.data.overall_geo_score - a.data.overall_geo_score);
  const you = done.find((r) => r.isYou);
  const rivals = done.filter((r) => !r.isYou);
  const failed = rows.filter((r) => r.status === "error");
  const label = (r) => (r.isYou ? `${hostOf(r.url)} (you)` : hostOf(r.url));
  const chartRows = done.map((r) => ({ label: label(r), signals: r.data.signals }));

  const gaps = you && rivals.length ? SIGNALS.map((s) => {
    const best = rivals.reduce((a, b) => (b.data.signals[s.key] > a.data.signals[s.key] ? b : a));
    return { s, yours: you.data.signals[s.key], best: best.data.signals[s.key], who: hostOf(best.url) };
  }) : [];
  const strengths = gaps.filter((g) => g.yours >= g.best);
  const weaknesses = gaps.filter((g) => g.yours < g.best).sort((a, b) => (a.yours - a.best) - (b.yours - b.best));
  const rank = you ? done.findIndex((r) => r.isYou) + 1 : null;
  const top = rivals[0];

  return (
    <>
      <PageHeader title="Competitor Analysis" description="Every page is checked the same way, against the same topic, so the scores are comparable." />

      <Card title="Pages to compare">
        <form onSubmit={run} className="cmp-form" noValidate>
          <div className="field">
            <label htmlFor="own">Your page</label>
            <input id="own" className="input" value={own} onChange={(e) => setOwn(e.target.value)} placeholder="https://yoursite.com/page" />
          </div>
          <div className="field">
            <label htmlFor="ckw">Topic <span className="opt">optional</span></label>
            <input id="ckw" className="input" value={keyword} onChange={(e) => setKeyword(e.target.value)} placeholder="Defaults to your page’s main heading" />
          </div>
          <div className="field full">
            <span className="field-label">Competitor pages</span>
            {others.map((v, i) => (
              <div className="cmp-row" key={i}>
                <input className="input" aria-label={`Competitor ${i + 1}`} value={v} placeholder="https://competitor.com/page"
                       onChange={(e) => setOthers((o) => o.map((x, j) => (j === i ? e.target.value : x)))} />
                <button type="button" className="icon-btn" aria-label={`Remove competitor ${i + 1}`} disabled={others.length === 1}
                        onClick={() => setOthers((o) => o.filter((_, j) => j !== i))}><Minus size={16} /></button>
              </div>
            ))}
            {others.length < MAX_COMPETITORS && (
              <button type="button" className="btn btn-ghost btn-sm self-start" onClick={() => setOthers((o) => [...o, ""])}><Plus size={16} /> Add competitor</button>
            )}
          </div>
          {err && <p className="field-error full" role="alert">{err}</p>}
          <div className="full cmp-actions">
            <button className="btn" type="submit" disabled={running}>{running ? <><Spinner /> Comparing</> : "Compare pages"}</button>
            <span className="hint">Pages are analyzed one at a time; each takes a few seconds.</span>
          </div>
        </form>
      </Card>

      {rows.length === 0 && (
        <Card className="mt">
          <div className="planned-note big"><Users size={22} aria-hidden="true" />
            <p>{current ? "Add one or more competitor pages above and press Compare pages." : <>Tip: <Link to="/overview">analyze your own page</Link> first and this form fills in your page and its topic.</>}</p></div>
        </Card>
      )}

      {rows.length > 0 && (
        <div className="stack mt" aria-live="polite">
          {(running || failed.length > 0) && (
            <Card title="Progress">
              <ul className="progress">
                {rows.map((r, i) => (
                  <li key={i}>
                    <span className="break">{hostOf(r.url)}{pathOf(r.url)}{r.isYou && " (you)"}</span>
                    {r.status === "running" && <span className="muted inline"><Spinner size={14} /> Analyzing</span>}
                    {r.status === "queued" && <span className="muted">Waiting</span>}
                    {r.status === "done" && <Badge variant="success">Done</Badge>}
                    {r.status === "error" && <span className="err-text">{r.error}</span>}
                  </li>
                ))}
              </ul>
            </Card>
          )}

          {done.length > 0 && (
            <>
              {you && rivals.length > 0 && (
                <Callout tone="info">
                  Your page ranks <strong>#{rank} of {done.length}</strong>.{" "}
                  {top && (you.data.overall_geo_score >= top.data.overall_geo_score
                    ? "It leads the comparison."
                    : <>The top page, {hostOf(top.url)}, scores {fmtScore(top.data.overall_geo_score - you.data.overall_geo_score)} points higher.</>)}
                </Callout>
              )}

              <div className="cmp-cards">
                {done.map((r, i) => (
                  <article key={r.url} className={`cmp-card ${r.isYou ? "you" : ""}`}>
                    <header><span className="rank">#{i + 1}</span>{r.isYou && <Badge variant="teal">You</Badge>}</header>
                    <ScoreRing value={r.data.overall_geo_score} size={104} stroke={9} />
                    <strong className="cmp-site">{hostOf(r.url)}</strong>
                    <span className="cmp-path">{pathOf(r.url) || "/"}</span>
                    <ul className="cmp-dims">
                      {SIGNALS.map((s, k) => <li key={s.key}><span><i style={{ background: C.dims[k] }} />{s.label}</span><b>{fmtScore(r.data.signals[s.key], 0)}</b></li>)}
                    </ul>
                  </article>
                ))}
              </div>

              <div className="row-2">
                <Card title="Areas side by side" description="Dimension-by-dimension comparison"><ComparisonChart rows={chartRows} /></Card>
                <Card title="Performance profile" description={you && top ? `You compared with ${hostOf(top.url)}` : undefined}>
                  <RadarProfile height={320} series={you && top
                    ? [{ name: "You", signals: you.data.signals, color: C.teal }, { name: hostOf(top.url), signals: top.data.signals, color: C.violet }]
                    : done.slice(0, 3).map((r, i) => ({ name: hostOf(r.url), signals: r.data.signals, color: C.series[i] }))} />
                </Card>
              </div>

              {you && rivals.length > 0 && (
                <div className="row-2">
                  <Card title="Strengths" description="Areas where you match or beat every competitor">
                    {strengths.length === 0 ? <p className="muted">No area where you lead yet.</p> : (
                      <ul className="sw-list good">{strengths.map(({ s, yours, best }) => <li key={s.key}><TrendingUp size={16} aria-hidden="true" /><span><b>{s.label}</b> {fmtScore(yours)} vs best competitor {fmtScore(best)}</span></li>)}</ul>
                    )}
                  </Card>
                  <Card title="Weaknesses" description="Where the best competitor is ahead">
                    {weaknesses.length === 0 ? <p className="muted">You are ahead or level in every area.</p> : (
                      <ul className="sw-list bad">{weaknesses.map(({ s, yours, best, who }) => <li key={s.key}><Minus size={16} aria-hidden="true" /><span><b>{s.label}</b> {fmtScore(yours)} vs {fmtScore(best)} ({who}), gap {signed(yours - best)}</span></li>)}</ul>
                    )}
                  </Card>
                </div>
              )}

              <Card title="Ranking" flush>
                <div className="table-wrap">
                  <table className="table">
                    <thead><tr><th>Rank</th><th>Page</th><th className="num">GEO score</th>
                      {SIGNALS.map((s) => <th key={s.key} className="num">{s.label}</th>)}
                      <th className="num">Words</th><th className="num">vs. you</th></tr></thead>
                    <tbody>
                      {done.map((r, i) => {
                        const delta = you ? r.data.overall_geo_score - you.data.overall_geo_score : null;
                        return (
                          <tr key={r.url} className={r.isYou ? "you" : ""}>
                            <td>{i + 1}</td>
                            <td><div className="cell-site"><strong>{hostOf(r.url)}{r.isYou && <> <Badge variant="teal">You</Badge></>}</strong><span>{pathOf(r.url) || "/"}</span></div></td>
                            <td className="num"><Pill tone={scoreTone(r.data.overall_geo_score)}>{fmtScore(r.data.overall_geo_score)}</Pill></td>
                            {SIGNALS.map((s) => <td key={s.key} className="num">{fmtScore(r.data.signals[s.key])}</td>)}
                            <td className="num">{r.data.page.word_count.toLocaleString()}</td>
                            <td className={`num delta ${delta > 0 ? "pos" : delta < 0 ? "neg" : ""}`}>{r.isYou || delta === null ? "—" : signed(delta)}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </Card>
            </>
          )}
        </div>
      )}
    </>
  );
}
