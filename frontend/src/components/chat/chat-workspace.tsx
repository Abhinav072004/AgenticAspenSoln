"use client";

import clsx from "clsx";
import {
  AlertTriangle,
  ArrowUp,
  BookOpen,
  Download,
  FileText,
  MessageSquarePlus,
  Paperclip,
  PanelLeft,
  Pencil,
  Square,
  Trash2,
  X,
} from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { useAuth } from "@/components/auth";
import { Markdown } from "@/components/markdown";
import { Alert, Badge, Button, Select, Spinner } from "@/components/ui";
import { api, ApiError, streamMessage } from "@/lib/api";
import { MODE_LABEL, timeAgo } from "@/lib/format";
import type { Conversation, ConversationDetail, DocumentItem, Message, Mode, Source } from "@/lib/types";

type UIMessage = Pick<Message, "role" | "content" | "citations"> & { id: string; pending?: boolean; liveSources?: Source[] };

const STARTERS: Record<Mode, string[]> = {
  general: [
    "What is the difference between counter-current and co-current heat exchangers?",
    "Explain the McCabe–Thiele method with a numerical example.",
    "Why does increasing reflux ratio increase energy consumption in a distillation column?",
    "Explain the reaction kinetics of catalytic hydrocracking.",
  ],
  research: [
    "Summarize the methodology and key findings of the attached papers.",
    "Compare the effect of temperature and steam-to-biomass ratio on hydrogen yield across these papers.",
    "Extract all experimental conditions with units in a table.",
    "What limitations and future research directions do the authors report?",
  ],
  agent: [],
  review: [
    "Write a literature review of the attached papers on the effect of temperature and gasifying agent on syngas quality.",
    "Identify agreements, contradictions and research gaps across the attached papers.",
    "Draft a related-work section comparing the methods and key results of these papers.",
    "Which experiments or simulations would best fill the gaps in these studies?",
  ],
  simulation: [
    "Help me model municipal solid waste and sewage sludge co-gasification in Aspen Plus.",
    "Which property method should I use for a sour-water stripper?",
    "My RadFrac column fails to converge. How do I troubleshoot it?",
    "How do I set up a sensitivity analysis on gasifier temperature?",
  ],
  troubleshooting: [
    "How can I reduce fouling in a crude oil preheat train?",
    "Help me troubleshoot a high pressure drop in a packed absorption column.",
    "Why is a centrifugal pump consuming more power than expected?",
    "Why is compressor discharge temperature increasing?",
  ],
};

function SourceList({ sources, highlight }: { sources: Source[]; highlight?: string }) {
  return (
    <div className="mt-3 space-y-1.5">
      <p className="text-xs font-medium uppercase tracking-wide text-muted">Sources</p>
      {sources.map((s) => (
        <details key={s.marker} id={`src-${s.marker}`} open={highlight === s.marker} className={clsx("rounded-lg border border-border bg-surface-2/50 px-3 py-2 text-sm", highlight === s.marker && "ring-2 ring-[var(--ring)]")}>
          <summary className="cursor-pointer list-none">
            <span className="mr-2 rounded bg-accent-soft px-1.5 text-xs font-semibold text-accent">{s.marker}</span>
            <Link href={`/app/research/${s.document_id}?page=${s.page_start}`} className="font-medium hover:underline">
              {s.title || s.filename}
            </Link>
            <span className="text-muted">
              {" "}
              · {s.page_start === s.page_end ? `p. ${s.page_start}` : `pp. ${s.page_start}–${s.page_end}`}
              {s.section ? ` · ${s.section}` : ""}
            </span>
          </summary>
          <p className="mt-2 whitespace-pre-wrap text-xs leading-relaxed text-muted">{s.snippet}…</p>
        </details>
      ))}
    </div>
  );
}

function AssistantMessage({ m }: { m: UIMessage }) {
  const [hl, setHl] = useState<string>();
  const cited = m.citations?.sources ?? [];
  const invalid = m.citations?.invalid ?? [];
  const live = m.liveSources ?? [];
  const sources = cited.length ? cited : m.pending ? live : [];
  const onCite = (mk: string) => {
    setHl(mk);
    document.getElementById(`src-${mk}`)?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  };
  return (
    <div className="min-w-0">
      {m.content ? <Markdown content={m.content} sources={sources.length ? sources : live} onCite={onCite} /> : <Spinner className="size-4" />}
      {!m.pending && invalid.length > 0 && (
        <Alert tone="warning" className="mt-3">
          Citation check: {invalid.join(", ")} did not match any retrieved source and should not be trusted.
        </Alert>
      )}
      {sources.length > 0 && !m.pending && <SourceList sources={sources} highlight={hl} />}
    </div>
  );
}

function DocPicker({ selected, onChange, onClose }: { selected: string[]; onChange: (ids: string[]) => void; onClose: () => void }) {
  const [docs, setDocs] = useState<DocumentItem[] | null>(null);
  useEffect(() => {
    api<DocumentItem[]>("/documents").then(setDocs).catch(() => setDocs([]));
  }, []);
  const toggle = (id: string) => onChange(selected.includes(id) ? selected.filter((x) => x !== id) : [...selected, id]);
  return (
    <div className="absolute bottom-full left-0 z-20 mb-2 w-[min(28rem,calc(100vw-2rem))] rounded-xl border border-border bg-surface p-3 shadow-xl">
      <div className="mb-2 flex items-center justify-between">
        <p className="text-sm font-medium">Ground answers in your documents</p>
        <button onClick={onClose} aria-label="Close" className="text-muted hover:text-text">
          <X className="size-4" />
        </button>
      </div>
      {docs === null ? (
        <Spinner />
      ) : docs.length === 0 ? (
        <p className="text-sm text-muted">
          No documents yet.{" "}
          <Link href="/app/research" className="text-accent hover:underline">
            Upload a paper
          </Link>
          .
        </p>
      ) : (
        <div className="max-h-64 space-y-1 overflow-y-auto">
          {docs.map((d) => (
            <label key={d.id} className={clsx("flex cursor-pointer items-start gap-2 rounded-lg px-2 py-1.5 text-sm hover:bg-surface-2", d.status !== "ready" && "opacity-50")}>
              <input type="checkbox" className="mt-1 accent-[var(--accent)]" disabled={d.status !== "ready"} checked={selected.includes(d.id)} onChange={() => toggle(d.id)} />
              <span className="min-w-0">
                <span className="line-clamp-1 font-medium">{d.title || d.filename}</span>
                <span className="text-xs text-muted">
                  {d.page_count} pages · {d.status}
                </span>
              </span>
            </label>
          ))}
        </div>
      )}
    </div>
  );
}

export function ChatWorkspace({ defaultMode = "general", lockMode = false }: { defaultMode?: Mode; lockMode?: boolean }) {
  const router = useRouter();
  const params = useSearchParams();
  const { config } = useAuth();
  const cid = params.get("c");

  const [list, setList] = useState<Conversation[]>([]);
  const [conv, setConv] = useState<ConversationDetail | null>(null);
  const [messages, setMessages] = useState<UIMessage[]>([]);
  const [mode, setMode] = useState<Mode>((params.get("mode") as Mode) || defaultMode);
  const [docIds, setDocIds] = useState<string[]>(() => {
    const raw = params.get("docs") ?? params.get("doc") ?? "";
    return raw.split(",").filter(Boolean);
  });
  const [docTitles, setDocTitles] = useState<Record<string, string>>({});
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [pickerOpen, setPickerOpen] = useState(false);
  const [listOpen, setListOpen] = useState(false);
  const [showAllDocs, setShowAllDocs] = useState(false);
  const [loadingConv, setLoadingConv] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const autoSent = useRef(false);
  const basePath = lockMode ? "/app/simulation" : "/app/copilot";

  const loadList = useCallback(() => {
    const q = lockMode ? `?mode=${defaultMode}` : "";
    api<Conversation[]>(`/conversations${q}`).then((l) => setList(l.filter((c) => c.mode !== "agent"))).catch(() => {});
  }, [lockMode, defaultMode]);

  useEffect(loadList, [loadList]);

  useEffect(() => {
    api<DocumentItem[]>("/documents")
      .then((ds) => setDocTitles(Object.fromEntries(ds.map((d) => [d.id, d.title || d.filename]))))
      .catch(() => {});
  }, [docIds.length]);

  useEffect(() => {
    if (!cid) {
      setConv(null);
      setMessages([]);
      return;
    }
    if (conv?.id === cid) return;
    setLoadingConv(true);
    api<ConversationDetail>(`/conversations/${cid}`)
      .then((c) => {
        setConv(c);
        setMode(c.mode);
        setDocIds(c.document_ids);
        setMessages(c.messages.map((m) => ({ ...m })));
      })
      .catch(() => {
        setError("Conversation not found.");
        router.replace(basePath);
      })
      .finally(() => setLoadingConv(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cid]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: busy ? "auto" : "smooth", block: "end" });
  }, [messages, busy]);

  const send = useCallback(
    async (text: string) => {
      const content = text.trim();
      if (!content || busy) return;
      setError("");
      setBusy(true);
      setInput("");
      let id = conv?.id;
      try {
        if (!id) {
          const created = await api<ConversationDetail>("/conversations", { method: "POST", json: { mode, document_ids: docIds } });
          id = created.id;
          setConv(created);
          router.replace(`${basePath}?c=${id}`);
        }
        const tmpUser: UIMessage = { id: `u-${Date.now()}`, role: "user", content, citations: {} };
        const tmpAsst: UIMessage = { id: `a-${Date.now()}`, role: "assistant", content: "", citations: {}, pending: true };
        setMessages((ms) => [...ms, tmpUser, tmpAsst]);
        const ac = new AbortController();
        abortRef.current = ac;
        const update = (fn: (m: UIMessage) => UIMessage) => setMessages((ms) => ms.map((m) => (m.id === tmpAsst.id ? fn(m) : m)));
        await streamMessage(
          id,
          content,
          (e) => {
            if (e.event === "sources") update((m) => ({ ...m, liveSources: e.data.sources }));
            else if (e.event === "delta") update((m) => ({ ...m, content: m.content + e.data.text }));
            else if (e.event === "done") update((m) => ({ ...m, id: e.data.message_id, pending: false, citations: e.data.citations }));
            else if (e.event === "error") {
              setError(e.data.message);
              update((m) => ({ ...m, pending: false, content: m.content || "_No response._" }));
            }
          },
          { documentIds: docIds, signal: ac.signal },
        );
        update((m) => ({ ...m, pending: false }));
      } catch (e) {
        if ((e as Error).name === "AbortError") {
          setMessages((ms) => ms.map((m) => (m.pending ? { ...m, pending: false, content: m.content + "\n\n_Stopped._" } : m)));
        } else {
          setError(e instanceof ApiError ? e.message : "Something went wrong. Please retry.");
          setMessages((ms) => ms.filter((m) => !(m.pending && !m.content)));
        }
      } finally {
        abortRef.current = null;
        setBusy(false);
        loadList();
      }
    },
    [busy, conv?.id, mode, docIds, router, basePath, loadList],
  );

  // Prompt handed over from the dashboard / other modules: ?q=...
  useEffect(() => {
    const q = params.get("q");
    if (q && !cid && !autoSent.current) {
      autoSent.current = true;
      send(q);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const newChat = () => {
    setConv(null);
    setMessages([]);
    setDocIds([]);
    setError("");
    setMode(defaultMode);
    router.replace(basePath);
  };

  const rename = async () => {
    if (!conv) return;
    const title = window.prompt("Rename conversation", conv.title)?.trim();
    if (!title) return;
    await api(`/conversations/${conv.id}`, { method: "PATCH", json: { title } });
    setConv({ ...conv, title });
    loadList();
  };

  const remove = async (id: string) => {
    if (!window.confirm("Delete this conversation permanently?")) return;
    await api(`/conversations/${id}`, { method: "DELETE" });
    if (conv?.id === id) newChat();
    loadList();
  };

  const changeMode = async (m: Mode) => {
    setMode(m);
    if (conv) await api(`/conversations/${conv.id}`, { method: "PATCH", json: { mode: m } }).catch(() => {});
  };

  const exportMd = () => conv && window.open(`/api/conversations/${conv.id}/export`, "_blank");

  const conversations = (
    <div className="flex h-full flex-col">
      <div className="p-3">
        <Button variant="secondary" className="w-full justify-start" onClick={newChat}>
          <MessageSquarePlus className="size-4" /> New conversation
        </Button>
      </div>
      <div className="flex-1 space-y-0.5 overflow-y-auto px-2 pb-3">
        {list.length === 0 && <p className="px-3 py-2 text-sm text-muted">No conversations yet.</p>}
        {list.map((c) => (
          <div key={c.id} className={clsx("group flex items-center rounded-lg", c.id === conv?.id ? "bg-accent-soft" : "hover:bg-surface-2")}>
            <Link href={`${basePath}?c=${c.id}`} onClick={() => setListOpen(false)} className="min-w-0 flex-1 px-3 py-2">
              <p className={clsx("truncate text-sm", c.id === conv?.id && "font-medium text-accent")}>{c.title}</p>
              <p className="text-xs text-muted">
                {MODE_LABEL[c.mode]} · {timeAgo(c.updated_at)}
              </p>
            </Link>
            <button onClick={() => remove(c.id)} aria-label="Delete conversation" className="mr-1 hidden size-7 items-center justify-center rounded text-muted hover:text-danger group-hover:inline-flex">
              <Trash2 className="size-3.5" />
            </button>
          </div>
        ))}
      </div>
    </div>
  );

  return (
    <div className="flex h-full min-h-0">
      <aside className="hidden w-64 shrink-0 border-r border-border bg-surface/60 md:block">{conversations}</aside>
      {listOpen && (
        <div className="fixed inset-0 z-30 md:hidden">
          <div className="absolute inset-0 bg-black/40" onClick={() => setListOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-72 max-w-[85vw] bg-surface shadow-xl">{conversations}</aside>
        </div>
      )}

      <section className="flex min-w-0 flex-1 flex-col">
        <div className="flex h-12 shrink-0 items-center gap-2 border-b border-border px-3">
          <button onClick={() => setListOpen(true)} aria-label="Conversations" className="inline-flex size-8 items-center justify-center rounded-lg text-muted hover:bg-surface-2 md:hidden">
            <PanelLeft className="size-4" />
          </button>
          <p className="min-w-0 flex-1 truncate text-sm font-medium">{conv?.title ?? (lockMode ? "New simulation session" : "New conversation")}</p>
          {!lockMode && (
            <Select value={mode} onChange={(e) => changeMode(e.target.value as Mode)} className="h-8 w-auto py-0 text-xs" aria-label="Mode">
              {(Object.keys(MODE_LABEL) as Mode[]).filter((m) => m !== "agent").map((m) => (
                <option key={m} value={m}>
                  {MODE_LABEL[m]}
                </option>
              ))}
            </Select>
          )}
          {conv && (
            <>
              <button onClick={rename} aria-label="Rename" className="inline-flex size-8 items-center justify-center rounded-lg text-muted hover:bg-surface-2">
                <Pencil className="size-4" />
              </button>
              <button onClick={exportMd} aria-label="Export Markdown" title="Export as Markdown" className="inline-flex size-8 items-center justify-center rounded-lg text-muted hover:bg-surface-2">
                <Download className="size-4" />
              </button>
            </>
          )}
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto">
          <div className="mx-auto max-w-3xl px-4 py-6">
            {config && !config.llm.configured && (
              <Alert tone="warning" className="mb-4">
                The AI model is not configured on this server, so answers are unavailable. Calculators, uploads and document search still work.
              </Alert>
            )}
            {loadingConv && <Spinner />}
            {!loadingConv && messages.length === 0 && (
              <div className="py-6">
                <h2 className="text-lg font-semibold">{lockMode ? "Process Simulation Assistant" : "How can I help with your engineering work?"}</h2>
                <p className="mt-1 text-sm text-muted">
                  {lockMode
                    ? "Guidance for Aspen Plus, Aspen HYSYS, DWSIM, MATLAB and Python: component and property-method selection, unit operations, flowsheet setup, sensitivity analysis and convergence troubleshooting. ASPEN.AI gives guidance only and does not run your simulator."
                    : mode === "research" || mode === "review"
                      ? mode === "review"
                        ? "Attach the papers to review with the paperclip. The draft cites the paper and page for every claim; check it against the full papers."
                        : "Attach papers with the paperclip. Answers cite the paper and page for every claim."
                      : "Answers include principles, governing equations, assumptions, units and limitations."}
                </p>
                <div className="mt-5 grid gap-2 sm:grid-cols-2">
                  {STARTERS[mode].map((s) => (
                    <button key={s} onClick={() => send(s)} className="rounded-xl border border-border bg-surface p-3 text-left text-sm hover:border-accent hover:bg-surface-2">
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            )}
            <div className="space-y-6">
              {messages.map((m) =>
                m.role === "user" ? (
                  <div key={m.id} className="flex justify-end">
                    <div className="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-md bg-accent-soft px-4 py-2.5 text-sm">{m.content}</div>
                  </div>
                ) : (
                  <div key={m.id} className="flex gap-3">
                    <div className="mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-lg bg-accent text-xs font-bold text-white dark:text-[#04181a]">A</div>
                    <AssistantMessage m={m} />
                  </div>
                ),
              )}
            </div>
            {error && (
              <Alert tone="error" className="mt-4">
                {error}
              </Alert>
            )}
            <div ref={bottomRef} />
          </div>
        </div>

        <div className="shrink-0 border-t border-border bg-bg px-3 pb-3 pt-2 sm:px-4">
          <div className="mx-auto max-w-3xl">
            {docIds.length > 0 && (
              <div className="mb-2 flex flex-wrap gap-1.5">
                {(showAllDocs ? docIds : docIds.slice(0, 3)).map((id) => (
                  <Badge key={id} tone="accent" className="max-w-full">
                    <FileText className="size-3 shrink-0" />
                    <span className="truncate">{docTitles[id] ?? "Document"}</span>
                    <button onClick={() => setDocIds(docIds.filter((x) => x !== id))} aria-label="Remove document">
                      <X className="size-3" />
                    </button>
                  </Badge>
                ))}
                {docIds.length > 3 && (
                  <button type="button" onClick={() => setShowAllDocs(!showAllDocs)} className="text-xs font-medium text-accent hover:underline">
                    {showAllDocs ? "Show less" : `+${docIds.length - 3} more`}
                  </button>
                )}
              </div>
            )}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                send(input);
              }}
              className="relative flex items-end gap-2 rounded-2xl border border-border bg-surface p-2 focus-within:border-accent"
            >
              {pickerOpen && <DocPicker selected={docIds} onChange={setDocIds} onClose={() => setPickerOpen(false)} />}
              <button type="button" onClick={() => setPickerOpen((v) => !v)} aria-label="Attach documents" title="Attach research documents" className="inline-flex size-9 shrink-0 items-center justify-center rounded-lg text-muted hover:bg-surface-2 hover:text-text">
                <Paperclip className="size-4" />
              </button>
              <textarea
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    send(input);
                  }
                }}
                rows={1}
                maxLength={20000}
                placeholder={docIds.length ? "Ask about the attached documents…" : "Ask an engineering question…"}
                className="max-h-48 min-h-9 flex-1 resize-none bg-transparent px-1 py-2 text-sm outline-none placeholder:text-muted"
                style={{ fieldSizing: "content" } as React.CSSProperties}
                aria-label="Message"
              />
              {busy ? (
                <Button type="button" size="sm" variant="secondary" onClick={() => abortRef.current?.abort()} aria-label="Stop" className="size-9 px-0">
                  <Square className="size-3.5" />
                </Button>
              ) : (
                <Button type="submit" size="sm" disabled={!input.trim()} aria-label="Send" className="size-9 px-0">
                  <ArrowUp className="size-4" />
                </Button>
              )}
            </form>
            <p className="mt-1.5 flex items-center justify-center gap-1 text-center text-[11px] text-muted">
              <AlertTriangle className="size-3" /> AI answers can be wrong. Verify critical values with the calculators and a qualified engineer.
              {docIds.length > 0 && (
                <span className="ml-1 hidden items-center gap-1 sm:inline-flex">
                  <BookOpen className="size-3" /> Grounded mode
                </span>
              )}
            </p>
          </div>
        </div>
      </section>
    </div>
  );
}
