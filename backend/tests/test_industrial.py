"""Phase 4 Industrial Intelligence: MSPC validation on labeled faults, maintenance trend, knowledge base, API."""

import io

import numpy as np
import pandas as pd
import pytest

from app.services.analytics import DataError
from app.services.industrial.benchmark import evaluate, generate
from app.services.industrial.knowledge import EQUIPMENT, EQUIPMENT_INDEX, TREES
from app.services.industrial.maintenance import change_point, predict
from app.services.industrial.multivariate import _events, monitor

# --------------------------------------------------------------------------- MSPC validation


@pytest.mark.parametrize("seed", [1, 4, 7])
def test_mspc_detects_labeled_faults_and_points_to_root_cause(seed):
    r = evaluate(seed=seed)
    assert r["components"] == 3  # three latent drivers in the synthetic process
    by = {f["fault"]: f for f in r["faults"]}
    # step faults: detected almost completely and immediately
    for name in ("sensor_bias", "pump_degradation"):
        assert by[name]["detection_rate"]["pca"] >= 0.95, by[name]
        assert by[name]["delay_samples"] == 0
    # the pump fault stays inside each sensor's normal range: univariate limits must miss most of it
    assert by["pump_degradation"]["detection_rate"]["univariate_z"] < 0.15
    # slow drift: detected once it has grown (ramp starts at 0)
    assert by["exchanger_fouling"]["detection_rate"]["pca"] >= 0.5
    assert by["exchanger_fouling"]["delay_samples"] < 0.15 * by["exchanger_fouling"]["samples"]
    assert all(f["root_cause_in_top2"] for f in r["faults"])
    assert r["false_alarm_rate"]["pca"] < 0.08  # nominal 2 % (α = 0.99 on T² and SPE); autocorrelation inflates it


def test_monitor_output_and_limits():
    df, _, _ = generate(n=1200, seed=1)
    r = monitor(df, baseline_fraction=0.35)
    assert r["time_column"] == "timestamp" and len(r["variables"]) == 8
    assert r["limits"]["t2"] > 0 and r["limits"]["spe"] > 0
    assert r["baseline_false_alarm_rate"]["t2"] < 0.03 and r["baseline_false_alarm_rate"]["spe"] < 0.03
    assert len(r["series"]["x"]) == len(r["series"]["t2"]) == len(r["series"]["alarm"])
    ev = r["events"][0]
    assert ev["samples"] >= 3 and ev["contributors"] and abs(sum(c["spe_share"] for c in ev["contributors"])) <= 1.0001


def test_monitor_validation_errors():
    df, _, _ = generate(n=200, seed=1)
    with pytest.raises(DataError):
        monitor(df, baseline_fraction=0.1)  # 20 baseline rows < 30
    with pytest.raises(DataError):
        monitor(df[["timestamp", "flow_m3h"]])
    with pytest.raises(DataError):
        monitor(df, columns=["nope", "flow_m3h"])
    const = df.copy()
    const["constant"] = 1.0
    assert any("constant" in n for n in monitor(const, baseline_fraction=0.5)["notes"])


def test_event_grouping():
    a = np.array([0, 1, 1, 1, 0, 0, 1, 1, 0, 0, 0, 1, 0], dtype=bool)
    assert _events(a, min_run=3, gap=2) == [(1, 7)]  # 1–3 and 6–7 merge across a 2-sample gap
    assert _events(a, min_run=1, gap=0) == [(1, 3), (6, 7), (11, 11)]


# --------------------------------------------------------------------------- predictive maintenance


def _vibration(n=300, slope=0.02, seed=0, step_at=None):
    rng = np.random.default_rng(seed)
    y = 2.0 + slope * np.arange(n) + rng.normal(0, 0.1, n)
    if step_at:
        y[step_at:] += 1.0
    return pd.DataFrame({"time": pd.date_range("2026-01-01", periods=n, freq="h"), "vibration_mm_s": y})


def test_time_to_threshold_linear():
    df = _vibration()
    r = predict(df, column="vibration_mm_s", threshold=11.0, direction="rising", window_fraction=0.5)
    # true line: 2 + 0.02 t reaches 11 at t = 450 h; latest point is t = 299 h -> ≈ 151 h to go
    assert r["slope"] == pytest.approx(0.02, rel=0.1)
    assert r["time_to_threshold"] == pytest.approx(151, rel=0.1)
    lo, hi = r["range"]
    assert lo < r["time_to_threshold"] < hi
    assert r["experimental"] and r["x_unit"] == "h"


def test_no_prediction_without_significant_trend_or_wrong_direction():
    flat = _vibration(slope=0.0, seed=3)
    r = predict(flat, column="vibration_mm_s", threshold=5, window_fraction=0.5)
    assert r["time_to_threshold"] is None and ("significant" in r["status"] or "away" in r["status"])
    falling = predict(_vibration(slope=-0.02), column="vibration_mm_s", threshold=11, direction="rising")
    assert falling["time_to_threshold"] is None and "away from the threshold" in falling["status"]
    reached = predict(_vibration(), column="vibration_mm_s", threshold=3, direction="rising")
    assert reached["time_to_threshold"] == 0.0


def test_change_point_detects_step():
    df = _vibration(slope=0.0, step_at=180)
    cp = predict(df, column="vibration_mm_s", threshold=10)["change_point"]
    assert abs(cp["index"] - 180) <= 3 and cp["shift"] == pytest.approx(1.0, abs=0.1) and cp["significant"]
    rng = np.random.default_rng(1)
    assert change_point(rng.normal(0, 1, 200))["p_value"] > 0.01


# --------------------------------------------------------------------------- knowledge base


def test_troubleshooting_trees_are_well_formed():
    for t in TREES:
        nodes = {n["id"]: n for n in t["nodes"]}
        assert len(nodes) == len(t["nodes"]), t["id"]
        assert t["start"] in nodes and t["equipment"] in EQUIPMENT_INDEX
        # every option points to an existing node; every path ends in a conclusion; no cycles
        def walk(nid, seen, nodes=nodes, tid=t["id"]):
            n = nodes[nid]
            assert nid not in seen, f"cycle in {tid}"
            if "conclusion" in n:
                assert n["causes"] and n["actions"]
                return 1
            assert len(n["options"]) >= 2
            return sum(walk(o["next"], seen | {nid}) for o in n["options"])
        assert walk(t["start"], frozenset()) >= 2
        reachable = set()
        stack = [t["start"]]
        while stack:
            nid = stack.pop()
            if nid in reachable:
                continue
            reachable.add(nid)
            stack += [o["next"] for o in nodes[nid].get("options", [])]
        assert reachable == set(nodes), f"unreachable nodes in {t['id']}: {set(nodes) - reachable}"


def test_knowledge_base_links_to_real_calculators():
    from app.calculators import REGISTRY

    for e in EQUIPMENT:
        assert e["failure_modes"] and e["references"]
        for c in e["calculators"]:
            assert c in REGISTRY, (e["id"], c)
    for t in TREES:
        for n in t["nodes"]:
            for c in n.get("calculators", []):
                assert c in REGISTRY, (t["id"], c)


# --------------------------------------------------------------------------- API


def _csv(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode()


def test_multivariate_endpoint(user_client):
    df, _, _ = generate(n=1500, seed=1)
    r = user_client.post("/api/industrial/multivariate", files={"file": ("plant.csv", _csv(df), "text/csv")}, data={"baseline_fraction": "0.35"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["components"] == 3 and body["event_count"] >= 2 and body["filename"] == "plant.csv"
    bad = user_client.post("/api/industrial/multivariate", files={"file": ("plant.csv", _csv(df), "text/csv")}, data={"alpha": "0.5"})
    assert bad.status_code == 422


def test_maintenance_endpoint(user_client):
    r = user_client.post(
        "/api/industrial/maintenance",
        files={"file": ("vib.csv", _csv(_vibration()), "text/csv")},
        data={"column": "vibration_mm_s", "threshold": "11", "direction": "rising"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["time_to_threshold"] == pytest.approx(151, rel=0.1)
    missing = user_client.post("/api/industrial/maintenance", files={"file": ("vib.csv", _csv(_vibration()), "text/csv")}, data={"column": "nope", "threshold": "1"})
    assert missing.status_code == 422


def test_knowledge_and_demo_endpoints(user_client, client):
    eq = user_client.get("/api/industrial/equipment").json()
    assert {e["id"] for e in eq} >= {"centrifugal_pump", "distillation_column", "shell_tube_hx"}
    pump = user_client.get("/api/industrial/equipment/centrifugal_pump").json()
    assert pump["trees"] and pump["failure_modes"]
    assert user_client.get("/api/industrial/equipment/nope").status_code == 404
    tree = user_client.get("/api/industrial/troubleshooting/pump_low_performance").json()
    assert tree["start"] == "q1"
    demo = client.get("/api/industrial/demo-dataset")
    assert demo.status_code == 200 and "synthetic" in demo.headers["content-disposition"]
    assert len(pd.read_csv(io.StringIO(demo.text))) == 3000


def test_upload_endpoints_require_login(client):
    df, _, _ = generate(n=300, seed=1)
    assert client.post("/api/industrial/multivariate", files={"file": ("p.csv", _csv(df), "text/csv")}).status_code == 401
