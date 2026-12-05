"""Simulation-results analysis (Process Simulation, Phase 3). Deterministic; nothing is stored.

Inputs
- Stream table exported from Aspen Plus / Aspen HYSYS / DWSIM as CSV or XLSX: one row per property,
  one column per stream (an optional units column after the labels), with optional "From" / "To" rows.
- Aspen Plus text report (.rep): run messages (errors / warnings), block list, convergence lines and the
  stream section (best effort: report layouts vary between versions, so results are labeled experimental).

Outputs: normalized streams (°C, bar, kg/h, kmol/h), overall and per-block mass balances,
and consistency checks (vapor fraction range, composition sums, negative flows, component vs total flow).
"""

import io
import math
import re
from dataclasses import dataclass, field

import pandas as pd
import pint

from app.calculators.core import Q_
from app.calculators.units import UNIT_CATEGORIES as _UNITS  # noqa: F401  (registers lbmol)

MAX_STREAMS = 500
NONE_MARKERS = {"", "----", "---", "--", "-", "none", "nan", "missing", "<empty>", "(none)"}


class ReportError(ValueError):
    pass


@dataclass
class Stream:
    name: str
    source: str | None = None  # block the stream comes from (None = feed)
    dest: str | None = None  # block it goes to (None = product)
    temperature_c: float | None = None
    pressure_bar: float | None = None
    vapor_fraction: float | None = None
    mass_flow_kgh: float | None = None
    mole_flow_kmolh: float | None = None
    components: dict[str, float] = field(default_factory=dict)
    component_basis: str = ""  # mass_flow | mole_flow | mass_frac | mole_frac
    notes: list[str] = field(default_factory=list)

    def public(self) -> dict:
        return {k: getattr(self, k) for k in ("name", "source", "dest", "temperature_c", "pressure_bar", "vapor_fraction", "mass_flow_kgh", "mole_flow_kmolh", "components", "component_basis", "notes")}


# --------------------------------------------------------------------------- units


def _unit_str(u: str) -> str:
    u = (u or "").strip().strip("[]()").replace("°", "deg").replace(" ", "")
    u = re.sub(r"(?i)^deg?c$|^c$", "degC", u)
    u = re.sub(r"(?i)^deg?f$|^f$", "degF", u)
    u = re.sub(r"(?i)^k$", "K", u)
    u = re.sub(r"(?i)hr\b", "hour", u)
    u = re.sub(r"(?i)/h$", "/hour", u)
    u = re.sub(r"(?i)^psia$", "psi", u)
    u = re.sub(r"(?i)^kpa$", "kPa", u)
    u = re.sub(r"(?i)^mpa$", "MPa", u)
    u = re.sub(r"(?i)^bara?$", "bar", u)
    u = re.sub(r"(?i)^atm$", "atm", u)
    u = re.sub(r"(?i)kmol", "kmol", u)
    u = re.sub(r"(?i)lbmol", "lbmol", u)
    u = re.sub(r"(?i)^kg/", "kg/", u)
    u = re.sub(r"(?i)tonne|metric_ton|\bt/", "tonne/", u)
    return u


def _convert(value: float | None, unit: str, target: str) -> tuple[float | None, str]:
    """Returns (converted value, note). Unknown or missing units keep the value and add a note."""
    if value is None:
        return None, ""
    raw = (unit or "").strip()
    if re.search(r"(?i)g$|gauge|barg|psig", raw):
        return value, f"gauge pressure '{raw}' kept as reported"
    u = _unit_str(raw)
    if not u:
        return value, f"no unit given; assumed {target}"
    try:
        return float(Q_(value, u).to(target).magnitude), ""
    except (pint.errors.PintError, ValueError, AttributeError):
        return value, f"unit '{raw}' not recognized; value kept as reported"


def _num(x) -> float | None:
    if x is None:
        return None
    if isinstance(x, int | float) and not isinstance(x, bool):
        return float(x) if math.isfinite(float(x)) else None
    s = str(x).strip().replace(",", "")
    if s.lower() in NONE_MARKERS:
        return None
    try:
        v = float(s.replace("D", "E").replace("d", "e"))  # Fortran-style exponents in .rep files
    except ValueError:
        return None
    return v if math.isfinite(v) else None


def _endpoint(x) -> str | None:
    s = str(x).strip() if x is not None else ""
    return None if s.lower() in NONE_MARKERS else s


# --------------------------------------------------------------------------- label classification

PROPS = [
    ("source", re.compile(r"^(from|source|from\s*:)\b", re.I)),
    ("dest", re.compile(r"^(to|destination|to\s*:)\b", re.I)),
    ("vapor_fraction", re.compile(r"^(vapou?r\s*frac(tion)?|vfrac|vf|vapou?r\s*phase\s*frac)", re.I)),
    ("temperature", re.compile(r"^(temp(erature)?)\b", re.I)),
    ("pressure", re.compile(r"^(pres(sure)?)\b", re.I)),
    ("mass_flow", re.compile(r"^(total\s+)?mass\s*flow(\s*rate)?\b(?!s)", re.I)),
    ("mole_flow", re.compile(r"^(total\s+)?(mole|molar)\s*flow(\s*rate)?\b(?!s)", re.I)),
]
SECTIONS = [
    ("mass_frac", re.compile(r"mass\s*frac", re.I)),
    ("mole_frac", re.compile(r"(mole|molar)\s*frac", re.I)),
    ("mass_flow", re.compile(r"(component\s*)?mass\s*flows?", re.I)),
    ("mole_flow", re.compile(r"(component\s*)?(mole|molar)\s*flows?", re.I)),
]
LABEL_UNIT = re.compile(r"^(.*?)\s*[\[(]([^\])]+)[\])]\s*$")


def _split_label(label: str) -> tuple[str, str]:
    m = LABEL_UNIT.match(label.strip())
    return (m.group(1).strip(), m.group(2).strip()) if m else (label.strip(), "")


def _assign(st: Stream, prop: str, value: float | None, unit: str) -> None:
    if prop == "temperature":
        st.temperature_c, note = _convert(value, unit, "degC")
    elif prop == "pressure":
        st.pressure_bar, note = _convert(value, unit, "bar")
    elif prop == "vapor_fraction":
        st.vapor_fraction, note = value, ""
    elif prop == "mass_flow":
        st.mass_flow_kgh, note = _convert(value, unit, "kg/hour")
    elif prop == "mole_flow":
        st.mole_flow_kmolh, note = _convert(value, unit, "kmol/hour")
    else:
        return
    if note and value is not None:
        st.notes.append(f"{prop.replace('_', ' ')}: {note}")


# --------------------------------------------------------------------------- stream tables (CSV / XLSX)


def parse_stream_table(data: bytes, filename: str) -> list[Stream]:
    name = filename.lower()
    try:
        if name.endswith(".csv"):
            grid = pd.read_csv(io.BytesIO(data), header=None, dtype=object, keep_default_na=False)
        elif name.endswith((".xlsx", ".xlsm")):
            grid = pd.read_excel(io.BytesIO(data), header=None, dtype=object, engine="openpyxl").fillna("")
        else:
            raise ReportError("Upload a stream table (.csv / .xlsx) or an Aspen Plus report (.rep / .txt).")
    except ReportError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise ReportError("The file could not be read as a table.") from exc
    rows = [[str(c).strip() for c in r] for r in grid.values.tolist()]
    rows = [r for r in rows if any(r)]
    if len(rows) < 2:
        raise ReportError("The table needs a header row with stream names and at least one property row.")

    header = rows[0]
    body = rows[1:]
    # A units column sits between labels and data when most of its cells are non-numeric and short.
    col1 = [r[1] for r in body if len(r) > 1 and r[1]]
    has_units = bool(col1) and sum(_num(x) is None for x in col1) / len(col1) > 0.6 and all(len(x) <= 16 for x in col1)
    first = 2 if has_units else 1
    names = [h or f"Stream {i}" for i, h in enumerate(header[first:], 1)]
    while names and not header[first + len(names) - 1]:
        names.pop()
    if not names:
        raise ReportError("No stream names were found in the first row.")
    if len(names) > MAX_STREAMS:
        raise ReportError(f"More than {MAX_STREAMS} streams.")
    streams = [Stream(n) for n in names]

    section = ""
    section_unit = ""
    for r in body:
        label_raw = r[0]
        unit = r[1] if has_units and len(r) > 1 else ""
        label, unit_in_label = _split_label(label_raw)
        unit = unit or unit_in_label
        cells = (r[first : first + len(names)] + [""] * len(names))[: len(names)]
        values = [_num(c) for c in cells]
        prop = next((p for p, rx in PROPS if rx.match(label)), None)
        if prop in ("source", "dest"):
            for st, c in zip(streams, cells, strict=True):
                setattr(st, prop, _endpoint(c))
            continue
        if all(v is None for v in values):
            sec = next((s for s, rx in SECTIONS if rx.search(label)), None)
            if sec:
                section, section_unit = sec, unit
            continue
        if prop:
            if prop in ("mass_flow", "mole_flow") and re.search(r"(?i)flows\b", label):
                prop = None  # a section title that happens to carry values is not a total
            else:
                for st, v in zip(streams, values, strict=True):
                    _assign(st, prop, v, unit)
                continue
        if section and label:
            for st, v in zip(streams, values, strict=True):
                if v is not None:
                    comp_v = v
                    if section in ("mass_flow", "mole_flow") and (unit or section_unit):
                        target = "kg/hour" if section == "mass_flow" else "kmol/hour"
                        comp_v, _ = _convert(v, unit or section_unit, target)
                    st.components[label] = comp_v
                    st.component_basis = section
    return streams


# --------------------------------------------------------------------------- Aspen Plus .rep

MSG = re.compile(r"^\s*\*+\s*(SEVERE ERROR|ERROR|WARNING)\b(.*)$", re.I)
BLOCK = re.compile(r"BLOCK:\s+(\S+)\s+MODEL:\s+(\S+)", re.I)
STREAM_ID = re.compile(r"^\s*STREAM ID\s+(.+)$", re.I)


def parse_rep(text: str) -> tuple[list[Stream], list[dict], list[dict], list[str]]:
    lines = text.splitlines()
    messages: list[dict] = []
    blocks: dict[str, str] = {}
    convergence: list[str] = []
    current_block = ""
    i = 0
    while i < len(lines):
        line = lines[i]
        b = BLOCK.search(line)
        if b:
            current_block = b.group(1)
            blocks.setdefault(b.group(1), b.group(2).upper())
        m = MSG.match(line)
        if m:
            body = [m.group(2).strip()] if m.group(2).strip() else []
            j = i + 1
            while j < len(lines) and lines[j].strip() and not MSG.match(lines[j]) and len(body) < 8:
                body.append(lines[j].strip())
                j += 1
            messages.append({"level": "error" if "ERROR" in m.group(1).upper() else "warning", "severity": m.group(1).upper(), "block": current_block, "text": " ".join(body)[:600]})
        if re.search(r"CONVERG", line, re.I) and re.search(r"NOT\s+CONVERGED|FAILED|CONVERGED", line, re.I):
            convergence.append(line.strip()[:200])
        i += 1

    streams: dict[str, Stream] = {}
    for idx, line in enumerate(lines):
        sid = STREAM_ID.match(line)
        if not sid:
            continue
        ids = sid.group(1).split()
        group = [streams.setdefault(n, Stream(n)) for n in ids]
        n = len(ids)
        section, section_unit, pending_total = "", "", False
        for row in lines[idx + 1 : idx + 400]:
            if STREAM_ID.match(row) or re.match(r"^\s*(BLOCK:|PROBLEM STATUS|U-O-S BLOCK SECTION)", row, re.I):
                break
            if not row.strip():
                pending_total = False
                continue
            tokens = row.split()
            if len(tokens) <= n:
                head = row.strip().rstrip(":").upper()
                if head.startswith("COMPONENTS"):
                    section, section_unit = "mole_flow", row.split(":", 1)[1].strip() if ":" in row else "KMOL/HR"
                    section = "mass_flow" if section_unit.upper().startswith(("KG", "LB", "TONNE")) else "mole_flow"
                elif head.startswith("MOLE-FRAC") or head.startswith("MOLE FRAC"):
                    section, section_unit = "mole_frac", ""
                elif head.startswith("MASS-FRAC") or head.startswith("MASS FRAC"):
                    section, section_unit = "mass_frac", ""
                elif head.startswith("TOTAL FLOW"):
                    pending_total, section = True, ""
                elif head.startswith(("STATE VARIABLES", "ENTHALPY", "ENTROPY", "DENSITY", "SUBSTREAM", "PHASE", "AVG MW")):
                    section, pending_total = "", False
                continue
            label_tokens, vals = tokens[:-n], tokens[-n:]
            label = " ".join(label_tokens).rstrip(":").strip()
            up = label.upper()
            if up in ("FROM", "TO"):
                for st, v in zip(group, vals, strict=True):
                    setattr(st, "source" if up == "FROM" else "dest", _endpoint(v))
                continue
            values = [_num(v) for v in vals]
            if all(v is None for v in values):
                continue
            if pending_total:
                unit = label
                if re.match(r"(?i)^(KG|LB|TONNE)", unit) and not re.search(r"(?i)/(L|CUM|CUFT|MIN)\b", unit) and "/" in unit:
                    for st, v in zip(group, values, strict=True):
                        _assign(st, "mass_flow", v, unit)
                elif re.match(r"(?i)^(KMOL|MOL|LBMOL)", unit):
                    for st, v in zip(group, values, strict=True):
                        _assign(st, "mole_flow", v, unit)
                continue
            if re.match(r"(?i)^TEMP\b", up):
                for st, v in zip(group, values, strict=True):
                    _assign(st, "temperature", v, label.split(None, 1)[1] if " " in label else "")
                continue
            if re.match(r"(?i)^PRES\b", up):
                for st, v in zip(group, values, strict=True):
                    _assign(st, "pressure", v, label.split(None, 1)[1] if " " in label else "")
                continue
            if re.match(r"(?i)^VFRAC\b", up):
                for st, v in zip(group, values, strict=True):
                    st.vapor_fraction = v
                continue
            if section and label and len(label_tokens) == 1:
                for st, v in zip(group, values, strict=True):
                    if v is not None:
                        cv = v
                        if section in ("mass_flow", "mole_flow"):
                            cv, _ = _convert(v, section_unit, "kg/hour" if section == "mass_flow" else "kmol/hour")
                        st.components[label] = cv
                        st.component_basis = section
    return list(streams.values()), [{"name": k, "model": v} for k, v in blocks.items()], messages, convergence


# --------------------------------------------------------------------------- balances & checks


def balances(streams: list[Stream]) -> dict:
    with_mass = [s for s in streams if s.mass_flow_kgh is not None]
    out: dict = {"basis": "mass flow (kg/h)", "overall": None, "blocks": []}
    if not with_mass:
        out["note"] = "No total mass flows were found, so mass balances could not be computed."
        return out
    if all(s.source is None and s.dest is None for s in streams):
        out["note"] = "No From/To rows were found, so feeds, products and blocks are unknown."
        return out
    feeds = [s for s in with_mass if s.source is None and s.dest is not None]
    products = [s for s in with_mass if s.dest is None and s.source is not None]
    fin, fout = sum(s.mass_flow_kgh for s in feeds), sum(s.mass_flow_kgh for s in products)
    out["overall"] = {"in": fin, "out": fout, "imbalance": fin - fout, "relative": (fin - fout) / max(fin, fout) if max(fin, fout) > 0 else 0.0, "feeds": [s.name for s in feeds], "products": [s.name for s in products]}
    names = sorted({x for s in streams for x in (s.source, s.dest) if x})
    for b in names:
        ins = [s for s in streams if s.dest == b]
        outs = [s for s in streams if s.source == b]
        if any(s.mass_flow_kgh is None for s in ins + outs):
            out["blocks"].append({"block": b, "in": None, "out": None, "relative": None, "note": "a connected stream has no mass flow"})
            continue
        i_, o_ = sum(s.mass_flow_kgh for s in ins), sum(s.mass_flow_kgh for s in outs)
        out["blocks"].append({"block": b, "in": i_, "out": o_, "relative": (i_ - o_) / max(i_, o_) if max(i_, o_) > 0 else 0.0, "inlets": [s.name for s in ins], "outlets": [s.name for s in outs]})
    return out


def checks(streams: list[Stream], bal: dict) -> list[dict]:
    found: list[dict] = []

    def add(level: str, msg: str, where: str = "") -> None:
        found.append({"level": level, "message": msg, "where": where})

    for s in streams:
        if s.vapor_fraction is not None and not -1e-6 <= s.vapor_fraction <= 1 + 1e-6:
            add("error", f"Vapor fraction {s.vapor_fraction:g} is outside 0–1.", s.name)
        for label, v in (("mass flow", s.mass_flow_kgh), ("mole flow", s.mole_flow_kmolh)):
            if v is not None and v < -1e-9:
                add("error", f"Negative {label} ({v:g}).", s.name)
        if s.temperature_c is not None and s.temperature_c < -273.15:
            add("error", f"Temperature {s.temperature_c:g} °C is below absolute zero (check units).", s.name)
        if s.pressure_bar is not None and s.pressure_bar <= 0:
            add("error", f"Non-positive pressure ({s.pressure_bar:g} bar).", s.name)
        if s.components and s.component_basis in ("mass_frac", "mole_frac"):
            tot = sum(s.components.values())
            if tot > 0 and abs(tot - 1) > 0.005:
                add("warning", f"{s.component_basis.replace('_', ' ')}s sum to {tot:.4f}, not 1.", s.name)
        if s.components and s.component_basis in ("mass_flow", "mole_flow"):
            total = s.mass_flow_kgh if s.component_basis == "mass_flow" else s.mole_flow_kmolh
            tot = sum(s.components.values())
            if total and abs(tot - total) / max(abs(total), 1e-12) > 0.005:
                add("warning", f"Component {s.component_basis.replace('_', ' ')}s sum to {tot:.6g}, but the total is {total:.6g}.", s.name)
        for n in s.notes:
            add("info", n, s.name)
    ov = bal.get("overall")
    if ov and abs(ov["relative"]) > 0.001:
        add("error" if abs(ov["relative"]) > 0.01 else "warning", f"Overall mass balance closes to {ov['relative'] * 100:.3f}% (feeds {ov['in']:.6g} kg/h, products {ov['out']:.6g} kg/h).", "flowsheet")
    for b in bal.get("blocks", []):
        if b.get("relative") is not None and abs(b["relative"]) > 0.001:
            add("error" if abs(b["relative"]) > 0.01 else "warning", f"Mass balance around the block closes to {b['relative'] * 100:.3f}%: check recycle convergence, purge streams or solid substreams not in the table.", b["block"])
    return found


def summarize(result: dict) -> str:
    """Compact text for the Simulation Assistant (parsed facts only, never the raw file)."""
    lines = [f"Simulation results from {result['filename']} ({result['source']}): {len(result['streams'])} streams, {len(result['blocks'])} blocks."]
    for m in result["messages"][:10]:
        lines.append(f"- {m['severity']}{' in ' + m['block'] if m['block'] else ''}: {m['text'][:200]}")
    for c in result["checks"]:
        if c["level"] in ("error", "warning"):
            lines.append(f"- Check ({c['level']}) {c['where']}: {c['message']}")
    ov = result["balance"].get("overall")
    if ov:
        lines.append(f"- Overall mass balance: in {ov['in']:.6g} kg/h, out {ov['out']:.6g} kg/h ({ov['relative'] * 100:.3f}%).")
    return "\n".join(lines)[:3000]


def analyze_report(data: bytes, filename: str) -> dict:
    name = filename.lower()
    blocks: list[dict] = []
    messages: list[dict] = []
    convergence: list[str] = []
    if name.endswith((".rep", ".txt")):
        text = data.decode("utf-8", errors="replace") if b"\x00" not in data[:4096] else ""
        if not text.strip():
            raise ReportError("The report file is empty or not a text report.")
        streams, blocks, messages, convergence = parse_rep(text)
        source = "aspen_plus_rep"
    else:
        streams = parse_stream_table(data, filename)
        source = "stream_table"
        blocks = [{"name": b, "model": ""} for b in sorted({x for s in streams for x in (s.source, s.dest) if x})]
    if not streams and not messages and not blocks:
        raise ReportError("No streams, blocks or run messages were recognized in this file.")
    bal = balances(streams)
    result = {
        "filename": filename,
        "source": source,
        "streams": [s.public() for s in streams],
        "blocks": blocks,
        "messages": messages,
        "convergence": convergence,
        "balance": bal,
        "checks": [],
    }
    result["checks"] = checks(streams, bal)
    result["summary"] = summarize(result)
    return result
