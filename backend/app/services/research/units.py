"""Deterministic unit normalization for extracted literature values (Pint, never the LLM).

Each field kind has one canonical display unit. Values whose unit cannot be parsed or has the wrong
dimension are kept as reported and flagged ``normalized=False`` — they are never silently converted.
Normal cubic metres (Nm³) are treated as m³ at normal conditions; the note records that.
"""

import re
from dataclasses import dataclass

import pint

from app.calculators.core import ureg

CANONICAL: dict[str, str] = {
    "temperature": "°C",
    "pressure": "bar",
    "percent": "%",
    "ratio": "–",
    "mass_yield": "g/kg",
    "volume_yield": "Nm³/kg",
    "energy_per_volume": "MJ/Nm³",
    "mass_concentration": "g/Nm³",
    "molar_energy": "kJ/mol",
    "inverse_time": "h⁻¹",
    "time": "h",
    "text": "",
}

# Pint target for each kind (Nm³ is mapped to m³ before parsing).
_PINT_TARGET = {
    "temperature": "degC",
    "pressure": "bar",
    "mass_yield": "g/kg",
    "volume_yield": "m**3/kg",
    "energy_per_volume": "MJ/m**3",
    "mass_concentration": "g/m**3",
    "molar_energy": "kJ/mol",
    "inverse_time": "1/hour",
    "time": "hour",
}

_PERCENT_BASIS = re.compile(r"^(vol|v/v|mol|wt|w/w|mass|v|%)?\s*%?\s*(vol|v/v|mol|wt|w/w|mass|db|daf|dry)?\.?$", re.I)
_BASIS_WORDS = re.compile(
    r"\b(biomass|fuel|feed(stock)?|coal|daf|db|dry( basis)?|wet|dry gas|of (biomass|fuel|feed)|sample|catalyst|gas)\b", re.I
)


@dataclass
class Normalized:
    value: float | None
    value_max: float | None
    unit: str
    normalized: bool
    note: str = ""


def _clean_unit(raw: str) -> tuple[str, str]:
    """Returns (pint-parsable unit string, basis note)."""
    u = (raw or "").strip()
    note = ""
    basis = _BASIS_WORDS.findall(u)
    if basis:
        note = "per " + " ".join(b[0] if isinstance(b, tuple) else b for b in basis).strip()
        u = _BASIS_WORDS.sub("", u)
    u = u.replace("−", "-").replace("–", "-").replace("·", " ").replace("⋅", " ")
    u = u.replace("³", "**3").replace("²", "**2").replace("⁻¹", "**-1").replace("µ", "u").replace("μ", "u")
    u = re.sub(r"\bN\s*m(?=\s*(?:\*\*|\^)?\s*-?\s*3)", "m", u)  # Nm3, Nm-3, Nm^3 -> m...
    u = re.sub(r"\bm\^?3\b", "m**3", u)
    u = re.sub(r"[°º˚]\s*C\b|\bdeg\s*C\b|\boC\b", "degC", u)
    u = re.sub(r"^\s*C\s*$", "degC", u)
    u = re.sub(r"[°º˚]\s*F\b", "degF", u)
    u = re.sub(r"\bhr\b|\bh\b", "hour", u)
    # "g kg-1" / "h-1" / "MJ m-3" style exponents
    u = re.sub(r"([A-Za-z]+)\s*\^?\s*-\s*1\b", r"/\1", u)
    u = re.sub(r"([A-Za-z]+(?:\*\*3)?)\s*\^?\s*-\s*3\b", r"/\1**3", u)
    u = re.sub(r"\s*/\s*", "/", u).strip()
    if u.startswith("/"):
        u = "1" + u
    u = re.sub(r"\s+/", "/", u)
    u = re.sub(r"(\w)\s+/", r"\1/", u)
    u = re.sub(r"(?<=[\w*])\s+(?=[A-Za-z/])", " ", u)
    return u.strip(" ()[],;"), note


def _percent(value: float | None, value_max: float | None, raw_unit: str) -> Normalized:
    u = (raw_unit or "").strip().lower().replace(" ", "").replace(".", "")
    if u in ("", "-", "fraction", "frac") and value is not None and value <= 1 and (value_max is None or value_max <= 1):
        return Normalized(value * 100, value_max * 100 if value_max is not None else None, "%", True, "converted from fraction")
    m = _PERCENT_BASIS.match(u)
    if "%" in u or (m and u):
        basis = next((b for b in (m.group(1), m.group(2)) if b and b != "%"), "") if m else ""
        basis = {"v/v": "vol", "v": "vol", "w/w": "wt", "mass": "wt"}.get((basis or "").lower(), (basis or "").lower())
        unit = f"{basis}%" if basis in ("vol", "mol", "wt") else "%"
        note = "" if basis in ("vol", "mol", "wt", "") else f"basis: {basis}"
        return Normalized(value, value_max, unit, True, note)
    return Normalized(value, value_max, raw_unit, False, "unrecognized percent unit")


def normalize(kind: str, value: float | None, value_max: float | None, raw_unit: str) -> Normalized:
    """Converts a reported value (or range) to the canonical unit for ``kind``."""
    if kind == "text" or value is None:
        return Normalized(value, value_max, raw_unit or "", value is None or kind == "text")
    if kind == "percent":
        return _percent(value, value_max, raw_unit)
    if kind == "ratio":
        u = (raw_unit or "").strip().lower()
        ok = u in ("", "-", "–", "kg/kg", "g/g", "mol/mol", "wt/wt", "w/w", "dimensionless", "ratio") or "/" in u and len(u) <= 12
        return Normalized(value, value_max, "–", ok, "" if ok else f"reported as {raw_unit}")
    target = _PINT_TARGET.get(kind)
    if not target:
        return Normalized(value, value_max, raw_unit, False, "unknown kind")
    unit, note = _clean_unit(raw_unit)
    if kind == "temperature" and not unit:
        return Normalized(value, value_max, raw_unit, False, "missing unit")
    try:
        q = ureg.Quantity(value, unit) if unit else ureg.Quantity(value)
        out = q.to(target).magnitude
        out_max = ureg.Quantity(value_max, unit).to(target).magnitude if value_max is not None else None
    except (pint.errors.PintError, ValueError, TypeError, AttributeError, AssertionError):
        return Normalized(value, value_max, raw_unit, False, "unit not convertible")
    label = CANONICAL[kind]
    if "Nm³" in label and not re.search(r"N\s*m", raw_unit or ""):
        label = label.replace("Nm³", "m³")  # reported per m³ (conditions not stated), not per normal m³
    return Normalized(_round(out), _round(out_max) if out_max is not None else None, label, True, note)


def _round(x: float) -> float:
    if x == 0:
        return 0.0
    from math import floor, log10

    return round(x, max(0, 6 - int(floor(log10(abs(x)))) - 1))
