"use client";

import { ArrowLeft, ArrowLeftRight } from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import { PageContainer } from "@/components/app-shell";
import { Alert, Button, Card, Input, Label, PageHeader, Select, Spinner } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { formatNumber, unitLabel } from "@/lib/format";

interface Category {
  name: string;
  units: string[];
}

interface Conversion {
  value: number;
  from_unit: string;
  to_unit: string;
  factor: number | null;
}

export default function UnitConverterPage() {
  const [cats, setCats] = useState<Category[] | null>(null);
  const [cat, setCat] = useState("Pressure");
  const [value, setValue] = useState("1");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [result, setResult] = useState<Conversion | null>(null);
  const [all, setAll] = useState<Record<string, number>>({});
  const [error, setError] = useState("");

  useEffect(() => {
    api<{ categories: Category[] }>("/units").then((r) => {
      setCats(r.categories);
      const c = r.categories.find((x) => x.name === "Pressure") ?? r.categories[0];
      setFrom(c.units[0]);
      setTo(c.units[1] ?? c.units[0]);
    });
  }, []);

  const units = useMemo(() => cats?.find((c) => c.name === cat)?.units ?? [], [cats, cat]);

  useEffect(() => {
    if (!from || !to || value.trim() === "" || !Number.isFinite(Number(value))) {
      setResult(null);
      return;
    }
    const v = Number(value);
    const t = setTimeout(async () => {
      try {
        setResult(await api<Conversion>("/units/convert", { method: "POST", json: { value: v, from_unit: from, to_unit: to } }));
        const rows = await Promise.all(
          units.map((u) => api<Conversion>("/units/convert", { method: "POST", json: { value: v, from_unit: from, to_unit: u } }).then((r) => [u, r.value] as const)),
        );
        setAll(Object.fromEntries(rows));
        setError("");
      } catch (e) {
        setError(e instanceof ApiError ? e.message : "Conversion failed");
      }
    }, 250);
    return () => clearTimeout(t);
  }, [value, from, to, units]);

  function pickCategory(name: string) {
    const c = cats?.find((x) => x.name === name);
    if (!c) return;
    setCat(name);
    setFrom(c.units[0]);
    setTo(c.units[1] ?? c.units[0]);
    setAll({});
  }

  return (
    <PageContainer>
      <Link href="/app/calculators" className="mb-4 inline-flex items-center gap-1 text-sm text-muted hover:text-text">
        <ArrowLeft className="size-4" /> All calculators
      </Link>
      <PageHeader icon={<ArrowLeftRight className="size-6 text-accent" />} title="Unit Converter" description="Engineering units converted with Pint, including offset temperature scales. Only units with matching dimensions can be converted." />
      {!cats ? (
        <Spinner />
      ) : (
        <div className="grid gap-6 lg:grid-cols-5">
          <Card className="space-y-4 p-4 lg:col-span-2">
            <div>
              <Label htmlFor="cat">Quantity</Label>
              <Select id="cat" value={cat} onChange={(e) => pickCategory(e.target.value)}>
                {cats.map((c) => (
                  <option key={c.name} value={c.name}>
                    {c.name}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="val">Value</Label>
              <Input id="val" inputMode="decimal" value={value} onChange={(e) => setValue(e.target.value)} />
            </div>
            <div className="flex items-end gap-2">
              <div className="flex-1">
                <Label htmlFor="from">From</Label>
                <Select id="from" value={from} onChange={(e) => setFrom(e.target.value)}>
                  {units.map((u) => (
                    <option key={u} value={u}>
                      {unitLabel(u)}
                    </option>
                  ))}
                </Select>
              </div>
              <Button variant="secondary" aria-label="Swap units" onClick={() => { setFrom(to); setTo(from); }}>
                <ArrowLeftRight className="size-4" />
              </Button>
              <div className="flex-1">
                <Label htmlFor="to">To</Label>
                <Select id="to" value={to} onChange={(e) => setTo(e.target.value)}>
                  {units.map((u) => (
                    <option key={u} value={u}>
                      {unitLabel(u)}
                    </option>
                  ))}
                </Select>
              </div>
            </div>
            {error && <Alert tone="error">{error}</Alert>}
            {result && (
              <div className="rounded-xl bg-accent-soft p-4">
                <p className="text-2xl font-semibold tabular-nums">
                  {formatNumber(result.value, 8)} <span className="text-base font-normal text-muted">{unitLabel(result.to_unit)}</span>
                </p>
                <p className="mt-1 text-xs text-muted">
                  {result.factor !== null ? `1 ${unitLabel(result.from_unit)} = ${formatNumber(result.factor, 10)} ${unitLabel(result.to_unit)}` : "Offset scale: no single conversion factor."}
                </p>
              </div>
            )}
          </Card>
          <Card className="p-4 lg:col-span-3">
            <h2 className="mb-2 text-sm font-semibold">
              {value || "—"} {unitLabel(from)} in all {cat.toLowerCase()} units
            </h2>
            <table className="w-full text-sm">
              <tbody>
                {units.map((u) => (
                  <tr key={u} className="border-b border-border last:border-0">
                    <td className="py-1.5 pr-3 text-muted">{unitLabel(u)}</td>
                    <td className="py-1.5 text-right font-medium tabular-nums">{all[u] !== undefined ? formatNumber(all[u], 8) : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        </div>
      )}
    </PageContainer>
  );
}
