import { SIGNALS } from "../lib/constants";
import { C } from "../lib/colors";
import { fmtScore, scoreTone } from "../lib/format";
import { ScorePill } from "./ui";

export default function SignalList({ signals, weakest, compact = false }) {
  return (
    <div className="dims">
      {SIGNALS.map((s, i) => {
        const v = signals ? signals[s.key] : null;
        const has = typeof v === "number";
        return (
          <div className="dim" key={s.key}>
            <div className="dim-name">
              <span className="dim-dot" style={{ background: C.dims[i] }} />
              {s.label}
              {has && <ScorePill value={v} />}
              {weakest === s.key && <span className="tag-weak">Weakest</span>}
            </div>
            <div className="dim-value">{fmtScore(v)}</div>
            <div className="bar" role="presentation"><i className={scoreTone(v)} style={{ width: `${has ? Math.max(0, Math.min(100, v)) : 0}%` }} /></div>
            {!compact && <p className="dim-blurb">{s.blurb}</p>}
          </div>
        );
      })}
    </div>
  );
}
