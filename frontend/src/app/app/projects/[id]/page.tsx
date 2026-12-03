"use client";

import { ArrowLeft, Calculator, FileText, MessageSquareText, Trash2 } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { PageContainer } from "@/components/app-shell";
import { Alert, Button, Card, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { MODE_LABEL, timeAgo } from "@/lib/format";
import type { Conversation, DocumentItem, Project, SavedCalculation } from "@/lib/types";

interface Detail {
  project: Project;
  conversations: Conversation[];
  documents: DocumentItem[];
  calculations: SavedCalculation[];
}

export default function ProjectDetail() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [d, setD] = useState<Detail | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<Detail>(`/projects/${id}`).then(setD).catch(() => setError("Project not found."));
  }, [id]);

  async function newConversation() {
    const c = await api<{ id: string }>("/conversations", { method: "POST", json: { project_id: id } });
    router.push(`/app/copilot?c=${c.id}`);
  }

  async function remove() {
    if (!window.confirm("Delete this project? Its conversations, documents and calculations are kept but unlinked.")) return;
    await api(`/projects/${id}`, { method: "DELETE" });
    router.replace("/app/projects");
  }

  if (error) return <PageContainer><Alert tone="error">{error}</Alert></PageContainer>;
  if (!d) return <PageContainer><Spinner /></PageContainer>;

  return (
    <PageContainer>
      <Link href="/app/projects" className="mb-4 inline-flex items-center gap-1 text-sm text-muted hover:text-text">
        <ArrowLeft className="size-4" /> Projects
      </Link>
      <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold">{d.project.name}</h1>
          <p className="mt-1 max-w-2xl text-sm text-muted">{d.project.description}</p>
        </div>
        <div className="flex gap-2">
          <Button onClick={newConversation}><MessageSquareText className="size-4" /> New conversation</Button>
          <Button variant="danger" onClick={remove} aria-label="Delete project"><Trash2 className="size-4" /></Button>
        </div>
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="p-4">
          <h2 className="mb-2 flex items-center gap-2 text-sm font-semibold"><MessageSquareText className="size-4 text-muted" /> Conversations</h2>
          {d.conversations.length === 0 ? <p className="text-sm text-muted">None yet.</p> : d.conversations.map((c) => (
            <Link key={c.id} href={`/app/copilot?c=${c.id}`} className="block rounded-lg px-2 py-1.5 text-sm hover:bg-surface-2">
              <span className="line-clamp-1">{c.title}</span>
              <span className="text-xs text-muted">{MODE_LABEL[c.mode]} · {timeAgo(c.updated_at)}</span>
            </Link>
          ))}
        </Card>
        <Card className="p-4">
          <h2 className="mb-2 flex items-center gap-2 text-sm font-semibold"><FileText className="size-4 text-muted" /> Documents</h2>
          {d.documents.length === 0 ? <p className="text-sm text-muted">Assign papers to this project from their detail page.</p> : d.documents.map((doc) => (
            <Link key={doc.id} href={`/app/research/${doc.id}`} className="block truncate rounded-lg px-2 py-1.5 text-sm hover:bg-surface-2">{doc.title || doc.filename}</Link>
          ))}
        </Card>
        <Card className="p-4">
          <h2 className="mb-2 flex items-center gap-2 text-sm font-semibold"><Calculator className="size-4 text-muted" /> Calculations</h2>
          {d.calculations.length === 0 ? <p className="text-sm text-muted">Choose this project when saving a calculation.</p> : d.calculations.map((c) => (
            <Link key={c.id} href={`/app/calculators/${c.calculator_id}?saved=${c.id}`} className="block truncate rounded-lg px-2 py-1.5 text-sm hover:bg-surface-2">{c.title}</Link>
          ))}
        </Card>
      </div>
    </PageContainer>
  );
}
