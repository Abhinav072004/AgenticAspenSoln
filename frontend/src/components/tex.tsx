"use client";

import katex from "katex";
import { useMemo } from "react";

export function Tex({ math, block = false, className }: { math: string; block?: boolean; className?: string }) {
  const html = useMemo(() => katex.renderToString(math, { displayMode: block, throwOnError: false, strict: "ignore", output: "html" }), [math, block]);
  return <span className={className} style={block ? { display: "block", overflowX: "auto", overflowY: "hidden" } : undefined} dangerouslySetInnerHTML={{ __html: html }} />;
}
