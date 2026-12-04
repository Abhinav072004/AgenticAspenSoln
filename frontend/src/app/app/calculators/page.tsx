"use client";

import { ArrowLeftRight, Calculator, Search } from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import { PageContainer } from "@/components/app-shell";
import { Badge, Card, Input, PageHeader, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import type { CalculatorSummary } from "@/lib/types";

export default function CalculatorsPage() {
  const [calcs, setCalcs] = useState<CalculatorSummary[] | null>(null);
  const [q, setQ] = useState("");
  useEffect(() => {
    api<{ calculators: CalculatorSummary[] }>("/calculators").then((r) => setCalcs(r.calculators));
  }, []);

  const groups = useMemo(() => {
    const needle = q.toLowerCase();
    const filtered = (calcs ?? []).filter((c) => !needle || [c.name, c.description, c.category, ...c.tags].join(" ").toLowerCase().includes(needle));
    return filtered.reduce<Record<string, CalculatorSummary[]>>((acc, c) => ((acc[c.category] ??= []).push(c), acc), {});
  }, [calcs, q]);

  return (
    <PageContainer>
      <PageHeader
        icon={<Calculator className="size-6 text-accent" />}
        title="Engineering Calculators"
        description="Deterministic, unit-aware calculations with equations, step-by-step solutions, assumptions and warnings. Results never come from the LLM."
        actions={
          <Link href="/app/calculators/units" className="inline-flex h-10 items-center gap-2 rounded-lg border border-border bg-surface px-4 text-sm font-medium hover:bg-surface-2">
            <ArrowLeftRight className="size-4" /> Unit converter
          </Link>
        }
      />
      <div className="relative mb-2 max-w-md">
        <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted" />
        <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search calculators (e.g. heat exchanger, reactor)" className="pl-9" aria-label="Search calculators" />
      </div>
      {calcs && <p className="mb-6 text-xs text-muted">{calcs.length} calculators</p>}
      {!calcs ? (
        <Spinner />
      ) : (
        <div className="space-y-8">
          {Object.entries(groups).map(([cat, items]) => (
            <section key={cat}>
              <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-muted">{cat}</h2>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {items.map((c) => (
                  <Link key={c.id} href={`/app/calculators/${c.id}`}>
                    <Card className="h-full p-4 transition-colors hover:border-accent">
                      <div className="flex items-start justify-between gap-2">
                        <h3 className="font-medium">{c.name}</h3>
                        {c.level === "screening" && <Badge tone="warning">Screening</Badge>}
                      </div>
                      <p className="mt-1 text-sm text-muted">{c.description}</p>
                    </Card>
                  </Link>
                ))}
              </div>
            </section>
          ))}
          {Object.keys(groups).length === 0 && <p className="text-sm text-muted">No calculators match “{q}”.</p>}
        </div>
      )}
    </PageContainer>
  );
}
