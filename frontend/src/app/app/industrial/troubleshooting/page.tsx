"use client";

import { ArrowLeft, Calculator, CheckCircle2, GitBranch, MessagesSquare, RotateCcw } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";

import { PageContainer } from "@/components/app-shell";
import { IndustrialTabs } from "@/components/industrial/ind-tabs";
import { Alert, Badge, Button, ButtonLink, Card, PageHeader, Spinner } from "@/components/ui";
import { api } from "@/lib/api";

interface FailureMode {
  name: string;
  symptoms: string[];
  causes: string[];
  checks: string[];
  actions: string[];
}

interface EquipmentSummary {
  id: string;
  name: string;
  category: string;
  summary: string;
  failure_modes: number;
}

interface Equipment extends Omit<EquipmentSummary, "failure_modes"> {
  monitor: string[];
  failure_modes: FailureMode[];
  calculators: string[];
  references: string[];
  trees: { id: string; title: string }[];
}

interface TreeNode {
  id: string;
  question?: string;
  help?: string;
  options?: { label: string; next: string }[];
  conclusion?: string;
  causes?: string[];
  actions?: string[];
  calculators?: string[];
}

interface Tree {
  id: string;
  title: string;
  equipment: string;
  start: string;
  nodes: TreeNode[];
}

function List({ title, items }: { title: string; items: string[] }) {
  return (
    <div>
      <p className="text-xs font-medium uppercase tracking-wide text-muted">{title}</p>
      <ul className="mt-1 list-disc space-y-0.5 pl-5 text-sm">
        {items.map((i) => <li key={i}>{i}</li>)}
      </ul>
    </div>
  );
}

function CalcLinks({ ids }: { ids: string[] }) {
  if (!ids.length) return null;
  return (
    <div className="flex flex-wrap gap-2">
      {ids.map((c) => (
        <Link key={c} href={`/app/calculators/${c}`} className="inline-flex items-center gap-1 rounded-md bg-accent-soft px-2 py-1 text-xs font-medium text-accent hover:underline">
          <Calculator className="size-3" /> {c.replace(/_/g, " ")}
        </Link>
      ))}
    </div>
  );
}

function TreeWalker({ tree }: { tree: Tree }) {
  const nodes = Object.fromEntries(tree.nodes.map((n) => [n.id, n]));
  const [path, setPath] = useState<{ node: string; answer?: string }[]>([{ node: tree.start }]);
  const current = nodes[path[path.length - 1].node];
  const answered = path.slice(0, -1).map((p) => ({ q: nodes[p.node].question ?? "", a: p.answer ?? "" }));
  const ask = current.conclusion
    ? `Troubleshooting "${tree.title}". My answers: ${answered.map((x) => `${x.q} → ${x.a}`).join("; ")}. The guide suggests: ${current.conclusion}. Help me confirm this diagnosis on my unit: which measurements, in what order, and what safe corrective actions?`
    : "";

  return (
    <Card className="p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h3 className="flex items-center gap-2 text-sm font-semibold"><GitBranch className="size-4 text-accent" /> {tree.title}</h3>
        <div className="flex gap-1">
          {path.length > 1 && <Button size="sm" variant="ghost" onClick={() => setPath(path.slice(0, -1))}><ArrowLeft className="size-3.5" /> Back</Button>}
          {path.length > 1 && <Button size="sm" variant="ghost" onClick={() => setPath([{ node: tree.start }])}><RotateCcw className="size-3.5" /> Restart</Button>}
        </div>
      </div>
      {answered.length > 0 && (
        <ol className="mb-3 space-y-1 border-l-2 border-border pl-3 text-xs text-muted">
          {answered.map((x, i) => <li key={i}>{x.q} <span className="font-medium text-text">→ {x.a}</span></li>)}
        </ol>
      )}
      {current.question ? (
        <div>
          <p className="text-base font-medium">{current.question}</p>
          {current.help && <p className="mt-1 text-xs text-muted">{current.help}</p>}
          <div className="mt-3 flex flex-wrap gap-2">
            {current.options?.map((o) => (
              <Button key={o.label} variant="secondary" onClick={() => setPath([...path.slice(0, -1), { node: current.id, answer: o.label }, { node: o.next }])}>
                {o.label}
              </Button>
            ))}
          </div>
        </div>
      ) : (
        <div className="space-y-3">
          <p className="flex items-start gap-2 text-base font-semibold"><CheckCircle2 className="mt-0.5 size-5 shrink-0 text-accent" /> Likely: {current.conclusion}</p>
          <div className="grid gap-3 sm:grid-cols-2">
            <List title="Possible causes" items={current.causes ?? []} />
            <List title="Actions" items={current.actions ?? []} />
          </div>
          <CalcLinks ids={current.calculators ?? []} />
          <ButtonLink href={`/app/copilot?mode=troubleshooting&q=${encodeURIComponent(ask)}`} variant="secondary">
            <MessagesSquare className="size-4" /> Continue with the troubleshooting copilot
          </ButtonLink>
        </div>
      )}
    </Card>
  );
}

function TroubleshootingView() {
  const router = useRouter();
  const params = useSearchParams();
  const eid = params.get("equipment");
  const tid = params.get("tree");
  const [list, setList] = useState<EquipmentSummary[] | null>(null);
  const [eq, setEq] = useState<Equipment | null>(null);
  const [tree, setTree] = useState<Tree | null>(null);

  useEffect(() => {
    api<EquipmentSummary[]>("/industrial/equipment").then(setList).catch(() => setList([]));
  }, []);
  useEffect(() => {
    setEq(null);
    if (eid) api<Equipment>(`/industrial/equipment/${eid}`).then(setEq).catch(() => setEq(null));
  }, [eid]);
  useEffect(() => {
    setTree(null);
    if (tid) api<Tree>(`/industrial/troubleshooting/${tid}`).then(setTree).catch(() => setTree(null));
  }, [tid]);

  const go = (q: string) => router.push(`/app/industrial/troubleshooting${q}`);

  return (
    <PageContainer wide>
      <PageHeader
        icon={<GitBranch className="size-6 text-accent" />}
        title="Equipment & troubleshooting"
        description="Failure modes, symptoms, checks and actions for common process equipment, with step-by-step troubleshooting guides linked to the calculators and the troubleshooting copilot."
      />
      <IndustrialTabs />
      <Alert tone="info" className="mb-4">General guidance from standard practice (API, TEMA, ISA, Kister). Plant procedures, OEM manuals and a qualified engineer take precedence. Follow your site&apos;s safety rules before any intervention on operating equipment.</Alert>
      <div className="grid gap-6 lg:grid-cols-4">
        <div className="space-y-2 lg:col-span-1">
          {list === null ? <Spinner /> : list.map((e) => (
            <button key={e.id} onClick={() => go(`?equipment=${e.id}`)} className={`w-full rounded-xl border p-3 text-left ${e.id === eid ? "border-accent bg-accent-soft" : "border-border bg-surface hover:border-accent"}`}>
              <span className="block text-sm font-medium">{e.name}</span>
              <span className="text-xs text-muted">{e.category} · {e.failure_modes} failure modes</span>
            </button>
          ))}
        </div>
        <div className="space-y-4 lg:col-span-3">
          {!eid ? (
            <Card className="p-6 text-sm text-muted">Choose equipment to see its failure modes and troubleshooting guides.</Card>
          ) : !eq ? (
            <Spinner />
          ) : (
            <>
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-lg font-semibold">{eq.name}</h2>
                  <Badge>{eq.category}</Badge>
                </div>
                <p className="mt-1 text-sm text-muted">{eq.summary}</p>
              </div>
              {eq.trees.length > 0 && (
                <div className="flex flex-wrap gap-2">
                  {eq.trees.map((t) => (
                    <Button key={t.id} variant={t.id === tid ? "primary" : "secondary"} onClick={() => go(`?equipment=${eq.id}&tree=${t.id}`)}>
                      <GitBranch className="size-4" /> {t.title}
                    </Button>
                  ))}
                </div>
              )}
              {tree && tree.equipment === eq.id && <TreeWalker key={tree.id} tree={tree} />}
              <Card className="p-4">
                <List title="What to monitor" items={eq.monitor} />
              </Card>
              {eq.failure_modes.map((f) => (
                <Card key={f.name} className="space-y-3 p-4">
                  <h3 className="text-sm font-semibold">{f.name}</h3>
                  <div className="grid gap-3 md:grid-cols-2">
                    <List title="Symptoms" items={f.symptoms} />
                    <List title="Likely causes" items={f.causes} />
                    <List title="Checks" items={f.checks} />
                    <List title="Actions" items={f.actions} />
                  </div>
                </Card>
              ))}
              <Card className="space-y-2 p-4">
                <p className="text-xs font-medium uppercase tracking-wide text-muted">Related calculators</p>
                <CalcLinks ids={eq.calculators} />
                <p className="pt-2 text-xs font-medium uppercase tracking-wide text-muted">References</p>
                <ul className="text-xs text-muted">{eq.references.map((r) => <li key={r}>{r}</li>)}</ul>
              </Card>
            </>
          )}
        </div>
      </div>
    </PageContainer>
  );
}

export default function Page() {
  return (
    <Suspense>
      <TroubleshootingView />
    </Suspense>
  );
}
