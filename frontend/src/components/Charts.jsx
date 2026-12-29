import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar, RadarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { SIGNALS } from "../lib/constants";
import { C } from "../lib/colors";

const axis = { fontSize: 12, fill: C.text2 };
const tip = { background: "#fff", border: `1px solid ${C.line}`, borderRadius: 10, fontSize: 13, boxShadow: "0 8px 24px -8px rgba(16,27,53,.18)" };
const cursor = { fill: "rgba(16,27,53,0.04)" };

/** series: [{ name, signals, color }]. Pass signals = null for an empty frame. */
export function RadarProfile({ series, height = 260 }) {
  const data = SIGNALS.map((s) => {
    const o = { axis: s.short || s.label };
    series.forEach((x, i) => { o[`s${i}`] = x.signals?.[s.key] ?? 0; });
    return o;
  });
  return (
    <div style={{ height }} role="img" aria-label="Radar chart of the seven scoring areas">
      <ResponsiveContainer width="100%" height="100%">
        <RadarChart data={data} outerRadius="62%" margin={{ top: 14, right: 56, bottom: 14, left: 56 }}>
          <PolarGrid stroke={C.line} />
          <PolarAngleAxis dataKey="axis" tick={{ ...axis, fill: C.text }} />
          <PolarRadiusAxis domain={[0, 100]} tick={false} axisLine={false} />
          {series.map((x, i) => (
            <Radar key={i} name={x.name} dataKey={`s${i}`} stroke={x.color} fill={x.color} fillOpacity={0.2} strokeWidth={2} animationDuration={700} />
          ))}
          <Tooltip contentStyle={tip} formatter={(v) => Number(v).toFixed(1)} />
          {series.length > 1 && <Legend iconType="circle" wrapperStyle={{ fontSize: 13 }} />}
        </RadarChart>
      </ResponsiveContainer>
    </div>
  );
}

/** One stacked bar showing each area's weighted share of the overall score. */
export function ContributionBar({ signals, weights }) {
  const row = { name: "Score" };
  SIGNALS.forEach((s) => { row[s.key] = (signals?.[s.key] ?? 0) * (weights?.[s.key] ?? s.weight); });
  return (
    <div style={{ height: 44 }} role="img" aria-label="Stacked bar of each area's contribution to the overall score">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={[row]} layout="vertical" margin={{ top: 4, right: 0, bottom: 4, left: 0 }}>
          <XAxis type="number" domain={[0, 100]} hide />
          <YAxis type="category" dataKey="name" hide />
          <Tooltip cursor={false} contentStyle={tip} formatter={(v) => Number(v).toFixed(1)} />
          {SIGNALS.map((s, i) => <Bar key={s.key} dataKey={s.key} name={s.label} stackId="a" fill={C.dims[i]} radius={i === 0 ? [6, 0, 0, 6] : 0} animationDuration={700} />)}
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function TermsChart({ terms }) {
  const data = (terms || []).map((t) => ({ term: t.term, score: t.score }));
  return (
    <div style={{ height: Math.max(200, data.length * 32 + 24) }} role="img" aria-label="Bar chart of the main topics on the page">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} layout="vertical" margin={{ top: 0, right: 16, bottom: 0, left: 0 }}>
          <CartesianGrid horizontal={false} stroke={C.line} />
          <XAxis type="number" tick={axis} tickLine={false} axisLine={{ stroke: C.line }} />
          <YAxis type="category" dataKey="term" width={104} tick={{ ...axis, fill: C.text }} tickLine={false} axisLine={false} />
          <Tooltip cursor={cursor} contentStyle={tip} formatter={(v) => Number(v).toFixed(3)} />
          <Bar dataKey="score" name="Importance" fill={C.teal} barSize={14} radius={[0, 6, 6, 0]} animationDuration={700} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

/** rows = [{ label, signals }] */
export function ComparisonChart({ rows }) {
  const data = SIGNALS.map((s) => {
    const o = { signal: s.short || s.label };
    rows.forEach((r, i) => { o[`s${i}`] = r.signals?.[s.key] ?? 0; });
    return o;
  });
  return (
    <div style={{ height: 320 }} role="img" aria-label="Grouped bar chart comparing the seven areas across websites">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -12 }}>
          <CartesianGrid vertical={false} stroke={C.line} />
          <XAxis dataKey="signal" tick={axis} tickLine={false} axisLine={{ stroke: C.line }} />
          <YAxis domain={[0, 100]} tick={axis} tickLine={false} axisLine={false} />
          <Tooltip cursor={cursor} contentStyle={tip} formatter={(v) => Number(v).toFixed(1)} />
          <Legend iconType="circle" wrapperStyle={{ fontSize: 13 }} />
          {rows.map((r, i) => <Bar key={i} dataKey={`s${i}`} name={r.label} fill={C.series[i % C.series.length]} radius={[6, 6, 0, 0]} animationDuration={700} />)}
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

/** Signed feature contributions returned by the prediction model. */
export function FeatureImportanceChart({ items }) {
  const data = [...items].sort((a, b) => Math.abs(b.contribution) - Math.abs(a.contribution)).slice(0, 10);
  return (
    <div style={{ height: Math.max(220, data.length * 34 + 24) }} role="img" aria-label="Bar chart of feature contributions to the prediction">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} layout="vertical" margin={{ top: 0, right: 16, bottom: 0, left: 0 }}>
          <CartesianGrid horizontal={false} stroke={C.line} />
          <XAxis type="number" tick={axis} tickLine={false} axisLine={{ stroke: C.line }} />
          <YAxis type="category" dataKey="feature" width={150} tick={{ ...axis, fill: C.text }} tickLine={false} axisLine={false} />
          <Tooltip cursor={cursor} contentStyle={tip} formatter={(v) => Number(v).toFixed(3)} />
          <Bar dataKey="contribution" name="Contribution" barSize={14} radius={6} animationDuration={700}>
            {data.map((d, i) => <Cell key={i} fill={d.contribution >= 0 ? C.violet : "#94A3B8"} />)}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function TrendChart({ points }) {
  return (
    <div style={{ height: 240 }} role="img" aria-label="Line chart of GEO score over time">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={points} margin={{ top: 8, right: 16, bottom: 0, left: -12 }}>
          <CartesianGrid vertical={false} stroke={C.line} />
          <XAxis dataKey="label" tick={axis} tickLine={false} axisLine={{ stroke: C.line }} />
          <YAxis domain={[0, 100]} tick={axis} tickLine={false} axisLine={false} />
          <Tooltip contentStyle={tip} formatter={(v) => Number(v).toFixed(1)} />
          <Line type="monotone" dataKey="score" name="GEO score" stroke={C.teal} strokeWidth={3} dot={{ r: 4, fill: "#fff", stroke: C.teal, strokeWidth: 2 }} activeDot={{ r: 6 }} animationDuration={800} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
