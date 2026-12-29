import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowUpRight, Minus, Plus, Search, TrendingUp, Users } from "lucide-react";
import { analyzeUrl, discoverCompetitors } from "../api/client";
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

/** Add a URL to the competitor list, filling the first empty slot or appending. */
function addCompetitorUrl(others, rawUrl, ownUrl) {
  const clean = normalizeUrl(rawUrl);
  if (!clean || clean === normalizeUrl(ownUrl || "")) return { others, added: false };
  const exists = others.some((o) => normalizeUrl(o) === clean);
  if (exists) return { others, added: false };
  const emptyIndex = others.findIndex((o) => !o.trim());
  if (emptyIndex >= 0) return { others: others.map((o, i) => (i === emptyIndex ? clean : o)), added: true };
  if (others.length >= MAX_COMPETITORS) return { others, added: false };
  return { others: [...others, clean], added: true };
}

export default function Competitors() {
  const { current, comparison, setComparison } = useAnalysis();
  const toast = useToast();
  const [own, setOwn] = useState(current?.data.url || "");
  const [others, setOthers] = useState(["", ""]);
  const [keyword, setKeyword] = useState(current?.data.target_query || "");
  const [err, setErr] = useState("");

  // Competitor discovery (live web search for top-ranking pages on the topic)
  const [discoverTopic, setDiscoverTopic] = useState(current?.data.target_query || "");
  const [discovery, setDiscovery] = useState(null);     // { status: "loading" | "done" | "error", candidates?, message?, topic? }
  const running = !!comparison?.running;

  // The current report may arrive after this page mounts (history loads async).
  // Prefill empty fields from it without overwriting anything the user typed.
  useEffect(() => {
    const d = current?.data;
    if (!d) return;
    setOwn((v) => v || d.url || "");
    setKeyword((v) => v || d.target_query || "");
    setDiscoverTopic((v) => v || d.target_query || "");
  }, [current]);
  const discovering = discovery?.status === "loading";
  const candidates = discovery?.candidates || [];

  async function findCompetitors(e) {
    e?.preventDefault?.();
    const topic = discoverTopic.trim();
    if (topic.length < 2) { setDiscovery({ status: "error", message: "Enter the topic you want competitors for (at least 2 characters)." }); return; }
    setDiscovery({ status: "loading" });
    try {
      const res = await discoverCompetitors({ keyword: topic, url: normalizeUrl(own) || "", limit: 6 });
      setDiscovery({ status: "done", candidates: res.candidates || [], message: res.message, topic: res.topic || topic, provider: res.provider, instance: res.instance });
    } catch (ex) {
      setDiscovery({ status: "error", message: ex.message });
    }
  }

  function chooseCandidate(url) {
    const result = addCompetitorUrl(others, url, own);
    if (!result.added) {
      toast.info(others.some((o) => normalizeUrl(o) === normalizeUrl(url)) ? "Already in your comparison list" : `You can compare up to ${MAX_COMPETITORS} competitors`);
      return;
    }
    setOthers(result.others);
    if (!keyword.trim()) setKeyword(discovery?.topic || discoverTopic.trim());
    toast.success(`${hostOf(url)} added to the comparison`);
  }

  function isChosen(url) {
    const clean = normalizeUrl(url);
    return others.some((o) => normalizeUrl(o) === clean);
  }

  async function run(e) {
    e.preventDefault();
    const ownUrl = normalizeUrl(own);
    const comps = others.map((o) => normalizeUrl(o)).filter(Boolean);
    if (!ownUrl) return setErr("Enter the address of your page.");
    if (!comps.length) return setErr("Add at least one competitor page — discover some above or paste a URL.");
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
        const data = reuse
          ? current.data
          : await analyzeUrl({ url: rows[i].url, keyword: shared, withRecommendations: false, withCompetitors: false, save: false });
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
  const latestDiscovery = current?.data?.competitors;
  const latestCandidates = latestDiscovery?.status === "ok" ? (latestDiscovery.candidates || []) : [];

  return (
    <>
      <PageHeader title="Competitor Analysis" description="Discover top-ranking pages for your topic, then compare them with your page — every page is checked the same way, against the same topic." />

      <Card title="Discover competitors" description="Searches the live web for top-ranking pages about a topic, excluding your own site and social/video networks. Nothing is invented — if search is unavailable you will see why." className="mb">
        <form className="discover-form" onSubmit={findCompetitors} noValidate>
          <div className="field grow">
            <label htmlFor="discover-topic">Topic to find competitors for</label>
            <input id="discover-topic" className="input" value={discoverTopic} onChange={(e) => setDiscoverTopic(e.target.value)} placeholder="e.g. how does search engine optimization work" />
          </div>
          <button className="btn" type="submit" disabled={discovering}>
            {discovering ? <><Spinner /> Searching</> : <><Search size={16} aria-hidden="true" /> Find competitors</>}
          </button>
        </form>

        {discovery?.status === "error" && (
          <div className="mt"><Callout tone="warn"><strong>Competitor discovery failed.</strong> {discovery.message}</Callout></div>
        )}

        {discovery?.status === "done" && candidates.length === 0 && (
          <div className="mt"><Callout tone="info"><strong>No usable competitor pages were found.</strong> {discovery.message || "Try a more specific topic, or paste competitor URLs manually below."}</Callout></div>
        )}

        {discovery?.status === "done" && candidates.length > 0 && (
          <div className="disc-result">
            <p className="small muted disc-meta">
              {candidates.length} top-ranking page{candidates.length === 1 ? "" : "s"} for “{discovery.topic}”{discovery.instance ? ` · via ${hostOf(discovery.instance)}` : ""}. Pick up to {MAX_COMPETITORS} to compare.
            </p>
            <ol className="disc-list">
              {candidates.map((c) => {
                const chosen = isChosen(c.url);
                return (
                  <li key={c.url}>
                    <span className="disc-pos">{c.position}</span>
                    <div className="disc-body">
                      <a href={c.url} target="_blank" rel="noreferrer" className="disc-title">{c.title || c.domain} <ArrowUpRight size={14} aria-hidden="true" /></a>
                      <span className="disc-domain">{c.domain}{pathOf(c.url) !== "/" ? pathOf(c.url) : ""}</span>
                      {c.snippet && <p className="disc-snippet">{c.snippet}</p>}
                    </div>
                    <button type="button" className={`btn btn-sm ${chosen ? "btn-secondary" : ""}`} disabled={chosen} onClick={() => chooseCandidate(c.url)}>
                      {chosen ? "Added" : <><Plus size={14} aria-hidden="true" /> Add</>}
                    </button>
                  </li>
                );
              })}
            </ol>
          </div>
        )}

        {latestCandidates.length > 0 && (
          <div className="disc-saved">
            <p className="small muted">From your current analysis of {hostOf(current.data.url)} ({latestCandidates.length} discovered for “{latestDiscovery.topic || current.data.target_query}”):</p>
            <div className="disc-chips">
              {latestCandidates.map((c) => {
                const chosen = isChosen(c.url);
                return (
                  <button type="button" key={c.url} className={`chip-btn ${chosen ? "on" : ""}`} disabled={chosen} onClick={() => chooseCandidate(c.url)} title={c.url}>
                    {chosen ? "Added" : <Plus size={13} aria-hidden="true" />} {c.domain}
                  </button>
                );
              })}
            </div>
            <Link className="card-link" to="/report">See the automatic comparison in your report</Link>
          </div>
        )}
      </Card>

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
            <span className="hint">Pages are analyzed one at a time with the same topic; each takes a few seconds. Comparison runs are not added to your analysis history.</span>
          </div>
        </form>
      </Card>

      {rows.length === 0 && (
        <Card className="mt">
          <div className="planned-note big"><Users size={22} aria-hidden="true" />
            <p>{current ? "Discover competitors for your topic above, add the ones you want, and press Compare pages." : <>Tip: <Link to="/analyze">analyze your own page</Link> first — this form then fills in your page and topic, and the report shows discovered competitors automatically.</>}</p></div>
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
                            <td className="num">{(r.data.page?.word_count ?? 0).toLocaleString()}</td>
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
