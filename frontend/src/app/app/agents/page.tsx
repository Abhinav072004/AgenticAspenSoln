import { Bot, CheckCircle2, CircleDashed } from "lucide-react";
import Link from "next/link";

import { PageContainer } from "@/components/app-shell";
import { Badge, Card, PageHeader } from "@/components/ui";

export const metadata = { title: "AI Agents" };

const AGENTS: { name: string; role: string; status: "available" | "planned"; via?: { href: string; label: string } }[] = [
  { name: "Research Agent", role: "Retrieves evidence from your papers with page-level citations.", status: "available", via: { href: "/app/research", label: "Research Intelligence" } },
  { name: "Engineering Calculation Agent", role: "Deterministic, unit-checked calculations with step-by-step solutions.", status: "available", via: { href: "/app/calculators", label: "Calculators" } },
  { name: "Process Simulation Agent", role: "Flowsheet, property-method and convergence guidance for Aspen Plus, HYSYS and DWSIM.", status: "available", via: { href: "/app/simulation", label: "Simulation Assistant" } },
  { name: "Data Analysis Agent", role: "Statistics, trends and anomaly screening on process data.", status: "available", via: { href: "/app/industrial", label: "Industrial Intelligence" } },
  { name: "Industrial Troubleshooting Agent", role: "Structured diagnosis: symptoms, ranked causes, checks, actions.", status: "available", via: { href: "/app/copilot?mode=troubleshooting", label: "Copilot · Troubleshooting" } },
  { name: "Literature Review Agent", role: "Multi-paper comparison tables and review drafts with traceable citations.", status: "planned" },
  { name: "Thermodynamics Agent", role: "EOS/activity-model selection and VLE calculations.", status: "planned" },
  { name: "Optimization Agent", role: "Parameter optimization over validated models and simulation results.", status: "planned" },
  { name: "Technical Report Agent", role: "Assembles results, calculations and citations into a report.", status: "planned" },
];

export default function AgentsPage() {
  return (
    <PageContainer>
      <PageHeader
        icon={<Bot className="size-6 text-accent" />}
        title="AI Agents"
        description="Specialized capabilities that a tool-calling orchestrator will coordinate in a future release. Today each capability runs as its own module."
      />
      <Card className="mb-6 p-4 text-sm">
        <p className="font-medium">How orchestration will work (Phase 5)</p>
        <p className="mt-1 text-muted">
          A single orchestrator decides when to retrieve documents, when to call a deterministic calculator or analytics tool, and when to ask you for missing data.
          Separate autonomous agents are added only where they measurably improve results. Example: <em>optimize biomass gasification for hydrogen</em> runs
          Research (evidence) → Engineering (equations, constraints) → Simulation (workflow) → Data (analysis) → Optimization → Report.
        </p>
      </Card>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {AGENTS.map((a) => (
          <Card key={a.name} className="flex flex-col p-4">
            <div className="flex items-start justify-between gap-2">
              <h3 className="font-medium">{a.name}</h3>
              {a.status === "available" ? (
                <Badge tone="success"><CheckCircle2 className="size-3" /> Available as module</Badge>
              ) : (
                <Badge><CircleDashed className="size-3" /> Planned</Badge>
              )}
            </div>
            <p className="mt-1 flex-1 text-sm text-muted">{a.role}</p>
            {a.via && (
              <Link href={a.via.href} className="mt-3 text-sm font-medium text-accent hover:underline">
                Open {a.via.label} →
              </Link>
            )}
          </Card>
        ))}
      </div>
    </PageContainer>
  );
}
