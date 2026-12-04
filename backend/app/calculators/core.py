"""Calculator framework: typed inputs with units (Pint), validation, steps, warnings.

Each calculator is a deterministic Python function. Inputs are converted to the field's
canonical SI unit before the function runs; outputs carry explicit units.
"""

import math
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Any

import pint

ureg = pint.UnitRegistry()
ureg.formatter.default_format = "~P"
Q_ = ureg.Quantity

G = 9.80665  # m/s²
R = 8.314462618  # J/(mol·K)


class CalculationError(ValueError):
    def __init__(self, message: str, field_key: str | None = None) -> None:
        super().__init__(message)
        self.field = field_key


@dataclass(frozen=True)
class InputField:
    key: str
    label: str
    unit: str = ""  # canonical unit used inside the function ("" = dimensionless)
    units: tuple[str, ...] = ()  # selectable units; first is the default shown in the UI
    default: float | str | None = None
    min: float | None = None  # in canonical unit
    max: float | None = None
    exclusive_min: bool = False
    help: str = ""
    kind: str = "number"  # number | select
    options: tuple[tuple[str, str], ...] = ()  # (value, label) for select

    def public(self) -> dict:
        d = asdict(self)
        d["units"] = list(self.units or ((self.unit,) if self.unit else ()))
        d["options"] = [{"value": v, "label": lbl} for v, lbl in self.options]
        return d


@dataclass
class Calc:
    steps: list[dict] = field(default_factory=list)
    outputs: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    charts: list[dict] = field(default_factory=list)

    def step(self, text: str, latex: str = "") -> None:
        self.steps.append({"text": text, "latex": latex})

    def out(self, key: str, label: str, value: float | str, unit: str = "", primary: bool = False) -> None:
        if isinstance(value, float) and not math.isfinite(value):
            raise CalculationError(f"{label} is not finite for these inputs.")
        self.outputs.append({"key": key, "label": label, "value": value, "unit": unit, "primary": primary})

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)

    def chart(self, title: str, x_label: str, y_label: str, series: list[dict], *, square: bool = False) -> None:
        """series: [{"name": str, "kind": "line" | "step" | "points" | "reference", "points": [[x, y], ...]}]"""
        self.charts.append({"title": title, "x_label": x_label, "y_label": y_label, "series": series, "square": square})


@dataclass(frozen=True)
class Calculator:
    id: str
    name: str
    category: str
    description: str
    inputs: tuple[InputField, ...]
    equations: tuple[str, ...]
    assumptions: tuple[str, ...]
    fn: Callable[[dict[str, Any], Calc], None]
    level: str = "educational"  # educational | screening
    references: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()

    def public(self, full: bool = True) -> dict:
        d = {
            "id": self.id,
            "name": self.name,
            "category": self.category,
            "description": self.description,
            "level": self.level,
            "tags": list(self.tags),
        }
        if full:
            d |= {
                "inputs": [f.public() for f in self.inputs],
                "equations": list(self.equations),
                "assumptions": list(self.assumptions),
                "references": list(self.references),
            }
        return d


def fmt(x: float, sig: int = 5) -> str:
    if x == 0 or not math.isfinite(x):
        return str(x)
    mag = abs(x)
    if 1e-3 <= mag < 1e6:
        return f"{x:.{max(0, sig - 1 - int(math.floor(math.log10(mag))))}f}".rstrip("0").rstrip(".")
    return f"{x:.{sig - 1}e}"


def convert_inputs(calc: Calculator, raw: dict[str, Any]) -> dict[str, Any]:
    values: dict[str, Any] = {}
    for f in calc.inputs:
        item = raw.get(f.key)
        if f.kind == "select":
            v = item.get("value") if isinstance(item, dict) else item
            v = f.default if v in (None, "") else v
            allowed = {o[0] for o in f.options}
            if v not in allowed:
                raise CalculationError(f"{f.label}: choose one of {sorted(allowed)}.", f.key)
            values[f.key] = v
            continue
        if isinstance(item, dict):
            value, unit = item.get("value"), item.get("unit") or f.unit
        else:
            value, unit = item, f.unit
        if value is None or value == "":
            if f.default is None:
                raise CalculationError(f"{f.label} is required.", f.key)
            value, unit = f.default, (f.units[0] if f.units else f.unit)
        try:
            value = float(value)
        except (TypeError, ValueError):
            raise CalculationError(f"{f.label} must be a number.", f.key) from None
        if not math.isfinite(value):
            raise CalculationError(f"{f.label} must be finite.", f.key)
        allowed_units = f.units or ((f.unit,) if f.unit else ("",))
        if unit not in allowed_units:
            raise CalculationError(f"{f.label}: unit '{unit}' is not supported. Use one of {list(allowed_units)}.", f.key)
        if f.unit:
            try:
                si = Q_(value, unit).to(f.unit).magnitude
            except pint.errors.PintError as exc:
                raise CalculationError(f"{f.label}: cannot convert {unit} to {f.unit}.", f.key) from exc
        else:
            si = value
        if f.unit == "K" and si <= 0:
            raise CalculationError(f"{f.label} must be above absolute zero.", f.key)
        if f.min is not None and (si <= f.min if f.exclusive_min else si < f.min):
            op = ">" if f.exclusive_min else "≥"
            raise CalculationError(f"{f.label} must be {op} {fmt(f.min)} {f.unit}.".strip(), f.key)
        if f.max is not None and si > f.max:
            raise CalculationError(f"{f.label} must be ≤ {fmt(f.max)} {f.unit}.".strip(), f.key)
        values[f.key] = float(si)
    return values


def run(calc: Calculator, raw: dict[str, Any]) -> dict:
    values = convert_inputs(calc, raw)
    c = Calc()
    calc.fn(values, c)
    return {
        "calculator_id": calc.id,
        "inputs_si": values,
        "outputs": c.outputs,
        "steps": c.steps,
        "warnings": c.warnings,
        "charts": c.charts,
        "equations": list(calc.equations),
        "assumptions": list(calc.assumptions),
        "level": calc.level,
    }
