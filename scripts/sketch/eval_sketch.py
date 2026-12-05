"""Sketch-to-simulation evaluation on the four repo sketches (images/cs1-cs4.png) with the real models.

Usage (from backend/, with LLM_* and SKETCH_VISION_MODEL set, e.g. from the root .env.deploy):
    PYTHONPATH=. .venv/Scripts/python ../scripts/sketch/eval_sketch.py
For each sketch: run the pipeline (vision description -> flowsheet JSON -> script), check the flowsheet against
hand-written expectations, and execute the generated HYSYS and Aspen Plus scripts against the fake win32com in
tests/fakes. Writes sketch_eval_report.json next to this script.
"""

import asyncio
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.config import get_settings  # noqa: E402
from app.services.llm import OpenAICompatProvider, build_llm  # noqa: E402
from app.services.sketch.flowsheet import Flowsheet, build  # noqa: E402
from app.services.sketch.pipeline import analyze  # noqa: E402

# What a careful engineer reads from each sketch. Kinds: minimum counts. Tags: equipment tags printed on it.
EXPECT = {
    "cs1": {"kinds": {"pump": 2, "valve": 1}, "any_of": [["separator", "three_phase_separator", "tank"]], "min_units": 4, "materials": ["water"]},
    "cs2": {"min_units": 6, "any_of": [["conversion_reactor", "cstr", "pfr", "equilibrium_reactor", "gibbs_reactor"]], "materials": ["jet", "caustic"]},
    "cs3": {"kinds": {"mixer": 1}, "any_of": [["distillation_column"], ["pump"]], "min_units": 6, "materials": ["crude"]},
    "cs4": {"tags": ["V-101", "P-101", "E-101", "H-101", "R-101", "C-101", "E-102", "V-102", "V-103", "E-103", "T-101"], "any_of": [["distillation_column"]], "min_units": 9, "materials": ["toluene", "hydrogen", "benzene"]},
}


def run_fake(script: str, name: str) -> tuple[bool, str]:
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / name
        p.write_text(script, encoding="utf-8")
        env = {**os.environ, "PYTHONPATH": str(ROOT / "tests" / "fakes")}
        r = subprocess.run([sys.executable, str(p)], capture_output=True, text=True, env=env, timeout=60)
        return r.returncode == 0 and "Simulation saved at" in r.stdout, (r.stderr or r.stdout)[-300:]


def score(case: str, out: dict) -> dict:
    exp = EXPECT[case]
    fs = out["flowsheet"]
    kinds = [u["kind"] for u in fs["units"]]
    ids = {u["id"].upper().replace("A/B", "") for u in fs["units"]}
    checks = {"min_units": len(fs["units"]) >= exp["min_units"]}
    for k, n in exp.get("kinds", {}).items():
        checks[f"kind:{k}"] = kinds.count(k) >= n
    for group in exp.get("any_of", []):
        checks["any:" + "|".join(group)] = any(k in kinds for k in group)
    if "tags" in exp:
        hit = [t for t in exp["tags"] if any(i.startswith(t) for i in ids)]
        checks["tag_recall>=0.8"] = len(hit) / len(exp["tags"]) >= 0.8
    mats = " ".join(fs["materials"]).lower()
    for m in exp["materials"]:
        checks[f"material:{m}"] = m in mats
    return checks


async def main() -> int:
    s = get_settings()
    llm = build_llm(s)
    vision = OpenAICompatProvider(s.sketch_vision_model, s.llm_api_key, s.llm_base_url, timeout=s.llm_timeout_seconds)
    rows = []
    for case in EXPECT:
        image = (ROOT / "images" / f"{case}.png").read_bytes()
        try:
            out = await analyze(vision, llm, image, "hysys")
        except Exception as exc:  # noqa: BLE001
            rows.append({"case": case, "error": repr(exc)[:300]})
            print("ERROR", case, repr(exc)[:300], flush=True)
            continue
        checks = score(case, out)
        hysys_ok, hysys_log = run_fake(out["script"], out["filename"])
        aspen = build(Flowsheet.model_validate(out["flowsheet"]), "aspenplus")
        aspen_ok, aspen_log = run_fake(aspen["script"], aspen["filename"])
        checks["hysys_script_runs"] = hysys_ok
        checks["aspenplus_script_runs"] = aspen_ok
        errors = [w["message"] for w in out["warnings"] if w["level"] == "error"]
        rows.append({
            "case": case, "checks": checks, "passed": all(checks.values()),
            "units": [f"{u['id']}:{u['kind']}" for u in out["flowsheet"]["units"]],
            "materials": out["flowsheet"]["materials"], "components": [c["match"] or c["material"] for c in out["components"]],
            "error_warnings": errors, "description": out["description"], "n_warnings": len(out["warnings"]), "usage": out["usage"],
            "script_logs": {"hysys": "" if hysys_ok else hysys_log, "aspenplus": "" if aspen_ok else aspen_log},
        })
        print(("PASS" if rows[-1]["passed"] else "FAIL"), case, {k: v for k, v in checks.items() if not v} or "", rows[-1]["units"], flush=True)
        await asyncio.sleep(float(os.environ.get("PACE_S", "10")))
    report = {"vision_model": s.sketch_vision_model, "text_model": s.llm_model, "passed": f"{sum(1 for r in rows if r.get('passed'))}/{len(rows)}", "rows": rows}
    (Path(__file__).parent / "sketch_eval_report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(report["passed"])
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
