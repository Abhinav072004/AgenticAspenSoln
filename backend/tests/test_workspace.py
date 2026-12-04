import io

import numpy as np
import pandas as pd

from tests.test_documents_rag import parse_sse


def test_projects_crud_and_links(user_client, fake_llm):
    p = user_client.post("/api/projects", json={"name": "MSW co-gasification", "domain": "energy_sustainability"}).json()
    conv = user_client.post("/api/conversations", json={"project_id": p["id"], "mode": "simulation"}).json()
    user_client.post("/api/calculations", json={"calculator_id": "reynolds", "inputs": {}, "project_id": p["id"]})
    detail = user_client.get(f"/api/projects/{p['id']}").json()
    assert detail["conversations"][0]["id"] == conv["id"]
    assert len(detail["calculations"]) == 1
    assert user_client.patch(f"/api/projects/{p['id']}", json={"name": "Renamed"}).json()["name"] == "Renamed"
    assert user_client.delete(f"/api/projects/{p['id']}").status_code == 204
    # linked conversation survives with project unset
    assert user_client.get(f"/api/conversations/{conv['id']}").json()["project_id"] is None


def test_general_chat_streams_and_persists_history(user_client, fake_llm):
    conv = user_client.post("/api/conversations", json={"mode": "general"}).json()
    r1 = user_client.post(f"/api/conversations/{conv['id']}/messages", json={"content": "Counter vs co-current exchangers?"})
    events = parse_sse(r1.text)
    assert events[0][1]["sources"] == []
    assert "".join(e[1]["text"] for e in events if e[0] == "delta").startswith("## Problem understanding")
    user_client.post(f"/api/conversations/{conv['id']}/messages", json={"content": "And the LMTD?"})
    # second call received the first turn as history
    assert [m.role for m in fake_llm.calls[-1]["messages"]] == ["user", "assistant", "user"]
    assert "Never claim to have run Aspen Plus" in fake_llm.calls[-1]["system"]


def test_conversation_rename_mode_export_delete(user_client, fake_llm):
    conv = user_client.post("/api/conversations", json={}).json()
    user_client.post(f"/api/conversations/{conv['id']}/messages", json={"content": "Explain McCabe-Thiele"})
    r = user_client.patch(f"/api/conversations/{conv['id']}", json={"title": "Distillation notes", "mode": "research"})
    assert r.json()["title"] == "Distillation notes" and r.json()["mode"] == "research"
    md = user_client.get(f"/api/conversations/{conv['id']}/export")
    assert md.status_code == 200 and md.text.startswith("# Distillation notes")
    assert "attachment" in md.headers["content-disposition"]
    assert len(user_client.get("/api/conversations?q=distill").json()) == 1
    assert user_client.delete(f"/api/conversations/{conv['id']}").status_code == 204
    assert user_client.get("/api/conversations").json() == []


def test_simulation_mode_prompt(user_client, fake_llm):
    conv = user_client.post("/api/conversations", json={"mode": "simulation"}).json()
    user_client.post(f"/api/conversations/{conv['id']}/messages", json={"content": "Model MSW gasification in Aspen Plus"})
    assert "HCOALGEN" in fake_llm.calls[-1]["system"]


def test_dashboard(user_client):
    d = user_client.get("/api/dashboard").json()
    assert set(d["counts"]) == {"conversations", "documents", "projects", "calculations"}


def test_process_data_analytics(user_client):
    rng = np.random.default_rng(0)
    n = 500
    df = pd.DataFrame(
        {
            "timestamp": pd.date_range("2026-01-01", periods=n, freq="min").astype(str),
            "outlet_temp_C": 120 + rng.normal(0, 0.5, n),
            "dp_kPa": np.linspace(20, 35, n) + rng.normal(0, 0.2, n),
        }
    )
    df.loc[250, "outlet_temp_C"] = 160  # injected spike
    buf = io.BytesIO()
    df.to_csv(buf, index=False)
    r = user_client.post("/api/analytics/process-data", files={"file": ("plant.csv", buf.getvalue(), "text/csv")})
    assert r.status_code == 200, r.text
    res = r.json()
    assert res["time_column"] == "timestamp" and res["rows"] == n
    temp = next(c for c in res["columns"] if c["name"] == "outlet_temp_C")
    assert 250 in [a["row"] for a in temp["anomalies"]]
    dp = next(c for c in res["columns"] if c["name"] == "dp_kPa")
    assert dp["trend_per_sample"] > 0.02  # rising ΔP trend detected (fouling signature)
    assert res["correlation"]["columns"] == ["outlet_temp_C", "dp_kPa"]

    bad = user_client.post("/api/analytics/process-data", files={"file": ("x.txt", b"abc", "text/plain")})
    assert bad.status_code == 422


def test_api_datetimes_are_timezone_aware(user_client):
    c = user_client.post("/api/conversations", json={}).json()
    assert c["created_at"].endswith(("Z", "+00:00"))
