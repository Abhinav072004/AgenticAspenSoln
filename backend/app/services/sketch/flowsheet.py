"""Flowsheet model, deterministic checks/normalization, and script generation for Aspen HYSYS / Aspen Plus.

The LLM only perceives (image -> description -> flowsheet JSON). Everything after that is deterministic: ids are
sanitized, unit kinds are restricted to the template's tables, multi-inlet single-inlet units get a mixer and
multi-outlet single-outlet units get a splitter, and every value written into the script goes through repr(),
so text read from an image can never become code.

The script fills the agentic_aspen templates (data/*_template.py.txt, copied unchanged from
agentic_aspen/instructions) with the same helper calls the Instantiation and Configuration agents emit.
"""

import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from .catalog import Resolution, resolve

DATA = Path(__file__).resolve().parent / "data"

KINDS = [
    "mixer", "tee", "pump", "compressor", "expander", "valve", "heater", "cooler", "heat_exchanger",
    "separator", "three_phase_separator", "tank", "conversion_reactor", "cstr", "pfr", "gibbs_reactor",
    "equilibrium_reactor", "component_splitter", "distillation_column", "absorber",
]
SINGLE_INLET = {"pump", "compressor", "expander", "valve", "heater", "cooler", "tee"}
SINGLE_OUTLET = {"pump", "compressor", "expander", "valve", "heater", "cooler", "mixer"}
CONNECT_POINTS = {"overhead", "bottom", "side", "unknown"}
# Values the model uses for "no unit" (the battery limit).
OUTSIDE = {"outside", "external", "battery limit", "battery_limit", "boundary", "environment", "atmosphere", "feed", "product", "none", "null", "n/a", "-"}

# Property packages as HYSYS names; Aspen Plus method names alongside.
PROPERTY_PACKAGES = {
    "Peng-Robinson": "PENG-ROB",
    "SRK": "RK-SOAVE",
    "NRTL": "NRTL",
    "UNIQUAC": "UNIQUAC",
    "ASME Steam": "STEAM-TA",
}
SIMULATORS = {"hysys": "Aspen HYSYS", "aspenplus": "Aspen Plus"}
MAX_UNITS, MAX_STREAMS, MAX_MATERIALS = 60, 150, 30


class Unit(BaseModel):
    id: str = Field(max_length=60)
    name: str = Field("", max_length=120)
    kind: str = Field("", max_length=40)


class Stream(BaseModel):
    id: str = Field(max_length=60)
    name: str = Field("", max_length=120)
    from_unit: str = Field("", max_length=60)
    to_unit: str = Field("", max_length=60)
    connect_point: str = Field("unknown", max_length=20)


class Flowsheet(BaseModel):
    case_name: str = Field("Sketch_case", max_length=80)
    property_package: str = Field("Peng-Robinson", max_length=40)
    property_package_reason: str = Field("", max_length=400)
    materials: list[str] = Field(default_factory=list, max_length=MAX_MATERIALS)
    units: list[Unit] = Field(default_factory=list, max_length=MAX_UNITS)
    feed_streams: list[Stream] = Field(default_factory=list, max_length=MAX_STREAMS)
    intermediate_streams: list[Stream] = Field(default_factory=list, max_length=MAX_STREAMS)
    product_streams: list[Stream] = Field(default_factory=list, max_length=MAX_STREAMS)


class Warning_(BaseModel):
    level: Literal["info", "warning", "error"]
    message: str


def _clean_id(raw: str, fallback: str) -> str:
    s = re.sub(r"[^A-Za-z0-9_\-]+", "_", str(raw or "").strip()).strip("_")[:40]
    return s or fallback


def _unique(base: str, used: set[str]) -> str:
    out, n = base, 2
    while out in used:
        out = f"{base}_{n}"
        n += 1
    used.add(out)
    return out


def normalize(fs: Flowsheet) -> tuple[Flowsheet, list[Warning_]]:
    """Sanitize ids and kinds, check references, and insert mixers/splitters where a template unit cannot take
    several inlets/outlets. Returns a new flowsheet plus the findings to show the engineer."""
    warns: list[Warning_] = []
    fs = fs.model_copy(deep=True)
    pp = next((k for k in PROPERTY_PACKAGES if k.lower() == fs.property_package.strip().lower()), None)
    if pp is None:
        warns.append(Warning_(level="warning", message=f"Property package '{fs.property_package}' is not one of {', '.join(PROPERTY_PACKAGES)}; using Peng-Robinson."))
        pp = "Peng-Robinson"
    fs.property_package = pp
    fs.case_name = _clean_id(fs.case_name, "Sketch_case")

    used_units: set[str] = set()
    rename: dict[str, str] = {}
    for i, u in enumerate(fs.units):
        new = _unique(_clean_id(u.id, f"U{i + 1}"), used_units)
        if u.id in rename:
            warns.append(Warning_(level="warning", message=f"Unit id {u.id} is used twice; the second one is renamed {new} and has no connections."))
        rename.setdefault(u.id, new)  # references go to the first unit with that id
        u.id = new
        kind = re.sub(r"[\s\-]+", "_", u.kind.strip().lower())
        if kind not in KINDS:
            warns.append(Warning_(level="error", message=f"Unit {u.id} ({u.name or 'unnamed'}) has kind '{u.kind or '?'}', which the templates do not support. It is commented out in the script; set its kind to one of the supported kinds and regenerate."))
            kind = "other"
        u.kind = kind
    ids = {u.id for u in fs.units}

    used_streams: set[str] = set()
    feeds, inters, products = [], [], []
    for group, label in ((fs.feed_streams, "feed"), (fs.intermediate_streams, "intermediate"), (fs.product_streams, "product")):
        for i, s in enumerate(group):
            s.id = _unique(_clean_id(s.id, f"{label[0].upper()}{i + 1}"), used_streams)
            s.connect_point = s.connect_point.strip().lower() if s.connect_point.strip().lower() in CONNECT_POINTS else "unknown"
            if label == "feed":
                s.from_unit = ""
            if label == "product":
                s.to_unit = ""
            for end in ("from_unit", "to_unit"):
                raw = getattr(s, end).strip()
                if raw.lower() in OUTSIDE:
                    raw = ""
                ref = rename.get(raw, _clean_id(raw, "")) if raw else ""
                if ref and ref not in ids:
                    warns.append(Warning_(level="error", message=f"Stream {s.id} refers to unknown unit '{raw}'; that connection is left out."))
                    ref = ""
                setattr(s, end, ref)
            # Classify by what the stream actually connects.
            if s.from_unit and s.to_unit:
                inters.append(s)
            elif s.to_unit:
                feeds.append(s)
            elif s.from_unit:
                products.append(s)
            else:
                warns.append(Warning_(level="warning", message=f"Stream {s.id} ({s.name or 'unnamed'}) is not connected to any unit; it is left out."))
    fs.feed_streams, fs.intermediate_streams, fs.product_streams = feeds, inters, products

    streams = fs.feed_streams + fs.intermediate_streams + fs.product_streams

    # A mixer in front of units that take one inlet.
    for u in list(fs.units):
        inlets = [s for s in streams if s.to_unit == u.id]
        if u.kind in SINGLE_INLET and len(inlets) > 1:
            mixer = _unique(_clean_id(f"MIX_{u.id}", "MIX"), used_units)
            fs.units.insert(fs.units.index(u), Unit(id=mixer, name=f"Mixer before {u.id}", kind="mixer"))
            for s in inlets:
                s.to_unit = mixer
            link = Stream(id=_unique(f"S_{mixer}", used_streams), name=f"Mixed feed to {u.id}", from_unit=mixer, to_unit=u.id)
            fs.intermediate_streams.append(link)
            streams.append(link)
            warns.append(Warning_(level="info", message=f"{u.id} ({u.kind}) takes one inlet but {len(inlets)} streams enter it; added mixer {mixer}."))
    # A splitter after units that have one outlet.
    for u in list(fs.units):
        outlets = [s for s in streams if s.from_unit == u.id]
        if u.kind in SINGLE_OUTLET and len(outlets) > 1:
            tee = _unique(_clean_id(f"TEE_{u.id}", "TEE"), used_units)
            fs.units.insert(fs.units.index(u) + 1, Unit(id=tee, name=f"Splitter after {u.id}", kind="tee"))
            for s in outlets:
                s.from_unit = tee
            link = Stream(id=_unique(f"S_{tee}", used_streams), name=f"Outlet of {u.id}", from_unit=u.id, to_unit=tee)
            fs.intermediate_streams.append(link)
            streams.append(link)
            warns.append(Warning_(level="info", message=f"{u.id} ({u.kind}) has one outlet but {len(outlets)} streams leave it; added splitter {tee}."))

    kind_of = {u.id: u.kind for u in fs.units}
    for u in fs.units:
        n_in = sum(1 for s in streams if s.to_unit == u.id)
        n_out = sum(1 for s in streams if s.from_unit == u.id)
        if n_in == 0:
            warns.append(Warning_(level="warning", message=f"{u.id} has no inlet stream."))
        if n_out == 0:
            warns.append(Warning_(level="warning", message=f"{u.id} has no outlet stream."))
        if kind_of[u.id] == "heat_exchanger" and n_in != 2:
            warns.append(Warning_(level="warning", message=f"Heat exchanger {u.id} has {n_in} inlet(s); a two-stream exchanger needs a hot and a cold inlet."))
    if not fs.units:
        warns.append(Warning_(level="error", message="No unit operations were found."))
    if not fs.feed_streams:
        warns.append(Warning_(level="warning", message="No feed streams were found."))
    return fs, warns


def resolve_materials(fs: Flowsheet) -> tuple[list[Resolution], list[Warning_]]:
    out, warns, seen = [], [], set()
    for m in fs.materials:
        key = m.strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        r = resolve(m)
        out.append(r)
        if r.status == "unresolved":
            warns.append(Warning_(level="warning", message=f"Material '{m}' was not found in the component catalog; add it to the component list by hand."))
        elif r.method in ("fuzzy", "partial"):
            warns.append(Warning_(level="info", message=f"Material '{m}' was matched approximately to '{r.match}'; check it."))
    if not out:
        warns.append(Warning_(level="warning", message="No materials were identified; the component list is empty."))
    return out, warns


def _replace_between(text: str, start: str, end: str, body: str) -> str:
    i, j = text.index(start), text.index(end)
    return text[:i] + body + text[j:]


def generate_script(fs: Flowsheet, resolutions: list[Resolution], simulator: str) -> str:
    """Fill the simulator template. fs must already be normalized."""
    if simulator not in SIMULATORS:
        raise ValueError(f"simulator must be one of {sorted(SIMULATORS)}")
    tpl = (DATA / f"{simulator}_template.py.txt").read_text(encoding="utf-8")
    comps: list[str] = []
    for r in resolutions:
        for name in (r.hysys if simulator == "hysys" else r.aspen):
            if name not in comps:
                comps.append(name)
    unresolved = [r.material for r in resolutions if r.status == "unresolved"]

    header = (
        f"# Generated by ASPEN.AI sketch-to-simulation for {SIMULATORS[simulator]}.\n"
        "# Review before running: unit kinds, connections and components come from an AI reading of a sketch.\n"
        "# Requires a licensed simulator with COM automation enabled (Windows, pywin32).\n"
    )
    tpl = header + tpl
    tpl = tpl.replace('case_name = "FILL_CASE_NAME"  # Basis Agent must fill', f"case_name = {fs.case_name!r}")
    if simulator == "hysys":
        tpl = tpl.replace('fluidpkg.PropertyPackageName = "FILL_PROPERTY_PACKAGE"  # Basis Agent must fill', f"fluidpkg.PropertyPackageName = {fs.property_package!r}")
        comp_end = "for comp in components:\n    fluidpkg.Components.Add(comp)"
    else:
        tpl = tpl.replace('property_method = "FILL_PROPERTY_PACKAGE"  # Basis Agent must fill', f"property_method = {PROPERTY_PACKAGES[fs.property_package]!r}")
        comp_end = "for comp in components:\n    add_component(comp)"
    comp_lines = "components = [\n" + "".join(f"    {c!r},\n" for c in comps) + "]\n"
    for m in unresolved:
        comp_lines += f"# MANUAL ACTION NEEDED: add the component(s) for {m!r}; it is not in the catalog.\n"
    tpl = _replace_between(tpl, "components = [\n", comp_end, comp_lines + "\n")

    lines = ["# === Step 4: Add Unit Operations ===", "units = {}"]
    for u in fs.units:
        call = f"units[{u.id!r}] = add_unit({u.id!r}, {u.kind!r})  # {u.name!r}"
        lines.append(call if u.kind != "other" else f"# MANUAL ACTION NEEDED: unsupported kind for {u.id!r} ({u.name!r}). " + call)
    lines += ["", "# === Step 5: Add Material Streams ===", "streams = {}"]
    all_streams = fs.feed_streams + fs.intermediate_streams + fs.product_streams
    for s in all_streams:
        lines.append(f"streams[{s.id!r}] = add_material_stream({s.id!r})" + (f"  # {s.name!r}" if s.name else ""))
    lines += ["", "# === Step 6: Connect Streams (grouped per unit) ==="]
    kind_of = {u.id: u.kind for u in fs.units}
    for u in fs.units:
        prefix = "# " if kind_of[u.id] == "other" else ""
        ins = [s for s in all_streams if s.to_unit == u.id]
        outs = [s for s in all_streams if s.from_unit == u.id]
        if not ins and not outs:
            continue
        lines.append(f"# {u.id}")
        lines += [f"{prefix}connect_inlet(units[{u.id!r}], streams[{s.id!r}])" for s in ins]
        lines += [f"{prefix}connect_outlet(units[{u.id!r}], streams[{s.id!r}], {s.connect_point!r})" for s in outs]
    body = "\n".join(lines) + "\n\n"
    return _replace_between(tpl, "# === Step 4: Add Unit Operations", "# === Step 7: Save Simulation ===", body)


def build(fs: Flowsheet, simulator: str) -> dict:
    """Normalize, resolve components and generate the script. Pure and deterministic."""
    norm, warns = normalize(fs)
    res, res_warns = resolve_materials(norm)
    script = generate_script(norm, res, simulator)
    return {
        "simulator": simulator,
        "flowsheet": norm.model_dump(),
        "components": [r.__dict__ for r in res],
        "warnings": [w.model_dump() for w in warns + res_warns],
        "script": script,
        "filename": f"{norm.case_name}_{simulator}.py",
    }
