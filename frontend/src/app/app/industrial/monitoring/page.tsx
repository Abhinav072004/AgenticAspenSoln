"use client";

import { Activity, FlaskConical, MessagesSquare, UploadCloud } from "lucide-react";
import { useMemo, useRef, useState } from "react";
import { CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Scatter, Tooltip, XAxis, YAxis } from "recharts";

import { PageContainer } from "@/components/app-shell";
import { demoFile, IndustrialTabs } from "@/components/industrial/ind-tabs";
import { Alert, Badge, Button, ButtonLink, Card, EmptyState, Input, Label, PageHeader, Select } from "@/components/ui";
import { ApiError, upload } from "@/lib/api";
import { formatNumber } from "@/lib/format";

interface Contributor {
  variable: string;
  spe_share: number;
  t2_share: number;
  mean_z: number;
}

interface MonitorEvent {
  start_row: number;
  end_row: number;
  start: string | number;
  end: string | number;
  samples: number;
  max_t2_ratio: number;
  max_spe_ratio: number | null;
  kind: string;
  contributors: Contributor[];
}

interface MonitorResult {
  filename: string;
  rows: number;
  variables: string[];
  time_column: string | null;
  notes: string[];
  baseline_rows: number;
  components: number;
  explained_variance: number[];
  limits: { alpha: number; t2: number; spe: number | null; isolation_forest: number };
  baseline_false_alarm_rate: { t2: number; spe: number; isolation_forest: number };
  alarm_rate_after_baseline: { t2: number; spe: number; isolation_forest: number };
  events: MonitorEvent[];
  event_count: number;
  series: { x: (string | number)[]; row: number[]; t2: (number | null)[]; spe: (number | null)[]; if_score: (number | null)[]; alarm: boolean[]; if_alarm: boolean[] };
  method: string;
}

type Point = { x: string | number; row: number; v: number | null; over: number | null };

function StatChart({ title, points, limit, unitLabel, baselineEnd, selected }: { title: string; points: Point[]; limit: number | null; unitLabel: string; baselineEnd: string | number | undefined; selected?: MonitorEvent }) {
  return (
    <figure>
      <figcaption className="mb-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted">
        <span className="text-sm font-semibold text-text">{title}</span>
        <span className="flex items-center gap-1.5"><span className="h-0.5 w-4 rounded bg-[var(--series-1)]" /> statistic</span>
        <span className="flex items-center gap-1.5"><span className="h-0 w-4 border-t border-dashed border-[var(--status-critical)]" /> {unitLabel} limit</span>
        <span className="flex items-center gap-1.5"><span className="size-2.5 rounded-full bg-[var(--status-critical)] ring-2 ring-[var(--surface)]" /> above limit</span>
      </figcaption>
      <div className="h-56 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={points} margin={{ top: 6, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid stroke="var(--grid)" vertical={false} />
            <XAxis dataKey="x" tick={{ fontSize: 11, fill: "var(--muted)" }} tickLine={false} axisLine={{ stroke: "var(--border)" }} minTickGap={64} />
            <YAxis scale="log" domain={["auto", "auto"]} allowDataOverflow tick={{ fontSize: 11, fill: "var(--muted)" }} tickLine={false} axisLine={false} width={52} tickFormatter={(v) => formatNumber(v, 2)} />
            <Tooltip
              formatter={(v) => formatNumber(Number(v), 4)}
              labelFormatter={(l) => String(l)}
              contentStyle={{ background: "var(--surface)", border: "1px solid var(--border)", borderRadius: 8, fontSize: 12 }}
            />
            {baselineEnd !== undefined && <ReferenceLine x={baselineEnd} stroke="var(--muted)" strokeDasharray="2 4" label={{ value: "end of baseline", position: "insideTopLeft", fontSize: 10, fill: "var(--muted)" }} />}
            {selected && <ReferenceLine x={selected.start} stroke="var(--accent)" />}
            {limit !== null && <ReferenceLine y={limit} stroke="var(--status-critical)" strokeDasharray="5 4" />}
            <Line type="linear" dataKey="v" name={title} stroke="var(--series-1)" strokeWidth={1.5} dot={false} isAnimationActive={false} connectNulls />
            <Scatter dataKey="over" name="Above limit" fill="var(--status-critical)" stroke="var(--surface)" strokeWidth={1.5} isAnimationActive={false} shape="circle" />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </figure>
  );
}

function ContributionBars({ e }: { e: MonitorEvent }) {
  const max = Math.max(...e.contributors.map((c) => c.spe_share + c.t2_share), 1e-9);
  return (
    <ul className="space-y-1.5">
      {e.contributors.map((c) => {
        const share = (c.spe_share + c.t2_share) / 2;
        return (
          <li key={c.variable} className="grid grid-cols-[minmax(0,10rem)_1fr_auto] items-center gap-2 text-xs">
            <span className="truncate font-medium" title={c.variable}>{c.variable}</span>
            <span className="h-2.5 rounded-r bg-[var(--series-1)]" style={{ width: `${Math.max(2, ((c.spe_share + c.t2_share) / max) * 100)}%` }} />
            <span className="tabular-nums text-muted">{formatNumber(share * 100, 2)}% · z̄ {formatNumber(c.mean_z, 2)}</span>
          </li>
        );
      })}
    </ul>
  );
}

export default function MonitoringPage() {
  const fileRef = useRef<HTMLInputElement>(null);
  const [res, setRes] = useState<MonitorResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [baseline, setBaseline] = useState("0.35");
  const [alpha, setAlpha] = useState("0.99");
  const [cols, setCols] = useState("");
  const [sel, setSel] = useState(0);

  async function run(file: File) {
    setBusy(true);
    setError("");
    const form = new FormData();
    form.append("file", file);
    form.append("baseline_fraction", baseline);
    form.append("alpha", alpha);
    if (cols.trim()) form.append("columns", cols);
    try {
      setRes(await upload<MonitorResult>("/industrial/multivariate", form));
      setSel(0);
    } catch (e) {
      setRes(null);
      setError(e instanceof ApiError ? e.message : e instanceof Error ? e.message : "Analysis failed");
    } finally {
      setBusy(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  const t2Points = useMemo<Point[]>(() => (res ? res.series.x.map((x, i) => ({ x, row: res.series.row[i], v: res.series.t2[i], over: res.series.t2[i] !== null && res.series.t2[i]! > res.limits.t2 ? res.series.t2[i] : null })) : []), [res]);
  const spePoints = useMemo<Point[]>(() => (res ? res.series.x.map((x, i) => ({ x, row: res.series.row[i], v: res.series.spe[i], over: res.limits.spe !== null && res.series.spe[i] !== null && res.series.spe[i]! > res.limits.spe ? res.series.spe[i] : null })) : []), [res]);
  const baselineEnd = res ? res.series.x[res.series.row.findIndex((r) => r >= res.baseline_rows)] : undefined;
  const event = res?.events[sel];
  const ask = event
    ? `Multivariate monitoring flagged an event from ${event.start} to ${event.end} (${event.samples} samples, ${event.kind}; max T² ${formatNumber(event.max_t2_ratio, 3)}× limit, max SPE ${formatNumber(event.max_spe_ratio, 3)}× limit). Top contributing variables: ${event.contributors.map((c) => `${c.variable} (mean z ${formatNumber(c.mean_z, 2)})`).join(", ")}. All variables: ${res?.variables.join(", ")}. What process or instrument problems could cause this pattern, and what should I check first?`
    : "";

  return (
    <PageContainer wide>
      <PageHeader
        icon={<Activity className="size-6 text-accent" />}
        title="Multivariate monitoring"
        description="PCA-based Hotelling T² and SPE (Q) charts plus an Isolation Forest cross-check, trained on a baseline of normal operation. Finds abnormal combinations of variables that single-variable limits miss, and ranks the variables behind each event."
      />
      <IndustrialTabs />

      <Card className="mb-4 grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-5 lg:items-end">
        <div>
          <Label htmlFor="baseline" hint="first part of the data, assumed normal">Baseline fraction</Label>
          <Select id="baseline" value={baseline} onChange={(e) => setBaseline(e.target.value)}>
            {["0.2", "0.25", "0.3", "0.35", "0.4", "0.5"].map((v) => (
              <option key={v} value={v}>{Math.round(Number(v) * 100)}%</option>
            ))}
          </Select>
        </div>
        <div>
          <Label htmlFor="alpha">Control-limit confidence</Label>
          <Select id="alpha" value={alpha} onChange={(e) => setAlpha(e.target.value)}>
            {["0.95", "0.99", "0.995", "0.999"].map((v) => (
              <option key={v} value={v}>{(Number(v) * 100).toFixed(1)}%</option>
            ))}
          </Select>
        </div>
        <div className="sm:col-span-2 lg:col-span-1">
          <Label htmlFor="cols" hint="optional, comma-separated">Variables</Label>
          <Input id="cols" value={cols} onChange={(e) => setCols(e.target.value)} placeholder="all numeric columns" />
        </div>
        <input ref={fileRef} type="file" accept=".csv,.xlsx,.xlsm" hidden onChange={(e) => e.target.files?.[0] && run(e.target.files[0])} />
        <Button onClick={() => fileRef.current?.click()} loading={busy}>
          <UploadCloud className="size-4" /> Upload data
        </Button>
        <Button variant="secondary" disabled={busy} onClick={async () => { try { await run(await demoFile()); } catch { setError("Could not load the demo dataset."); } }}>
          <FlaskConical className="size-4" /> Try demo data
        </Button>
      </Card>

      {error && <Alert tone="error" className="mb-4">{error}</Alert>}
      {!res ? (
        <EmptyState icon={<Activity className="size-8" />} title="Upload time-ordered process data">
          At least two numeric columns; a time column is detected automatically. The first part of the file (baseline) must represent normal operation. The demo dataset is synthetic: a pumped stream cooled in a heat exchanger with three injected faults.
        </EmptyState>
      ) : (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span className="font-medium">{res.filename}</span>
            <Badge>{res.rows.toLocaleString()} rows · {res.variables.length} variables</Badge>
            <Badge tone="warning">Screening tool</Badge>
          </div>
          {res.notes.map((n) => <Alert key={n} tone="info">{n}</Alert>)}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {[
              ["Principal components", `${res.components} (${formatNumber(res.explained_variance.slice(0, res.components).reduce((a, b) => a + b, 0) * 100, 3)}% var.)`],
              ["Events after baseline", String(res.event_count)],
              ["Alarm rate after baseline", `${formatNumber(Math.max(res.alarm_rate_after_baseline.t2, res.alarm_rate_after_baseline.spe) * 100, 3)}%`],
              ["Baseline false-alarm rate", `${formatNumber(Math.max(res.baseline_false_alarm_rate.t2, res.baseline_false_alarm_rate.spe) * 100, 2)}%`],
            ].map(([k, v]) => (
              <Card key={k} className="p-4">
                <p className="text-xs font-medium uppercase tracking-wide text-muted">{k}</p>
                <p className="mt-1 text-xl font-semibold tabular-nums">{v}</p>
              </Card>
            ))}
          </div>
          <Card className="space-y-5 p-4">
            <StatChart title="Hotelling T² (variation inside the model)" points={t2Points} limit={res.limits.t2} unitLabel={`${(res.limits.alpha * 100).toFixed(1)}%`} baselineEnd={baselineEnd} selected={event} />
            <StatChart title="SPE / Q (variation the model cannot explain)" points={spePoints} limit={res.limits.spe} unitLabel={`${(res.limits.alpha * 100).toFixed(1)}%`} baselineEnd={baselineEnd} selected={event} />
            <p className="text-xs text-muted">Log scale. {res.method}</p>
          </Card>

          {res.events.length > 0 && (
            <div className="grid gap-4 lg:grid-cols-5">
              <Card className="p-4 lg:col-span-2">
                <h2 className="mb-2 text-sm font-semibold">Events ({res.event_count})</h2>
                <ul className="max-h-96 space-y-1 overflow-y-auto">
                  {res.events.map((e, i) => (
                    <li key={e.start_row}>
                      <button onClick={() => setSel(i)} className={`w-full rounded-lg px-3 py-2 text-left text-xs ${i === sel ? "bg-accent-soft" : "hover:bg-surface-2"}`}>
                        <span className="block font-medium">{String(e.start)} → {String(e.end)}</span>
                        <span className="text-muted">{e.samples} samples · {e.kind} · top: {e.contributors[0]?.variable}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              </Card>
              {event && (
                <Card className="p-4 lg:col-span-3">
                  <h2 className="text-sm font-semibold">Contributing variables</h2>
                  <p className="mb-3 text-xs text-muted">
                    {event.kind}. Max T² {formatNumber(event.max_t2_ratio, 3)}× limit{event.max_spe_ratio !== null ? `, max SPE ${formatNumber(event.max_spe_ratio, 3)}× limit` : ""}. Share of the T² + SPE contribution; z̄ is the mean standardized deviation (sign shows direction).
                  </p>
                  <ContributionBars e={event} />
                  <ButtonLink href={`/app/copilot?mode=troubleshooting&q=${encodeURIComponent(ask)}`} variant="secondary" className="mt-4">
                    <MessagesSquare className="size-4" /> Troubleshoot with the copilot
                  </ButtonLink>
                  <p className="mt-2 text-xs text-muted">Contributions point to where the deviation shows up, which is not always the root cause (a fault can propagate to correlated variables).</p>
                </Card>
              )}
            </div>
          )}
        </div>
      )}
    </PageContainer>
  );
}
