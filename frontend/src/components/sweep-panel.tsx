"use client";

import { LineChart as LineIcon } from "lucide-react";
import { useMemo, useState } from "react";

import { CalcChart, type ChartSpec } from "@/components/calc-chart";
import { Alert, Button, Card, Input, Label, Select } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { unitLabel } from "@/lib/format";
import type { CalculatorSpec } from "@/lib/types";

interface SweepResult {
  x: number[];
  x_label: string;
  x_unit: string;
  outputs: { key: string; label: string; unit: string; primary: boolean; values: (number | null)[] }[];
  errors: (string | null)[];
}

/** Sensitivity: vary one numeric input over a range and plot any numeric output. */
export function SweepPanel({ spec, payload, form }: { spec: CalculatorSpec; payload: Record<string, unknown>; form: Record<string, { value: string; unit: string }> }) {
  const numeric = useMemo(() => spec.inputs.filter((f) => f.kind !== "select"), [spec]);
  const [vary, setVary] = useState(numeric[0]?.key ?? "");
  const current = Number(form[vary]?.value);
  const [start, setStart] = useState("");
  const [stop, setStop] = useState("");
  const [result, setResult] = useState<SweepResult | null>(null);
  const [outKey, setOutKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  if (!numeric.length) return null;
  const field = numeric.find((f) => f.key === vary) ?? numeric[0];
  const unit = form[field.key]?.unit || field.units[0] || "";
  const defStart = Number.isFinite(current) && current !== 0 ? current * 0.5 : 0;
  const defStop = Number.isFinite(current) && current !== 0 ? current * 1.5 : 1;

  async function runSweep() {
    setBusy(true);
    setError("");
    try {
      const r = await api<SweepResult>(`/calculators/${spec.id}/sweep`, {
        method: "POST",
        json: { inputs: payload, vary: field.key, start: Number(start || defStart), stop: Number(stop || defStop), unit, points: 25 },
      });
      setResult(r);
      if (!r.outputs.some((o) => o.key === outKey)) setOutKey(r.outputs.find((o) => o.primary)?.key ?? r.outputs[0]?.key ?? "");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Sensitivity run failed");
    } finally {
      setBusy(false);
    }
  }

  const out = result?.outputs.find((o) => o.key === outKey);
  const failed = result?.errors.filter(Boolean).length ?? 0;
  const chart: ChartSpec | null =
    result && out
      ? {
          title: `${out.label} vs ${result.x_label}`,
          x_label: `${result.x_label}${result.x_unit ? ` (${unitLabel(result.x_unit)})` : ""}`,
          y_label: `${out.label}${out.unit ? ` (${out.unit})` : ""}`,
          series: [{ name: out.label, kind: "line", points: result.x.map((x, i) => [x, out.values[i]] as [number, number | null]).filter((p): p is [number, number] => p[1] !== null) }],
        }
      : null;

  return (
    <Card className="p-4 print:hidden">
      <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold">
        <LineIcon className="size-4 text-accent" /> Sensitivity analysis
      </h2>
      <div className="grid gap-3 sm:grid-cols-4">
        <div className="sm:col-span-2">
          <Label htmlFor="sweep-vary">Vary</Label>
          <Select id="sweep-vary" value={field.key} onChange={(e) => { setVary(e.target.value); setStart(""); setStop(""); setResult(null); }}>
            {numeric.map((f) => (
              <option key={f.key} value={f.key}>
                {f.label}
              </option>
            ))}
          </Select>
        </div>
        <div>
          <Label htmlFor="sweep-from">From {unit && `(${unitLabel(unit)})`}</Label>
          <Input id="sweep-from" inputMode="decimal" value={start} placeholder={String(+defStart.toPrecision(4))} onChange={(e) => setStart(e.target.value)} />
        </div>
        <div>
          <Label htmlFor="sweep-to">To</Label>
          <Input id="sweep-to" inputMode="decimal" value={stop} placeholder={String(+defStop.toPrecision(4))} onChange={(e) => setStop(e.target.value)} />
        </div>
      </div>
      <div className="mt-3 flex flex-wrap items-end gap-3">
        <Button variant="secondary" onClick={runSweep} loading={busy}>
          Run sensitivity
        </Button>
        {result && (
          <div className="min-w-48 flex-1">
            <Label htmlFor="sweep-out">Plot output</Label>
            <Select id="sweep-out" value={outKey} onChange={(e) => setOutKey(e.target.value)}>
              {result.outputs.map((o) => (
                <option key={o.key} value={o.key}>
                  {o.label}
                  {o.unit ? ` (${o.unit})` : ""}
                </option>
              ))}
            </Select>
          </div>
        )}
      </div>
      {error && <Alert tone="error" className="mt-3">{error}</Alert>}
      {chart && (
        <div className="mt-4">
          <CalcChart chart={chart} />
          {failed > 0 && <p className="mt-1 text-xs text-muted">{failed} of {result?.x.length} points are outside the valid range and were left out.</p>}
        </div>
      )}
    </Card>
  );
}
