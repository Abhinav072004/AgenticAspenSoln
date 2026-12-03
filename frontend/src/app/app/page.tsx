"use client";

import { ArrowUp, Calculator, FileText, FolderKanban, MessageSquareText, Microscope, Workflow, Factory } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { PageContainer } from "@/components/app-shell";
import { useAuth } from "@/components/auth";
import { Badge, Card, EmptyState, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { MODE_LABEL, timeAgo } from "@/lib/format";
import type { Conversation, DocumentItem, Domain, Project, SavedCalculation } from "@/lib/types";

interface Dash {
  counts: Record<string, number>;
  recent_conversations: Conversation[];
  recent_documents: DocumentItem[];
  recent_projects: Project[];
  recent_calculations: SavedCalculation[];
}

const QUICK = [
  { href: "/app/calculators/lmtd", label: "LMTD", icon: Calculator },
  { href: "/app/calculators/pipe_pressure_drop", label: "Pipe ΔP", icon: Calculator },
  { href: "/app/calculators/distillation_shortcut", label: "FUG distillation", icon: Calculator },
  { href: "/app/calculators/effectiveness_ntu", label: "ε-NTU", icon: Calculator },
  { href: "/app/research", label: "Upload paper", icon: Microscope },
  { href: "/app/simulation", label: "Simulation help", icon: Workflow },
  { href: "/app/industrial", label: "Analyze plant data", icon: Factory },
];

const TOPICS = [
  "Effect of steam-to-biomass ratio on H₂ yield in gasification",
  "Pinch analysis for a crude preheat train",
  "Choosing a property method for amine gas sweetening",
  "Plastic and biomass co-pyrolysis synergies",
  "Relief valve sizing basis for a fire case (API 521)",
  "Catalyst deactivation in hydrotreating",
];

function Section({ title, href, children }: { title: string; href: string; children: React.ReactNode }) {
  return (
    <Card className="p-4">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-sm font-semibold">{title}</h2>
        <Link href={href} className="text-xs font-medium text-accent hover:underline">
          View all
        </Link>
      </div>
      {children}
    </Card>
  );
}

export default function Dashboard() {
  const { user, refresh } = useAuth();
  const router = useRouter();
  const [dash, setDash] = useState<Dash | null>(null);
  const [domains, setDomains] = useState<Domain[]>([]);
  const [q, setQ] = useState("");

  useEffect(() => {
    api<Dash>("/dashboard").then(setDash).catch(() => {});
    api<{ domains: Domain[] }>("/domains").then((d) => setDomains(d.domains)).catch(() => {});
  }, []);

  const ask = (text: string) => text.trim() && router.push(`/app/copilot?q=${encodeURIComponent(text.trim())}`);
  const mine = user?.profile?.domains ?? [];
  const toggleDomain = async (key: string) => {
    const next = mine.includes(key) ? mine.filter((d) => d !== key) : [...mine, key];
    await api("/auth/me", { method: "PATCH", json: { domains: next } });
    refresh();
  };

  const first = user?.full_name?.split(" ")[0];

  return (
    <PageContainer>
      <h1 className="text-2xl font-semibold tracking-tight">{first ? `Welcome back, ${first}` : "Welcome to ASPEN.AI"}</h1>
      <p className="mt-1 text-sm text-muted">Research, calculate, simulate and troubleshoot in one place.</p>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          ask(q);
        }}
        className="mt-6 flex items-center gap-2 rounded-2xl border border-border bg-surface p-2 shadow-sm focus-within:border-accent"
      >
        <MessageSquareText className="ml-2 size-5 shrink-0 text-muted" />
        <input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Ask ASPEN.AI, e.g. why does fouling reduce U in a crude preheat exchanger?"
          className="h-10 min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-muted"
          aria-label="Ask ASPEN.AI"
        />
        <button type="submit" aria-label="Ask" className="inline-flex size-10 shrink-0 items-center justify-center rounded-xl bg-accent text-white disabled:opacity-50 dark:text-[#04181a]" disabled={!q.trim()}>
          <ArrowUp className="size-4" />
        </button>
      </form>

      <div className="mt-4 flex flex-wrap gap-2">
        {QUICK.map(({ href, label, icon: Icon }) => (
          <Link key={href} href={href} className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-surface px-3 py-1.5 text-sm hover:border-accent hover:text-accent">
            <Icon className="size-3.5" /> {label}
          </Link>
        ))}
      </div>

      {!dash ? (
        <div className="mt-10 flex justify-center">
          <Spinner />
        </div>
      ) : (
        <>
          <div className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
            {[
              ["Conversations", dash.counts.conversations, "/app/history"],
              ["Documents", dash.counts.documents, "/app/documents"],
              ["Projects", dash.counts.projects, "/app/projects"],
              ["Saved calculations", dash.counts.calculations, "/app/history"],
            ].map(([label, n, href]) => (
              <Link key={label as string} href={href as string}>
                <Card className="p-4 hover:border-accent">
                  <p className="text-2xl font-semibold">{n as number}</p>
                  <p className="text-xs text-muted">{label as string}</p>
                </Card>
              </Link>
            ))}
          </div>

          <div className="mt-6 grid gap-4 lg:grid-cols-2">
            <Section title="Recent conversations" href="/app/history">
              {dash.recent_conversations.length === 0 ? (
                <p className="text-sm text-muted">Start by asking a question above.</p>
              ) : (
                <ul className="space-y-1">
                  {dash.recent_conversations.map((c) => (
                    <li key={c.id}>
                      <Link href={`/app/copilot?c=${c.id}`} className="flex items-center justify-between gap-2 rounded-lg px-2 py-1.5 text-sm hover:bg-surface-2">
                        <span className="truncate">{c.title}</span>
                        <span className="shrink-0 text-xs text-muted">
                          {MODE_LABEL[c.mode]} · {timeAgo(c.updated_at)}
                        </span>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </Section>
            <Section title="Recently uploaded papers" href="/app/research">
              {dash.recent_documents.length === 0 ? (
                <p className="text-sm text-muted">Upload a PDF in Research Intelligence to ask questions with citations.</p>
              ) : (
                <ul className="space-y-1">
                  {dash.recent_documents.map((d) => (
                    <li key={d.id}>
                      <Link href={`/app/research/${d.id}`} className="flex items-center gap-2 rounded-lg px-2 py-1.5 text-sm hover:bg-surface-2">
                        <FileText className="size-4 shrink-0 text-muted" />
                        <span className="truncate">{d.title || d.filename}</span>
                        {d.status !== "ready" && <Badge tone={d.status === "failed" ? "danger" : "warning"}>{d.status}</Badge>}
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </Section>
            <Section title="Saved calculations" href="/app/history">
              {dash.recent_calculations.length === 0 ? (
                <p className="text-sm text-muted">Run a calculator and save the result to see it here.</p>
              ) : (
                <ul className="space-y-1">
                  {dash.recent_calculations.map((c) => (
                    <li key={c.id}>
                      <Link href={`/app/calculators/${c.calculator_id}?saved=${c.id}`} className="flex items-center justify-between gap-2 rounded-lg px-2 py-1.5 text-sm hover:bg-surface-2">
                        <span className="truncate">{c.title}</span>
                        <span className="shrink-0 text-xs text-muted">{timeAgo(c.created_at)}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </Section>
            <Section title="Projects" href="/app/projects">
              {dash.recent_projects.length === 0 ? (
                <EmptyState icon={<FolderKanban className="size-6" />} title="No projects yet">
                  Group conversations, papers and calculations by project.
                </EmptyState>
              ) : (
                <ul className="space-y-1">
                  {dash.recent_projects.map((p) => (
                    <li key={p.id}>
                      <Link href={`/app/projects/${p.id}`} className="flex items-center gap-2 rounded-lg px-2 py-1.5 text-sm hover:bg-surface-2">
                        <FolderKanban className="size-4 shrink-0 text-muted" />
                        <span className="truncate">{p.name}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </Section>
          </div>
        </>
      )}

      <div className="mt-6 grid gap-4 lg:grid-cols-3">
        <Card className="p-4 lg:col-span-2">
          <h2 className="text-sm font-semibold">Your engineering domains</h2>
          <p className="mb-3 text-xs text-muted">Select the areas you work in. They personalize your workspace.</p>
          <div className="flex flex-wrap gap-2">
            {domains.map((d) => (
              <button
                key={d.key}
                onClick={() => toggleDomain(d.key)}
                aria-pressed={mine.includes(d.key)}
                className={`rounded-lg border px-3 py-1.5 text-sm ${mine.includes(d.key) ? "border-accent bg-accent-soft text-accent" : "border-border hover:bg-surface-2"}`}
              >
                {d.name}
              </button>
            ))}
          </div>
        </Card>
        <Card className="p-4">
          <h2 className="mb-2 text-sm font-semibold">Recommended topics</h2>
          <ul className="space-y-1">
            {TOPICS.map((t) => (
              <li key={t}>
                <button onClick={() => ask(`Explain: ${t}`)} className="w-full rounded-lg px-2 py-1.5 text-left text-sm text-muted hover:bg-surface-2 hover:text-text">
                  {t}
                </button>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </PageContainer>
  );
}
