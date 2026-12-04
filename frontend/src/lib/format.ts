export function formatNumber(v: number | string | null | undefined, sig = 5): string {
  if (v === null || v === undefined) return "—";
  if (typeof v === "string") return v;
  if (!Number.isFinite(v)) return String(v);
  if (v === 0) return "0";
  const mag = Math.abs(v);
  if (mag >= 1e6 || mag < 1e-3) return v.toExponential(sig - 1).replace(/\.?0+e/, "e");
  return Number(v.toPrecision(sig)).toLocaleString("en-US", { maximumFractionDigits: 10 });
}

export function timeAgo(iso: string): string {
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  if (s < 86400 * 7) return `${Math.floor(s / 86400)}d ago`;
  return new Date(iso).toLocaleDateString();
}

export function fileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export const MODE_LABEL: Record<string, string> = {
  general: "Engineering",
  research: "Research",
  review: "Literature review",
  agent: "AI Agent",
  simulation: "Simulation",
  troubleshooting: "Troubleshooting",
};

/** Display labels for pint unit strings. */
export function unitLabel(u: string): string {
  const map: Record<string, string> = {
    degC: "°C", degF: "°F", "kg/m^3": "kg/m³", "g/cm^3": "g/cm³", "lb/ft^3": "lb/ft³", "Pa*s": "Pa·s", "mPa*s": "mPa·s",
    "m^3/h": "m³/h", "m^3/s": "m³/s", "gallon/minute": "gpm", "kJ/(kg*K)": "kJ/(kg·K)", "J/(kg*K)": "J/(kg·K)",
    "W/(m^2*K)": "W/(m²·K)", "kW/(m^2*K)": "kW/(m²·K)", "m^2*K/W": "m²·K/W", "W/(m*K)": "W/(m·K)", "m^2": "m²",
    "ft^2": "ft²", "m^2/s": "m²/s", "cm^2/s": "cm²/s", "mol/m^3": "mol/m³", "kmol/m^3": "kmol/m³", "1/s": "s⁻¹",
    "1/min": "min⁻¹", "1/h": "h⁻¹", inch: "in",
  };
  if (map[u]) return map[u];
  return u
    .replace(/\^2/g, "²")
    .replace(/\^3/g, "³")
    .replace(/\*/g, "·")
    .replace(/degR/g, "°R")
    .replace(/degF/g, "°F")
    .replace(/degC/g, "°C")
    .replace(/inch_Hg/g, "inHg")
    .replace(/oil_barrel/g, "bbl")
    .replace(/ton_of_refrigeration/g, "TR")
    .replace(/imperial_gallon/g, "imp gal")
    .replace(/_/g, " ");
}
