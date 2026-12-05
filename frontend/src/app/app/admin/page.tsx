"use client";

import { ShieldCheck } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { PageContainer } from "@/components/app-shell";
import { useAuth } from "@/components/auth";
import { Alert, Badge, Card, EmptyState, Input, PageHeader, Select } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { timeAgo } from "@/lib/format";

interface Overview {
  days: number;
  users: { total: number; new_7d: number; active_7d: number; by_plan: Record<string, number> };
  content: { documents: number; conversations: number; saved_calculations: number };
  ai_requests: number;
  daily: { day: string; kind: string; requests: number; tokens: number }[];
  models: { model: string; requests: number; tokens_in: number; tokens_out: number }[];
}
interface AdminUser {
  id: string;
  email: string;
  full_name: string;
  plan: string;
  is_admin: boolean;
  is_active: boolean;
  created_at: string;
  requests_30d: number;
}

const fmt = (n: number) => n.toLocaleString("en-US");

export default function AdminPage() {
  const { user } = useAuth();
  const [ov, setOv] = useState<Overview | null>(null);
  const [users, setUsers] = useState<{ total: number; users: AdminUser[] }>({ total: 0, users: [] });
  const [q, setQ] = useState("");
  const [error, setError] = useState("");

  const loadUsers = useCallback((query: string) => {
    api<{ total: number; users: AdminUser[] }>(`/admin/users?limit=100&q=${encodeURIComponent(query)}`).then(setUsers).catch(() => {});
  }, []);

  useEffect(() => {
    if (!user?.is_admin) return;
    api<Overview>("/admin/overview?days=14").then(setOv).catch((e) => setError(e instanceof ApiError ? e.message : "Could not load the overview."));
    loadUsers("");
  }, [user?.is_admin, loadUsers]);

  async function patch(u: AdminUser, body: Partial<Pick<AdminUser, "plan" | "is_active">>) {
    setError("");
    try {
      await api(`/admin/users/${u.id}`, { method: "PATCH", json: body });
      loadUsers(q);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Update failed.");
    }
  }

  if (user && !user.is_admin) {
    return (
      <PageContainer>
        <EmptyState icon={<ShieldCheck className="size-8" />} title="Admins only">This page is for platform administrators.</EmptyState>
      </PageContainer>
    );
  }

  // daily table: one row per day, one column per kind
  const kinds = ov ? Array.from(new Set(ov.daily.map((d) => d.kind))).sort() : [];
  const days = ov ? Array.from(new Set(ov.daily.map((d) => d.day))).sort().reverse() : [];

  return (
    <PageContainer wide>
      <PageHeader icon={<ShieldCheck className="size-6 text-accent" />} title="Admin" description="Platform usage and user management. Aggregates only: no message contents or document text." />
      {error && <Alert tone="error" className="mb-4">{error}</Alert>}
      {ov && (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {[
              ["Users", fmt(ov.users.total), `${ov.users.new_7d} new in 7 days`],
              ["Active (7 days)", fmt(ov.users.active_7d), "used an AI feature"],
              [`AI requests (${ov.days} days)`, fmt(ov.ai_requests), "chat, agents, sketch, summaries, extraction"],
              ["Documents", fmt(ov.content.documents), `${fmt(ov.content.conversations)} conversations · ${fmt(ov.content.saved_calculations)} saved calcs`],
            ].map(([k, v, sub]) => (
              <Card key={k} className="p-4">
                <p className="text-xs font-medium uppercase tracking-wide text-muted">{k}</p>
                <p className="mt-1 text-2xl font-semibold tabular-nums">{v}</p>
                <p className="text-xs text-muted">{sub}</p>
              </Card>
            ))}
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <Card className="overflow-x-auto p-4">
              <h2 className="mb-2 text-sm font-semibold">Requests per day</h2>
              {days.length === 0 ? <p className="text-sm text-muted">No usage yet.</p> : (
                <table className="w-full text-sm tabular-nums">
                  <thead className="text-left text-xs text-muted">
                    <tr><th className="py-1 pr-3">Day</th>{kinds.map((k) => <th key={k} className="pr-3 text-right">{k}</th>)}</tr>
                  </thead>
                  <tbody>
                    {days.map((d) => (
                      <tr key={d} className="border-t border-border">
                        <td className="py-1 pr-3">{d}</td>
                        {kinds.map((k) => <td key={k} className="pr-3 text-right">{ov.daily.find((x) => x.day === d && x.kind === k)?.requests ?? "·"}</td>)}
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </Card>
            <Card className="overflow-x-auto p-4">
              <h2 className="mb-2 text-sm font-semibold">Models ({ov.days} days)</h2>
              <table className="w-full text-sm tabular-nums">
                <thead className="text-left text-xs text-muted">
                  <tr><th className="py-1 pr-3">Model</th><th className="pr-3 text-right">Requests</th><th className="pr-3 text-right">Tokens in</th><th className="text-right">Tokens out</th></tr>
                </thead>
                <tbody>
                  {ov.models.map((m) => (
                    <tr key={m.model} className="border-t border-border">
                      <td className="py-1 pr-3 break-all">{m.model}</td>
                      <td className="pr-3 text-right">{fmt(m.requests)}</td>
                      <td className="pr-3 text-right">{fmt(m.tokens_in)}</td>
                      <td className="text-right">{fmt(m.tokens_out)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="mt-3 text-xs text-muted">Users by plan: {Object.entries(ov.users.by_plan).map(([k, v]) => `${k} ${v}`).join(" · ")}</p>
            </Card>
          </div>
        </div>
      )}
      <Card className="mt-4 overflow-x-auto p-4">
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <h2 className="text-sm font-semibold">Users ({users.total})</h2>
          <form
            className="ml-auto w-full sm:w-64"
            onSubmit={(e) => {
              e.preventDefault();
              loadUsers(q);
            }}
          >
            <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search email or name" aria-label="Search users" />
          </form>
        </div>
        <table className="w-full text-sm">
          <thead className="text-left text-xs text-muted">
            <tr><th className="py-1 pr-3">User</th><th className="pr-3">Joined</th><th className="pr-3 text-right">Requests (30 d)</th><th className="pr-3">Plan</th><th>Access</th></tr>
          </thead>
          <tbody>
            {users.users.map((u) => (
              <tr key={u.id} className="border-t border-border">
                <td className="py-1.5 pr-3">
                  <p className="break-all">{u.email}</p>
                  <p className="text-xs text-muted">{u.full_name} {u.is_admin && <Badge tone="accent">admin</Badge>}</p>
                </td>
                <td className="pr-3 text-xs text-muted">{timeAgo(u.created_at)}</td>
                <td className="pr-3 text-right tabular-nums">{u.requests_30d}</td>
                <td className="pr-3">
                  <Select value={u.plan} onChange={(e) => patch(u, { plan: e.target.value })} aria-label={`Plan for ${u.email}`} className="!h-8 !w-24">
                    <option value="free">Free</option>
                    <option value="pro">Pro</option>
                    <option value="team">Team</option>
                  </Select>
                </td>
                <td>
                  {u.id === user?.id ? <span className="text-xs text-muted">you</span> : (
                    <button className={`text-xs hover:underline ${u.is_active ? "text-danger" : "text-accent"}`} onClick={() => patch(u, { is_active: !u.is_active })}>
                      {u.is_active ? "Deactivate" : "Reactivate"}
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </PageContainer>
  );
}
