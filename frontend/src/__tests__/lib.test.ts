import { describe, expect, it } from "vitest";

import { parseSSE } from "@/lib/api";
import { fileSize, formatNumber, unitLabel } from "@/lib/format";

describe("parseSSE", () => {
  it("parses complete events and keeps the partial remainder", () => {
    const buf = 'event: sources\ndata: {"sources":[],"documents_attached":0}\n\nevent: delta\ndata: {"text":"Hel"}\n\nevent: delta\ndata: {"te';
    const { events, rest } = parseSSE(buf);
    expect(events.map((e) => e.event)).toEqual(["sources", "delta"]);
    expect(events[1].data).toEqual({ text: "Hel" });
    expect(rest).toBe('event: delta\ndata: {"te');
  });
  it("handles CRLF and skips malformed JSON", () => {
    const { events } = parseSSE('event: delta\r\ndata: {"text":"a"}\r\n\r\nevent: delta\r\ndata: {oops\r\n\r\n');
    expect(events).toHaveLength(1);
  });
});

describe("format", () => {
  it("formats engineering numbers with significant figures", () => {
    expect(formatNumber(69.52119)).toBe("69.521");
    expect(formatNumber(49800.399)).toBe("49,800");
    expect(formatNumber(1.234e-5)).toBe("1.234e-5");
    expect(formatNumber(0)).toBe("0");
    expect(formatNumber("turbulent")).toBe("turbulent");
    expect(formatNumber(null)).toBe("—");
  });
  it("labels units and sizes", () => {
    expect(unitLabel("degC")).toBe("°C");
    expect(unitLabel("W/(m^2*K)")).toBe("W/(m²·K)");
    expect(fileSize(2_500_000)).toBe("2.4 MB");
  });
});
