"use client";

import { useCallback, useEffect, useState } from "react";

import { api } from "./api";
import type { DocumentItem } from "./types";

/** Lists the user's documents and polls while any are still processing. */
export function useDocuments() {
  const [docs, setDocs] = useState<DocumentItem[] | null>(null);
  const load = useCallback(() => api<DocumentItem[]>("/documents").then(setDocs).catch(() => setDocs([])), []);
  useEffect(() => {
    load();
  }, [load]);
  // poll while any document is processing
  useEffect(() => {
    if (!docs?.some((d) => d.status === "processing")) return;
    const t = setTimeout(load, 2000);
    return () => clearTimeout(t);
  }, [docs, load]);
  return { docs, load };
}

