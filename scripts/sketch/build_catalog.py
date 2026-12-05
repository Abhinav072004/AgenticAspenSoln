"""Builds backend/app/services/sketch/data/catalog.json from the agentic_aspen component catalog.

Usage: python scripts/sketch/build_catalog.py   (needs pandas + openpyxl)
The catalog is the same one the agentic_aspen Basis agent retrieves from (components_list.xlsx and
mixture_recipes.txt); the backend reads the compact JSON so it needs neither the workbook nor LangChain.
"""

import json
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAG = ROOT / "agentic_aspen" / "RAG"
OUT = ROOT / "backend" / "app" / "services" / "sketch" / "data" / "catalog.json"
SEP = "========================================"


def main() -> None:
    df = pd.read_excel(RAG / "components_list.xlsx")
    components = []
    for name, group in df.groupby("component_name", sort=False):
        aliases = list(dict.fromkeys(str(v).strip() for v in group["full_name"] if str(v).strip() and str(v) != "nan"))
        formula = str(group["formula"].iloc[0]).strip()
        components.append([str(name).strip(), formula if formula != "nan" else "", aliases])
    recipes = []
    for block in (RAG / "mixture_recipes.txt").read_text(encoding="utf-8").split(SEP):
        m = re.search(r"(?im)^\s*Mixture_name\s*:\s*(.+?)\s*$", block)
        if not m:
            continue
        sec = re.search(r"(?is)HYSYS_components:\s*\n(.*?)(?:\n\S|\Z)", block)
        parts = re.findall(r"-\s*(.+?)\s*\(([\d.]+)\)", sec.group(1)) if sec else []
        al = re.search(r"(?im)^Aliases:\s*\n((?:\s*-\s*.+\n?)+)", block)
        aliases = re.findall(r"-\s*(.+?)\s*$", al.group(1), re.M) if al else []
        recipes.append({"name": m.group(1), "aliases": aliases, "components": [[n, float(f)] for n, f in parts]})
    OUT.write_text(json.dumps({"components": components, "recipes": recipes}, separators=(",", ":")), encoding="utf-8")
    print(f"{len(components)} components, {len(recipes)} recipes -> {OUT}")


if __name__ == "__main__":
    main()
