"use client";

import { FolderKanban, Plus } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { PageContainer } from "@/components/app-shell";
import { Alert, Button, Card, EmptyState, Input, Label, PageHeader, Select, Spinner, Textarea } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { timeAgo } from "@/lib/format";
import type { Domain, Project } from "@/lib/types";

export default function ProjectsPage() {
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [domains, setDomains] = useState<Domain[]>([]);
  const [creating, setCreating] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = () => api<Project[]>("/projects").then(setProjects);
  useEffect(() => {
    load();
    api<{ domains: Domain[] }>("/domains").then((d) => setDomains(d.domains));
  }, []);

  async function create(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true);
    setError("");
    try {
      await api("/projects", { method: "POST", json: { name: f.get("name"), description: f.get("description"), domain: f.get("domain") } });
      setCreating(false);
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed");
    } finally {
      setBusy(false);
    }
  }

  const domainName = (k: string) => domains.find((d) => d.key === k)?.name;

  return (
    <PageContainer>
      <PageHeader
        icon={<FolderKanban className="size-6 text-accent" />}
        title="My Projects"
        description="Group conversations, research papers and saved calculations by engineering project."
        actions={
          <Button onClick={() => setCreating((v) => !v)}>
            <Plus className="size-4" /> New project
          </Button>
        }
      />
      {creating && (
        <Card className="mb-6 p-4">
          <form onSubmit={create} className="grid gap-4 sm:grid-cols-2">
            <div>
              <Label htmlFor="name">Name</Label>
              <Input id="name" name="name" required maxLength={200} placeholder="e.g. MSW + sewage sludge co-gasification" />
            </div>
            <div>
              <Label htmlFor="domain">Domain</Label>
              <Select id="domain" name="domain" defaultValue="">
                <option value="">—</option>
                {domains.map((d) => (
                  <option key={d.key} value={d.key}>{d.name}</option>
                ))}
              </Select>
            </div>
            <div className="sm:col-span-2">
              <Label htmlFor="description">Description</Label>
              <Textarea id="description" name="description" rows={3} maxLength={5000} />
            </div>
            {error && <Alert tone="error" className="sm:col-span-2">{error}</Alert>}
            <div className="flex gap-2 sm:col-span-2">
              <Button type="submit" loading={busy}>Create project</Button>
              <Button type="button" variant="ghost" onClick={() => setCreating(false)}>Cancel</Button>
            </div>
          </form>
        </Card>
      )}
      {!projects ? (
        <Spinner />
      ) : projects.length === 0 ? (
        <EmptyState icon={<FolderKanban className="size-8" />} title="No projects yet">Create a project to organize your engineering work.</EmptyState>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {projects.map((p) => (
            <Link key={p.id} href={`/app/projects/${p.id}`}>
              <Card className="h-full p-4 hover:border-accent">
                <h3 className="font-medium">{p.name}</h3>
                {p.domain && <p className="mt-0.5 text-xs text-accent">{domainName(p.domain)}</p>}
                <p className="mt-1 line-clamp-2 text-sm text-muted">{p.description || "No description"}</p>
                <p className="mt-2 text-xs text-muted">Updated {timeAgo(p.updated_at)}</p>
              </Card>
            </Link>
          ))}
        </div>
      )}
    </PageContainer>
  );
}
