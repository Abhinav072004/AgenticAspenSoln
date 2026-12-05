"use client";

import { AlertTriangle, Check, Copy, Download, Info, PenLine, RefreshCw, UploadCloud, Workflow, XCircle } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { PageContainer } from "@/components/app-shell";
import { SimTabs } from "@/components/simulation/sim-tabs";
import { Alert, Badge, Button, Card, EmptyState, PageHeader, Select, Textarea } from "@/components/ui";
import { api, ApiError, upload } from "@/lib/api";

type Simulator = "hysys" | "aspenplus";

interface Unit {
  id: string;
  name: string;
  kind: string;
}
interface Stream {
  id: string;
  name: string;
  from_unit: string;
  to_unit: string;
  connect_point: string;
}
interface Flowsheet {
  case_name: string;
  property_package: string;
  property_package_reason: string;
  materials: string[];
  units: Unit[];
  feed_streams: Stream[];
  intermediate_streams: Stream[];
  product_streams: Stream[];
}
interface Result {
  simulator: Simulator;
  flowsheet: Flowsheet;
  components: { material: string; status: "pure" | "mixture" | "unresolved"; match: string; method: string; hysys: string[]; aspen: string[] }[];
  warnings: { level: "info" | "warning" | "error"; message: string }[];
  script: string;
  filename: string;
  description?: string;
}
interface Options {
  simulators: Record<Simulator, string>;
  vision_configured: boolean;
  max_image_mb: number;
}

const LEVEL = {
  error: { icon: XCircle, cls: "text-danger" },
  warning: { icon: AlertTriangle, cls: "text-warning" },
  info: { icon: Info, cls: "text-muted" },
};

export default function SketchPage() {
  const fileRef = useRef<HTMLInputElement>(null);
  const [opts, setOpts] = useState<Options | null>(null);
  const [simulator, setSimulator] = useState<Simulator>("hysys");
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [res, setRes] = useState<Result | null>(null);
  const [description, setDescription] = useState("");
  const [editing, setEditing] = useState(false);
  const [json, setJson] = useState("");
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    api<Options>("/sketch/options").then(setOpts).catch(() => {});
  }, []);
  useEffect(() => {
    if (!file) return;
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  async function analyze() {
    if (!file) return;
    setBusy(true);
    setError("");
    const form = new FormData();
    form.append("file", file);
    form.append("simulator", simulator);
    try {
      const r = await upload<Result>("/sketch/analyze", form);
      setRes(r);
      setDescription(r.description ?? "");
      setEditing(false);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "The sketch could not be analyzed.");
    } finally {
      setBusy(false);
    }
  }

  async function regenerate(flowsheet: Flowsheet, sim: Simulator) {
    setBusy(true);
    setError("");
    try {
      setRes(await api<Result>("/sketch/generate", { method: "POST", json: { flowsheet, simulator: sim } }));
      setEditing(false);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "The script could not be generated.");
    } finally {
      setBusy(false);
    }
  }

  function applyJson() {
    try {
      regenerate(JSON.parse(json) as Flowsheet, simulator);
    } catch {
      setError("The flowsheet is not valid JSON.");
    }
  }

  function download() {
    if (!res) return;
    const url = URL.createObjectURL(new Blob([res.script], { type: "text/x-python" }));
    const a = Object.assign(document.createElement("a"), { href: url, download: res.filename });
    a.click();
    URL.revokeObjectURL(url);
  }

  const fs = res?.flowsheet;
  const streams = fs ? [...fs.feed_streams.map((s) => ({ ...s, type: "feed" })), ...fs.intermediate_streams.map((s) => ({ ...s, type: "internal" })), ...fs.product_streams.map((s) => ({ ...s, type: "product" }))] : [];
  const counts = res ? (["error", "warning"] as const).map((l) => res.warnings.filter((w) => w.level === l).length) : [0, 0];

  return (
    <div className="flex h-full flex-col">
      <SimTabs />
      <div className="min-h-0 flex-1 overflow-y-auto">
        <PageContainer wide>
          <PageHeader
            icon={<Workflow className="size-6 text-accent" />}
            title="Sketch to simulation"
            description="Upload a process flow diagram or a clean sketch. A vision model reads it, ASPEN.AI turns it into a structured flowsheet you can review and edit, and generates an Aspen HYSYS or Aspen Plus Python (COM) script. The script is never run here: run it on a machine with a licensed simulator. Nothing is stored."
          />
          {opts && !opts.vision_configured && (
            <Alert tone="warning" className="mb-4">Reading images needs a vision model, which is not configured on this server. You can still paste a flowsheet JSON below and generate a script.</Alert>
          )}
          {error && <Alert tone="error" className="mb-4">{error}</Alert>}

          <Card className="mb-4 space-y-3 p-4">
            <div className="flex flex-wrap items-center gap-2">
              <input ref={fileRef} type="file" accept="image/png,image/jpeg,image/webp" hidden onChange={(e) => setFile(e.target.files?.[0] ?? null)} aria-label="Flowsheet image" />
              <Button variant="secondary" onClick={() => fileRef.current?.click()}>
                <UploadCloud className="size-4" /> {file ? "Change image" : "Choose image"}
              </Button>
              <Select value={simulator} onChange={(e) => setSimulator(e.target.value as Simulator)} aria-label="Target simulator" className="w-auto">
                <option value="hysys">Aspen HYSYS</option>
                <option value="aspenplus">Aspen Plus</option>
              </Select>
              <Button onClick={analyze} disabled={!file || opts?.vision_configured === false} loading={busy && !!file}>
                <Workflow className="size-4" /> Generate flowsheet
              </Button>
              {!res && (
                <Button
                  variant="ghost"
                  onClick={() => {
                    setEditing(true);
                    setJson(JSON.stringify({ case_name: "My_case", property_package: "Peng-Robinson", materials: [], units: [], feed_streams: [], intermediate_streams: [], product_streams: [] }, null, 1));
                  }}
                >
                  <PenLine className="size-4" /> Start from JSON
                </Button>
              )}
              <span className="text-xs text-muted">PNG, JPEG or WebP, up to {opts?.max_image_mb ?? 8} MB. Reading takes about 10–40 s.</span>
            </div>
            {preview && (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={preview} alt="Uploaded flowsheet" className="max-h-72 w-full rounded-lg border border-border bg-white object-contain" />
            )}
          </Card>

          {editing && (
            <Card className="mb-4 space-y-2 p-4">
              <h2 className="text-sm font-semibold">Edit flowsheet (JSON)</h2>
              <p className="text-xs text-muted">Fix unit kinds, ids or connections, then regenerate. Regenerating is deterministic and uses no AI.</p>
              <Textarea value={json} onChange={(e) => setJson(e.target.value)} rows={18} className="font-mono text-xs" aria-label="Flowsheet JSON" spellCheck={false} />
              <div className="flex gap-2">
                <Button onClick={applyJson} loading={busy}>
                  <RefreshCw className="size-4" /> Regenerate script
                </Button>
                <Button variant="ghost" onClick={() => setEditing(false)}>Cancel</Button>
              </div>
            </Card>
          )}

          {!res && !editing && (
            <EmptyState icon={<Workflow className="size-8" />} title="From drawing to simulator script">
              Works best with clear PFDs: labelled equipment, visible stream lines and arrows. The AI reading is a draft: review the units, streams and components before running the script.
            </EmptyState>
          )}

          {res && fs && (
            <div className="space-y-4">
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                {[
                  ["Unit operations", String(fs.units.length)],
                  ["Streams", String(streams.length)],
                  ["Components", String(res.components.reduce((n, c) => n + (res.simulator === "hysys" ? c.hysys : c.aspen).length, 0))],
                  ["Errors / warnings", `${counts[0]} / ${counts[1]}`],
                ].map(([k, v]) => (
                  <Card key={k} className="p-4">
                    <p className="text-xs font-medium uppercase tracking-wide text-muted">{k}</p>
                    <p className="mt-1 text-2xl font-semibold tabular-nums">{v}</p>
                  </Card>
                ))}
              </div>

              {res.warnings.length > 0 && (
                <Card className="p-4">
                  <h2 className="mb-2 text-sm font-semibold">Checks</h2>
                  <ul className="space-y-1.5 text-sm">
                    {res.warnings.map((w, i) => {
                      const L = LEVEL[w.level];
                      return (
                        <li key={i} className="flex gap-2">
                          <L.icon className={`mt-0.5 size-4 shrink-0 ${L.cls}`} aria-label={w.level} />
                          <span>{w.message}</span>
                        </li>
                      );
                    })}
                  </ul>
                </Card>
              )}

              <div className="grid gap-4 lg:grid-cols-2">
                <Card className="overflow-x-auto p-4">
                  <h2 className="mb-2 text-sm font-semibold">Unit operations</h2>
                  <table className="w-full text-sm">
                    <thead className="text-left text-xs text-muted">
                      <tr><th className="py-1 pr-3">ID</th><th className="pr-3">Name</th><th>Kind</th></tr>
                    </thead>
                    <tbody>
                      {fs.units.map((u) => (
                        <tr key={u.id} className="border-t border-border">
                          <td className="py-1 pr-3 font-mono text-xs">{u.id}</td>
                          <td className="pr-3">{u.name}</td>
                          <td>{u.kind === "other" ? <Badge tone="danger">unsupported</Badge> : <Badge>{u.kind}</Badge>}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </Card>
                <Card className="overflow-x-auto p-4">
                  <h2 className="mb-2 text-sm font-semibold">Basis</h2>
                  <p className="text-sm">
                    <span className="text-muted">Case</span> <span className="font-mono">{fs.case_name}</span> · <span className="text-muted">Property package</span> <b>{fs.property_package}</b>
                  </p>
                  {fs.property_package_reason && <p className="mt-1 text-xs text-muted">{fs.property_package_reason}</p>}
                  <table className="mt-3 w-full text-sm">
                    <thead className="text-left text-xs text-muted">
                      <tr><th className="py-1 pr-3">Material</th><th className="pr-3">Match</th><th>{res.simulator === "hysys" ? "HYSYS" : "Aspen Plus"} components</th></tr>
                    </thead>
                    <tbody>
                      {res.components.map((c) => (
                        <tr key={c.material} className="border-t border-border align-top">
                          <td className="py-1 pr-3">{c.material}</td>
                          <td className="pr-3">{c.status === "unresolved" ? <Badge tone="warning">not found</Badge> : <span className="text-xs">{c.match} <span className="text-muted">({c.method})</span></span>}</td>
                          <td className="font-mono text-xs">{(res.simulator === "hysys" ? c.hysys : c.aspen).join(", ")}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </Card>
              </div>

              <Card className="overflow-x-auto p-4">
                <h2 className="mb-2 text-sm font-semibold">Streams</h2>
                <table className="w-full text-sm">
                  <thead className="text-left text-xs text-muted">
                    <tr><th className="py-1 pr-3">ID</th><th className="pr-3">Name</th><th className="pr-3">Type</th><th className="pr-3">From</th><th className="pr-3">To</th><th>Port</th></tr>
                  </thead>
                  <tbody>
                    {streams.map((s) => (
                      <tr key={s.id} className="border-t border-border">
                        <td className="py-1 pr-3 font-mono text-xs">{s.id}</td>
                        <td className="pr-3">{s.name}</td>
                        <td className="pr-3 text-xs text-muted">{s.type}</td>
                        <td className="pr-3 font-mono text-xs">{s.from_unit || "—"}</td>
                        <td className="pr-3 font-mono text-xs">{s.to_unit || "—"}</td>
                        <td className="text-xs">{s.connect_point}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </Card>

              {description && (
                <Card className="p-4">
                  <details>
                    <summary className="cursor-pointer text-sm font-semibold">What the vision model read</summary>
                    <pre className="mt-2 whitespace-pre-wrap text-xs text-muted">{description}</pre>
                  </details>
                </Card>
              )}

              <Card className="p-4">
                <div className="mb-2 flex flex-wrap items-center gap-2">
                  <h2 className="text-sm font-semibold">{res.filename}</h2>
                  <Select
                    value={res.simulator}
                    onChange={(e) => {
                      const sim = e.target.value as Simulator;
                      setSimulator(sim);
                      regenerate(fs, sim);
                    }}
                    aria-label="Script simulator"
                    className="w-auto"
                  >
                    <option value="hysys">Aspen HYSYS</option>
                    <option value="aspenplus">Aspen Plus</option>
                  </Select>
                  <div className="ml-auto flex flex-wrap gap-2">
                    <Button
                      variant="ghost"
                      onClick={() => {
                        setJson(JSON.stringify(fs, null, 1));
                        setEditing(true);
                        window.scrollTo({ top: 0, behavior: "smooth" });
                      }}
                    >
                      <PenLine className="size-4" /> Edit flowsheet
                    </Button>
                    <Button
                      variant="secondary"
                      onClick={() => {
                        navigator.clipboard?.writeText(res.script).then(() => {
                          setCopied(true);
                          setTimeout(() => setCopied(false), 1500);
                        });
                      }}
                    >
                      {copied ? <Check className="size-4" /> : <Copy className="size-4" />} Copy
                    </Button>
                    <Button onClick={download}>
                      <Download className="size-4" /> Download .py
                    </Button>
                  </div>
                </div>
                <p className="mb-2 text-xs text-muted">Run with Python on Windows with pywin32 and a licensed {res.simulator === "hysys" ? "Aspen HYSYS" : "Aspen Plus"}. COM type and port names vary between versions; lines marked MANUAL ACTION NEEDED need your attention.</p>
                <pre className="max-h-[32rem] overflow-auto rounded-lg bg-surface-2 p-3 text-xs" aria-label="Generated script">{res.script}</pre>
              </Card>
            </div>
          )}
        </PageContainer>
      </div>
    </div>
  );
}
