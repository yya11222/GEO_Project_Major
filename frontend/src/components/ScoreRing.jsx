import { useEffect, useId, useState } from "react";
import { fmtScore, scoreTone } from "../lib/format";

const STOPS = {
  good: ["#4ADE9D", "#16A36A"],
  warn: ["#F8D08F", "#E9A23B"],
  bad: ["#F4A0A6", "#E15B64"],
  none: ["#CBD5E1", "#CBD5E1"],
};

export default function ScoreRing({ value, size = 176, stroke = 12, onDark = false }) {
  const has = typeof value === "number" && !Number.isNaN(value);
  const v = has ? Math.max(0, Math.min(100, value)) : 0;
  const [shown, setShown] = useState(0);
  useEffect(() => {
    const id = requestAnimationFrame(() => setShown(v));
    return () => cancelAnimationFrame(id);
  }, [v]);

  const gid = "g" + useId().replace(/:/g, "");
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  const tone = scoreTone(has ? value : null);
  const [a, b] = STOPS[tone];

  return (
    <div className={`ring ${onDark ? "on-dark" : ""}`} style={{ width: size, height: size }} role="img"
         aria-label={has ? `GEO score ${fmtScore(value)} out of 100` : "No GEO score yet"}>
      <svg width={size} height={size} aria-hidden="true">
        <defs>
          <linearGradient id={gid} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor={a} /><stop offset="100%" stopColor={b} />
          </linearGradient>
        </defs>
        <circle className="ring-track" cx={size / 2} cy={size / 2} r={r} strokeWidth={stroke}
                strokeDasharray={has ? undefined : "2 9"} strokeLinecap="round" />
        {has && (
          <circle className="ring-fill" cx={size / 2} cy={size / 2} r={r} strokeWidth={stroke} stroke={`url(#${gid})`}
                  strokeLinecap="round" strokeDasharray={c} strokeDashoffset={c * (1 - shown / 100)} />
        )}
      </svg>
      <div className="ring-label">
        <span className="ring-value" style={{ fontSize: size * 0.27 }}>{has ? fmtScore(value) : "—"}</span>
        <span className="ring-of">out of 100</span>
      </div>
    </div>
  );
}
