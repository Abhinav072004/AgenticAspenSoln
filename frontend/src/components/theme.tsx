"use client";

import { Moon, Sun } from "lucide-react";
import { useEffect, useState } from "react";

/** Inline script that applies the saved theme before paint (no flash). */
export const themeScript = `(function(){try{var t=localStorage.getItem('aspen-theme');var d=t?t==='dark':window.matchMedia('(prefers-color-scheme: dark)').matches;if(d)document.documentElement.classList.add('dark');}catch(e){}})();`;

export function ThemeToggle({ className = "" }: { className?: string }) {
  const [dark, setDark] = useState(false);
  useEffect(() => {
    setDark(document.documentElement.classList.contains("dark"));
  }, []);
  const toggle = () => {
    const next = !dark;
    setDark(next);
    document.documentElement.classList.toggle("dark", next);
    try {
      localStorage.setItem("aspen-theme", next ? "dark" : "light");
    } catch {}
  };
  return (
    <button onClick={toggle} aria-label="Toggle theme" className={`inline-flex size-9 items-center justify-center rounded-lg text-muted hover:bg-surface-2 hover:text-text ${className}`}>
      {dark ? <Sun className="size-4" /> : <Moon className="size-4" />}
    </button>
  );
}
