"use client";

import { Settings } from "lucide-react";
import { useEffect, useState } from "react";

import { PageContainer } from "@/components/app-shell";
import { useAuth } from "@/components/auth";
import { ApiKeysCard, PlanCard } from "@/components/settings/plan-and-keys";
import { ThemeToggle } from "@/components/theme";
import { Alert, Badge, Button, Card, Input, Label, PageHeader, Select } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import type { Domain } from "@/lib/types";

export default function SettingsPage() {
  const { user, config, refresh, logout } = useAuth();
  const [domains, setDomains] = useState<Domain[]>([]);
  const [types, setTypes] = useState<{ key: string; label: string }[]>([]);
  const [form, setForm] = useState({
    full_name: user?.full_name ?? "",
    user_type: user?.profile?.user_type ?? "",
    institution: user?.profile?.institution ?? "",
    domains: user?.profile?.domains ?? [],
  });
  const [msg, setMsg] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<{ domains: Domain[]; user_types: { key: string; label: string }[] }>("/domains").then((d) => {
      setDomains(d.domains);
      setTypes(d.user_types);
    });
  }, []);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    try {
      await api("/auth/me", { method: "PATCH", json: form });
      await refresh();
      setMsg({ tone: "success", text: "Profile saved." });
    } catch (err) {
      setMsg({ tone: "error", text: err instanceof ApiError ? err.message : "Save failed" });
    } finally {
      setBusy(false);
    }
  }

  const resend = async () => {
    await api("/auth/resend-verification", { method: "POST" }).catch(() => {});
    setMsg({ tone: "success", text: "If your email is unverified, a new verification link has been issued." });
  };

  return (
    <PageContainer>
      <PageHeader icon={<Settings className="size-6 text-accent" />} title="Settings" />
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <Card className="p-5">
            <form onSubmit={save} className="space-y-4">
            <h2 className="font-semibold">Profile</h2>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <Label htmlFor="full_name">Full name</Label>
                <Input id="full_name" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} maxLength={200} />
              </div>
              <div>
                <Label htmlFor="institution">Institution / company</Label>
                <Input id="institution" value={form.institution} onChange={(e) => setForm({ ...form, institution: e.target.value })} maxLength={200} />
              </div>
              <div className="sm:col-span-2">
                <Label htmlFor="user_type">Role</Label>
                <Select id="user_type" value={form.user_type} onChange={(e) => setForm({ ...form, user_type: e.target.value })}>
                  <option value="">—</option>
                  {types.map((t) => <option key={t.key} value={t.key}>{t.label}</option>)}
                </Select>
              </div>
            </div>
            <div>
              <Label>Engineering domains</Label>
              <div className="flex flex-wrap gap-2">
                {domains.map((d) => {
                  const on = form.domains.includes(d.key);
                  return (
                    <button
                      type="button"
                      key={d.key}
                      aria-pressed={on}
                      onClick={() => setForm({ ...form, domains: on ? form.domains.filter((x) => x !== d.key) : [...form.domains, d.key] })}
                      className={`rounded-lg border px-3 py-1.5 text-sm ${on ? "border-accent bg-accent-soft text-accent" : "border-border hover:bg-surface-2"}`}
                    >
                      {d.name}
                    </button>
                  );
                })}
              </div>
            </div>
            {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
            <Button type="submit" loading={busy}>Save profile</Button>
          </form>
          </Card>
          <ApiKeysCard />
        </div>
        <div className="space-y-4">
          <PlanCard />
          <Card className="space-y-3 p-5">
            <h2 className="font-semibold">Account</h2>
            <p className="text-sm">{user?.email}</p>
            <div className="flex items-center gap-2 text-sm">
              {user?.email_verified ? <Badge tone="success">Email verified</Badge> : (
                <>
                  <Badge tone="warning">Email not verified</Badge>
                  <button onClick={resend} className="text-accent hover:underline">Resend link</button>
                </>
              )}
            </div>
            <div className="flex items-center justify-between text-sm">
              <span>Theme</span>
              <ThemeToggle />
            </div>
            <Button variant="secondary" onClick={logout} className="w-full">Log out</Button>
          </Card>
          <Card className="space-y-2 p-5 text-sm">
            <h2 className="font-semibold">AI configuration</h2>
            <p className="text-muted">
              Model: {config?.llm.configured ? <span className="text-text">{config.llm.provider} · {config.llm.model || "default"}</span> : <Badge tone="warning">not configured</Badge>}
            </p>
            <p className="text-muted">
              Retrieval embeddings: <span className="text-text">{config?.embedding.model}</span>
              {!config?.embedding.semantic && " (lexical fallback)"}
            </p>
            <p className="text-xs text-muted">Your documents and conversations are private and are never used to train models.</p>
          </Card>
        </div>
      </div>
    </PageContainer>
  );
}
