import { ArrowRight, Calculator, Factory, MessageSquareText, Microscope, ShieldCheck, Workflow } from "lucide-react";
import Link from "next/link";

import { ThemeToggle } from "@/components/theme";
import { ButtonLink, Logo } from "@/components/ui";

const MODULES = [
  { icon: MessageSquareText, title: "AI Copilot", text: "Structured engineering answers with governing equations, assumptions, units and limitations. LaTeX, tables and streaming included." },
  { icon: Microscope, title: "Research Intelligence", text: "Upload papers and ask questions across them. Every claim is cited to the paper and page, and missing evidence is stated as not found." },
  { icon: Calculator, title: "Engineering Calculators", text: "Deterministic, unit-aware calculations (LMTD, ε-NTU, Darcy–Weisbach, FUG distillation, CSTR/PFR) with step-by-step solutions." },
  { icon: Workflow, title: "Process Simulation Assistant", text: "Guidance for Aspen Plus, HYSYS and DWSIM: property methods, nonconventional solids, flowsheet setup and convergence troubleshooting." },
  { icon: Factory, title: "Industrial Intelligence", text: "Upload process data to get statistics, trends and anomaly screening. Diagnostic troubleshooting runs in a dedicated copilot mode." },
  { icon: ShieldCheck, title: "Built for accuracy", text: "Calculations never come from the LLM. Uploaded documents stay private to your account and are never used for training." },
];

const FLOW = ["Research", "Understanding", "Calculations", "Process design", "Simulation", "Optimization", "Industry"];

export default function Landing() {
  return (
    <div className="min-h-dvh">
      <header className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
        <Logo />
        <div className="flex items-center gap-1 sm:gap-2">
          <ThemeToggle />
          <Link href="/login" className="rounded-lg px-3 py-2 text-sm font-medium text-muted hover:text-text">
            Log in
          </Link>
          <ButtonLink href="/register" className="h-9">
            Get started
          </ButtonLink>
        </div>
      </header>

      <section className="mx-auto max-w-6xl px-4 pb-16 pt-12 sm:px-6 sm:pt-20">
        <p className="mb-4 inline-flex items-center gap-2 rounded-full border border-border bg-surface px-3 py-1 text-xs font-medium text-muted">
          <span className="size-1.5 rounded-full bg-accent" /> For chemical, petroleum & process engineers
        </p>
        <h1 className="max-w-4xl text-4xl font-semibold leading-tight tracking-tight sm:text-5xl lg:text-6xl">
          The AI intelligence platform for <span className="text-accent">chemical & process industries</span>
        </h1>
        <p className="mt-5 max-w-2xl text-base text-muted sm:text-lg">
          One workspace for literature, engineering knowledge, verified calculations, simulation guidance and plant data, with transparent equations and traceable citations.
        </p>
        <div className="mt-8 flex flex-wrap gap-3">
          <ButtonLink href="/register" className="h-11 px-5">
            Create free account <ArrowRight className="size-4" />
          </ButtonLink>
          <ButtonLink href="/login" variant="secondary" className="h-11 px-5">
            I already have an account
          </ButtonLink>
        </div>
        <div className="mt-12 flex flex-wrap items-center gap-2 text-sm text-muted">
          {FLOW.map((s, i) => (
            <span key={s} className="flex items-center gap-2">
              <span className="rounded-md border border-border bg-surface px-2.5 py-1">{s}</span>
              {i < FLOW.length - 1 && <ArrowRight className="size-3.5" />}
            </span>
          ))}
        </div>
      </section>

      <section className="border-t border-border bg-surface">
        <div className="mx-auto grid max-w-6xl gap-4 px-4 py-14 sm:grid-cols-2 sm:px-6 lg:grid-cols-3">
          {MODULES.map(({ icon: Icon, title, text }) => (
            <div key={title} className="rounded-xl border border-border bg-bg p-5">
              <div className="mb-3 inline-flex size-9 items-center justify-center rounded-lg bg-accent-soft text-accent">
                <Icon className="size-5" />
              </div>
              <h3 className="font-semibold">{title}</h3>
              <p className="mt-1.5 text-sm text-muted">{text}</p>
            </div>
          ))}
        </div>
      </section>

      <footer className="mx-auto flex max-w-6xl flex-col gap-2 px-4 py-8 text-xs text-muted sm:flex-row sm:justify-between sm:px-6">
        <span>© {new Date().getFullYear()} ASPEN.AI</span>
        <span>Engineering outputs support, but do not replace, verification by a qualified engineer. Not affiliated with AspenTech.</span>
      </footer>
    </div>
  );
}
