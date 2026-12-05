import { expect, test } from "vitest";
import { readdirSync, readFileSync, statSync } from "node:fs";
import path from "node:path";

// An effect written as `useEffect(() => expr, deps)` returns expr's value, and React calls a returned value as the
// cleanup. Browser APIs that now return Promises (scrollIntoView) then crash the page ("u is not a function").
function files(dir: string): string[] {
  return readdirSync(dir).flatMap((f) => {
    const p = path.join(dir, f);
    return statSync(p).isDirectory() ? files(p) : /\.tsx?$/.test(f) && !p.includes("__tests__") ? [p] : [];
  });
}

test("effects use block bodies, never concise expression bodies", () => {
  const offenders = files(path.resolve(__dirname, "..")).filter((f) => /useEffect\(\(\)\s*=>\s*[^{\s]/.test(readFileSync(f, "utf8")));
  expect(offenders).toEqual([]);
});
