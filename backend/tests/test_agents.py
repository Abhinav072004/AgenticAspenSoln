"""Phase 5 orchestrator: tool execution, validation feedback, citations, number grounding, limits, persistence."""

import json

import pytest

from app.main import app
from app.services.agents.orchestrator import MAX_TOOL_CALLS, ungrounded_numbers
from app.services.llm import LLMProvider, StreamChunk, get_llm
from tests.conftest import GASIFICATION_PDF_PAGES, make_client, make_pdf, register
from tests.test_documents_rag import parse_sse, upload


class ScriptedLLM(LLMProvider):
    """Returns the next scripted reply; a callable entry receives the last user message (the observation)."""

    name = "scripted"

    def __init__(self, script):
        super().__init__("scripted-model")
        self.script = list(script)
        self.seen: list[str] = []
        self.systems: list[str] = []

    async def stream(self, system, messages, *, max_tokens, temperature):
        self.systems.append(system)
        self.seen.append(messages[-1].content)
        item = self.script.pop(0) if self.script else {"action": "final", "answer": "done"}
        text = item(messages[-1].content) if callable(item) else item if isinstance(item, str) else json.dumps(item)
        yield StreamChunk(text=text)
        yield StreamChunk(done=True, tokens_in=50, tokens_out=20)


def use(script) -> ScriptedLLM:
    llm = ScriptedLLM(script)
    app.dependency_overrides[get_llm] = lambda: llm
    return llm


def run(client, content, conversation_id=None):
    r = client.post("/api/agents/run", json={"content": content, "conversation_id": conversation_id})
    assert r.status_code == 200, r.text
    return parse_sse(r.text)


LMTD_INPUTS = {
    "th_in": {"value": 150, "unit": "degC"},
    "th_out": {"value": 90, "unit": "degC"},
    "tc_in": {"value": 30, "unit": "degC"},
    "tc_out": {"value": 70, "unit": "degC"},
    "arrangement": "counter",
    "f_factor": 1,
}


def test_calculator_flow_with_validation_feedback_and_persistence(user_client):
    def final_from_observation(obs: str):
        lmtd = next(o for o in json.loads(obs.split("\n", 1)[1])["outputs"] if o["label"] == "LMTD")
        return json.dumps({"action": "final", "answer": f"The LMTD is **{lmtd['value']:.3f} K** (run_calculator: lmtd)."})

    llm = use([
        {"action": "tool", "tool": "find_calculators", "arguments": {"query": "log mean temperature difference heat exchanger"}, "reason": "find the calculator"},
        {"action": "tool", "tool": "run_calculator", "arguments": {"calculator_id": "lmtd", "inputs": {"th_in": {"value": 150, "unit": "degC"}}}, "reason": "try"},
        {"action": "tool", "tool": "run_calculator", "arguments": {"calculator_id": "lmtd", "inputs": LMTD_INPUTS}, "reason": "all inputs"},
        final_from_observation,
    ])
    events = run(user_client, "Counter-current exchanger: hot 150→90 °C, cold 30→70 °C. What is the LMTD?")
    kinds = [e for e, _ in events]
    assert kinds[0] == "start" and kinds[-1] == "done" and kinds.count("step") == 3
    results = [d for e, d in events if e == "tool_result"]
    assert "lmtd" in results[0]["summary"]
    assert results[1]["ok"] is False and "Missing inputs" in results[1]["summary"]  # example defaults are never used silently
    assert results[2]["ok"] and "69.5" in results[2]["summary"]
    final = next(d for e, d in events if e == "final")
    assert "69.521 K" in final["answer"] and final["ungrounded_numbers"] == []
    assert "Missing inputs" in llm.seen[2]  # the error was fed back to the model as an observation
    assert "run_calculator" in llm.systems[0] and "lmtd (Log-Mean Temperature Difference)" in llm.systems[0]

    conv_id = events[0][1]["conversation_id"]
    detail = user_client.get(f"/api/conversations/{conv_id}").json()
    assert detail["mode"] == "agent" and [m["role"] for m in detail["messages"]] == ["user", "assistant"]
    assert len(detail["messages"][1]["citations"]["trace"]) == 3
    # the copilot chat endpoint refuses to continue an agent run
    assert user_client.post(f"/api/conversations/{conv_id}/messages", json={"content": "hi"}).status_code == 409


def test_document_search_citations_and_isolation(user_client):
    upload(user_client, make_pdf(GASIFICATION_PDF_PAGES))
    use([
        {"action": "tool", "tool": "search_documents", "arguments": {"query": "steam-to-biomass ratio tar content"}},
        {"action": "final", "answer": "At S/B = 1.5 tar fell to 2 g/Nm3 [S1]. Unsupported [S9]."},
    ])
    events = run(user_client, "What did my paper report about tar?")
    final = next(d for e, d in events if e == "final")
    assert [s["marker"] for s in final["citations"]["sources"]] == ["S1"] and final["citations"]["invalid"] == ["S9"]
    assert final["citations"]["sources"][0]["page_start"] in (2, 3)

    other = make_client()
    register(other, "eve@example.com")
    app.dependency_overrides[get_llm] = lambda: ScriptedLLM([{"action": "tool", "tool": "search_documents", "arguments": {"query": "tar content"}}, {"action": "final", "answer": "none"}])
    ev = run(other, "tar?")
    res = next(d for e, d in ev if e == "tool_result")
    assert res["summary"].startswith("0 passages")  # another user's papers are invisible


def test_ungrounded_numbers_are_flagged(user_client):
    use([
        {"action": "tool", "tool": "convert_units", "arguments": {"value": 100, "from_unit": "degC", "to_unit": "degF"}},
        {"action": "final", "answer": "100 °C is 212 °F, and the pump needs 999.9 kW."},
    ])
    final = next(d for e, d in run(user_client, "Convert 100 °C to °F") if e == "final")
    assert final["ungrounded_numbers"] == ["999.9"]


def test_ungrounded_number_rules():
    ev = ['{"value": 69.52119, "unit": "K"}', "hot 150→90 °C"]
    assert ungrounded_numbers("LMTD ≈ 69.52 K for 150 °C inlet; use 3 shells; see [S12]; in 2024.", ev) == []
    assert ungrounded_numbers("1. First\n2. Second: 45.7 kW", ev) == ["45.7"]
    assert ungrounded_numbers("Use $Q = U A \\Delta T_{lm}$ with 0.5 safety", ev) == ["0.5"]
    # scientific notation is compared by value
    assert ungrounded_numbers("\\[ Re = 1.12 \\times 10^{5} \\] (1.12 × 10^5)", ['{"value": 112022}']) == []
    assert ungrounded_numbers("Re = 3.4 × 10^5", ['{"value": 112022}']) == ["340000"]
    assert ungrounded_numbers("Re ≈ 1.12 × 10⁵; k = 2.5 × 10⁻³", ['{"value": 112022}', '{"k": 0.0025}']) == []


def test_hand_computed_numeric_answer_is_sent_back_for_a_calculator(user_client):
    llm = use([
        {"action": "final", "answer": "NPSHa = 10.5 + 3 - 1.2 - 2.06 = 10.2 m."},
        {"action": "tool", "tool": "convert_units", "arguments": {"value": 100, "from_unit": "degC", "to_unit": "degF"}},
        {"action": "final", "answer": "It is 212 °F."},
    ])
    events = run(user_client, "Water at 60 °C, vapor pressure 19.9 kPa, density 983 kg/m3, 3 m static head. NPSH available?")
    final = next(d for e, d in events if e == "final")
    assert [s["tool"] for s in final["trace"]] == ["convert_units"]
    assert "calculation task" in llm.seen[1]
    # conceptual questions are answered directly, without the extra round
    llm = use([{"action": "final", "answer": "Turbulent flow starts near Re 4000."}])
    final = next(d for e, d in run(user_client, "Why does turbulence increase heat transfer?") if e == "final")
    assert final["trace"] == [] and len(llm.seen) == 1


def test_invalid_json_repair_and_unknown_tool(user_client):
    use([
        "Sure, let me think about that...",
        {"action": "tool", "tool": "launch_rocket", "arguments": {}},
        {"action": "final", "answer": "Explained."},
    ])
    events = run(user_client, "Explain pinch analysis")
    step = next(d for e, d in events if e == "tool_result")
    assert step["ok"] is False and "Unknown tool" in step["summary"]
    assert next(d for e, d in events if e == "final")["answer"] == "Explained."

    use(["not json", "still not json"])
    final = next(d for e, d in run(user_client, "x") if e == "final")
    assert final["answer"] == "still not json"


def test_tool_budget_is_enforced(user_client):
    looping = [{"action": "tool", "tool": "find_calculators", "arguments": {"query": "pump"}}] * (MAX_TOOL_CALLS + 5)
    llm = use(looping)
    events = run(user_client, "loop forever")
    assert [e for e, _ in events].count("step") == MAX_TOOL_CALLS
    assert any("Tool budget exhausted" in s for s in llm.seen)
    assert next(e for e, _ in events if e == "final")


def test_equipment_and_paper_tools(user_client):
    use([
        {"action": "tool", "tool": "equipment_knowledge", "arguments": {"equipment": "centrifugal pump cavitation"}},
        {"action": "tool", "tool": "paper_parameters", "arguments": {"template": "gasification"}},
        {"action": "tool", "tool": "equipment_knowledge", "arguments": {"equipment": "spaceship"}},
        {"action": "final", "answer": "Check NPSH."},
    ])
    results = [d for e, d in run(user_client, "pump is noisy") if e == "tool_result"]
    assert results[0]["ok"] and results[0]["summary"].startswith("Centrifugal pump")
    assert results[1]["ok"] and results[1]["summary"] == "0 papers"
    assert results[2]["ok"] is False


def test_agent_endpoints_validation(user_client):
    assert {t["name"] for t in user_client.get("/api/agents/tools").json()} >= {"run_calculator", "search_documents", "equipment_knowledge"}
    assert make_client().post("/api/agents/run", json={"content": "hi"}).status_code == 401  # not configured details hidden from anonymous users
    conv = user_client.post("/api/conversations", json={"mode": "general"}).json()
    use([])
    assert user_client.post("/api/agents/run", json={"content": "hi", "conversation_id": conv["id"]}).status_code == 404


@pytest.mark.parametrize("bad", [{"calculator_id": "nope", "inputs": {}}, {"inputs": {}}])
def test_run_calculator_rejects_bad_ids(user_client, bad):
    use([{"action": "tool", "tool": "run_calculator", "arguments": bad}, {"action": "final", "answer": "ok"}])
    res = next(d for e, d in run(user_client, "x") if e == "tool_result")
    assert res["ok"] is False


def test_eval_tasks_reference_real_tools_and_calculators():
    from pathlib import Path

    from app.calculators import REGISTRY
    from app.services.agents.tools import TOOLS

    tasks = json.loads((Path(__file__).resolve().parents[2] / "scripts" / "agent_eval" / "tasks.json").read_text(encoding="utf-8"))
    assert len(tasks) >= 20 and len({t["id"] for t in tasks}) == len(tasks)
    for t in tasks:
        assert all(x in TOOLS for x in t["tools"]), t["id"]
        assert all(c in REGISTRY for c in t.get("calculators", [])), t["id"]


def test_native_tool_calling_path(user_client, monkeypatch):
    """OpenAI-compatible providers use real function calling: tools are sent, tool_calls executed, results returned as tool messages."""
    import httpx

    import app.services.llm.providers as prov
    from app.services.llm.providers import OpenAICompatProvider

    bodies = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        bodies.append(body)
        if len(bodies) == 1:
            args = json.dumps({"value": 100, "from_unit": "degC", "to_unit": "degF"})
            msg = {"role": "assistant", "content": None, "tool_calls": [{"id": "call_1", "type": "function", "function": {"name": "convert_units", "arguments": args}}]}
        elif len(bodies) == 2:
            msg = {"role": "assistant", "content": ""}  # empty content, action hidden in the reasoning channel
            msg["reasoning"] = 'I will answer. {"action": "final", "answer": "100 °C = 212 °F."}'
        return httpx.Response(200, json={"choices": [{"message": msg, "finish_reason": "stop"}], "usage": {"prompt_tokens": 10, "completion_tokens": 5}})

    real = httpx.AsyncClient
    monkeypatch.setattr(prov.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    llm = OpenAICompatProvider("m", "k", "https://example.invalid/v1")
    app.dependency_overrides[get_llm] = lambda: llm
    events = run(user_client, "Convert 100 °C to °F")
    final = next(d for e, d in events if e == "final")
    assert final["native_tools"] is True and final["answer"] == "100 °C = 212 °F." and final["ungrounded_numbers"] == []
    assert {t["function"]["name"] for t in bodies[0]["tools"]} >= {"run_calculator", "convert_units"}
    assert bodies[0]["tools"][0]["function"]["parameters"]["type"] == "object"
    second = bodies[1]["messages"]
    assert second[-2]["tool_calls"][0]["id"] == "call_1" and second[-1] == {"role": "tool", "tool_call_id": "call_1", "content": second[-1]["content"]}
    assert '"value": 212' in second[-1]["content"]
