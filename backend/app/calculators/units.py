"""Unit converter: categories of common chemical-engineering units, converted with Pint."""

import math

import pint

from .core import Q_, CalculationError, ureg

if "lbmol" not in ureg:
    ureg.define("lbmol = 453.59237 * mol = lb_mol")  # pound-mole (exact)

UNIT_CATEGORIES: dict[str, tuple[str, ...]] = {
    "Temperature": ("degC", "K", "degF", "degR"),
    "Pressure": ("bar", "kPa", "Pa", "MPa", "atm", "psi", "mmHg", "torr", "inch_Hg"),
    "Length": ("m", "mm", "cm", "km", "inch", "ft", "yard", "mile"),
    "Area": ("m^2", "cm^2", "mm^2", "ft^2", "inch^2", "hectare", "acre"),
    "Volume": ("m^3", "L", "mL", "ft^3", "gallon", "imperial_gallon", "oil_barrel"),
    "Mass": ("kg", "g", "tonne", "lb", "ton"),
    "Volumetric flow": ("m^3/h", "m^3/s", "L/min", "L/s", "gallon/minute", "ft^3/min", "oil_barrel/day"),
    "Mass flow": ("kg/s", "kg/h", "tonne/h", "tonne/day", "lb/h"),
    "Molar flow": ("mol/s", "kmol/h", "lbmol/h"),
    "Energy": ("J", "kJ", "MJ", "kWh", "cal", "kcal", "Btu", "therm"),
    "Power / heat duty": ("W", "kW", "MW", "hp", "Btu/h", "kcal/h", "ton_of_refrigeration"),
    "Density": ("kg/m^3", "g/cm^3", "lb/ft^3", "lb/gallon"),
    "Dynamic viscosity": ("Pa*s", "mPa*s", "cP", "P", "lb/(ft*s)"),
    "Kinematic viscosity": ("m^2/s", "cSt", "St", "ft^2/s"),
    "Thermal conductivity": ("W/(m*K)", "Btu/(h*ft*degR)", "kcal/(h*m*K)"),
    "Heat-transfer coefficient": ("W/(m^2*K)", "kW/(m^2*K)", "Btu/(h*ft^2*degR)", "kcal/(h*m^2*K)"),
    "Specific heat": ("J/(kg*K)", "kJ/(kg*K)", "Btu/(lb*degR)", "cal/(g*K)"),
    "Specific enthalpy": ("J/kg", "kJ/kg", "Btu/lb", "kcal/kg"),
    "Molar energy": ("J/mol", "kJ/mol", "kcal/mol", "Btu/lbmol"),
    "Heat flux": ("W/m^2", "kW/m^2", "Btu/(h*ft^2)"),
    "Fouling resistance": ("m^2*K/W", "h*ft^2*degR/Btu"),
}

ALLOWED = {u for units in UNIT_CATEGORIES.values() for u in units}


def convert(value: float, from_unit: str, to_unit: str) -> dict:
    if from_unit not in ALLOWED or to_unit not in ALLOWED:
        raise CalculationError("Unknown unit: choose units from the list.")
    if not math.isfinite(value):
        raise CalculationError("Value must be finite.")
    try:
        q = Q_(value, from_unit)
        out = q.to(to_unit)
    except pint.errors.DimensionalityError as exc:
        raise CalculationError(f"Cannot convert {from_unit} to {to_unit}: different dimensions.") from exc
    except pint.errors.PintError as exc:
        raise CalculationError(f"Conversion failed: {exc}") from exc
    # Plain temperatures have an offset, so there is no single multiplication factor.
    factor = None if from_unit in UNIT_CATEGORIES["Temperature"] else float(f"{Q_(1, from_unit).to(to_unit).magnitude:.12g}")
    return {"value": float(f"{out.magnitude:.12g}"), "from_unit": from_unit, "to_unit": to_unit, "factor": factor}
