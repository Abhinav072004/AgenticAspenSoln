"use client";

import { memo, type ReactNode } from "react";
import ReactMarkdown from "react-markdown";
import rehypeKatex from "rehype-katex";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";

import type { Source } from "@/lib/types";

const CITE = /\[(S\d+(?:\s*[,;]\s*S?\d+)*)\]/g;

/** Rewrites citation brackets some models emit (【S2】, ［S2］, 〔S2〕) to the canonical [S2]. */
export function normalizeCitations(md: string, markers?: string[]): string {
  const out = md.replace(/[【［〔]\s*(S\d+(?:\s*[,;]\s*S?\d+)*)\s*[】］〕]/g, "[$1]");
  if (!markers?.length) return out;
  // Bare markers ("S4", "**S1, S6**") become [S4] only when they match a retrieved source, never inside [...].
  const valid = new Set(markers);
  return out
    .split(/(\[[^\]\n]*\])/)
    .map((part, i) => (i % 2 ? part : part.replace(/(?<![\w/[])S(\d{1,3})(?![\w/\]])/g, (m, n) => (valid.has(`S${Number(n)}`) ? `[S${Number(n)}]` : m))))
    .join("");
}

/** Normalizes LaTeX delimiters many models emit: \( \) and \[ \]. */
export function normalizeMath(md: string): string {
  return md
    .replace(/\\\[([\s\S]+?)\\\]/g, (_, m) => `\n$$${m}$$\n`)
    .replace(/\\\(([\s\S]+?)\\\)/g, (_, m) => `$${m}$`);
}

function withCitations(children: ReactNode, sources: Source[] | undefined, onCite?: (marker: string) => void): ReactNode {
  if (!sources?.length) return children;
  const valid = new Set(sources.map((s) => s.marker));
  const walk = (node: ReactNode): ReactNode => {
    if (typeof node === "string") {
      const parts: ReactNode[] = [];
      let last = 0;
      for (const m of node.matchAll(CITE)) {
        parts.push(node.slice(last, m.index));
        const markers = m[1].split(/[,;]/).map((s) => "S" + s.trim().replace(/^S/, ""));
        parts.push(
          <span key={`${m.index}`} className="whitespace-nowrap">
            {markers.map((mk) => (
              <button
                key={mk}
                type="button"
                onClick={() => onCite?.(mk)}
                title={valid.has(mk) ? sources.find((s) => s.marker === mk)?.title || mk : "Citation not found in retrieved sources"}
                className={
                  valid.has(mk)
                    ? "mx-0.5 rounded bg-accent-soft px-1 align-super text-[0.68rem] font-semibold text-accent hover:underline"
                    : "mx-0.5 rounded bg-orange-500/15 px-1 align-super text-[0.68rem] font-semibold text-danger line-through"
                }
              >
                {mk}
              </button>
            ))}
          </span>,
        );
        last = (m.index ?? 0) + m[0].length;
      }
      if (!parts.length) return node;
      parts.push(node.slice(last));
      return parts;
    }
    if (Array.isArray(node)) return node.map((n, i) => <span key={i}>{walk(n)}</span>);
    return node;
  };
  return walk(children);
}

export const Markdown = memo(function Markdown({ content, sources, onCite }: { content: string; sources?: Source[]; onCite?: (m: string) => void }) {
  const cite = (children: ReactNode) => withCitations(children, sources, onCite);
  return (
    <div className="prose-aspen">
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[[rehypeKatex, { throwOnError: false, strict: "ignore" }]]}
        components={{
          p: ({ children }) => <p>{cite(children)}</p>,
          li: ({ children }) => <li>{cite(children)}</li>,
          td: ({ children }) => <td>{cite(children)}</td>,
          th: ({ children }) => <th>{cite(children)}</th>,
          strong: ({ children }) => <strong>{cite(children)}</strong>,
          a: ({ href, children }) => (
            <a href={href} target="_blank" rel="noopener noreferrer nofollow">
              {children}
            </a>
          ),
        }}
      >
        {normalizeMath(normalizeCitations(content, sources?.map((s) => s.marker)))}
      </ReactMarkdown>
    </div>
  );
});
