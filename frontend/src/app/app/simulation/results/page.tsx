"use client";

import { AlertTriangle, CheckCircle2, FileSearch, Info, MessagesSquare, UploadCloud, XCircle } from "lucide-react";
import { useRef, useState } from "react";

import { PageContainer } from "@/components/app-shell";
import { SimTabs } from "@/components/simulation/sim-tabs";
import { Alert, Badge, Button, ButtonLink, Card, EmptyState, PageHeader } from "@/components/ui";
import { ApiError, upload } from "@/lib/api";
import { formatNumber } from "@/lib/format";

interface SimStream {
  name: string;
  source: string | null;
  dest: string | null;
  temperature_c: number | null;
  pressure_bar: number | null;
  vapor_fraction: number | null;
  mass_flow_kgh: number | null;
  mole_flow_kmolh: number | null;
  components: Record<string, number>;
  component_basis: string;
}

interface Analysis {
  filename: string;
  source: "aspen_plus_rep" | "stream_table";
  streams: SimStream[];
  blocks: { name: string; model: string }[];
  messages: { level: "error" | "warning"; severity: string; block: string; text: string }[];
  convergence: string[];
  balance: {
    overall: { in: number; out: number; relative: number; feeds: string[]; products: string[] } | null;
    blocks: { block: string; in: number | null; out: number | null; relative: number | null; note?: string }[];
    note?: string;
  };
  checks: { level: "error" | "warning" | "info"; message: string; where: string }[];
  summary: string;
}

const LEVEL = {
  error: { icon: XCircle, cls: "text-danger" },
  warning: { icon: AlertTriangle, cls: "text-warning" },
  info: { icon: Info, cls: "text-muted" },
};

function pct(x: number | null | undefined) {
  return x === null || x === undefined ? "—" : `${formatNumber(x * 100, 3)}%`;
}

export default function SimulationResultsPage() {
  const fileRef = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [res, setRes] = useState<Analysis | null>(null);

  async function onFile(f: File | undefined) {
    if (!f) return;
    setBusy(true);
    setError("");
    const form = new FormData();
    form.append("file", f);
    try {
      setRes(await upload<Analysis>("/simulation/analyze", form));
    } catch (e) {
      setRes(null);
      setError(e instanceof ApiError ? e.message : "Analysis failed");
    } finally {
      setBusy(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  const errors = res ? res.messages.filter((m) => m.level === "error").length + res.checks.filter((c) => c.level === "error").length : 0;
  const warnings = res ? res.messages.filter((m) => m.level === "warning").length + res.checks.filter((c) => c.level === "warning").length : 0;
  const ov = res?.balance.overall;
  const ask = res ? `Help me interpret and troubleshoot these simulation results. Explain the likely causes of each error and warning and what to check in the model.\n\n${res.summary}`.slice(0, 1800) : "";

  return (
    <div className="flex h-full flex-col">
      <SimTabs />
      <div className="min-h-0 flex-1 overflow-y-auto">
        <PageContainer wide>
          <PageHeader
            icon={<FileSearch className="size-6 text-accent" />}
            title="Analyze simulation results"
            description="Upload an Aspen Plus report (.rep) or a stream table exported from Aspen Plus, HYSYS or DWSIM (.csv / .xlsx). ASPEN.AI checks mass balances and physical consistency deterministically. Nothing is stored."
            actions={
              <>
                <input ref={fileRef} type="file" accept=".rep,.txt,.csv,.xlsx,.xlsm" hidden onChange={(e) => onFile(e.target.files?.[0])} />
                <Button onClick={() => fileRef.current?.click()} loading={busy}>
                  <UploadCloud className="size-4" /> Upload results
                </Button>
              </>
            }
          />
          {error && <Alert tone="error" className="mb-4">{error}</Alert>}
          {!res ? (
            <button className="w-full" onClick={() => fileRef.current?.click()}>
              <EmptyState icon={<UploadCloud className="size-8" />} title="Upload a report or stream table">
                Stream tables: one row per property (Temperature, Pressure, Vapor Fraction, Mass Flow, component rows), one column per stream, optional units column and From / To rows.
                Aspen Plus .rep parsing is experimental: report layouts vary between versions, so compare with your report.
              </EmptyState>
            </button>
          ) : (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center gap-2 text-sm">
                <span className="font-medium">{res.filename}</span>
                <Badge>{res.source === "aspen_plus_rep" ? "Aspen Plus report (experimental parser)" : "Stream table"}</Badge>
                <ButtonLink href={`/app/simulation?q=${encodeURIComponent(ask)}`} variant="secondary" className="ml-auto">
                  <MessagesSquare className="size-4" /> Ask the Simulation Assistant
                </ButtonLink>
              </div>

              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                {[
                  ["Streams", String(res.streams.length)],
                  ["Blocks", String(res.blocks.length)],
                  ["Errors / warnings", `${errors} / ${warnings}`],
                  ["Overall mass balance", ov ? pct(ov.relative) : "—"],
                ].map(([k, v]) => (
                  <Card key={k} className="p-4">
                    <p className="text-xs font-medium uppercase tracking-wide text-muted">{k}</p>
                    <p className="mt-1 text-2xl font-semibold tabular-nums">{v}</p>
                  </Card>
                ))}
              </div>

              {(res.messages.length > 0 || res.convergence.length > 0) && (
                <Card className="p-4">
                  <h2 className="mb-2 text-sm font-semibold">Run messages</h2>
                  <ul className="space-y-2 text-sm">
                    {res.messages.map((m, i) => {
                      const L = LEVEL[m.level];
                      return (
                        <li key={i} className="flex gap-2">
                          <L.icon className={`mt-0.5 size-4 shrink-0 ${L.cls}`} aria-label={m.level} />
                          <span>
                            <span className="font-medium">{m.severity}</span>
                            {m.block && <span className="text-muted"> · block {m.block}</span>}
                            <span className="block text-muted">{m.text}</span>
                          </span>
                        </li>
                      );
                    })}
                    {res.convergence.map((c, i) => (
                      <li key={`c${i}`} className="flex gap-2 text-muted">
                        <Info className="mt-0.5 size-4 shrink-0" /> {c}
                      </li>
                    ))}
                  </ul>
                </Card>
              )}

              <Card className="p-4">
                <h2 className="mb-2 text-sm font-semibold">Consistency checks</h2>
                {res.checks.filter((c) => c.level !== "info").length === 0 ? (
                  <p className="flex items-center gap-2 text-sm text-success">
                    <CheckCircle2 className="size-4" /> No balance or consistency problems found in the parsed data.
                  </p>
                ) : null}
                <ul className="space-y-1.5 text-sm">
                  {res.checks.map((c, i) => {
                    const L = LEVEL[c.level];
                    return (
                      <li key={i} className="flex gap-2">
                        <L.icon className={`mt-0.5 size-4 shrink-0 ${L.cls}`} aria-label={c.level} />
                        <span>
                          {c.where && <span className="font-medium">{c.where}: </span>}
                          <span className={c.level === "info" ? "text-muted" : ""}>{c.message}</span>
                        </span>
                      </li>
                    );
                  })}
                </ul>
                {res.balance.note && <p className="mt-2 text-xs text-muted">{res.balance.note}</p>}
              </Card>

              {res.balance.blocks.length > 0 && (
                <Card className="p-4">
                  <h2 className="mb-2 text-sm font-semibold">Mass balance by block (kg/h)</h2>
                  <div className="overflow-x-auto">
                    <table className="w-full min-w-max text-sm">
                      <thead>
                        <tr className="border-b border-border text-left text-xs uppercase tracking-wide text-muted">
                          <th className="py-1.5 pr-4 font-medium">Block</th>
                          <th className="py-1.5 pr-4 text-right font-medium">In</th>
                          <th className="py-1.5 pr-4 text-right font-medium">Out</th>
                          <th className="py-1.5 text-right font-medium">Imbalance</th>
                        </tr>
                      </thead>
                      <tbody>
                        {res.balance.blocks.map((b) => (
                          <tr key={b.block} className="border-b border-border last:border-0 tabular-nums">
                            <td className="py-1.5 pr-4 font-medium">
                              {b.block}
                              {res.blocks.find((x) => x.name === b.block)?.model && <span className="ml-1 text-xs text-muted">{res.blocks.find((x) => x.name === b.block)?.model}</span>}
                            </td>
                            <td className="py-1.5 pr-4 text-right">{formatNumber(b.in)}</td>
                            <td className="py-1.5 pr-4 text-right">{formatNumber(b.out)}</td>
                            <td className={`py-1.5 text-right ${b.relative !== null && Math.abs(b.relative) > 0.001 ? "font-semibold text-danger" : ""}`}>{b.note ?? pct(b.relative)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </Card>
              )}

              {res.streams.length > 0 && (
                <Card className="p-4">
                  <h2 className="mb-2 text-sm font-semibold">Streams (normalized units)</h2>
                  <div className="overflow-x-auto">
                    <table className="w-full min-w-max text-sm">
                      <thead>
                        <tr className="border-b border-border text-left text-xs uppercase tracking-wide text-muted">
                          {["Stream", "From", "To", "T (°C)", "P (bar)", "Vapor frac.", "Mass flow (kg/h)", "Mole flow (kmol/h)", "Components"].map((h) => (
                            <th key={h} className="py-1.5 pr-4 font-medium">
                              {h}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {res.streams.map((s) => (
                          <tr key={s.name} className="border-b border-border align-top last:border-0 tabular-nums">
                            <td className="py-1.5 pr-4 font-medium">{s.name}</td>
                            <td className="py-1.5 pr-4 text-muted">{s.source ?? "feed"}</td>
                            <td className="py-1.5 pr-4 text-muted">{s.dest ?? "product"}</td>
                            <td className="py-1.5 pr-4">{formatNumber(s.temperature_c)}</td>
                            <td className="py-1.5 pr-4">{formatNumber(s.pressure_bar)}</td>
                            <td className="py-1.5 pr-4">{formatNumber(s.vapor_fraction, 3)}</td>
                            <td className="py-1.5 pr-4">{formatNumber(s.mass_flow_kgh)}</td>
                            <td className="py-1.5 pr-4">{formatNumber(s.mole_flow_kmolh)}</td>
                            <td className="max-w-72 py-1.5 text-xs text-muted">
                              {Object.entries(s.components)
                                .slice(0, 8)
                                .map(([k, v]) => `${k} ${formatNumber(v, 4)}`)
                                .join(" · ")}
                              {s.component_basis && <span className="block">({s.component_basis.replace("_", " ")})</span>}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </Card>
              )}
              <p className="text-xs text-muted">Checks use the totals in the uploaded file; solid substreams, heat and work streams are not included. Verify flagged items in the simulator.</p>
            </div>
          )}
        </PageContainer>
      </div>
    </div>
  );
}
