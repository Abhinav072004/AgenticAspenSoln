"""Synthetic process benchmark with labeled faults (for validation tests, the eval script and the demo dataset).

A pumped hot stream is cooled by cooling water in a heat exchanger. Three latent drivers (feed flow F, feed
temperature Tf, cooling-water temperature Tc) follow slow AR(1) processes; eight sensors depend on them, so the
sensors are correlated the way real plant data is. After a normal period, three faults are injected:

1. sensor_bias          : the outlet-temperature transmitter reads +4 °C (step).
2. pump_degradation     : pump power rises 10 % for the same flow (efficiency loss). Every sensor stays inside
                          its normal range: a correlation break that univariate limits miss.
3. exchanger_fouling    : outlet temperature drifts up to +6 °C and cooling-water outlet down (slow drift).

The data is synthetic and says so; it demonstrates the method, it is not plant data.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

SENSORS = ["flow_m3h", "pump_power_kw", "pump_dp_bar", "t_hot_in_c", "t_hot_out_c", "t_cw_in_c", "t_cw_out_c", "duty_kw"]


@dataclass
class Fault:
    name: str
    start: int
    end: int  # inclusive
    root_variable: str
    description: str
    affected: tuple[str, ...] = ()  # other sensors the fault physically moves (acceptable root-cause pointers)


def _ar1(n: int, phi: float, sigma: float, rng: np.random.Generator) -> np.ndarray:
    e = rng.normal(0, sigma, n)
    out = np.empty(n)
    out[0] = e[0] / np.sqrt(1 - phi**2)
    for i in range(1, n):
        out[i] = phi * out[i - 1] + e[i]
    return out


def generate(n: int = 3000, seed: int = 7) -> tuple[pd.DataFrame, np.ndarray, list[Fault]]:
    rng = np.random.default_rng(seed)
    f = 50 + _ar1(n, 0.95, 1.2, rng)  # m³/h; drivers mix within a few days so a 35 % baseline covers normal variability
    tf = 150 + _ar1(n, 0.97, 0.6, rng)  # °C
    tc = 25 + _ar1(n, 0.97, 0.3, rng)  # °C
    noise = lambda s: rng.normal(0, s, n)  # noqa: E731

    flow = f + noise(0.3)
    power = 0.8 * f + noise(0.25)
    dp = 0.0012 * f**2 + 1.0 + noise(0.03)
    t_in = tf + noise(0.2)
    t_out = 0.55 * tf + 0.45 * tc + 0.15 * (f - 50) + 12 + noise(0.25)
    t_cw_in = tc + noise(0.1)
    t_cw_out = tc + 0.25 * (tf - tc) - 0.05 * (f - 50) + noise(0.2)
    duty = 1.6 * f * (t_in - t_out) / 3.6 * 1.0 + noise(15)

    faults = [
        Fault("sensor_bias", int(0.45 * n), int(0.52 * n), "t_hot_out_c", "Outlet temperature transmitter reads +4 °C", ("duty_kw",)),
        Fault("pump_degradation", int(0.62 * n), int(0.70 * n), "pump_power_kw", "Pump power +10 % at the same flow"),
        Fault("exchanger_fouling", int(0.80 * n), int(0.95 * n), "t_hot_out_c", "Outlet temperature drifts up to +6 °C", ("t_cw_out_c", "duty_kw")),
    ]
    labels = np.zeros(n, dtype=int)
    for k, flt in enumerate(faults, 1):
        sl = slice(flt.start, flt.end + 1)
        labels[sl] = k
        if flt.name == "sensor_bias":
            t_out[sl] += 4.0
        elif flt.name == "pump_degradation":
            power[sl] *= 1.10
        elif flt.name == "exchanger_fouling":
            ramp = np.linspace(0, 1, flt.end - flt.start + 1)
            t_out[sl] += 6.0 * ramp
            t_cw_out[sl] -= 2.5 * ramp
    duty = 1.6 * flow * (t_in - t_out) / 3.6 + noise(15)

    time = pd.date_range("2026-01-01", periods=n, freq="h")
    df = pd.DataFrame({"timestamp": time, **dict(zip(SENSORS, [flow, power, dp, t_in, t_out, t_cw_in, t_cw_out, duty], strict=True))})
    df[SENSORS] = df[SENSORS].round(4)
    return df, labels, faults


def demo_vibration_csv(seed: int = 3) -> str:
    """Synthetic pump bearing vibration (mm/s RMS, hourly, 60 days): stable, then slow wear, with a step after a
    maintenance-induced misalignment. For trying the predictive-maintenance tool; not plant data."""
    rng = np.random.default_rng(seed)
    n = 24 * 60
    t = np.arange(n)
    y = 2.2 + rng.normal(0, 0.15, n)
    wear = np.clip(t - 24 * 20, 0, None) * 0.0035  # degradation starts on day 20
    y = y + wear
    y[24 * 35 :] += 0.6  # step on day 35
    df = pd.DataFrame({"timestamp": pd.date_range("2026-03-01", periods=n, freq="h"), "bearing_vibration_mm_s": y.round(3), "motor_current_a": (48 + 0.3 * wear + rng.normal(0, 0.4, n)).round(2)})
    return df.to_csv(index=False)


def demo_csv() -> str:
    df, _, _ = generate()
    return df.to_csv(index=False)  # served as synthetic_demo_hx_loop.csv


def evaluate(n: int = 3000, seed: int = 7, baseline_fraction: float = 0.35) -> dict:
    """Scores the monitoring methods on the labeled benchmark (detection rate, false alarms, delay, root cause)."""
    from app.services.analytics import analyze

    from .multivariate import monitor

    df, labels, faults = generate(n, seed)
    r = monitor(df, baseline_fraction=baseline_fraction)
    nb = r["baseline_rows"]
    rows = np.array(r["series"]["row"])
    pca = np.zeros(n, bool)
    pca[rows] = np.array(r["series"]["alarm"])
    forest = np.zeros(n, bool)
    forest[rows] = np.array(r["series"]["if_alarm"])
    uni = np.zeros(n, bool)
    for c in analyze(df.copy())["columns"]:
        for a in c["anomalies"]:
            uni[a["row"]] = True
    normal = labels == 0
    normal[:nb] = False
    out = {
        "rows": n,
        "baseline_rows": nb,
        "components": r["components"],
        "false_alarm_rate": {"pca": float(pca[normal].mean()), "isolation_forest": float(forest[normal].mean()), "univariate_z": float(uni[normal].mean())},
        "faults": [],
        "events_total": r["event_count"],
        "false_events": sum(1 for e in r["events"] if not any(e["end_row"] >= f.start and e["start_row"] <= f.end for f in faults)),
        "post_baseline_normal_samples": int(normal.sum()),
    }
    for k, f in enumerate(faults, 1):
        m = labels == k
        hits = np.flatnonzero(pca & m)
        events = [e for e in r["events"] if e["end_row"] >= f.start and e["start_row"] <= f.end]
        top = [c["variable"] for c in events[0]["contributors"][:2]] if events else []
        out["faults"].append(
            {
                "fault": f.name,
                "description": f.description,
                "samples": int(m.sum()),
                "detection_rate": {"pca": float(pca[m].mean()), "isolation_forest": float(forest[m].mean()), "univariate_z": float(uni[m].mean())},
                "delay_samples": int(hits[0] - f.start) if len(hits) else None,
                "expected_root": f.root_variable,
                "top_contributors": top,
                "acceptable_roots": [f.root_variable, *f.affected],
                "root_cause_in_top2": any(v in top for v in (f.root_variable, *f.affected)),
            }
        )
    return out
