"use client";

import { AlertTriangle, Bot, Calculator, CheckCircle2, Search, Send, Square, Wrench, XCircle } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useRef, useState } from "react";

import { PageContainer } from "@/components/app-shell";
import { Markdown } from "@/components/markdown";
import { Alert, Badge, Button, Card, PageHeader, Spinner, Textarea } from "@/components/ui";
import { api, ApiError, streamPost } from "@/lib/api";
import { timeAgo } from "@/lib/format";
import type { Source } from "@/lib/types";

interface Step {
  step: number;
  tool: string;
  arguments: Record<string, unknown>;
  reason?: string;
  ok?: boolean;
  summary?: string;
}

interface Final {
  answer: string;
  trace: Step[];
  citations: { sources: Source[]; invalid: string[] };
  ungrounded_numbers: string[];
}

interface Turn {
  question: string;
  steps: Step[];
  final?: Final;
  error?: string;
}

interface ConvSummary {
  id: string;
  title: string;
  updated_at: string;
}

interface ConvDetail {
  id: string;
  messages: { role: string; content: string; citations: { sources?: Source[]; invalid?: string[]; trace?: Step[]; ungrounded_numbers?: string[] } }[];
}

const TOOL_ICON: Record<string, typeof Calculator> = {
  run_calculator: Calculator,
  describe_calculator: Calculator,
  find_calculators: Search,
  convert_units: Calculator,
  search_documents: Search,
  paper_parameters: Search,
  equipment_knowledge: Wrench,
};

const EXAMPLES = [
  "A pump delivers 50 m³/h of water against 40 m head at 75 % efficiency. What shaft power and NPSH margin do I need to check?",
  "Counter-current exchanger: hot 150 → 90 °C, cold 30 → 70 °C, U = 450 W/m²K, duty 800 kW. LMTD and area?",
  "Our centrifugal pump makes a crackling noise and discharge pressure fluctuates. What should we check first?",
  "What tar content and H₂ concentration did my uploaded gasification papers report?",
];

function Timeline({ steps, running }: { steps: Step[]; running: boolean }) {
  if (!steps.length && !running) return null;
  return (
    <ol className="space-y-2 border-l-2 border-border pl-4">
      {steps.map((s) => {
        const Icon = TOOL_ICON[s.tool] ?? Bot;
        return (
          <li key={s.step} className="relative text-sm">
            <span className="absolute -left-[1.45rem] top-0.5 flex size-5 items-center justify-center rounded-full bg-surface">
              {s.ok === undefined ? <Spinner className="size-3.5" /> : s.ok ? <CheckCircle2 className="size-4 text-success" /> : <XCircle className="size-4 text-danger" />}
            </span>
            <p className="flex flex-wrap items-center gap-2 font-medium">
              <Icon className="size-3.5 text-accent" /> {s.tool}
              {typeof s.arguments.calculator_id === "string" && (
                <Link href={`/app/calculators/${s.arguments.calculator_id}`} className="text-xs font-normal text-accent hover:underline">
                  {s.arguments.calculator_id}
                </Link>
              )}
            </p>
            {s.reason && <p className="text-xs text-muted">{s.reason}</p>}
            {s.summary && <p className={`mt-0.5 text-xs ${s.ok ? "text-text" : "text-danger"}`}>{s.summary}</p>}
            <details className="mt-0.5 text-xs text-muted">
              <summary className="cursor-pointer select-none">arguments</summary>
              <pre className="mt-1 overflow-x-auto rounded bg-surface-2 p-2">{JSON.stringify(s.arguments, null, 1)}</pre>
            </details>
          </li>
        );
      })}
      {running && (
        <li className="text-sm text-muted">
          <Spinner className="mr-2 inline size-3.5" /> thinking…
        </li>
      )}
    </ol>
  );
}

function Answer({ final }: { final: Final }) {
  return (
    <div className="space-y-3">
      <div className="prose-aspen">
        <Markdown content={final.answer} sources={final.citations.sources} />
      </div>
      {final.citations.sources.length > 0 && (
        <div className="space-y-1">
          <p className="text-xs font-medium uppercase tracking-wide text-muted">Sources</p>
          {final.citations.sources.map((s) => (
            <Link key={s.marker} href={`/app/research/${s.document_id}?page=${s.page_start}`} className="block rounded-lg border border-border px-3 py-1.5 text-xs hover:border-accent">
              <Badge tone="accent" className="mr-2">{s.marker}</Badge>
              {s.title || s.filename} · p. {s.page_start}
            </Link>
          ))}
        </div>
      )}
      {final.ungrounded_numbers.length > 0 && (
        <p className="flex items-start gap-2 rounded-lg bg-amber-500/10 px-3 py-2 text-xs text-warning">
          <AlertTriangle className="mt-0.5 size-3.5 shrink-0" />
          <span>
            These numbers were not produced by a tool or given in your question, so they come from the model&apos;s general knowledge: <b>{final.ungrounded_numbers.join(", ")}</b>. Verify them before use.
          </span>
        </p>
      )}
      {final.ungrounded_numbers.length === 0 && final.trace.length > 0 && (
        <p className="flex items-center gap-2 text-xs text-success"><CheckCircle2 className="size-3.5" /> Every number in the answer traces back to your question or a tool result.</p>
      )}
    </div>
  );
}

function AgentsView() {
  const router = useRouter();
  const params = useSearchParams();
  const convParam = params.get("c");
  const [runs, setRuns] = useState<ConvSummary[]>([]);
  const [convId, setConvId] = useState<string | null>(convParam);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [input, setInput] = useState(params.get("q") ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const abort = useRef<AbortController | null>(null);
  const bottom = useRef<HTMLDivElement>(null);

  const loadRuns = useCallback(() => {
    api<ConvSummary[]>("/conversations?mode=agent&limit=30").then(setRuns).catch(() => {});
  }, []);
  useEffect(loadRuns, [loadRuns]);

  useEffect(() => {
    setConvId(convParam);
    if (!convParam) {
      setTurns([]);
      return;
    }
    api<ConvDetail>(`/conversations/${convParam}`)
      .then((c) => {
        const t: Turn[] = [];
        for (const m of c.messages) {
          if (m.role === "user") t.push({ question: m.content, steps: [] });
          else if (m.role === "assistant" && t.length) {
            const trace = m.citations?.trace ?? [];
            t[t.length - 1] = { ...t[t.length - 1], steps: trace, final: { answer: m.content, trace, citations: { sources: m.citations?.sources ?? [], invalid: m.citations?.invalid ?? [] }, ungrounded_numbers: m.citations?.ungrounded_numbers ?? [] } };
          }
        }
        setTurns(t);
      })
      .catch(() => setError("Run not found."));
  }, [convParam]);

  useEffect(() => {
    // Braces matter: newer browsers return a Promise from scrollIntoView, and React would call it as a cleanup.
    bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns]);

  async function send(text: string) {
    const q = text.trim();
    if (!q || busy) return;
    setBusy(true);
    setError("");
    setInput("");
    setTurns((t) => [...t, { question: q, steps: [] }]);
    const update = (fn: (t: Turn) => Turn) => setTurns((all) => [...all.slice(0, -1), fn(all[all.length - 1])]);
    abort.current = new AbortController();
    let newId: string | null = null;
    try {
      await streamPost(
        "/agents/run",
        { content: q, conversation_id: convId },
        (event, data) => {
          if (event === "start") newId = String(data.conversation_id);
          else if (event === "step") update((t) => ({ ...t, steps: [...t.steps, data as unknown as Step] }));
          else if (event === "tool_result") update((t) => ({ ...t, steps: t.steps.map((s) => (s.step === (data as unknown as Step).step ? (data as unknown as Step) : s)) }));
          else if (event === "final") update((t) => ({ ...t, final: data as unknown as Final }));
          else if (event === "error") update((t) => ({ ...t, error: String(data.message) }));
        },
        abort.current.signal,
      );
    } catch (e) {
      if (!(e instanceof DOMException && e.name === "AbortError")) update((t) => ({ ...t, error: e instanceof ApiError ? e.message : "The agent run failed." }));
    } finally {
      setBusy(false);
      abort.current = null;
      if (newId && newId !== convId) {
        setConvId(newId);
        router.replace(`/app/agents?c=${newId}`);
      }
      loadRuns();
    }
  }

  return (
    <PageContainer wide>
      <PageHeader
        icon={<Bot className="size-6 text-accent" />}
        title="AI Agents"
        description="An orchestrator that plans and calls ASPEN.AI's tools for you: the deterministic calculators, unit conversion, your research library and the equipment knowledge base. Every tool call is shown, and numbers are checked against the tool results."
      />
      <div className="grid gap-6 lg:grid-cols-4">
        <aside className="space-y-2 lg:col-span-1">
          <Button variant="secondary" className="w-full" onClick={() => router.push("/app/agents")}>New task</Button>
          <p className="pt-2 text-xs font-medium uppercase tracking-wide text-muted">Recent runs</p>
          {runs.length === 0 && <p className="text-xs text-muted">No runs yet.</p>}
          {runs.map((r) => (
            <button key={r.id} onClick={() => router.push(`/app/agents?c=${r.id}`)} className={`w-full rounded-lg px-3 py-2 text-left text-xs ${r.id === convId ? "bg-accent-soft" : "hover:bg-surface-2"}`}>
              <span className="line-clamp-2 font-medium">{r.title}</span>
              <span className="text-muted">{timeAgo(r.updated_at)}</span>
            </button>
          ))}
        </aside>
        <div className="space-y-4 lg:col-span-3">
          {error && <Alert tone="error">{error}</Alert>}
          {turns.length === 0 && (
            <Card className="p-4">
              <p className="mb-3 text-sm font-medium">Try a task</p>
              <div className="grid gap-2 sm:grid-cols-2">
                {EXAMPLES.map((e) => (
                  <button key={e} onClick={() => send(e)} className="rounded-xl border border-border bg-surface p-3 text-left text-sm hover:border-accent hover:bg-surface-2">
                    {e}
                  </button>
                ))}
              </div>
            </Card>
          )}
          {turns.map((t, i) => (
            <Card key={i} className="space-y-4 p-4">
              <p className="rounded-xl bg-accent-soft px-3 py-2 text-sm">{t.question}</p>
              <Timeline steps={t.steps} running={busy && i === turns.length - 1 && !t.final && !t.error} />
              {t.error && <Alert tone="error">{t.error}</Alert>}
              {t.final && <Answer final={t.final} />}
            </Card>
          ))}
          <div ref={bottom} />
          <form
            onSubmit={(e) => {
              e.preventDefault();
              send(input);
            }}
            className="flex items-end gap-2 rounded-2xl border border-border bg-surface p-2 focus-within:border-accent"
          >
            <Textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  send(input);
                }
              }}
              rows={2}
              placeholder={turns.length ? "Follow-up task…" : "Describe an engineering task…"}
              className="min-h-0 flex-1 resize-none border-0 bg-transparent focus:ring-0"
              aria-label="Agent task"
            />
            {busy ? (
              <Button type="button" variant="secondary" onClick={() => abort.current?.abort()} aria-label="Stop">
                <Square className="size-4" />
              </Button>
            ) : (
              <Button type="submit" disabled={!input.trim()} aria-label="Run">
                <Send className="size-4" />
              </Button>
            )}
          </form>
          <p className="text-xs text-muted">Answers can be wrong. Calculations are deterministic, but the agent chooses inputs and assumptions: check the trace, and have a qualified engineer verify safety-critical results.</p>
        </div>
      </div>
    </PageContainer>
  );
}

export default function Page() {
  return (
    <Suspense>
      <AgentsView />
    </Suspense>
  );
}
