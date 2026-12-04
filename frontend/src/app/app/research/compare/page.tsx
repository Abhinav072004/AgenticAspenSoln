"use client";

import { AlertTriangle, ArrowLeft, CheckCircle2, Download, FileText, HelpCircle, NotebookPen, RefreshCw, Table2, Wand2 } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useState } from "react";

import { PageContainer } from "@/components/app-shell";
import { Alert, Badge, Button, ButtonLink, Card, EmptyState, PageHeader, Select, Spinner } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useDocuments } from "@/lib/hooks";
import type { CompareRow, CompareTable, ExtractionStatus, ExtractionTemplate, Observation } from "@/lib/types";

const RUNNING: ExtractionStatus[] = ["queued", "processing"];

function shortRef(r: CompareRow): string {
  const a = r.authors[0]?.split(" ").slice(-1)[0];
  const who = a ? (r.authors.length > 2 ? `${a} et al.` : r.authors.map((x) => x.split(" ").slice(-1)[0]).join(" & ")) : "";
  return [who, r.year ? `(${r.year})` : ""].filter(Boolean).join(" ");
}

async function download(body: object, filename: string) {
  const res = await fetch("/api/research/compare/export", {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", "X-Requested-With": "aspen" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error("Export failed");
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

function StatusIcon({ o }: { o: Observation }) {
  if (o.status === "verified") return <CheckCircle2 className="size-3.5 shrink-0 text-success" aria-label="Verified: quote found on this page" />;
  if (o.status === "partial") return <HelpCircle className="size-3.5 shrink-0 text-warning" aria-label="Quote found, but the number is not in it" />;
  return <AlertTriangle className="size-3.5 shrink-0 text-danger" aria-label="Not verified: quote not found in the text" />;
}

function Cell({ items, docId }: { items: Observation[] | undefined; docId: string }) {
  if (!items?.length) return <span className="text-muted">—</span>;
  return (
    <ul className="space-y-1.5">
      {items.map((o, i) => {
        const rep = o.reported;
        const converted = o.value !== null && (rep.unit || "") !== (o.unit || "") && o.normalized;
        const tip = [
          `“${o.quote}”`,
          converted ? `Reported as ${rep.value}${rep.value_max !== null ? `–${rep.value_max}` : ""} ${rep.unit}` : "",
          !o.normalized && o.value !== null ? "Unit could not be normalized: shown as reported" : "",
          o.source_corrected ? "Source excerpt corrected during verification" : "",
          o.elided ? "Shortened table-row quote, matched on a single row" : "",
        ]
          .filter(Boolean)
          .join("\n");
        return (
          <li key={i} className="flex items-start gap-1.5" title={tip}>
            <StatusIcon o={o} />
            <span className="min-w-0">
              <span className={o.status === "unverified" ? "line-through decoration-danger/60" : "font-medium"}>{o.display}</span>
              {o.conditions && <span className="block text-xs text-muted">@ {o.conditions}</span>}
              {o.page && (
                <Link
                  href={`/app/research/${docId}?page=${o.page_start}&hl=${encodeURIComponent(o.quote.slice(0, 160))}`}
                  className="ml-1.5 whitespace-nowrap text-xs text-accent hover:underline"
                >
                  {o.page}
                </Link>
              )}
            </span>
          </li>
        );
      })}
    </ul>
  );
}

function ComparePage() {
  const router = useRouter();
  const params = useSearchParams();
  const ids = useMemo(() => (params.get("docs") || "").split(",").filter(Boolean), [params]);
  const templateId = params.get("template") || "gasification";
  const { docs } = useDocuments();
  const [templates, setTemplates] = useState<ExtractionTemplate[]>([]);
  const [table, setTable] = useState<CompareTable | null>(null);
  const [showUnverified, setShowUnverified] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [picked, setPicked] = useState<string[]>([]);

  const setUrl = (docIds: string[], tid = templateId) => router.replace(`/app/research/compare?template=${tid}&docs=${docIds.join(",")}`);

  useEffect(() => {
    api<ExtractionTemplate[]>("/research/templates").then(setTemplates).catch(() => {});
  }, []);

  const load = useCallback(async () => {
    if (!ids.length) return;
    try {
      setTable(await api<CompareTable>("/research/compare", { method: "POST", json: { document_ids: ids, template: templateId, include_unverified: showUnverified } }));
      setError("");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not load the comparison.");
    }
  }, [ids, templateId, showUnverified]);

  useEffect(() => {
    load();
  }, [load]);

  const running = table?.rows.some((r) => RUNNING.includes(r.status)) ?? false;
  useEffect(() => {
    if (!running) return;
    const t = setTimeout(load, 4000);
    return () => clearTimeout(t);
  }, [running, table, load]);

  async function extract(force: boolean) {
    setBusy(true);
    setError("");
    try {
      await api("/research/extractions", { method: "POST", json: { document_ids: ids, template: templateId, force } });
      await load();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not start extraction.");
    } finally {
      setBusy(false);
    }
  }

  async function exportAs(format: "md" | "csv") {
    try {
      await download({ document_ids: ids, template: templateId, format, include_unverified: showUnverified }, `comparison-${templateId}.${format}`);
    } catch {
      setError("Export failed. Please retry.");
    }
  }

  const ready = (docs ?? []).filter((d) => d.status === "ready");

  if (!ids.length) {
    return (
      <PageContainer>
        <Link href="/app/research" className="mb-4 inline-flex items-center gap-1 text-sm text-muted hover:text-text">
          <ArrowLeft className="size-4" /> Research library
        </Link>
        <PageHeader icon={<Table2 className="size-6 text-accent" />} title="Compare papers" description="Choose up to 20 papers to extract and compare their parameters side by side." />
        {docs === null ? (
          <Spinner />
        ) : ready.length === 0 ? (
          <EmptyState icon={<FileText className="size-8" />} title="No processed papers yet">
            Upload PDFs in the <Link href="/app/research" className="text-accent hover:underline">Research library</Link> first.
          </EmptyState>
        ) : (
          <Card className="p-4">
            <div className="max-h-96 space-y-1 overflow-y-auto">
              {ready.map((d) => (
                <label key={d.id} className="flex cursor-pointer items-start gap-2 rounded-lg p-2 text-sm hover:bg-surface-2">
                  <input
                    type="checkbox"
                    className="mt-1 accent-[var(--accent)]"
                    checked={picked.includes(d.id)}
                    onChange={(e) => setPicked((p) => (e.target.checked ? [...p, d.id].slice(0, 20) : p.filter((x) => x !== d.id)))}
                  />
                  <span>
                    {d.title || d.filename}
                    <span className="block text-xs text-muted">{[d.authors.slice(0, 3).join(", "), d.year].filter(Boolean).join(" · ")}</span>
                  </span>
                </label>
              ))}
            </div>
            <Button className="mt-3" disabled={!picked.length} onClick={() => setUrl(picked)}>
              Compare {picked.length || ""} papers
            </Button>
          </Card>
        )}
      </PageContainer>
    );
  }

  const rows = table?.rows ?? [];
  const missing = rows.filter((r) => ["missing", "failed", "interrupted"].includes(r.status)).length;
  const hidden = rows.reduce((n, r) => n + r.hidden_unverified, 0);
  const anyReady = rows.some((r) => r.status === "ready");
  const reviewQ = "Write a literature review of the attached papers: scope, methods and systems compared, key findings by theme with a comparison table, agreements and contradictions, research gaps, and suggested next experiments.";

  return (
    <PageContainer wide>
      <Link href="/app/research" className="mb-4 inline-flex items-center gap-1 text-sm text-muted hover:text-text">
        <ArrowLeft className="size-4" /> Research library
      </Link>
      <PageHeader
        icon={<Table2 className="size-6 text-accent" />}
        title="Compare papers"
        description="Parameters extracted by AI, each checked against the PDF text and linked to the page it came from. Units are normalized deterministically."
        actions={
          <>
            <Button variant="secondary" onClick={() => exportAs("md")} disabled={!anyReady}>
              <Download className="size-4" /> Markdown
            </Button>
            <Button variant="secondary" onClick={() => exportAs("csv")} disabled={!anyReady}>
              <Download className="size-4" /> CSV
            </Button>
            <ButtonLink href={`/app/copilot?mode=review&docs=${ids.join(",")}&q=${encodeURIComponent(reviewQ)}`}>
              <NotebookPen className="size-4" /> Draft literature review
            </ButtonLink>
          </>
        }
      />

      <Card className="mb-4 flex flex-wrap items-center gap-3 p-3">
        <Select value={templateId} onChange={(e) => setUrl(ids, e.target.value)} className="h-9 w-full sm:w-72" aria-label="Extraction template">
          {(templates.length ? templates : [{ id: templateId, name: templateId } as ExtractionTemplate]).map((t) => (
            <option key={t.id} value={t.id}>
              {t.name}
            </option>
          ))}
        </Select>
        {missing > 0 && (
          <Button onClick={() => extract(false)} loading={busy}>
            <Wand2 className="size-4" /> Extract data from {missing} paper{missing > 1 ? "s" : ""}
          </Button>
        )}
        {missing === 0 && anyReady && (
          <Button variant="ghost" onClick={() => extract(true)} loading={busy} disabled={running}>
            <RefreshCw className="size-4" /> Re-extract all
          </Button>
        )}
        <label className="ml-auto flex items-center gap-2 text-sm text-muted">
          <input type="checkbox" className="accent-[var(--accent)]" checked={showUnverified} onChange={(e) => setShowUnverified(e.target.checked)} />
          Show unverified values
        </label>
      </Card>

      {error && <Alert tone="error" className="mb-4">{error}</Alert>}
      {running && (
        <Alert tone="info" className="mb-4">
          Extracting… papers are processed one at a time to stay within the AI provider&apos;s rate limits (about 15–30 s each).
        </Alert>
      )}

      {table === null ? (
        <Spinner />
      ) : (
        <>
          <div className="overflow-x-auto rounded-xl border border-border bg-surface">
            <table className="w-full min-w-max border-collapse text-sm">
              <thead>
                <tr className="border-b border-border bg-surface-2/60 text-left text-xs uppercase tracking-wide text-muted">
                  <th className="sticky left-0 z-10 w-36 min-w-36 sm:w-64 sm:min-w-64 bg-surface-2 px-3 py-2 font-medium">Paper</th>
                  {table.fields.map((f) => (
                    <th key={f.key} className="min-w-40 px-3 py-2 font-medium">
                      {f.label}
                      {table.template.fields.find((x) => x.key === f.key)?.unit && (
                        <span className="ml-1 normal-case text-muted/80">[{table.template.fields.find((x) => x.key === f.key)?.unit}]</span>
                      )}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.document_id} className="border-b border-border align-top last:border-0">
                    <th scope="row" className="sticky left-0 z-10 w-36 min-w-36 sm:w-64 sm:min-w-64 bg-surface px-3 py-3 text-left font-normal">
                      <Link href={`/app/research/${r.document_id}`} className="line-clamp-3 font-medium hover:text-accent">
                        {r.title}
                      </Link>
                      <span className="mt-0.5 block text-xs text-muted">{shortRef(r) || "Authors not detected"}</span>
                      <span className="mt-1 flex flex-wrap items-center gap-1">
                        {RUNNING.includes(r.status) ? (
                          <Badge tone="accent">
                            <Spinner className="size-3" /> {r.status}
                          </Badge>
                        ) : r.status === "ready" ? (
                          <Badge tone="success">
                            {(r.stats.verified ?? 0) + (r.stats.partial ?? 0)}/{r.stats.total ?? 0} verified
                          </Badge>
                        ) : r.status === "missing" ? (
                          <Badge>not extracted</Badge>
                        ) : (
                          <Badge tone="danger" className="max-w-56 whitespace-normal" >
                            {r.status}
                            {r.error ? `: ${r.error}` : ""}
                          </Badge>
                        )}
                      </span>
                    </th>
                    {table.fields.map((f) => (
                      <td key={f.key} className="max-w-64 px-3 py-3">
                        <Cell items={r.cells[f.key]} docId={r.document_id} />
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
            {table.fields.length === 0 && (
              <p className="p-4 text-sm text-muted">{running ? "Values appear here as each paper finishes." : "No values yet. Click “Extract data” to start."}</p>
            )}
          </div>
          <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-xs text-muted">
            <span className="inline-flex items-center gap-1">
              <CheckCircle2 className="size-3.5 text-success" /> quote found on the cited page
            </span>
            <span className="inline-flex items-center gap-1">
              <HelpCircle className="size-3.5 text-warning" /> quote found, number not in it
            </span>
            <span className="inline-flex items-center gap-1">
              <AlertTriangle className="size-3.5 text-danger" /> not found in the text: check the paper
            </span>
            {hidden > 0 && !showUnverified && <span>{hidden} unverified value{hidden > 1 ? "s" : ""} hidden</span>}
            <span>Hover a value for its quote; click the page to see it highlighted.</span>
          </div>
        </>
      )}
    </PageContainer>
  );
}

export default function Page() {
  return (
    <Suspense>
      <ComparePage />
    </Suspense>
  );
}
