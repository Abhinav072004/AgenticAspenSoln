"use client";

import clsx from "clsx";
import {
  Bot,
  Calculator,
  Factory,
  FileText,
  FolderKanban,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquareText,
  Microscope,
  Settings,
  ShieldCheck,
  Workflow,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { useAuth } from "./auth";
import { ThemeToggle } from "./theme";
import { Logo } from "./ui";

export const NAV = [
  { href: "/app", label: "Dashboard", icon: LayoutDashboard },
  { href: "/app/copilot", label: "AI Copilot", icon: MessageSquareText },
  { href: "/app/research", label: "Research Intelligence", icon: Microscope },
  { href: "/app/calculators", label: "Engineering Calculators", icon: Calculator },
  { href: "/app/simulation", label: "Process Simulation", icon: Workflow },
  { href: "/app/industrial", label: "Industrial Intelligence", icon: Factory },
  { href: "/app/agents", label: "AI Agents", icon: Bot },
  { href: "/app/projects", label: "My Projects", icon: FolderKanban },
  { href: "/app/documents", label: "My Documents", icon: FileText },
  { href: "/app/history", label: "History", icon: History },
  { href: "/app/settings", label: "Settings", icon: Settings },
];

const ADMIN_NAV = { href: "/app/admin", label: "Admin", icon: ShieldCheck };

function isActive(pathname: string, href: string) {
  return href === "/app" ? pathname === "/app" : pathname === href || pathname.startsWith(href + "/");
}

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname();
  const { user, logout } = useAuth();
  return (
    <div className="flex h-full flex-col">
      <div className="flex h-14 items-center px-4">
        <Link href="/app" onClick={onNavigate}>
          <Logo />
        </Link>
      </div>
      <nav className="flex-1 space-y-0.5 overflow-y-auto px-2 py-2" aria-label="Main">
        {[...NAV, ...(user?.is_admin ? [ADMIN_NAV] : [])].map(({ href, label, icon: Icon }) => (
          <Link
            key={href}
            href={href}
            onClick={onNavigate}
            className={clsx(
              "flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm transition-colors",
              isActive(pathname, href) ? "bg-accent-soft font-medium text-accent" : "text-muted hover:bg-surface-2 hover:text-text",
            )}
          >
            <Icon className="size-4 shrink-0" />
            {label}
          </Link>
        ))}
      </nav>
      <div className="border-t border-border p-3">
        <div className="flex items-center gap-2">
          <div className="flex size-8 shrink-0 items-center justify-center rounded-full bg-accent-soft text-sm font-semibold text-accent">
            {(user?.full_name || user?.email || "?").slice(0, 1).toUpperCase()}
          </div>
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium">{user?.full_name || "Engineer"}</p>
            <p className="truncate text-xs text-muted">{user?.email}</p>
          </div>
          <ThemeToggle />
          <button onClick={logout} aria-label="Log out" className="inline-flex size-9 items-center justify-center rounded-lg text-muted hover:bg-surface-2 hover:text-text">
            <LogOut className="size-4" />
          </button>
        </div>
      </div>
    </div>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const pathname = usePathname();
  useEffect(() => {
    setOpen(false);
  }, [pathname]);
  const current = NAV.find((n) => isActive(pathname, n.href));

  return (
    <div className="flex h-dvh overflow-hidden print:block print:h-auto print:overflow-visible">
      <aside className="hidden w-64 shrink-0 border-r border-border bg-surface lg:block print:hidden">
        <Sidebar />
      </aside>

      {open && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true">
          <div className="absolute inset-0 bg-black/40" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-72 max-w-[85vw] border-r border-border bg-surface shadow-xl">
            <button onClick={() => setOpen(false)} aria-label="Close menu" className="absolute right-2 top-3 inline-flex size-9 items-center justify-center rounded-lg text-muted hover:bg-surface-2">
              <X className="size-5" />
            </button>
            <Sidebar onNavigate={() => setOpen(false)} />
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center gap-2 border-b border-border bg-surface px-3 lg:hidden print:hidden">
          <button onClick={() => setOpen(true)} aria-label="Open menu" className="inline-flex size-9 items-center justify-center rounded-lg hover:bg-surface-2">
            <Menu className="size-5" />
          </button>
          <span className="truncate text-sm font-medium">{current?.label ?? "ASPEN.AI"}</span>
          <div className="ml-auto">
            <ThemeToggle />
          </div>
        </header>
        <main className="min-h-0 flex-1 overflow-y-auto print:overflow-visible">{children}</main>
      </div>
    </div>
  );
}

export function PageContainer({ children, wide = false }: { children: ReactNode; wide?: boolean }) {
  return <div className={clsx("mx-auto w-full px-4 py-6 sm:px-6 lg:py-8", wide ? "max-w-7xl" : "max-w-6xl")}>{children}</div>;
}
