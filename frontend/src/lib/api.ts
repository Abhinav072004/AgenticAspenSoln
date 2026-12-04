/** Same-origin API client. Cookies carry the session; X-Requested-With satisfies the backend CSRF check. */

export class ApiError extends Error {
  status: number;
  code?: string;
  field?: string;
  constructor(status: number, message: string, code?: string, field?: string) {
    super(message);
    this.status = status;
    this.code = code;
    this.field = field;
  }
}

async function parseError(res: Response): Promise<ApiError> {
  let message = `Request failed (${res.status})`;
  let code: string | undefined;
  let field: string | undefined;
  try {
    const body = await res.json();
    const d = body?.detail;
    if (typeof d === "string") message = d;
    else if (d && typeof d === "object") {
      message = d.message ?? message;
      field = d.field ?? undefined;
    }
    code = body?.code;
  } catch {
    if (res.status === 429) message = "Too many requests. Please wait a moment.";
    else if (res.status >= 500) message = "The server is unavailable. Please try again shortly.";
  }
  return new ApiError(res.status, message, code, field);
}

export async function api<T = unknown>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const { json, headers, ...rest } = init;
  const h = new Headers(headers);
  h.set("X-Requested-With", "aspen");
  let body = rest.body;
  if (json !== undefined) {
    h.set("Content-Type", "application/json");
    body = JSON.stringify(json);
  }
  const res = await fetch(`/api${path}`, { credentials: "same-origin", ...rest, headers: h, body });
  if (!res.ok) throw await parseError(res);
  if (res.status === 204) return undefined as T;
  const ct = res.headers.get("content-type") || "";
  return (ct.includes("application/json") ? res.json() : res.text()) as Promise<T>;
}

export type StreamEvent =
  | { event: "sources"; data: { sources: import("./types").Source[]; documents_attached: number } }
  | { event: "delta"; data: { text: string } }
  | { event: "done"; data: { message_id: string; citations: import("./types").Citations; model: string } }
  | { event: "error"; data: { message: string } };

/** Parses a text/event-stream body into events. Exported for tests. */
export function parseSSE(buffer: string): { events: StreamEvent[]; rest: string } {
  const events: StreamEvent[] = [];
  const blocks = buffer.split(/\r?\n\r?\n/);
  const rest = blocks.pop() ?? "";
  for (const block of blocks) {
    let event = "message";
    const data: string[] = [];
    for (const line of block.split(/\r?\n/)) {
      if (line.startsWith("event:")) event = line.slice(6).trim();
      else if (line.startsWith("data:")) data.push(line.slice(5).trimStart());
    }
    if (!data.length) continue;
    try {
      events.push({ event, data: JSON.parse(data.join("\n")) } as StreamEvent);
    } catch {
      /* ignore malformed event */
    }
  }
  return { events, rest };
}

export async function streamMessage(
  conversationId: string,
  content: string,
  onEvent: (e: StreamEvent) => void,
  opts: { documentIds?: string[]; signal?: AbortSignal } = {},
): Promise<void> {
  const res = await fetch(`/api/conversations/${conversationId}/messages`, {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", "X-Requested-With": "aspen", Accept: "text/event-stream" },
    body: JSON.stringify({ content, document_ids: opts.documentIds }),
    signal: opts.signal,
  });
  if (!res.ok || !res.body) throw await parseError(res);
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    const { events, rest } = parseSSE(buf);
    buf = rest;
    events.forEach(onEvent);
  }
  if (buf.trim()) parseSSE(buf + "\n\n").events.forEach(onEvent);
}

export async function upload<T>(path: string, form: FormData): Promise<T> {
  return api<T>(path, { method: "POST", body: form });
}

/** POSTs JSON and streams Server-Sent Events back as (event, data) pairs (used by the AI Agents page). */
export async function streamPost(path: string, body: unknown, onEvent: (event: string, data: Record<string, unknown>) => void, signal?: AbortSignal): Promise<void> {
  const res = await fetch(`/api${path}`, {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", "X-Requested-With": "aspen", Accept: "text/event-stream" },
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok || !res.body) throw await parseError(res);
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = "";
  const emit = (events: StreamEvent[]) => events.forEach((e) => onEvent(e.event, e.data as unknown as Record<string, unknown>));
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    const { events, rest } = parseSSE(buf);
    buf = rest;
    emit(events);
  }
  if (buf.trim()) emit(parseSSE(buf + "\n\n").events);
}
