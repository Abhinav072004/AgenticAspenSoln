"use client";

import { FileSearch, MessagesSquare, Workflow } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

const TABS = [
  { href: "/app/simulation", label: "Assistant", icon: MessagesSquare },
  { href: "/app/simulation/sketch", label: "Sketch to simulation", icon: Workflow },
  { href: "/app/simulation/results", label: "Analyze results", icon: FileSearch },
];

export function SimTabs() {
  const path = usePathname();
  return (
    <nav className="flex h-11 shrink-0 items-center gap-1 overflow-x-auto whitespace-nowrap border-b border-border bg-surface px-3" aria-label="Process simulation">
      {TABS.map(({ href, label, icon: Icon }) => {
        const active = path === href;
        return (
          <Link
            key={href}
            href={href}
            aria-current={active ? "page" : undefined}
            className={`inline-flex h-8 items-center gap-1.5 rounded-lg px-3 text-sm font-medium ${active ? "bg-accent-soft text-accent" : "text-muted hover:bg-surface-2 hover:text-text"}`}
          >
            <Icon className="size-4" /> {label}
          </Link>
        );
      })}
    </nav>
  );
}
