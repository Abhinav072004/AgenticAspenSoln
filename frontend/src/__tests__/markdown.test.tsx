import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Markdown, normalizeCitations, normalizeMath } from "@/components/markdown";
import type { Source } from "@/lib/types";

const src: Source = { marker: "S1", document_id: "d1", filename: "a.pdf", title: "Gasification paper", page_start: 3, page_end: 3, section: "Results", snippet: "..." };

describe("Markdown", () => {
  it("converts LaTeX paren and bracket delimiters", () => {
    expect(normalizeMath(String.raw`a \(x^2\) b`)).toBe("a $x^2$ b");
    expect(normalizeMath(String.raw`\[E=mc^2\]`)).toContain("$$E=mc^2$$");
  });

  it("renders valid and invalid citation chips", () => {
    render(<Markdown content={"H2 yield rose [S1]. Unsupported [S9]."} sources={[src]} />);
    expect(screen.getByRole("button", { name: "S1" })).toHaveAttribute("title", "Gasification paper");
    expect(screen.getByRole("button", { name: "S9" })).toHaveAttribute("title", "Citation not found in retrieved sources");
  });

  it("renders tables and KaTeX", () => {
    const { container } = render(<Markdown content={"| T | H2 |\n|---|---|\n| 800 | 45 |\n\n$$Q = UA\Delta T$$"} />);
    expect(container.querySelector("table")).not.toBeNull();
    expect(container.querySelector(".katex")).not.toBeNull();
  });
});

describe("normalizeCitations", () => {
  it("rewrites full-width and lenticular citation brackets", () => {
    expect(normalizeCitations("rose to 54 vol%【S2】 and 61 g/kg ［S3, S6］.")).toBe("rose to 54 vol%[S2] and 61 g/kg [S3, S6].");
    expect(normalizeCitations("plain [S1] and 【note】 stay")).toBe("plain [S1] and 【note】 stay");
  });
  it("wraps bare markers only when they match a source, never inside brackets", () => {
    const md = "Only **S4** and S9; see [S1, S2]; | S1, S6 |; S/B = 1; S12";
    expect(normalizeCitations(md, ["S1", "S2", "S4", "S6", "S9"])).toBe("Only **[S4]** and [S9]; see [S1, S2]; | [S1], [S6] |; S/B = 1; S12");
    expect(normalizeCitations("S4 alone")).toBe("S4 alone");
  });
});
