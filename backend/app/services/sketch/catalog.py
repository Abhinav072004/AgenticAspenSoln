"""Component lookup over the agentic_aspen catalog (exact -> synonym -> mixture recipe -> fuzzy).

The catalog (data/catalog.json) is built from agentic_aspen/RAG by scripts/sketch/build_catalog.py. Names are
the HYSYS component names; Aspen Plus databank names are derived with the same rules as agentic_aspen's
vectorless RAG (aspen_databank_name), so both simulators get names from one source.
"""

import json
import re
from dataclasses import dataclass, field
from difflib import get_close_matches
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data" / "catalog.json"

# Same everyday-word synonyms as agentic_aspen/RAG/vectorless_rag.py
SYNONYMS = {
    "steam": "Water",
    "process water": "Water",
    "wash water": "Water",
    "effluent water": "Water",
    "fresh water": "Water",
    "brine": "Water",
    "caustic": "Caustic Solution",
    "caustic soda": "Caustic Solution",
    "crude": "Crude Oil",
    "kerosene": "Jet Fuel",
    "diesel": "Diesel Blend",
    "air": "Air",
}

ASPEN_NAME_OVERRIDES = {
    "H2O": "WATER",
    "CO2": "CARBON-DIOXIDE",
    "CO": "CARBON-MONOXIDE",
    "H2S": "HYDROGEN-SULFIDE",
    "SO2": "SULFUR-DIOXIDE",
    "NH3": "AMMONIA",
    "NACL": "SODIUM-CHLORIDE",
    "NaOH": "SODIUM-HYDROXIDE",
    "Hydrogen": "HYDROGEN",
    "Nitrogen": "NITROGEN",
    "Oxygen": "OXYGEN",
    "Air": "AIR",
}

_NOISE = {"feed", "fresh", "raw", "batch", "stream", "inlet", "outlet", "make-up", "makeup", "product", "recycle"}


def aspen_databank_name(simulator_name: str, aliases: list[str] | tuple[str, ...] = ()) -> str:
    """Best-effort Aspen Plus databank name (mirrors agentic_aspen.RAG.vectorless_rag.aspen_databank_name)."""
    if simulator_name in ASPEN_NAME_OVERRIDES:
        return ASPEN_NAME_OVERRIDES[simulator_name]

    def word_like(name: str) -> bool:
        letters = re.sub(r"[^A-Za-z]", "", name)
        return (
            len(letters) >= 4
            and re.fullmatch(r"[A-Za-z0-9,\-_ ]+", name) is not None
            and not re.fullmatch(r"(?:[A-Z][a-z]?\d*)+", name)
        )

    for candidate in [simulator_name, *aliases]:
        if word_like(candidate):
            name = re.sub(r"[\s_]+", "-", candidate.strip()).upper()
            return re.sub(r"^I-", "ISO", name)
    return simulator_name.upper()


def _norm(text: str) -> str:
    return re.sub(r"[\s_\-]+", " ", str(text).lower()).strip()


@dataclass
class Resolution:
    material: str
    status: str  # "pure" | "mixture" | "unresolved"
    match: str = ""  # catalog entry that matched
    method: str = ""  # exact | synonym | fuzzy
    hysys: list[str] = field(default_factory=list)
    aspen: list[str] = field(default_factory=list)


@lru_cache(maxsize=1)
def _index() -> tuple[dict[str, tuple[str, str, list[str]]], dict[str, dict], list[str]]:
    data = json.loads(DATA.read_text(encoding="utf-8"))
    comps: dict[str, tuple[str, str, list[str]]] = {}
    for name, formula, aliases in data["components"]:
        entry = (name, formula, aliases)
        for key in [name, *aliases]:
            comps.setdefault(_norm(key), entry)
        if formula:
            comps.setdefault(formula.lower(), entry)  # first catalog entry wins for isomers (C4H10 -> n-Butane)
    recipes: dict[str, dict] = {}
    for r in data["recipes"]:
        for key in [r["name"], *r["aliases"]]:
            recipes[_norm(key)] = r
    return comps, recipes, list(comps)


def _pure(name: str, method: str, material: str) -> Resolution:
    comps, _, _ = _index()
    entry = comps.get(_norm(name)) or comps[name.lower()]
    hysys_name, _, aliases = entry
    return Resolution(material, "pure", hysys_name, method, [hysys_name], [aspen_databank_name(hysys_name, aliases)])


def _mixture(recipe: dict, method: str, material: str) -> Resolution:
    comps, _, _ = _index()
    hysys, aspen = [], []
    for name, _frac in recipe["components"]:
        entry = comps.get(_norm(name))
        hysys.append(entry[0] if entry else name)
        aspen.append(aspen_databank_name(entry[0], entry[2]) if entry else aspen_databank_name(name))
    return Resolution(material, "mixture", recipe["name"], method, hysys, aspen)


def resolve(material: str) -> Resolution:
    """Map a material name from the flowsheet (e.g. "Crude oil", "CO2", "fresh water") to catalog components."""
    comps, recipes, keys = _index()
    raw = str(material).strip()[:120]
    q = _norm(raw)
    if not q:
        return Resolution(raw, "unresolved")
    if q in recipes:
        return _mixture(recipes[q], "exact", raw)
    if q in comps:
        return _pure(q, "exact", raw)
    if q in SYNONYMS:
        target = SYNONYMS[q]
        return _mixture(recipes[_norm(target)], "synonym", raw) if _norm(target) in recipes else _pure(target, "synonym", raw)
    stripped = " ".join(w for w in q.split() if w not in _NOISE)
    if stripped and stripped != q:
        inner = resolve(stripped)
        if inner.status != "unresolved":
            inner.material = raw
            return inner
    variants = [k for k in recipes if k.startswith(q + " (")]  # "natural gas" -> "natural gas (sweet)"
    if variants:
        return _mixture(recipes[variants[0]], "partial", raw)
    close = get_close_matches(q, list(recipes), n=1, cutoff=0.88)
    if close:
        return _mixture(recipes[close[0]], "fuzzy", raw)
    close = get_close_matches(q, keys, n=1, cutoff=0.9)
    if close:
        return _pure(close[0], "fuzzy", raw)
    return Resolution(raw, "unresolved")
