import { Bar, BarChart, CartesianGrid, Cell, Line, LineChart, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, Area, AreaChart } from "recharts";
import type { Contribution } from "@/lib/types";
import { fmtDate, pct } from "@/lib/format";

export const C = { navy: "#0B1F3A", teal: "#0E9AA7", amber: "#D97706", green: "#2E9E73", grid: "#E2E8F0", axis: "#64748B" };
const axis = { stroke: C.axis, fontSize: 12, tickLine: false } as const;

export function ProbabilityGauge({ probability, threshold, display }: { probability: number; threshold: number; display: string }) {
  const r = 70, circ = 2 * Math.PI * r, arc = circ * 0.75;
  const positive = probability >= threshold;
  const col = positive ? C.amber : C.teal;
  const tickAngle = 135 + 270 * threshold;
  const tx = (rad: number) => 90 + rad * Math.cos((tickAngle * Math.PI) / 180);
  const ty = (rad: number) => 90 + rad * Math.sin((tickAngle * Math.PI) / 180);
  return (
    <figure className="mx-auto w-56" aria-label={`Model estimate ${display}. Decision threshold ${(threshold * 100).toFixed(0)} percent.`}>
      <svg viewBox="0 0 180 180" role="img" aria-hidden>
        <circle cx="90" cy="90" r={r} fill="none" stroke="#E2E8F0" strokeWidth="14" strokeLinecap="round" strokeDasharray={`${arc} ${circ}`} transform="rotate(135 90 90)" />
        <circle cx="90" cy="90" r={r} fill="none" stroke={col} strokeWidth="14" strokeLinecap="round" strokeDasharray={`${Math.max(arc * probability, 0.5)} ${circ}`} transform="rotate(135 90 90)" style={{ transition: "stroke-dasharray .8s ease" }} />
        <line x1={tx(r - 12)} y1={ty(r - 12)} x2={tx(r + 12)} y2={ty(r + 12)} stroke={C.navy} strokeWidth="2.5" />
        <text x="90" y="92" textAnchor="middle" className="fill-navy-900" style={{ fontSize: 30, fontWeight: 700 }}>{display}</text>
        <text x="90" y="112" textAnchor="middle" className="fill-slate-500" style={{ fontSize: 10 }}>model estimate</text>
      </svg>
      <figcaption className="sr-only">Tick mark shows the decision threshold.</figcaption>
    </figure>
  );
}

export function ContributionChart({ items, top = 8 }: { items: Contribution[]; top?: number }) {
  const data = items.slice(0, top).map((c) => ({ name: `${c.label} (${c.value_display})`, shap: c.shap }));
  return (
    <div role="img" aria-label="Bar chart of the inputs that most influenced the model's score">
      <ResponsiveContainer width="100%" height={Math.max(200, data.length * 38 + 40)}>
        <BarChart data={data} layout="vertical" margin={{ left: 8, right: 16, top: 4, bottom: 18 }}>
          <CartesianGrid stroke={C.grid} horizontal={false} />
          <XAxis type="number" domain={[(m: number) => Math.min(m, 0), (m: number) => Math.max(m, 0)]} {...axis} label={{ value: "← lowers model score   |   raises model score →", position: "insideBottom", offset: -10, fontSize: 11, fill: C.axis }} />
          <YAxis type="category" dataKey="name" width={170} {...axis} fontSize={11} />
          <ReferenceLine x={0} stroke={C.navy} />
          <Tooltip formatter={(v: number) => [v.toFixed(3), "Contribution (log-odds)"]} />
          <Bar dataKey="shap" radius={3} maxBarSize={22}>{data.map((d, i) => <Cell key={i} fill={d.shap > 0 ? C.amber : C.teal} />)}</Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function TrendChart({ data }: { data: { date: string; probability: number }[] }) {
  const rows = data.map((d) => ({ ...d, label: fmtDate(d.date), p: +(d.probability * 100).toFixed(1) }));
  return (
    <div role="img" aria-label="Line chart of model output over your saved assessments">
      <ResponsiveContainer width="100%" height={260}>
        <LineChart data={rows} margin={{ left: -8, right: 12, top: 8 }}>
          <CartesianGrid stroke={C.grid} vertical={false} />
          <XAxis dataKey="label" {...axis} minTickGap={24} /><YAxis domain={[0, 100]} unit="%" {...axis} />
          <Tooltip formatter={(v: number) => [`${v}%`, "Model probability"]} />
          <Line type="monotone" dataKey="p" stroke={C.teal} strokeWidth={2.5} dot={{ r: 3 }} activeDot={{ r: 5 }} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export function FrequencyChart({ data }: { data: { period: string; count: number }[] }) {
  return (
    <div role="img" aria-label="Bar chart of assessments per month">
      <ResponsiveContainer width="100%" height={220}>
        <BarChart data={data} margin={{ left: -16, right: 8, top: 8 }}>
          <CartesianGrid stroke={C.grid} vertical={false} /><XAxis dataKey="period" {...axis} /><YAxis allowDecimals={false} {...axis} />
          <Tooltip formatter={(v: number) => [v, "Assessments"]} /><Bar dataKey="count" fill={C.navy} radius={[4, 4, 0, 0]} maxBarSize={36} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function SimpleLine({ data, xKey, yKey, xLabel, yLabel, color = C.teal, diagonal }: { data: Record<string, number>[]; xKey: string; yKey: string; xLabel: string; yLabel: string; color?: string; diagonal?: boolean }) {
  return (
    <ResponsiveContainer width="100%" height={260}>
      <LineChart data={data} margin={{ left: 0, right: 12, top: 8, bottom: 16 }}>
        <CartesianGrid stroke={C.grid} /><XAxis dataKey={xKey} type="number" domain={[0, 1]} {...axis} label={{ value: xLabel, position: "insideBottom", offset: -8, fontSize: 11, fill: C.axis }} />
        <YAxis domain={[0, 1]} {...axis} label={{ value: yLabel, angle: -90, position: "insideLeft", fontSize: 11, fill: C.axis }} /><Tooltip formatter={(v: number) => v.toFixed(3)} />
        {diagonal && <ReferenceLine segment={[{ x: 0, y: 0 }, { x: 1, y: 1 }]} stroke={C.axis} strokeDasharray="4 4" />}
        <Line type="monotone" dataKey={yKey} stroke={color} strokeWidth={2.5} dot={false} isAnimationActive={false} />
      </LineChart>
    </ResponsiveContainer>
  );
}

export function DailyBar({ data, label }: { data: { date: string; count: number }[]; label: string }) {
  return (
    <ResponsiveContainer width="100%" height={220}>
      <AreaChart data={data} margin={{ left: -16, right: 8, top: 8 }}>
        <CartesianGrid stroke={C.grid} vertical={false} /><XAxis dataKey="date" {...axis} tickFormatter={(d: string) => d.slice(5)} /><YAxis allowDecimals={false} {...axis} />
        <Tooltip formatter={(v: number) => [v, label]} /><Area type="monotone" dataKey="count" stroke={C.teal} fill="#C9EEF1" strokeWidth={2} />
      </AreaChart>
    </ResponsiveContainer>
  );
}

export function ImportanceChart({ data }: { data: { label: string; mean_abs_shap: number }[] }) {
  const rows = data.slice(0, 12).map((d) => ({ name: d.label, v: d.mean_abs_shap }));
  return (
    <div role="img" aria-label="Bar chart of global feature importance (mean absolute SHAP value)">
      <ResponsiveContainer width="100%" height={rows.length * 32 + 40}>
        <BarChart data={rows} layout="vertical" margin={{ left: 8, right: 16 }}>
          <CartesianGrid stroke={C.grid} horizontal={false} /><XAxis type="number" {...axis} /><YAxis type="category" dataKey="name" width={190} {...axis} fontSize={11} />
          <Tooltip formatter={(v: number) => [v.toFixed(3), "Mean |SHAP|"]} /><Bar dataKey="v" fill={C.teal} radius={[0, 4, 4, 0]} maxBarSize={20} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function DependencePlot({ values, shap, xLabel }: { values: number[]; shap: number[]; xLabel: string }) {
  const pts = values.map((v, i) => ({ x: v, y: shap[i] }));
  return (
    <ResponsiveContainer width="100%" height={260}>
      <ScatterChart margin={{ left: 0, right: 12, top: 8, bottom: 16 }}>
        <CartesianGrid stroke={C.grid} /><XAxis type="number" dataKey="x" name={xLabel} domain={["dataMin", "dataMax"]} {...axis} label={{ value: xLabel, position: "insideBottom", offset: -8, fontSize: 11, fill: C.axis }} />
        <YAxis type="number" dataKey="y" name="SHAP" {...axis} width={56} label={{ value: "Contribution", angle: -90, position: "insideLeft", offset: 8, fontSize: 11, fill: C.axis }} />
        <ReferenceLine y={0} stroke={C.navy} /><Tooltip cursor={{ strokeDasharray: "3 3" }} formatter={(v: number) => v.toFixed(2)} />
        <Scatter data={pts} fill={C.teal} fillOpacity={0.45} isAnimationActive={false} />
      </ScatterChart>
    </ResponsiveContainer>
  );
}

/** Compact SHAP summary ("beeswarm"-style): one row per feature, dot colour = feature value (low navy → high amber). */
export function SummaryPlot({ samples, order, labels }: { samples: Record<string, { values: number[]; shap: number[] }>; order: string[]; labels: Record<string, string> }) {
  const rows = order.slice(0, 10), W = 520, rowH = 36, left = 150, H = rows.length * rowH + 40;
  let maxAbs = 0.1;
  rows.forEach((f) => samples[f]?.shap.forEach((s) => { maxAbs = Math.max(maxAbs, Math.abs(s)); }));
  const x = (s: number) => left + ((s + maxAbs) / (2 * maxAbs)) * (W - left - 16);
  const color = (t: number) => { const a = [11, 31, 58], b = [217, 119, 6]; return `rgb(${a.map((v, i) => Math.round(v + (b[i] - v) * t)).join(",")})`; };
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="SHAP summary plot: each dot is a person in the model's test data" className="w-full">
      <line x1={x(0)} x2={x(0)} y1={8} y2={H - 28} stroke={C.axis} strokeDasharray="3 3" />
      {rows.map((f, r) => {
        const s = samples[f]; if (!s) return null;
        const mn = Math.min(...s.values), mx = Math.max(...s.values), cy = r * rowH + 24;
        return (
          <g key={f}><text x={left - 8} y={cy + 4} textAnchor="end" fontSize="12" fill="#334155">{labels[f] ?? f}</text>
            {s.shap.slice(0, 300).map((v, i) => <circle key={i} cx={x(v)} cy={cy + ((i * 37) % 17) - 8} r="2.3" fill={color(mx === mn ? 0.5 : (s.values[i] - mn) / (mx - mn))} fillOpacity="0.7" />)}</g>
        );
      })}
      <text x={left} y={H - 8} fontSize="11" fill={C.axis}>← lowers score</text><text x={W - 16} y={H - 8} textAnchor="end" fontSize="11" fill={C.axis}>raises score →</text>
      <text x={W - 16} y={12} textAnchor="end" fontSize="11" fill={C.axis}>colour: low value (navy) → high (amber)</text>
    </svg>
  );
}

export const probTooltip = (p: number) => pct(p);
