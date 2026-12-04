"use client";

import { FlaskConical, UploadCloud, Wrench } from "lucide-react";
import { useMemo, useRef, useState } from "react";
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { PageContainer } from "@/components/app-shell";
import { demoFile, IndustrialTabs } from "@/components/industrial/ind-tabs";
import { Alert, Badge, Button, Card, EmptyState, Input, Label, PageHeader, Select } from "@/components/ui";
import { ApiError, upload } from "@/lib/api";
import { formatNumber } from "@/lib/format";

interface Prediction {
  filename: string;
  column: string;
  x_unit: string;
  model: string;
  direction: string;
  threshold: number;
  slope: number;
  slope_unit: string;
  r_squared: number;
  p_value: number;
  residual_sigma: number;
  current_value: number;
  status: string;
  time_to_threshold: number | null;
  range: [number, number] | null;
  window_start: number;
  points_in_window: number;
  change_point: { index: number; x: number; at: string | number; p_value: number; shift: number; mean_before: number; mean_after: number; significant: boolean } | null;
  series: { x: number[]; y: number[] };
  fit: { x: number[]; y: number[] };
  time_origin?: string;
}

async function csvColumns(f: File): Promise<string[]> {
  if (!f.name.toLowerCase().endsWith(".csv")) return [];
  const head = (await f.slice(0, 64 * 1024).text()).split(/\r?\n/)[0] ?? "";
  return head.split(",").map((c) => c.trim().replace(/^"|"$/g, "")).filter(Boolean);
}

function duration(v: number, unit: string): string {
  if (unit !== "h") return `${formatNumber(v, 3)} ${unit}`;
  return v >= 48 ? `${formatNumber(v / 24, 3)} days` : `${formatNumber(v, 3)} h`;
}

export default function MaintenancePage() {
  const fileRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [columns, setColumns] = useState<string[]>([]);
  const [column, setColumn] = useState("");
  const [threshold, setThreshold] = useState("");
  const [direction, setDirection] = useState("rising");
  const [model, setModel] = useState("linear");
  const [windowFrac, setWindowFrac] = useState("0.5");
  const [res, setRes] = useState<Prediction | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function pick(f: File) {
    setFile(f);
    setRes(null);
    const cols = (await csvColumns(f)).filter((c) => !/time|date/i.test(c));
    setColumns(cols);
    if (cols.length && !cols.includes(column)) setColumn(cols[0]);
  }

  async function loadDemo() {
    try {
      const f = await demoFile("maintenance");
      await pick(f);
      setColumn("bearing_vibration_mm_s");
      setThreshold("7.1");
      setDirection("rising");
      setWindowFrac("0.3");
    } catch {
      setError("Could not load the demo dataset.");
    }
  }

  async function run() {
    if (!file) return;
    setBusy(true);
    setError("");
    const form = new FormData();
    form.append("file", file);
    form.append("column", column);
    form.append("threshold", threshold);
    form.append("direction", direction);
    form.append("model", model);
    form.append("window_fraction", windowFrac);
    try {
      setRes(await upload<Prediction>("/industrial/maintenance", form));
    } catch (e) {
      setRes(null);
      setError(e instanceof ApiError ? e.message : "Prediction failed");
    } finally {
      setBusy(false);
    }
  }

  const data = useMemo(() => {
    if (!res) return [];
    const pts: { x: number; y?: number; fit?: number }[] = res.series.x.map((x, i) => ({ x, y: res.series.y[i] }));
    res.fit.x.forEach((x, i) => pts.push({ x, fit: res.fit.y[i] }));
    return pts.sort((a, b) => a.x - b.x);
  }, [res]);

  return (
    <PageContainer wide>
      <PageHeader
        icon={<Wrench className="size-6 text-accent" />}
        title="Predictive maintenance"
        description="Fit the degradation trend of a health indicator (vibration, ΔP, approach temperature, fouling resistance) and estimate when it reaches an alarm threshold. Also detects level shifts."
      />
      <IndustrialTabs />
      <Alert tone="warning" className="mb-4">
        Experimental. A trend extrapolation is not a validated remaining-useful-life model: failure mechanisms can accelerate. Use it to prioritize inspection, never to postpone required maintenance.
      </Alert>

      <Card className="mb-4 grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-4 lg:items-end">
        <input ref={fileRef} type="file" accept=".csv,.xlsx,.xlsm" hidden onChange={(e) => e.target.files?.[0] && pick(e.target.files[0])} />
        <div className="sm:col-span-2 flex gap-2">
          <Button variant="secondary" onClick={() => fileRef.current?.click()} className="flex-1">
            <UploadCloud className="size-4" /> {file ? file.name : "Choose file"}
          </Button>
          <Button variant="ghost" onClick={loadDemo} title="Synthetic pump bearing vibration with slow wear">
            <FlaskConical className="size-4" /> Demo
          </Button>
        </div>
        <div>
          <Label htmlFor="col">Indicator column</Label>
          {columns.length ? (
            <Select id="col" value={column} onChange={(e) => setColumn(e.target.value)}>
              {columns.map((c) => <option key={c}>{c}</option>)}
            </Select>
          ) : (
            <Input id="col" value={column} onChange={(e) => setColumn(e.target.value)} placeholder="column name" />
          )}
        </div>
        <div>
          <Label htmlFor="thr">Alarm threshold</Label>
          <Input id="thr" inputMode="decimal" value={threshold} onChange={(e) => setThreshold(e.target.value)} placeholder="e.g. 7.1" />
          <p className="mt-1 text-xs text-muted">Use your site or OEM alarm limit.</p>
        </div>
        <div>
          <Label htmlFor="dir">Degrades when</Label>
          <Select id="dir" value={direction} onChange={(e) => setDirection(e.target.value)}>
            <option value="rising">rising</option>
            <option value="falling">falling</option>
          </Select>
        </div>
        <div className="grid grid-cols-2 gap-2">
          <div>
            <Label htmlFor="win">Fit window</Label>
            <Select id="win" value={windowFrac} onChange={(e) => setWindowFrac(e.target.value)}>
              {["0.1", "0.2", "0.3", "0.5", "1"].map((v) => <option key={v} value={v}>last {Math.round(Number(v) * 100)}%</option>)}
            </Select>
          </div>
          <div>
            <Label htmlFor="model">Model</Label>
            <Select id="model" value={model} onChange={(e) => setModel(e.target.value)}>
              <option value="linear">linear</option>
              <option value="exponential">exponential</option>
            </Select>
          </div>
        </div>
        <Button className="sm:col-span-2 lg:col-span-1" onClick={run} loading={busy} disabled={!file || !column || threshold.trim() === ""}>
          Estimate time to threshold
        </Button>
      </Card>

      {error && <Alert tone="error" className="mb-4">{error}</Alert>}
      {!res ? (
        <EmptyState icon={<Wrench className="size-8" />} title="Choose a file, an indicator and its alarm threshold">
          Time-ordered CSV/XLSX. With a time column, results are in hours or days; otherwise in samples.
        </EmptyState>
      ) : (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Card className="p-4 sm:col-span-2">
              <p className="text-xs font-medium uppercase tracking-wide text-muted">Time to threshold</p>
              <p className="mt-1 text-2xl font-semibold tabular-nums">{res.time_to_threshold === null ? "No prediction" : duration(res.time_to_threshold, res.x_unit)}</p>
              {res.range && <p className="text-xs text-muted">Range {duration(res.range[0], res.x_unit)} – {duration(res.range[1], res.x_unit)} (±2σ band)</p>}
              <p className="mt-2 text-sm">{res.status}</p>
            </Card>
            <Card className="p-4">
              <p className="text-xs font-medium uppercase tracking-wide text-muted">Trend</p>
              <p className="mt-1 text-lg font-semibold tabular-nums">{formatNumber(res.slope, 3)}</p>
              <p className="text-xs text-muted">{res.slope_unit} · R² {formatNumber(res.r_squared, 3)} · p {formatNumber(res.p_value, 2)}</p>
            </Card>
            <Card className="p-4">
              <p className="text-xs font-medium uppercase tracking-wide text-muted">Level shift (CUSUM)</p>
              {res.change_point?.significant ? (
                <>
                  <p className="mt-1 text-lg font-semibold tabular-nums">{res.change_point.shift > 0 ? "+" : ""}{formatNumber(res.change_point.shift, 3)}</p>
                  <p className="text-xs text-muted">at {String(res.change_point.at)} · p {formatNumber(res.change_point.p_value, 2)}</p>
                </>
              ) : (
                <p className="mt-1 text-sm text-muted">No significant single shift.</p>
              )}
            </Card>
          </div>
          <Card className="p-4">
            <figure>
              <figcaption className="mb-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted">
                <span className="text-sm font-semibold text-text">{res.column}</span>
                <Badge tone="warning">Experimental</Badge>
                <span className="flex items-center gap-1.5"><span className="h-0.5 w-4 rounded bg-[var(--series-1)]" /> measured</span>
                <span className="flex items-center gap-1.5"><span className="h-0.5 w-4 rounded bg-[var(--series-2)]" /> fitted trend ({res.model})</span>
                <span className="flex items-center gap-1.5"><span className="h-0 w-4 border-t border-dashed border-[var(--status-critical)]" /> threshold</span>
              </figcaption>
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={data} margin={{ top: 6, right: 8, bottom: 18, left: 0 }}>
                    <CartesianGrid stroke="var(--grid)" vertical={false} />
                    <XAxis type="number" dataKey="x" domain={["dataMin", "dataMax"]} tick={{ fontSize: 11, fill: "var(--muted)" }} tickLine={false} axisLine={{ stroke: "var(--border)" }} tickFormatter={(v) => formatNumber(v, 3)} label={{ value: res.x_unit === "h" ? `hours since ${res.time_origin ?? "start"}` : "sample", position: "insideBottom", offset: -10, fontSize: 11, fill: "var(--muted)" }} />
                    <YAxis domain={["auto", "auto"]} tick={{ fontSize: 11, fill: "var(--muted)" }} tickLine={false} axisLine={false} width={56} tickFormatter={(v) => formatNumber(v, 3)} />
                    <Tooltip formatter={(v) => formatNumber(Number(v), 4)} labelFormatter={(l) => `${formatNumber(Number(l), 4)} ${res.x_unit}`} contentStyle={{ background: "var(--surface)", border: "1px solid var(--border)", borderRadius: 8, fontSize: 12 }} />
                    <ReferenceLine y={res.threshold} stroke="var(--status-critical)" strokeDasharray="5 4" />
                    {res.change_point?.significant && <ReferenceLine x={res.change_point.x} stroke="var(--muted)" strokeDasharray="2 4" label={{ value: "level shift", position: "insideTopLeft", fontSize: 10, fill: "var(--muted)" }} />}
                    <Line dataKey="y" name="measured" stroke="var(--series-1)" strokeWidth={1.5} dot={false} isAnimationActive={false} connectNulls />
                    <Line dataKey="fit" name="trend" stroke="var(--series-2)" strokeWidth={2} dot={false} isAnimationActive={false} connectNulls />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </figure>
            <p className="mt-2 text-xs text-muted">Fit on {res.points_in_window} points. Residual σ = {formatNumber(res.residual_sigma, 3)}. No prediction is made when the trend is not statistically significant (p ≥ 0.05) or moves away from the threshold.</p>
          </Card>
        </div>
      )}
    </PageContainer>
  );
}
