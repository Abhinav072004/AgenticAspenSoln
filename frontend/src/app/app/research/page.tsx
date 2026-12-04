"use client";

import { FileText, Microscope, Search, Table2, Trash2, UploadCloud } from "lucide-react";
import Link from "next/link";
import { useRef, useState } from "react";

import { PageContainer } from "@/components/app-shell";
import { useAuth } from "@/components/auth";
import { Alert, Badge, Button, Card, EmptyState, Input, PageHeader, Spinner } from "@/components/ui";
import { api, ApiError, upload } from "@/lib/api";
import { fileSize, timeAgo } from "@/lib/format";
import { useDocuments } from "@/lib/hooks";

interface Hit {
  document_id: string;
  title: string;
  filename: string;
  pages: string;
  page_start: number;
  section: string;
  text: string;
}

export default function ResearchPage() {
  const { config } = useAuth();
  const { docs, error: docsError, load } = useDocuments();
  const [uploading, setUploading] = useState(false);
  const [msg, setMsg] = useState<{ tone: "error" | "success"; text: string } | null>(null);
  const [selected, setSelected] = useState<string[]>([]);
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<Hit[] | null>(null);
  const [searching, setSearching] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  async function onFiles(files: FileList | null) {
    if (!files?.length) return;
    // Copy first: clearing the input below empties the live FileList.
    const list = Array.from(files);
    setUploading(true);
    setMsg(null);
    const errors: string[] = [];
    for (const f of list) {
      const form = new FormData();
      form.append("file", f);
      try {
        await upload("/documents", form);
      } catch (e) {
        errors.push(`${f.name}: ${e instanceof ApiError ? e.message : "upload failed"}`);
      }
    }
    setUploading(false);
    if (fileRef.current) fileRef.current.value = "";
    setMsg(errors.length ? { tone: "error", text: errors.join(" · ") } : { tone: "success", text: `${list.length} file(s) uploaded. Processing usually takes a few seconds.` });
    load();
  }

  async function remove(id: string) {
    if (!window.confirm("Delete this document and its extracted text?")) return;
    await api(`/documents/${id}`, { method: "DELETE" });
    setSelected((s) => s.filter((x) => x !== id));
    load();
  }

  async function search(e: React.FormEvent) {
    e.preventDefault();
    if (!query.trim()) return;
    setSearching(true);
    try {
      const r = await api<{ results: Hit[] }>("/documents/search", { method: "POST", json: { query, document_ids: selected.length ? selected : null } });
      setHits(r.results);
    } finally {
      setSearching(false);
    }
  }

  const askHref = `/app/copilot?mode=research${selected.length === 1 ? `&doc=${selected[0]}` : ""}`;

  return (
    <PageContainer>
      <PageHeader
        icon={<Microscope className="size-6 text-accent" />}
        title="Research Intelligence"
        description="Upload research papers, search your library and ask questions answered only from your documents, with paper and page citations."
        actions={
          <>
            <input ref={fileRef} type="file" accept="application/pdf,.pdf" multiple hidden onChange={(e) => onFiles(e.target.files)} />
            <Link href="/app/research/compare" className="inline-flex h-10 items-center gap-2 rounded-lg border border-border bg-surface px-4 text-sm font-medium hover:bg-surface-2">
              <Table2 className="size-4" /> Compare papers
            </Link>
            <Button onClick={() => fileRef.current?.click()} loading={uploading}>
              <UploadCloud className="size-4" /> Upload PDFs
            </Button>
          </>
        }
      />

      {docsError && (
        <Alert tone="error" className="mb-4">
          {docsError}
        </Alert>
      )}
      {msg && (
        <Alert tone={msg.tone} className="mb-4">
          {msg.text}
        </Alert>
      )}
      {config && !config.embedding.semantic && (
        <p className="mb-4 text-xs text-muted">
          Retrieval: hybrid BM25 + lexical hash embeddings ({config.embedding.model}). Configure a semantic embedding model for better matching of paraphrased questions.
        </p>
      )}

      <div className="grid gap-6 lg:grid-cols-5">
        <div className="lg:col-span-3">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold">Library {docs ? `(${docs.length})` : ""}</h2>
            {selected.length > 0 && (
              <div className="flex items-center gap-2">
                <span className="text-xs text-muted">{selected.length} selected</span>
                {selected.length === 1 ? (
                  <Link href={askHref} className="text-sm font-medium text-accent hover:underline">
                    Ask about this paper →
                  </Link>
                ) : (
                  <CompareButton ids={selected} />
                )}
              </div>
            )}
          </div>
          {docs === null ? (
            <Spinner />
          ) : docs.length === 0 ? (
            <button className="w-full" onClick={() => fileRef.current?.click()}>
              <EmptyState icon={<UploadCloud className="size-8" />} title="Upload your first research paper">
                PDF with selectable text (not scanned), up to {config?.max_upload_mb ?? 25} MB. Your documents are private to your account.
              </EmptyState>
            </button>
          ) : (
            <div className="space-y-2">
              {docs.map((d) => (
                <Card key={d.id} className="flex items-start gap-3 p-3">
                  <input
                    type="checkbox"
                    aria-label={`Select ${d.title || d.filename}`}
                    className="mt-1 accent-[var(--accent)]"
                    disabled={d.status !== "ready"}
                    checked={selected.includes(d.id)}
                    onChange={() => setSelected((s) => (s.includes(d.id) ? s.filter((x) => x !== d.id) : [...s, d.id]))}
                  />
                  <FileText className="mt-0.5 size-5 shrink-0 text-muted" />
                  <div className="min-w-0 flex-1">
                    <Link href={`/app/research/${d.id}`} className="line-clamp-2 text-sm font-medium hover:text-accent">
                      {d.title || d.filename}
                    </Link>
                    <p className="mt-0.5 text-xs text-muted">
                      {d.authors.slice(0, 3).join(", ")}
                      {d.authors.length > 3 ? " et al." : ""}
                      {d.year ? ` · ${d.year}` : ""} · {d.page_count || "?"} pages · {fileSize(d.size_bytes)} · {timeAgo(d.created_at)}
                    </p>
                    {d.status === "failed" && <p className="mt-1 text-xs text-danger">{d.error}</p>}
                  </div>
                  {d.status !== "ready" && (
                    <Badge tone={d.status === "failed" ? "danger" : "warning"}>
                      {d.status === "processing" && <Spinner className="size-3" />}
                      {d.status}
                    </Badge>
                  )}
                  <button onClick={() => remove(d.id)} aria-label="Delete document" className="text-muted hover:text-danger">
                    <Trash2 className="size-4" />
                  </button>
                </Card>
              ))}
            </div>
          )}
        </div>

        <div className="lg:col-span-2">
          <h2 className="mb-3 text-sm font-semibold">Search {selected.length ? "selected papers" : "all papers"}</h2>
          <form onSubmit={search} className="flex gap-2">
            <Input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="e.g. steam-to-biomass ratio" aria-label="Search documents" />
            <Button type="submit" variant="secondary" loading={searching} aria-label="Search">
              <Search className="size-4" />
            </Button>
          </form>
          <div className="mt-3 space-y-2">
            {hits?.length === 0 && <p className="text-sm text-muted">No matching passages found.</p>}
            {hits?.map((h, i) => (
              <Card key={i} className="p-3">
                <Link href={`/app/research/${h.document_id}?page=${h.page_start}`} className="text-xs font-medium text-accent hover:underline">
                  {h.title || h.filename} · {h.pages}
                  {h.section ? ` · ${h.section}` : ""}
                </Link>
                <p className="mt-1 line-clamp-5 text-xs leading-relaxed text-muted">{h.text}</p>
              </Card>
            ))}
          </div>
        </div>
      </div>
    </PageContainer>
  );
}

function CompareButton({ ids }: { ids: string[] }) {
  const q = "Compare these papers: objectives, feedstock/system, methodology, key operating conditions (with units) and main results. Use a comparison table with citations, then explain any inconsistencies.";
  return (
    <>
      <Link href={`/app/copilot?mode=research&docs=${ids.join(",")}&q=${encodeURIComponent(q)}`} className="text-sm font-medium text-accent hover:underline">
        Ask copilot
      </Link>
      <Link href={`/app/research/compare?docs=${ids.slice(0, 20).join(",")}`} className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-accent px-3 text-sm font-medium text-white dark:text-[#04181a]">
        <Table2 className="size-3.5" /> Compare {ids.length} papers
      </Link>
    </>
  );
}
