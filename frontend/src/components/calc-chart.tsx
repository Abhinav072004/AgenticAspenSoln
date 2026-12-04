"use client";

import { useState } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { formatNumber } from "@/lib/format";

export interface ChartSeries {
  name: string;
  kind: "line" | "step" | "points" | "reference";
  points: [number, number][];
}

export interface ChartSpec {
  title: string;
  x_label: string;
  y_label: string;
  series: ChartSeries[];
  square?: boolean;
}

// Fixed categorical order from the validated palette; reference lines are neutral, never a series hue.
const SERIES = ["var(--series-1)", "var(--series-2)", "var(--series-3)", "var(--series-4)", "var(--series-5)", "var(--series-6)"];

function colors(series: ChartSeries[]): string[] {
  let i = 0;
  return series.map((s) => (s.kind === "reference" ? "var(--muted)" : SERIES[i++ % SERIES.length]));
}

function HoverTip({ active, payload }: { active?: boolean; payload?: { name: string; value: number; color: string; payload: { x: number } }[] }) {
  if (!active || !payload?.length) return null;
  const x = payload[0].payload.x;
  return (
    <div className="rounded-lg border border-border bg-surface px-3 py-2 text-xs shadow-sm">
      <p className="mb-1 font-medium tabular-nums">x = {formatNumber(x, 4)}</p>
      {payload.map((p) => (
        <p key={p.name} className="flex items-center gap-2 tabular-nums text-text">
          <span className="h-0.5 w-3 rounded" style={{ background: p.color }} />
          {p.name}: {formatNumber(p.value, 4)}
        </p>
      ))}
    </div>
  );
}

export function CalcChart({ chart }: { chart: ChartSpec }) {
  const [table, setTable] = useState(false);
  const cols = colors(chart.series);
  const xs = chart.series.flatMap((s) => s.points.map((p) => p[0]));
  const domainX: [number, number] = chart.square ? [0, 1] : [Math.min(...xs), Math.max(...xs)];
  const domainY: [number | "auto", number | "auto"] = chart.square ? [0, 1] : ["auto", "auto"];
  const named = chart.series.length > 1;

  return (
    <figure>
      <figcaption className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <span className="text-sm font-semibold">{chart.title}</span>
        <button type="button" onClick={() => setTable(!table)} className="text-xs font-medium text-accent hover:underline">
          {table ? "Show chart" : "Show data"}
        </button>
      </figcaption>
      {named && (
        <ul className="mb-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted" aria-label="Legend">
          {chart.series.map((s, i) => (
            <li key={s.name} className="flex items-center gap-1.5">
              <span className="inline-block h-0.5 w-4 rounded" style={{ background: cols[i], borderTop: s.kind === "reference" ? "1px dashed var(--muted)" : undefined }} />
              {s.name}
            </li>
          ))}
        </ul>
      )}
      {table ? (
        <div className="max-h-72 overflow-auto rounded-lg border border-border text-xs">
          {chart.series.map((s) => (
            <table key={s.name} className="w-full">
              <caption className="bg-surface-2 px-2 py-1 text-left font-medium">{s.name}</caption>
              <thead>
                <tr className="text-muted">
                  <th className="px-2 py-1 text-left font-normal">{chart.x_label}</th>
                  <th className="px-2 py-1 text-left font-normal">{chart.y_label}</th>
                </tr>
              </thead>
              <tbody>
                {s.points.map(([x, y], i) => (
                  <tr key={i} className="border-t border-border tabular-nums">
                    <td className="px-2 py-0.5">{formatNumber(x, 5)}</td>
                    <td className="px-2 py-0.5">{formatNumber(y, 5)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ))}
        </div>
      ) : (
        <div className={chart.square ? "mx-auto aspect-square w-full max-w-md" : "h-72 w-full"}>
          <ResponsiveContainer width="100%" height="100%">
            <LineChart margin={{ top: 8, right: 12, bottom: 24, left: 4 }}>
              <CartesianGrid stroke="var(--grid)" />
              <XAxis
                type="number"
                dataKey="x"
                domain={domainX}
                allowDuplicatedCategory={false}
                tick={{ fontSize: 11, fill: "var(--muted)" }}
                tickLine={false}
                axisLine={{ stroke: "var(--border)" }}
                tickFormatter={(v) => formatNumber(v, 3)}
                label={{ value: chart.x_label, position: "insideBottom", offset: -14, fontSize: 11, fill: "var(--muted)" }}
              />
              <YAxis
                type="number"
                domain={domainY}
                tick={{ fontSize: 11, fill: "var(--muted)" }}
                tickLine={false}
                axisLine={false}
                width={56}
                tickFormatter={(v) => formatNumber(v, 3)}
                label={{ value: chart.y_label, angle: -90, position: "insideLeft", offset: 10, fontSize: 11, fill: "var(--muted)", style: { textAnchor: "middle" } }}
              />
              <Tooltip content={<HoverTip />} cursor={{ stroke: "var(--muted)", strokeDasharray: "3 3" }} />
              {chart.series.map((s, i) => (
                <Line
                  key={s.name}
                  name={s.name}
                  data={s.points.map(([x, y]) => ({ x, y }))}
                  dataKey="y"
                  type="linear"
                  stroke={cols[i]}
                  strokeWidth={s.kind === "reference" ? 1 : 2}
                  strokeDasharray={s.kind === "reference" ? "4 4" : undefined}
                  dot={s.kind === "points" ? { r: 4, fill: cols[i], stroke: "var(--surface)", strokeWidth: 2 } : false}
                  activeDot={s.kind === "reference" ? false : { r: 4, stroke: "var(--surface)", strokeWidth: 2 }}
                  isAnimationActive={false}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </figure>
  );
}
