import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowUpRight, Info, RefreshCw, Users } from "lucide-react";
import { comparePages } from "../api/client";
import { SIGNALS } from "../lib/constants";
import { C } from "../lib/colors";
import { fmtScore, hostOf, pathOf, scoreTone } from "../lib/format";
import { Badge, Callout, Card, Pill, Spinner } from "./ui";
import { ComparisonChart } from "./Charts";

const AUTO_COMPARE_COUNT = 3;
const signed = (n) => (n > 0 ? `+${n.toFixed(1)}` : n < 0 ? `−${Math.abs(n).toFixed(1)}` : "0.0");

/**
 * Discovered competitor landscape from the analysis, plus an on-demand real
 * comparison. Results are computed live through POST /compare and are never
 * inserted into analysis history.
 */
export default function CompetitorPanel({ entry }) {
  const d = entry?.data || {};
  const discovery = d.competitors || null;
  const candidates = discovery?.candidates || [];
  const topic = d.target_query || discovery?.topic || "";
  const topUrls = candidates.slice(0, AUTO_COMPARE_COUNT).map((c) => c.url);
  const signature = `${entry?.id || "none"}|${topUrls.join("|")}|${topic}`;

  const [state, setState] = useState({ status: "idle", rows: [], error: "" });
  const started = useRef(null);
  const currentSignature = useRef(signature);
  currentSignature.current = signature;

  async function execute(urls, sig) {
    setState({ status: "running", rows: [], error: "" });
    try {
      const payload = await comparePages({ urls, keyword: topic });
      if (currentSignature.current !== sig) return;
      const rows = (payload.rows || []).map((row, i) => ({
        url: row.url || urls[i],
        ok: !!row.ok,
        data: row.data || null,
        error: row.error || "",
      }));
      setState({ status: "done", rows, error: "" });
    } catch (e) {
      if (currentSignature.current !== sig) return;
      setState({ status: "error", rows: [], error: e.message });
    }
  }

  useEffect(() => {
    if (!entry) return;
    if (started.current === signature) return;
    started.current = signature;
    if (!topUrls.length) { setState({ status: "idle", rows: [], error: "" }); return; }
    execute(topUrls, signature);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [signature]);

  if (!discovery) {
    return (
      <Card>
        {d.competitors_skipped ? (
          <div className="planned-note big">
            <Info size={22} aria-hidden="true" />
            <div>
              <p>Competitor discovery was switched off for this analysis. You can still find and compare pages from the Competitor Analysis page.</p>
              <div style={{ marginTop: 14 }}><Link className="btn btn-secondary btn-sm" to="/competitors">Open Competitor Analysis</Link></div>
            </div>
          </div>
        ) : (
          <div className="planned-note big">
            <Users size={22} aria-hidden="true" />
            <div>
              <p>This saved report was created before automatic competitor discovery. Re-run the analysis to find competitors, or compare pages manually.</p>
              <div style={{ marginTop: 14 }}><Link className="btn btn-secondary btn-sm" to="/competitors">Compare manually</Link></div>
            </div>
          </div>
        )}
      </Card>
    );
  }

  if (discovery.status !== "ok" || candidates.length === 0) {
    return (
      <Card>
        <Callout tone={discovery.status === "unavailable" ? "warn" : "info"}>
          <strong>{discovery.status === "unavailable" ? "Competitor discovery is unavailable." : "No competitors found automatically."}</strong>{" "}
          {discovery.message || "Search returned no usable pages for this topic."}
          {Array.isArray(discovery.errors) && discovery.errors.length > 0 && (
            <span className="block small" style={{ marginTop: 6 }}>Provider detail: {discovery.errors[0]}</span>
          )}
          <div style={{ marginTop: 12 }}>
            <Link className="btn btn-secondary btn-sm" to="/competitors">Find and compare competitors</Link>
          </div>
        </Callout>
      </Card>
    );
  }

  const okRows = state.rows.filter((r) => r.ok && r.data);
  const failedRows = state.rows.filter((r) => !r.ok);
  const ranked = [
    { url: d.url, isYou: true, data: d },
    ...okRows.map((r) => ({ url: r.url, isYou: false, data: r.data })),
  ].sort((a, b) => b.data.overall_geo_score - a.data.overall_geo_score);
  const you = ranked.find((r) => r.isYou);
  const rivals = ranked.filter((r) => !r.isYou);
  const rank = you ? ranked.findIndex((r) => r.isYou) + 1 : null;
  const top = ranked[0];
  const gaps = you && rivals.length ? SIGNALS.map((s) => {
    const best = rivals.reduce((a, b) => (b.data.signals?.[s.key] > a.data.signals?.[s.key] ? b : a));
    const yours = you.data.signals?.[s.key] ?? 0;
    const bestScore = best.data.signals?.[s.key] ?? 0;
    return { s, yours, best: bestScore, who: hostOf(best.url), gap: yours - bestScore };
  }) : [];
  const chartRows = ranked.map((r) => ({ label: r.isYou ? "You" : hostOf(r.url), signals: r.data.signals }));

  return (
    <>
      <Card
        title="Discovered competitors"
        description={`Top-ranking pages for “${discovery.topic || topic}” · source: ${discovery.provider || "web search"}${discovery.instance ? ` (${hostOf(discovery.instance)})` : ""}`}
        aside={<Badge variant="neutral">{candidates.length} found</Badge>}
      >
        <ol className="disc-list">
          {candidates.map((c) => (
            <li key={c.url}>
              <span className="disc-pos">{c.position}</span>
              <div className="disc-body">
                <a href={c.url} target="_blank" rel="noreferrer" className="disc-title">
                  {c.title || c.domain} <ArrowUpRight size={14} aria-hidden="true" />
                </a>
                <span className="disc-domain">{c.domain}{pathOf(c.url) !== "/" ? pathOf(c.url) : ""}</span>
                {c.snippet && <p className="disc-snippet">{c.snippet}</p>}
              </div>
              {topUrls.includes(c.url) && <Badge variant="teal">Compared</Badge>}
            </li>
          ))}
        </ol>
      </Card>

      <div className="mt">
        {state.status === "running" && (
          <Card>
            <p className="loading-note" role="status" style={{ marginBottom: 0 }}>
              <Spinner /> Comparing your page with the top {topUrls.length} discovered competitor{topUrls.length === 1 ? "" : "s"} on the same topic…
            </p>
          </Card>
        )}

        {state.status === "error" && (
          <Callout tone="bad">
            <strong>The competitor comparison failed.</strong> {state.error}
            <div style={{ marginTop: 12 }}>
              <button className="btn btn-secondary btn-sm" onClick={() => execute(topUrls, signature)}>
                <RefreshCw size={14} /> Try again
              </button>
            </div>
          </Callout>
        )}

        {state.status === "done" && okRows.length === 0 && (
          <Callout tone="warn">
            <strong>None of the discovered pages could be fetched for comparison.</strong>{" "}
            {failedRows[0]?.error || "The sites may block automated requests."} You can still compare other pages manually.
            <div style={{ marginTop: 12 }}><Link className="btn btn-secondary btn-sm" to="/competitors">Compare pages manually</Link></div>
          </Callout>
        )}

        {state.status === "done" && okRows.length > 0 && you && (
          <div className="stack">
            <Callout tone="info">
              Your page ranks <strong>#{rank} of {ranked.length}</strong> against the top discovered {okRows.length === 1 ? "competitor" : "competitors"} for “{discovery.topic || topic}”.{" "}
              {top?.isYou
                ? "It leads this comparison on overall GEO score."
                : top && <>The leader, {hostOf(top.url)}, scores {fmtScore(top.data.overall_geo_score)} vs {fmtScore(d.overall_geo_score)} for your page ({signed(d.overall_geo_score - top.data.overall_geo_score)}).</>}
            </Callout>

            {failedRows.length > 0 && (
              <Callout tone="warn">
                <strong>{failedRows.length} discovered page{failedRows.length === 1 ? "" : "s"} could not be analyzed</strong> and {failedRows.length === 1 ? "was" : "were"} left out: {failedRows.map((r) => hostOf(r.url)).join(", ")}. {failedRows[0].error}
              </Callout>
            )}

            <div className="row-1-2">
              <Card title="Areas side by side" description="Same scoring pipeline, same topic">
                <ComparisonChart rows={chartRows} />
              </Card>
              <Card title="Gap to the best competitor" description="Positive means you lead that area">
                <ul className="gap-list">
                  {gaps.map(({ s, yours, best, who, gap }) => (
                    <li key={s.key}>
                      <span className="gap-name">{s.label}</span>
                      <span className="gap-vals">{fmtScore(yours)} <i>vs</i> {fmtScore(best)} <small className="muted">({who})</small></span>
                      <span className={`badge ${gap >= 0 ? "success" : gap > -10 ? "warning" : "error"}`}>{signed(gap)}</span>
                    </li>
                  ))}
                </ul>
              </Card>
            </div>

            <Card title="Comparison ranking" flush>
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>Rank</th><th>Page</th><th className="num">GEO score</th>
                      {SIGNALS.map((s) => <th key={s.key} className="num">{s.short || s.label}</th>)}
                    </tr>
                  </thead>
                  <tbody>
                    {ranked.map((r, i) => (
                      <tr key={r.url} className={r.isYou ? "you" : ""}>
                        <td>{i + 1}</td>
                        <td><div className="cell-site"><strong>{hostOf(r.url)} {r.isYou && <Badge variant="teal">You</Badge>}</strong><span>{pathOf(r.url) || "/"}</span></div></td>
                        <td className="num"><Pill tone={scoreTone(r.data.overall_geo_score)}>{fmtScore(r.data.overall_geo_score)}</Pill></td>
                        {SIGNALS.map((s) => <td key={s.key} className="num">{fmtScore(r.data.signals?.[s.key])}</td>)}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          </div>
        )}
      </div>

      <div className="cmp-foot">
        <span className="small muted">Discovered pages are real search results for this topic, compared live with the same pipeline and topic. Only selected competitors are fetched.</span>
        <Link className="btn btn-secondary btn-sm" to="/competitors">Open full competitor analysis</Link>
      </div>
    </>
  );
}
