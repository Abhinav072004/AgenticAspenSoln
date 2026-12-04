"use client";

import { ArrowLeft, BadgeCheck, ExternalLink, MessageSquareText, Search, Sparkles } from "lucide-react";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";

import { PageContainer } from "@/components/app-shell";
import { Alert, Badge, Button, ButtonLink, Card, Select, Spinner } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { fileSize } from "@/lib/format";
import type { DocumentItem, Project } from "@/lib/types";

interface Chunk {
  chunk_index: number;
  page_start: number;
  page_end: number;
  section: string;
  text: string;
}

/** Highlights the quoted evidence (or each part of a "..."-shortened quote) inside a chunk. */
function Highlighted({ text, quote }: { text: string; quote: string }) {
  const parts = quote
    .split(/\s*(?:\.\.\.|…)\s*/)
    .map((p) => p.trim())
    .filter((p) => p.length >= 3);
  if (!parts.length) return <>{text}</>;
  const lower = text.toLowerCase();
  const ranges: [number, number][] = [];
  for (const p of parts) {
    const i = lower.indexOf(p.toLowerCase());
    if (i >= 0) ranges.push([i, i + p.length]);
  }
  if (!ranges.length) return <>{text}</>;
  ranges.sort((a, b) => a[0] - b[0]);
  const out: React.ReactNode[] = [];
  let last = 0;
  ranges.forEach(([a, b], k) => {
    if (a < last) return;
    out.push(text.slice(last, a), <mark key={k} className="rounded bg-yellow-200 px-0.5 text-inherit dark:bg-yellow-500/30">{text.slice(a, b)}</mark>);
    last = b;
  });
  out.push(text.slice(last));
  return <>{out}</>;
}

const SUMMARY_FIELDS: [string, string][] = [
  ["objective", "Objective"],
  ["feedstock_or_system", "Feedstock / system"],
  ["methodology", "Methodology"],
  ["experimental_conditions", "Experimental conditions"],
  ["key_parameters", "Key parameters"],
  ["key_results", "Key results"],
  ["conclusions", "Conclusions"],
  ["limitations", "Limitations"],
  ["future_work", "Future research directions"],
];

function DocumentDetail() {
  const { id } = useParams<{ id: string }>();
  const search = useSearchParams();
  const initialPage = Number(search.get("page") || 1);
  const highlight = search.get("hl") || "";
  const [doc, setDoc] = useState<DocumentItem | null>(null);
  const [error, setError] = useState("");
  const [page, setPage] = useState(initialPage);
  const [chunks, setChunks] = useState<Chunk[] | null>(null);
  const [summarizing, setSummarizing] = useState(false);
  const [projects, setProjects] = useState<Project[]>([]);
  const [enriching, setEnriching] = useState(false);

  const load = useCallback(() => {
    api<DocumentItem>(`/documents/${id}`)
      .then(setDoc)
      .catch((e) => setError(e instanceof ApiError ? e.message : "Failed to load"));
  }, [id]);

  useEffect(load, [load]);
  useEffect(() => {
    api<Project[]>("/projects").then(setProjects).catch(() => {});
  }, []);
  useEffect(() => {
    if (doc?.status === "processing") {
      const t = setTimeout(load, 2000);
      return () => clearTimeout(t);
    }
  }, [doc, load]);
  useEffect(() => {
    if (doc?.status !== "ready") return;
    setChunks(null);
    api<Chunk[]>(`/documents/${id}/chunks?page=${page}`).then(setChunks).catch(() => setChunks([]));
  }, [doc?.status, id, page]);

  async function summarize() {
    setSummarizing(true);
    setError("");
    try {
      setDoc(await api<DocumentItem>(`/documents/${id}/summary`, { method: "POST" }));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Summary failed");
    } finally {
      setSummarizing(false);
    }
  }

  async function enrich() {
    setEnriching(true);
    setError("");
    try {
      setDoc(await api<DocumentItem>(`/research/documents/${id}/enrich`, { method: "POST" }));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Metadata lookup failed");
    } finally {
      setEnriching(false);
    }
  }

  async function setProject(pid: string) {
    setDoc(await api<DocumentItem>(`/documents/${id}`, { method: "PATCH", json: { project_id: pid || null } }));
  }

  if (error && !doc) return <PageContainer><Alert tone="error">{error}</Alert></PageContainer>;
  if (!doc) return <PageContainer><Spinner /></PageContainer>;

  const hasSummary = Object.keys(doc.summary || {}).some((k) => !k.startsWith("_"));

  return (
    <PageContainer>
      <Link href="/app/research" className="mb-4 inline-flex items-center gap-1 text-sm text-muted hover:text-text">
        <ArrowLeft className="size-4" /> Research library
      </Link>
      <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
        <div className="min-w-0">
          <h1 className="text-xl font-semibold leading-snug sm:text-2xl">{doc.title || doc.filename}</h1>
          <p className="mt-1 text-sm text-muted">
            {doc.authors.join(", ") || "Authors not detected"}
            {doc.year ? ` · ${doc.year}` : ""}
            {doc.venue ? ` · ${doc.venue}` : ""}
          </p>
          <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-muted">
            <Badge tone={doc.status === "ready" ? "success" : doc.status === "failed" ? "danger" : "warning"}>{doc.status}</Badge>
            <span>{doc.page_count} pages</span>
            <span>· {fileSize(doc.size_bytes)}</span>
            <span>· {doc.filename}</span>
            {doc.doi && (
              <a className="text-accent hover:underline" href={`https://doi.org/${doc.doi}`} target="_blank" rel="noopener noreferrer">
                · DOI {doc.doi}
              </a>
            )}
            {doc.metadata_source === "crossref" ? (
              <span className="inline-flex items-center gap-1 text-success" title="Title, authors, year and venue confirmed from the DOI record on Crossref">
                <BadgeCheck className="size-3.5" /> Metadata from Crossref
              </span>
            ) : (
              doc.doi &&
              doc.status === "ready" && (
                <Button size="sm" variant="ghost" onClick={enrich} loading={enriching} title="Looks up the DOI on Crossref (only the DOI is sent)">
                  <Search className="size-3.5" /> Look up metadata
                </Button>
              )
            )}
          </div>
        </div>
        <div className="flex shrink-0 flex-wrap gap-2">
          <ButtonLink href={`/app/copilot?mode=research&doc=${doc.id}`}>
            <MessageSquareText className="size-4" /> Ask about this paper
          </ButtonLink>
          <a href={`/api/documents/${doc.id}/file`} target="_blank" rel="noopener noreferrer" className="inline-flex h-10 items-center gap-2 rounded-lg border border-border bg-surface px-4 text-sm font-medium hover:bg-surface-2">
            <ExternalLink className="size-4" /> Open PDF
          </a>
        </div>
      </div>

      {doc.status === "failed" && <Alert tone="error" className="mt-4">{doc.error}</Alert>}
      {error && <Alert tone="error" className="mt-4">{error}</Alert>}

      <div className="mt-6 grid gap-6 lg:grid-cols-5">
        <div className="space-y-4 lg:col-span-2">
          <Card className="p-4">
            <h2 className="mb-2 text-sm font-semibold">Abstract</h2>
            <p className="text-sm leading-relaxed text-muted">{doc.abstract || "No abstract detected in the first pages."}</p>
            {doc.keywords.length > 0 && (
              <div className="mt-3 flex flex-wrap gap-1.5">
                {doc.keywords.map((k) => (
                  <Badge key={k}>{k}</Badge>
                ))}
              </div>
            )}
          </Card>
          <Card className="p-4">
            <h2 className="mb-2 text-sm font-semibold">Project</h2>
            <Select value={doc.project_id ?? ""} onChange={(e) => setProject(e.target.value)} aria-label="Project">
              <option value="">No project</option>
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </Select>
          </Card>
        </div>

        <div className="space-y-4 lg:col-span-3">
          <Card className="p-4">
            <div className="mb-3 flex items-center justify-between gap-2">
              <h2 className="text-sm font-semibold">AI structured summary</h2>
              <Button size="sm" variant={hasSummary ? "secondary" : "primary"} onClick={summarize} loading={summarizing} disabled={doc.status !== "ready"}>
                <Sparkles className="size-3.5" /> {hasSummary ? "Regenerate" : "Generate"}
              </Button>
            </div>
            {hasSummary ? (
              <dl className="space-y-3">
                {SUMMARY_FIELDS.filter(([k]) => doc.summary[k]).map(([k, label]) => (
                  <div key={k}>
                    <dt className="text-xs font-medium uppercase tracking-wide text-muted">{label}</dt>
                    <dd className="mt-0.5 text-sm">{doc.summary[k]}</dd>
                  </div>
                ))}
                <p className="text-xs text-muted">Generated by {doc.summary._model} from retrieved excerpts. &quot;Not stated&quot; means the excerpts did not contain it. Verify against the PDF.</p>
              </dl>
            ) : (
              <p className="text-sm text-muted">Extract objective, methodology, conditions, parameters, results, limitations and future work from the paper.</p>
            )}
          </Card>

          <Card className="p-4">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-sm font-semibold">Extracted text</h2>
              <div className="flex items-center gap-2 text-sm">
                <Button size="sm" variant="secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>
                  ‹
                </Button>
                <span className="tabular-nums text-muted">
                  Page {page} / {doc.page_count || "?"}
                </span>
                <Button size="sm" variant="secondary" disabled={page >= doc.page_count} onClick={() => setPage(page + 1)}>
                  ›
                </Button>
              </div>
            </div>
            {chunks === null ? (
              <Spinner />
            ) : chunks.length === 0 ? (
              <p className="text-sm text-muted">No indexed text on this page (it may be a figure, the reference list, or blank).</p>
            ) : (
              <div className="max-h-[28rem] space-y-3 overflow-y-auto">
                {chunks.map((c) => (
                  <div key={c.chunk_index} className="rounded-lg bg-surface-2/60 p-3 text-sm leading-relaxed">
                    {c.section && <p className="mb-1 text-xs font-medium text-accent">{c.section}</p>}
                    {highlight ? <Highlighted text={c.text} quote={highlight} /> : c.text}
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>
      </div>
    </PageContainer>
  );
}

export default function Page() {
  return (
    <Suspense>
      <DocumentDetail />
    </Suspense>
  );
}
