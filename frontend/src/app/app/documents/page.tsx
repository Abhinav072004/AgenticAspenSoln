"use client";

import { FileText, Trash2 } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { PageContainer } from "@/components/app-shell";
import { Alert, Badge, ButtonLink, Card, EmptyState, Input, PageHeader, Select, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { fileSize, timeAgo } from "@/lib/format";
import { useDocuments } from "@/lib/hooks";
import type { Project } from "@/lib/types";

export default function DocumentsPage() {
  const { docs, error: docsError, load } = useDocuments();
  const [projects, setProjects] = useState<Project[]>([]);
  const [q, setQ] = useState("");
  useEffect(() => {
    api<Project[]>("/projects").then(setProjects).catch(() => {});
  }, []);

  const move = async (id: string, pid: string) => {
    await api(`/documents/${id}`, { method: "PATCH", json: { project_id: pid || null } });
    load();
  };
  const remove = async (id: string) => {
    if (!window.confirm("Delete this document?")) return;
    await api(`/documents/${id}`, { method: "DELETE" });
    load();
  };
  const filtered = (docs ?? []).filter((d) => !q || `${d.title} ${d.filename} ${d.authors.join(" ")}`.toLowerCase().includes(q.toLowerCase()));

  return (
    <PageContainer>
      <PageHeader
        icon={<FileText className="size-6 text-accent" />}
        title="My Documents"
        description="All your uploaded documents. Private to your account and never used for model training."
        actions={<ButtonLink href="/app/research">Upload in Research</ButtonLink>}
      />
      {docsError && (
        <Alert tone="error" className="mb-4">
          {docsError}
        </Alert>
      )}
      <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Filter by title, filename or author" className="mb-4 max-w-md" aria-label="Filter documents" />
      {docs === null ? (
        <Spinner />
      ) : filtered.length === 0 ? (
        <EmptyState icon={<FileText className="size-8" />} title={docs.length ? "No matches" : "No documents yet"} />
      ) : (
        <Card className="divide-y divide-border">
          {filtered.map((d) => (
            <div key={d.id} className="flex flex-col gap-2 p-3 sm:flex-row sm:items-center">
              <div className="min-w-0 flex-1">
                <Link href={`/app/research/${d.id}`} className="line-clamp-1 text-sm font-medium hover:text-accent">{d.title || d.filename}</Link>
                <p className="text-xs text-muted">{d.filename} · {d.page_count} pages · {fileSize(d.size_bytes)} · {timeAgo(d.created_at)}</p>
              </div>
              {d.status !== "ready" && <Badge tone={d.status === "failed" ? "danger" : "warning"}>{d.status}</Badge>}
              <Select value={d.project_id ?? ""} onChange={(e) => move(d.id, e.target.value)} className="h-8 sm:w-48" aria-label="Project">
                <option value="">No project</option>
                {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </Select>
              <button onClick={() => remove(d.id)} aria-label="Delete" className="self-end text-muted hover:text-danger sm:self-auto"><Trash2 className="size-4" /></button>
            </div>
          ))}
        </Card>
      )}
    </PageContainer>
  );
}
