"use client";

import { Activity, BarChart3, GitBranch, Wrench } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

const TABS = [
  { href: "/app/industrial", label: "Data analysis", icon: BarChart3 },
  { href: "/app/industrial/monitoring", label: "Multivariate monitoring", icon: Activity },
  { href: "/app/industrial/maintenance", label: "Predictive maintenance", icon: Wrench },
  { href: "/app/industrial/troubleshooting", label: "Equipment & troubleshooting", icon: GitBranch },
];

export function IndustrialTabs() {
  const path = usePathname();
  return (
    <nav className="-mx-1 mb-6 flex gap-1 overflow-x-auto px-1 pb-1" aria-label="Industrial Intelligence">
      {TABS.map(({ href, label, icon: Icon }) => {
        const active = path === href;
        return (
          <Link
            key={href}
            href={href}
            aria-current={active ? "page" : undefined}
            className={`inline-flex h-9 shrink-0 items-center gap-1.5 rounded-lg px-3 text-sm font-medium ${active ? "bg-accent-soft text-accent" : "text-muted hover:bg-surface-2 hover:text-text"}`}
          >
            <Icon className="size-4" /> {label}
          </Link>
        );
      })}
    </nav>
  );
}

/** Fetches the synthetic labeled demo dataset as a File (for trying the tools without plant data). */
export async function demoFile(kind: "monitoring" | "maintenance" = "monitoring"): Promise<File> {
  const res = await fetch(`/api/industrial/demo-dataset?kind=${kind}`, { credentials: "same-origin" });
  if (!res.ok) throw new Error("Could not load the demo dataset");
  const name = kind === "maintenance" ? "synthetic_demo_pump_vibration.csv" : "synthetic_demo_hx_loop.csv";
  return new File([await res.blob()], name, { type: "text/csv" });
}
