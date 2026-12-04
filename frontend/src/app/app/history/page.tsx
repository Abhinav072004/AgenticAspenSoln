"use client";

import { Calculator, History, MessageSquareText, Trash2 } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { PageContainer } from "@/components/app-shell";
import { Card, Input, PageHeader, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { formatNumber, MODE_LABEL, timeAgo } from "@/lib/format";
import type { Conversation, SavedCalculation } from "@/lib/types";

export default function HistoryPage() {
  const [convs, setConvs] = useState<Conversation[] | null>(null);
  const [calcs, setCalcs] = useState<SavedCalculation[] | null>(null);
  const [q, setQ] = useState("");

  const load = () => {
    api<Conversation[]>("/conversations?limit=500").then(setConvs);
    api<SavedCalculation[]>("/calculations").then(setCalcs);
  };
  useEffect(load, []);

  const delCalc = async (id: string) => {
    if (!window.confirm("Delete this saved calculation?")) return;
    await api(`/calculations/${id}`, { method: "DELETE" });
    load();
  };
  const match = (s: string) => !q || s.toLowerCase().includes(q.toLowerCase());

  return (
    <PageContainer>
      <PageHeader icon={<History className="size-6 text-accent" />} title="History" description="Your conversations and saved calculations." />
      <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search history" className="mb-4 max-w-md" aria-label="Search history" />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card className="p-4">
          <h2 className="mb-2 flex items-center gap-2 text-sm font-semibold"><MessageSquareText className="size-4 text-muted" /> Conversations</h2>
          {!convs ? <Spinner /> : convs.filter((c) => match(c.title)).length === 0 ? <p className="text-sm text-muted">Nothing here yet.</p> : (
            <ul className="divide-y divide-border">
              {convs.filter((c) => match(c.title)).map((c) => (
                <li key={c.id}>
                  <Link href={c.mode === "simulation" ? `/app/simulation?c=${c.id}` : c.mode === "agent" ? `/app/agents?c=${c.id}` : `/app/copilot?c=${c.id}`} className="flex items-center justify-between gap-3 px-1 py-2 text-sm hover:text-accent">
                    <span className="truncate">{c.title}</span>
                    <span className="shrink-0 text-xs text-muted">{MODE_LABEL[c.mode]} · {timeAgo(c.updated_at)}</span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card className="p-4">
          <h2 className="mb-2 flex items-center gap-2 text-sm font-semibold"><Calculator className="size-4 text-muted" /> Saved calculations</h2>
          {!calcs ? <Spinner /> : calcs.filter((c) => match(c.title + c.calculator_id)).length === 0 ? <p className="text-sm text-muted">Nothing here yet.</p> : (
            <ul className="divide-y divide-border">
              {calcs.filter((c) => match(c.title + c.calculator_id)).map((c) => {
                const p = c.result.outputs.find((o) => o.primary);
                return (
                  <li key={c.id} className="flex items-center gap-2 py-2">
                    <Link href={`/app/calculators/${c.calculator_id}?saved=${c.id}`} className="min-w-0 flex-1 text-sm hover:text-accent">
                      <span className="block truncate">{c.title}</span>
                      {p && <span className="text-xs text-muted">{p.label}: {formatNumber(p.value)} {p.unit} · {timeAgo(c.created_at)}</span>}
                    </Link>
                    <button onClick={() => delCalc(c.id)} aria-label="Delete" className="text-muted hover:text-danger"><Trash2 className="size-4" /></button>
                  </li>
                );
              })}
            </ul>
          )}
        </Card>
      </div>
    </PageContainer>
  );
}
