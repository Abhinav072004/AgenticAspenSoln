"use client";

import { useCallback, useEffect, useState } from "react";

import { api, ApiError } from "./api";
import type { DocumentItem } from "./types";

/**
 * Lists the user's documents and polls while any are still processing.
 * A failed request keeps the last good list and reports `error` instead of showing an empty library.
 */
export function useDocuments() {
  const [docs, setDocs] = useState<DocumentItem[] | null>(null);
  const [error, setError] = useState("");
  const load = useCallback(
    () =>
      api<DocumentItem[]>("/documents")
        .then((d) => {
          setDocs(d);
          setError("");
        })
        .catch((e) => {
          setDocs((prev) => prev ?? []);
          setError(e instanceof ApiError ? e.message : "Could not load your documents. Retrying…");
        }),
    [],
  );
  useEffect(() => {
    load();
  }, [load]);
  // poll while any document is processing, and retry after a failed load
  useEffect(() => {
    if (!error && !docs?.some((d) => d.status === "processing")) return;
    const t = setTimeout(load, error ? 5000 : 2000);
    return () => clearTimeout(t);
  }, [docs, error, load]);
  return { docs, error, load };
}
