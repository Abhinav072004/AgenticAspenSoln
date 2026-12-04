"use client";

import { AlertOctagon, Factory, FlaskConical, MessageSquareText, UploadCloud } from "lucide-react";
import Link from "next/link";
import { useMemo, useRef, useState } from "react";
import { CartesianGrid, ComposedChart, Line, ResponsiveContainer, Scatter, Tooltip, XAxis, YAxis } from "recharts";

import { PageContainer } from "@/components/app-shell";
import { IndustrialTabs } from "@/components/industrial/ind-tabs";
import { Alert, Badge, Button, Card, Label, PageHeader, Select } from "@/components/ui";
import { ApiError, upload } from "@/lib/api";
import { formatNumber } from "@/lib/format";

interface ColumnStats {
  name: string;
  count: number;
  missing: number;
  mean: number | null;
  std: number | null;
  min: number | null;
  median: number | null;
  max: number | null;
  p05: number | null;
  p95: number | null;
  trend_per_sample: number | null;
  anomaly_count: number;
  anomaly_fraction: number | null;
  anomalies: { row: number; x: string | number; value: number | null; z: number | null }[];
  series: { x: (string | number)[]; y: (number | null)[]; rolling_mean: (number | null)[]; anomaly: boolean[] };
}

interface Analysis {
  filename: string;
  rows: number;
  time_column: string | null;
  method: string;
  columns: ColumnStats[];
  correlation: { columns: string[]; matrix: (number | null)[][] } | null;
}

const TROUBLESHOOT = [
  "Why is a heat exchanger losing efficiency over time?",
  "Why is a pump consuming more power than expected?",
  "Why is a distillation column experiencing high pressure drop?",
  "Why is reactor conversion decreasing?",
  "Why is gasifier syngas composition changing?",
  "Why is a compressor's discharge temperature increasing?",
];

function Legend() {
  const item = (color: string, label: string, dot = false) => (
    <span className="inline-flex items-center gap-1.5">
      {dot ? <span className="size-2.5 rounded-full ring-2 ring-[var(--surface)]" style={{ background: color }} /> : <span className="h-0.5 w-4 rounded" style={{ background: color }} />}
      {label}
    </span>
  );
  return (
    <div className="flex flex-wrap gap-4 text-xs text-muted">
      {item("var(--series-1)", "Measured value")}
      {item("var(--series-2)", "Rolling mean")}
      {item("var(--status-critical)", "Anomaly", true)}
    </div>
  );
}

function ChartTooltip({ active, payload }: { active?: boolean; payload?: { payload: { x: string | number; y: number | null; mean: number | null; anomaly: boolean } }[] }) {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload;
  return (
    <div className="rounded-lg border border-border bg-surface px-3 py-2 text-xs shadow-lg">
      <p className="mb-1 font-medium">{String(p.x)}</p>
      <p>Value: {formatNumber(p.y)}</p>
      <p className="text-muted">Rolling mean: {formatNumber(p.mean)}</p>
      {p.anomaly && <p className="mt-1 flex items-center gap-1 font-medium text-danger"><AlertOctagon className="size-3" /> Flagged anomaly</p>}
    </div>
  );
}

export default function IndustrialPage() {
  const [data, setData] = useState<Analysis | null>(null);
  const [col, setCol] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [z, setZ] = useState("3.5");
  const fileRef = useRef<HTMLInputElement>(null);

  async function analyze(file: File) {
    setBusy(true);
    setError("");
    const form = new FormData();
    form.append("file", file);
    form.append("z_threshold", z);
    try {
      const res = await upload<Analysis>("/analytics/process-data", form);
      setData(res);
      setCol(res.columns[0]?.name ?? "");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Analysis failed");
    } finally {
      setBusy(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  const current = data?.columns.find((c) => c.name === col);
  const points = useMemo(
    () => current?.series.x.map((x, i) => ({ x, y: current.series.y[i], mean: current.series.rolling_mean[i], anomaly: current.series.anomaly[i], a: current.series.anomaly[i] ? current.series.y[i] : null })) ?? [],
    [current],
  );

  const askPrompt = useMemo(() => {
    if (!data) return "";
    const lines = data.columns.slice(0, 12).map(
      (c) => `- ${c.name}: mean ${formatNumber(c.mean)}, std ${formatNumber(c.std)}, min ${formatNumber(c.min)}, max ${formatNumber(c.max)}, trend ${formatNumber(c.trend_per_sample)}/sample, ${c.anomaly_count} anomalies`,
    );
    return `I analyzed process data (${data.rows} rows${data.time_column ? `, time column "${data.time_column}"` : ""}). Summary statistics:\n${lines.join("\n")}\n\nWhat could explain these trends and anomalies, what should I check first, and what additional data would help diagnose the issue?`;
  }, [data]);

  return (
    <PageContainer>
      <PageHeader
        icon={<Factory className="size-6 text-accent" />}
        title="Industrial Intelligence"
        description="Upload historical process data (CSV or Excel) for statistics, trends and anomaly screening, then troubleshoot with the copilot."
      />
      <IndustrialTabs />

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="p-4 lg:col-span-2">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
            <div className="flex-1">
              <p className="text-sm font-semibold">Process data analysis</p>
              <p className="text-xs text-muted">Columns become variables. A time/date column is detected automatically. Data is analyzed in memory and not stored.</p>
            </div>
            <div className="w-36">
              <Label htmlFor="z">Robust z threshold</Label>
              <Select id="z" value={z} onChange={(e) => setZ(e.target.value)}>
                {["2.5", "3", "3.5", "4", "5"].map((v) => (
                  <option key={v}>{v}</option>
                ))}
              </Select>
            </div>
            <input ref={fileRef} type="file" accept=".csv,.xlsx,.xlsm" hidden onChange={(e) => e.target.files?.[0] && analyze(e.target.files[0])} />
            <Button onClick={() => fileRef.current?.click()} loading={busy}>
              <UploadCloud className="size-4" /> Upload CSV / XLSX
            </Button>
          </div>
          {error && <Alert tone="error" className="mt-3">{error}</Alert>}
          <Alert tone="info" className="mt-3">
            <Badge tone="warning" className="mr-1">Experimental</Badge> Anomaly detection is univariate statistical screening ({data?.method ?? "robust z-score on median/MAD"}). It is not a validated predictive-maintenance model and is not connected to live plant systems.
          </Alert>
        </Card>
        <Card className="p-4">
          <p className="mb-2 text-sm font-semibold">Troubleshooting assistant</p>
          <ul className="space-y-1">
            {TROUBLESHOOT.map((t) => (
              <li key={t}>
                <Link href={`/app/copilot?mode=troubleshooting&q=${encodeURIComponent(t)}`} className="block rounded-lg px-2 py-1.5 text-sm text-muted hover:bg-surface-2 hover:text-text">
                  {t}
                </Link>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      {data && current && (
        <div className="mt-6 space-y-4">
          <Card className="p-4">
            <div className="mb-3 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <p className="text-sm font-semibold">{data.filename}</p>
                <p className="text-xs text-muted">
                  {data.rows.toLocaleString()} rows · {data.columns.length} numeric variables{data.time_column ? ` · time: ${data.time_column}` : ""}
                </p>
              </div>
              <div className="flex gap-2">
                <Select value={col} onChange={(e) => setCol(e.target.value)} aria-label="Variable" className="sm:w-56">
                  {data.columns.map((c) => (
                    <option key={c.name}>{c.name}</option>
                  ))}
                </Select>
                <Link href={`/app/copilot?mode=troubleshooting&q=${encodeURIComponent(askPrompt)}`} className="inline-flex h-10 shrink-0 items-center gap-1.5 rounded-lg bg-accent px-3 text-sm font-medium text-white dark:text-[#04181a]">
                  <MessageSquareText className="size-4" /> Diagnose
                </Link>
              </div>
            </div>
            <h2 className="text-sm font-medium">{current.name}</h2>
            <div className="mb-2 mt-1"><Legend /></div>
            <div className="h-72 w-full">
              <ResponsiveContainer>
                <ComposedChart data={points} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
                  <CartesianGrid stroke="var(--grid)" vertical={false} />
                  <XAxis dataKey="x" tick={{ fontSize: 11, fill: "var(--muted)" }} tickLine={false} axisLine={{ stroke: "var(--border)" }} minTickGap={48} />
                  <YAxis tick={{ fontSize: 11, fill: "var(--muted)" }} tickLine={false} axisLine={false} width={56} domain={["auto", "auto"]} tickFormatter={(v) => formatNumber(v, 3)} />
                  <Tooltip content={<ChartTooltip />} cursor={{ stroke: "var(--muted)", strokeDasharray: "3 3" }} />
                  <Line type="monotone" dataKey="y" stroke="var(--series-1)" strokeWidth={2} dot={false} isAnimationActive={false} connectNulls />
                  <Line type="monotone" dataKey="mean" stroke="var(--series-2)" strokeWidth={2} dot={false} isAnimationActive={false} connectNulls />
                  <Scatter dataKey="a" fill="var(--status-critical)" stroke="var(--surface)" strokeWidth={2} isAnimationActive={false} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          </Card>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card className="overflow-x-auto p-4">
              <h2 className="mb-2 text-sm font-semibold">Descriptive statistics</h2>
              <table className="w-full min-w-[34rem] text-xs">
                <thead className="text-muted">
                  <tr className="border-b border-border text-left">
                    {["Variable", "Mean", "Std", "Min", "P95", "Max", "Trend/sample", "Anomalies"].map((h) => (
                      <th key={h} className="py-1.5 pr-2 font-medium">{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {data.columns.map((c) => (
                    <tr key={c.name} onClick={() => setCol(c.name)} className={`cursor-pointer border-b border-border last:border-0 hover:bg-surface-2 ${c.name === col ? "bg-accent-soft" : ""}`}>
                      <td className="py-1.5 pr-2 font-medium">{c.name}</td>
                      {[c.mean, c.std, c.min, c.p95, c.max, c.trend_per_sample].map((v, i) => (
                        <td key={i} className="py-1.5 pr-2 tabular-nums">{formatNumber(v, 4)}</td>
                      ))}
                      <td className="py-1.5 tabular-nums">{c.anomaly_count > 0 ? <Badge tone="danger">{c.anomaly_count}</Badge> : 0}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
            <Card className="p-4">
              <h2 className="mb-2 flex items-center gap-1.5 text-sm font-semibold">
                <FlaskConical className="size-4 text-muted" /> Flagged points: {current.name}
              </h2>
              {current.anomalies.length === 0 ? (
                <p className="text-sm text-muted">No points exceed the threshold.</p>
              ) : (
                <div className="max-h-64 overflow-y-auto">
                  <table className="w-full text-xs">
                    <thead className="text-muted">
                      <tr className="border-b border-border text-left">
                        <th className="py-1 font-medium">Row / time</th>
                        <th className="py-1 font-medium">Value</th>
                        <th className="py-1 font-medium">Robust z</th>
                      </tr>
                    </thead>
                    <tbody>
                      {current.anomalies.map((a) => (
                        <tr key={a.row} className="border-b border-border last:border-0">
                          <td className="py-1">{String(a.x)}</td>
                          <td className="py-1 tabular-nums">{formatNumber(a.value)}</td>
                          <td className="py-1 tabular-nums">{formatNumber(a.z, 3)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>
          </div>
        </div>
      )}
    </PageContainer>
  );
}
