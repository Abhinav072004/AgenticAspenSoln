"use client";

import { ArrowLeft, Download, Play, Printer, Save } from "lucide-react";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";

import { PageContainer } from "@/components/app-shell";
import { CalcChart } from "@/components/calc-chart";
import { SweepPanel } from "@/components/sweep-panel";
import { Tex } from "@/components/tex";
import { Alert, Badge, Button, Card, Input, Label, Select, Spinner } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { formatNumber, unitLabel } from "@/lib/format";
import type { CalcResult, CalculatorSpec, Project, SavedCalculation } from "@/lib/types";

type FormState = Record<string, { value: string; unit: string }>;

function initialForm(spec: CalculatorSpec): FormState {
  return Object.fromEntries(
    spec.inputs.map((f) => [f.key, { value: f.default === null ? "" : String(f.default), unit: f.kind === "select" ? "" : (f.units[0] ?? "") }]),
  );
}

function toPayload(spec: CalculatorSpec, form: FormState) {
  return Object.fromEntries(spec.inputs.map((f) => [f.key, f.kind === "select" ? form[f.key].value : { value: form[f.key].value, unit: form[f.key].unit }]));
}

function reportMarkdown(spec: CalculatorSpec, form: FormState, r: CalcResult): string {
  const lines = [`# ${spec.name}`, "", `_ASPEN.AI calculation report · ${new Date().toLocaleString()} · level: ${r.level}_`, "", "## Inputs", "", "| Input | Value |", "|---|---|"];
  spec.inputs.forEach((f) => lines.push(`| ${f.label} | ${form[f.key].value} ${f.kind === "select" ? "" : unitLabel(form[f.key].unit)} |`));
  lines.push("", "## Results", "", "| Output | Value | Unit |", "|---|---|---|");
  r.outputs.forEach((o) => lines.push(`| ${o.label} | ${formatNumber(o.value)} | ${o.unit} |`));
  lines.push("", "## Equations", "", ...r.equations.map((e) => `$$${e}$$`), "", "## Solution steps", "");
  r.steps.forEach((s, i) => lines.push(`${i + 1}. ${s.text}${s.latex ? `: $${s.latex}$` : ""}`));
  lines.push("", "## Assumptions", "", ...r.assumptions.map((a) => `- ${a}`));
  if (r.warnings.length) lines.push("", "## Warnings", "", ...r.warnings.map((w) => `- ${w}`));
  lines.push("", "> Educational/screening calculation. Verify with validated design methods and a qualified engineer before use in design or operation.");
  return lines.join("\n");
}

function CalculatorView() {
  const { id } = useParams<{ id: string }>();
  const savedId = useSearchParams().get("saved");
  const [spec, setSpec] = useState<CalculatorSpec | null>(null);
  const [form, setForm] = useState<FormState>({});
  const [result, setResult] = useState<CalcResult | null>(null);
  const [error, setError] = useState<{ message: string; field?: string } | null>(null);
  const [running, setRunning] = useState(false);
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState("");
  const [projects, setProjects] = useState<Project[]>([]);
  const [title, setTitle] = useState("");
  const [projectId, setProjectId] = useState("");

  const run = useCallback(
    async (s: CalculatorSpec, f: FormState) => {
      setRunning(true);
      setError(null);
      setSavedMsg("");
      try {
        setResult(await api<CalcResult>(`/calculators/${s.id}/run`, { method: "POST", json: { inputs: toPayload(s, f) } }));
      } catch (e) {
        setResult(null);
        setError(e instanceof ApiError ? { message: e.message, field: e.field } : { message: "Calculation failed" });
      } finally {
        setRunning(false);
      }
    },
    [],
  );

  useEffect(() => {
    api<CalculatorSpec>(`/calculators/${id}`)
      .then(async (s) => {
        setSpec(s);
        let f = initialForm(s);
        if (savedId) {
          const saved = await api<SavedCalculation>(`/calculations/${savedId}`).catch(() => null);
          if (saved) {
            setTitle(saved.title);
            setProjectId(saved.project_id ?? "");
            f = { ...f };
            for (const [k, v] of Object.entries(saved.inputs)) {
              if (!f[k]) continue;
              if (v && typeof v === "object") {
                const o = v as { value: unknown; unit?: string };
                f[k] = { value: String(o.value ?? ""), unit: o.unit ?? f[k].unit };
              } else f[k] = { ...f[k], value: String(v) };
            }
          }
        }
        setForm(f);
        run(s, f);
      })
      .catch(() => setError({ message: "Calculator not found." }));
    api<Project[]>("/projects").then(setProjects).catch(() => {});
  }, [id, savedId, run]);

  async function save() {
    if (!spec) return;
    setSaving(true);
    try {
      await api("/calculations", { method: "POST", json: { calculator_id: spec.id, title: title || spec.name, inputs: toPayload(spec, form), project_id: projectId || null } });
      setSavedMsg("Saved to your calculations.");
    } catch (e) {
      setError({ message: e instanceof ApiError ? e.message : "Save failed" });
    } finally {
      setSaving(false);
    }
  }

  function download() {
    if (!spec || !result) return;
    const blob = new Blob([reportMarkdown(spec, form, result)], { type: "text/markdown" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `${spec.id}-report.md`;
    a.click();
    URL.revokeObjectURL(a.href);
  }

  if (!spec) return <PageContainer>{error ? <Alert tone="error">{error.message}</Alert> : <Spinner />}</PageContainer>;

  const primary = result?.outputs.filter((o) => o.primary) ?? [];

  return (
    <PageContainer wide>
      <Link href="/app/calculators" className="mb-4 inline-flex items-center gap-1 text-sm text-muted hover:text-text print:hidden">
        <ArrowLeft className="size-4" /> All calculators
      </Link>
      <div className="mb-6">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="text-xl font-semibold sm:text-2xl">{spec.name}</h1>
          <Badge>{spec.category}</Badge>
          <Badge tone={spec.level === "screening" ? "warning" : "accent"}>{spec.level === "screening" ? "Screening-level" : "Educational / idealized"}</Badge>
        </div>
        <p className="mt-1 text-sm text-muted">{spec.description}</p>
        <p className="mt-1 hidden text-xs text-muted print:block">ASPEN.AI calculation report · {new Date().toLocaleString()}{title ? ` · ${title}` : ""}</p>
      </div>

      <div className="grid gap-6 lg:grid-cols-5">
        <Card className="p-4 lg:col-span-2 print:break-inside-avoid">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              run(spec, form);
            }}
            className="space-y-4"
          >
            {spec.inputs.map((f) => (
              <div key={f.key}>
                <Label htmlFor={f.key}>{f.label}</Label>
                {f.kind === "select" ? (
                  <Select id={f.key} value={form[f.key]?.value ?? ""} onChange={(e) => setForm({ ...form, [f.key]: { ...form[f.key], value: e.target.value } })}>
                    {f.options.map((o) => (
                      <option key={o.value} value={o.value}>
                        {o.label}
                      </option>
                    ))}
                  </Select>
                ) : (
                  <div className="flex gap-2">
                    <Input
                      id={f.key}
                      inputMode="decimal"
                      value={form[f.key]?.value ?? ""}
                      onChange={(e) => setForm({ ...form, [f.key]: { ...form[f.key], value: e.target.value } })}
                      aria-invalid={error?.field === f.key}
                      className={error?.field === f.key ? "border-danger" : ""}
                    />
                    {f.units.length > 1 ? (
                      <Select aria-label={`${f.label} unit`} className="w-32 shrink-0" value={form[f.key]?.unit ?? ""} onChange={(e) => setForm({ ...form, [f.key]: { ...form[f.key], unit: e.target.value } })}>
                        {f.units.map((u) => (
                          <option key={u} value={u}>
                            {unitLabel(u)}
                          </option>
                        ))}
                      </Select>
                    ) : f.units.length === 1 ? (
                      <span className="flex h-10 w-32 shrink-0 items-center rounded-lg bg-surface-2 px-3 text-sm text-muted">{unitLabel(f.units[0])}</span>
                    ) : null}
                  </div>
                )}
                {f.help && <p className="mt-1 text-xs text-muted">{f.help}</p>}
              </div>
            ))}
            <Button type="submit" className="w-full print:hidden" loading={running}>
              <Play className="size-4" /> Calculate
            </Button>
          </form>
        </Card>

        <div className="space-y-4 lg:col-span-3">
          {error && <Alert tone="error">{error.message}</Alert>}
          {result && (
            <>
              <div className="grid gap-3 sm:grid-cols-2">
                {primary.map((o) => (
                  <Card key={o.key} className="p-4">
                    <p className="text-xs font-medium uppercase tracking-wide text-muted">{o.label}</p>
                    <p className="mt-1 text-2xl font-semibold tabular-nums">
                      {formatNumber(o.value)} <span className="text-base font-normal text-muted">{o.unit}</span>
                    </p>
                  </Card>
                ))}
              </div>
              {result.warnings.map((w) => (
                <Alert key={w} tone="warning">
                  {w}
                </Alert>
              ))}
              <Card className="p-4">
                <h2 className="mb-2 text-sm font-semibold">All results</h2>
                <table className="w-full text-sm">
                  <tbody>
                    {result.outputs.map((o) => (
                      <tr key={o.key} className="border-b border-border last:border-0">
                        <td className="py-1.5 pr-3 text-muted">{o.label}</td>
                        <td className="py-1.5 text-right font-medium tabular-nums">
                          {formatNumber(o.value)} <span className="font-normal text-muted">{o.unit}</span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </Card>
              {(result.charts ?? []).map((ch) => (
                <Card key={ch.title} className="p-4 print:break-inside-avoid">
                  <CalcChart chart={ch} />
                </Card>
              ))}
              <Card className="p-4">
                <h2 className="mb-3 text-sm font-semibold">Step-by-step solution</h2>
                <ol className="space-y-3">
                  {result.steps.map((s, i) => (
                    <li key={i} className="text-sm">
                      <p className="text-muted">
                        {i + 1}. {s.text}
                      </p>
                      {s.latex && <Tex math={s.latex} block className="mt-1" />}
                    </li>
                  ))}
                </ol>
              </Card>
              <div className="grid gap-4 md:grid-cols-2">
                <Card className="p-4">
                  <h2 className="mb-2 text-sm font-semibold">Governing equations</h2>
                  <div className="space-y-2 text-sm">
                    {spec.equations.map((e) => (
                      <Tex key={e} math={e} block />
                    ))}
                  </div>
                </Card>
                <Card className="p-4">
                  <h2 className="mb-2 text-sm font-semibold">Assumptions & limitations</h2>
                  <ul className="list-disc space-y-1 pl-5 text-sm text-muted">
                    {spec.assumptions.map((a) => (
                      <li key={a}>{a}</li>
                    ))}
                  </ul>
                  {spec.references.length > 0 && (
                    <>
                      <h3 className="mb-1 mt-3 text-xs font-semibold uppercase tracking-wide text-muted">References</h3>
                      <ul className="space-y-0.5 text-xs text-muted">
                        {spec.references.map((r) => (
                          <li key={r}>{r}</li>
                        ))}
                      </ul>
                    </>
                  )}
                </Card>
              </div>
              <SweepPanel spec={spec} payload={toPayload(spec, form)} form={form} />
              <Card className="p-4 print:hidden">
                <h2 className="mb-3 text-sm font-semibold">Save & export</h2>
                <div className="flex flex-col gap-2 sm:flex-row">
                  <Input value={title} onChange={(e) => setTitle(e.target.value)} placeholder={`Title (e.g. E-101 ${spec.name})`} maxLength={200} aria-label="Calculation title" />
                  <Select value={projectId} onChange={(e) => setProjectId(e.target.value)} className="sm:w-48" aria-label="Project">
                    <option value="">No project</option>
                    {projects.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name}
                      </option>
                    ))}
                  </Select>
                  <Button onClick={save} loading={saving}>
                    <Save className="size-4" /> Save
                  </Button>
                  <Button variant="secondary" onClick={download}>
                    <Download className="size-4" /> Markdown
                  </Button>
                  <Button variant="secondary" onClick={() => window.print()}>
                    <Printer className="size-4" /> Print / PDF
                  </Button>
                </div>
                {savedMsg && <p className="mt-2 text-sm text-success">{savedMsg}</p>}
              </Card>
              <p className="text-xs text-muted">
                {spec.level === "screening" ? "Screening-level estimate." : "Idealized educational calculation."} Verify with validated design methods and a qualified engineer before use in design or operation.
              </p>
            </>
          )}
        </div>
      </div>
    </PageContainer>
  );
}

export default function Page() {
  return (
    <Suspense>
      <CalculatorView />
    </Suspense>
  );
}
