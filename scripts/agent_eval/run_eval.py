"""Agent tool-selection evaluation (Phase 5 exit criterion).

Usage:  BASE=http://localhost:8000 python scripts/agent_eval/run_eval.py [--only id1,id2]
Creates a throw-away account, uploads 3 synthetic gasification papers (for the document tasks), runs every task
in tasks.json through /api/agents/run with the server's configured LLM, and scores:
  - tool selection: the expected tool was used (for conceptual tasks: no tool was used)
  - calculator choice: run_calculator succeeded with an acceptable calculator
  - answer: the expected number (when given) appears in the final answer within 2 %
  - grounding: numbers in the answer that are not traceable to the question or tool results
Writes agent_eval_report.json next to this script.
"""

import json
import os
import re
import sys
import tempfile
import time
import uuid
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
BASE = os.environ.get("BASE", "http://localhost:8000").rstrip("/")
sys.path.insert(0, str(HERE.parent / "research_eval"))


def sse_events(text: str) -> list[tuple[str, dict]]:
    out = []
    for block in text.strip().split("\n\n"):
        ev = next((ln[7:] for ln in block.split("\n") if ln.startswith("event: ")), None)
        data = next((ln[6:] for ln in block.split("\n") if ln.startswith("data: ")), None)
        if ev and data:
            out.append((ev, json.loads(data)))
    return out


SCI = re.compile(r"(\d+(?:\.\d+)?)\s*(?:\\times|\\cdot|×|·|x)\s*10\s*\^\s*\{?\s*(-?\d+)\s*\}?")


def numbers(s: str) -> list[float]:
    s = re.sub(r"10([⁻]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+)", lambda m: "10^" + m.group(1).translate(str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻", "0123456789-")), s or "")
    s = SCI.sub(lambda m: f"{float(m.group(1)) * 10 ** int(m.group(2)):.10g}", s or "")  # 1.12 × 10^5 -> 112000
    return [float(x.replace(",", "")) for x in re.findall(r"\d[\d,]*\.?\d*", s) if x.replace(",", "").replace(".", "", 1).isdigit()]


def main() -> int:
    tasks = json.loads((HERE / "tasks.json").read_text(encoding="utf-8"))
    if "--only" in sys.argv:
        keep = set(sys.argv[sys.argv.index("--only") + 1].split(","))
        tasks = [t for t in tasks if t["id"] in keep]
    c = httpx.Client(base_url=BASE, timeout=600, headers={"X-Requested-With": "aspen"})
    email = f"agenteval{uuid.uuid4().hex[:8]}@example.com"
    c.post("/api/auth/register", json={"email": email, "password": "Eval-pass-12345", "full_name": "Agent Eval"}).raise_for_status()
    print("account", email)

    if any(t["id"].startswith("papers") for t in tasks):
        import make_papers

        with tempfile.TemporaryDirectory() as d:
            make_papers.main(Path(d))
            for f in ("paper01.pdf", "paper02.pdf", "paper04.pdf"):
                with open(Path(d) / f, "rb") as fh:
                    c.post("/api/documents", files={"file": (f, fh, "application/pdf")}).raise_for_status()
        time.sleep(5)

    rows = []
    for t in tasks:
        t0 = time.time()
        for attempt in range(3):  # free-tier provider limits: retry a task whose run ended in a rate-limit error
            try:
                r = c.post("/api/agents/run", json={"content": t["query"]})
                ev = sse_events(r.text)
            except httpx.HTTPError as exc:
                ev = [("error", {"message": repr(exc)})]
            err_msg = next((d["message"] for e, d in ev if e == "error"), "")
            if "rate limit" not in err_msg.lower() or attempt == 2:
                break
            print(f"  rate limited on {t['id']}; waiting 60 s and retrying", flush=True)
            time.sleep(60)
        final = next((d for e, d in ev if e == "final"), None)
        err = next((d["message"] for e, d in ev if e == "error"), None)
        steps = [d for e, d in ev if e == "tool_result"]
        conv = next((d.get("conversation_id") for e, d in ev if e == "start"), None)
        model = ""
        if conv:
            try:
                msgs = c.get(f"/api/conversations/{conv}").json().get("messages", [])
                model = next((m["model"] for m in reversed(msgs) if m["role"] == "assistant"), "")
            except (httpx.HTTPError, ValueError):
                pass
        used = [s["tool"] for s in steps]
        calcs_ok = [s["arguments"].get("calculator_id") for s in steps if s["tool"] == "run_calculator" and s["ok"]]
        expected = t["tools"]
        tool_ok = (not used) if not expected else any(u in expected for u in used)
        calc_ok = None if "calculators" not in t else any(cid in t["calculators"] for cid in calcs_ok)
        ans_ok = None
        if "expect" in t and final:
            ans_ok = any(abs(n - t["expect"]) <= 0.02 * abs(t["expect"]) for n in numbers(final["answer"]))
        rows.append({
            "id": t["id"], "tool_ok": tool_ok, "calculator_ok": calc_ok, "answer_ok": ans_ok, "tools_used": used,
            "calculators_run": calcs_ok, "ungrounded": final["ungrounded_numbers"] if final else None,
            "seconds": round(time.time() - t0, 1), "error": err, "model": model,
        })
        flag = "PASS" if tool_ok and calc_ok is not False and ans_ok is not False and not err else "FAIL"
        time.sleep(float(os.environ.get("PACE_S", "20")))  # stay under the provider's tokens-per-minute limit
        print(f"{flag} {t['id']:<18} tools={used} calcs={calcs_ok} answer_ok={ans_ok} ungrounded={rows[-1]['ungrounded']} {rows[-1]['seconds']}s {model} {err or ''}", flush=True)

    def rate(key):
        vals = [r[key] for r in rows if r[key] is not None]
        return f"{sum(vals)}/{len(vals)}"

    report = {
        "base": BASE,
        "tasks": len(rows),
        "tool_selection": rate("tool_ok"),
        "calculator_choice": rate("calculator_ok"),
        "expected_answers": rate("answer_ok"),
        "errors": sum(1 for r in rows if r["error"]),
        "models": sorted({r["model"] for r in rows if r["model"]}),
        "answers_with_ungrounded_numbers": sum(1 for r in rows if r["ungrounded"]),
        "rows": rows,
    }
    (HERE / "agent_eval_report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "rows"}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
