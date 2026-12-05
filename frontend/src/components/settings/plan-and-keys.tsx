"use client";

import { Check, Copy, KeyRound, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { Alert, Badge, Button, Card, Input } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { timeAgo } from "@/lib/format";

interface Plan {
  key: string;
  name: string;
  ai_requests_per_day: number | null;
  uploads_per_day: number | null;
  api_keys: number;
  description: string;
}
interface PlanSummary {
  plan: Plan;
  usage: { ai_requests: number; uploads: number; api_keys: number };
  limits_enabled: boolean;
  plans: Plan[];
  billing: string;
}
interface ApiKey {
  id: string;
  name: string;
  prefix: string;
  created_at: string;
  last_used_at: string | null;
}

function Meter({ label, used, limit, enabled }: { label: string; used: number; limit: number | null; enabled: boolean }) {
  const pct = limit && enabled ? Math.min(100, (used / limit) * 100) : 0;
  return (
    <div>
      <div className="flex justify-between text-sm">
        <span>{label}</span>
        <span className="tabular-nums text-muted">
          {used} / {limit === null || !enabled ? "unlimited" : limit}
        </span>
      </div>
      {limit !== null && enabled && (
        <div className="mt-1 h-1.5 rounded-full bg-surface-2" role="meter" aria-label={label} aria-valuenow={used} aria-valuemin={0} aria-valuemax={limit}>
          <div className={`h-1.5 rounded-full ${pct >= 90 ? "bg-danger" : "bg-accent"}`} style={{ width: `${pct}%` }} />
        </div>
      )}
    </div>
  );
}

export function PlanCard() {
  const [s, setS] = useState<PlanSummary | null>(null);
  useEffect(() => {
    api<PlanSummary>("/account/plan").then(setS).catch(() => {});
  }, []);
  if (!s) return null;
  return (
    <Card className="space-y-3 p-5">
      <div className="flex items-center justify-between">
        <h2 className="font-semibold">Plan &amp; usage</h2>
        <Badge tone="accent">{s.plan.name}</Badge>
      </div>
      <p className="text-xs text-muted">Last 24 hours.</p>
      <Meter label="AI requests" used={s.usage.ai_requests} limit={s.plan.ai_requests_per_day} enabled={s.limits_enabled} />
      <Meter label="Uploads" used={s.usage.uploads} limit={s.plan.uploads_per_day} enabled={s.limits_enabled} />
      <details className="text-xs text-muted">
        <summary className="cursor-pointer select-none">Compare plans</summary>
        <table className="mt-2 w-full">
          <thead className="text-left">
            <tr><th className="py-1">Plan</th><th>AI / day</th><th>Uploads / day</th><th>API keys</th></tr>
          </thead>
          <tbody className="text-text">
            {s.plans.map((p) => (
              <tr key={p.key} className="border-t border-border">
                <td className="py-1">{p.name}</td>
                <td>{p.ai_requests_per_day ?? "∞"}</td>
                <td>{p.uploads_per_day ?? "∞"}</td>
                <td>{p.api_keys}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="mt-2">{s.billing}</p>
      </details>
    </Card>
  );
}

export function ApiKeysCard() {
  const [keys, setKeys] = useState<ApiKey[]>([]);
  const [name, setName] = useState("");
  const [fresh, setFresh] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    api<ApiKey[]>("/account/api-keys").then(setKeys).catch(() => {});
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  async function create(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) return;
    setBusy(true);
    setError("");
    try {
      const k = await api<ApiKey & { key: string }>("/account/api-keys", { method: "POST", json: { name: name.trim() } });
      setFresh(k.key);
      setName("");
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not create the key.");
    } finally {
      setBusy(false);
    }
  }

  async function revoke(id: string) {
    if (!confirm("Revoke this key? Scripts using it will stop working.")) return;
    await api(`/account/api-keys/${id}`, { method: "DELETE" }).catch(() => {});
    load();
  }

  return (
    <Card className="space-y-3 p-5">
      <h2 className="flex items-center gap-2 font-semibold">
        <KeyRound className="size-4 text-accent" /> API keys
      </h2>
      <p className="text-xs text-muted">
        Call the ASPEN.AI API from scripts with <code className="rounded bg-surface-2 px-1">Authorization: Bearer &lt;key&gt;</code>. Keys act as you, count toward your plan, and cannot manage keys or the account.
      </p>
      {fresh && (
        <Alert tone="success">
          <p className="mb-1 font-medium">Copy your new key now. It will not be shown again.</p>
          <div className="flex items-center gap-2">
            <code className="min-w-0 flex-1 truncate rounded bg-surface-2 px-2 py-1 text-xs" aria-label="New API key">{fresh}</code>
            <Button
              size="sm"
              variant="secondary"
              onClick={() =>
                navigator.clipboard?.writeText(fresh).then(() => {
                  setCopied(true);
                  setTimeout(() => setCopied(false), 1500);
                })
              }
              aria-label="Copy key"
            >
              {copied ? <Check className="size-4" /> : <Copy className="size-4" />}
            </Button>
          </div>
        </Alert>
      )}
      {error && <Alert tone="error">{error}</Alert>}
      <form onSubmit={create} className="flex gap-2">
        <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="Key name, e.g. Aspen script" maxLength={100} aria-label="API key name" />
        <Button type="submit" loading={busy} disabled={!name.trim()}>Create</Button>
      </form>
      <ul className="divide-y divide-border text-sm">
        {keys.map((k) => (
          <li key={k.id} className="flex items-center gap-2 py-2">
            <div className="min-w-0 flex-1">
              <p className="truncate font-medium">{k.name}</p>
              <p className="text-xs text-muted">
                <code>{k.prefix}…</code> · created {timeAgo(k.created_at)} · {k.last_used_at ? `used ${timeAgo(k.last_used_at)}` : "never used"}
              </p>
            </div>
            <Button size="sm" variant="ghost" onClick={() => revoke(k.id)} aria-label={`Revoke ${k.name}`}>
              <Trash2 className="size-4" />
            </Button>
          </li>
        ))}
        {keys.length === 0 && <li className="py-2 text-xs text-muted">No API keys.</li>}
      </ul>
    </Card>
  );
}
