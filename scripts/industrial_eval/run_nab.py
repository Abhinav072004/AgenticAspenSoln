"""Validation on a public dataset: NAB 'machine_temperature_system_failure' (Numenta Anomaly Benchmark).

Real temperature-sensor data from an internal component of a large industrial machine, with four labeled
anomaly windows; the last one is a catastrophic failure. Source: https://github.com/numenta/NAB
(data and labels are fetched at run time and not redistributed here).

Usage (from backend/ with its virtualenv):  python ../scripts/industrial_eval/run_nab.py
Scores ASPEN.AI's univariate robust-z screening and the multivariate monitor on simple engineered features
(value, 12-sample rolling mean and std, 1-step change), and the CUSUM change point.
"""

import io
import json
import sys
import urllib.request

import numpy as np
import pandas as pd

sys.path.insert(0, ".")
from app.services.analytics import analyze  # noqa: E402
from app.services.industrial.maintenance import change_point  # noqa: E402
from app.services.industrial.multivariate import monitor  # noqa: E402

BASE = "https://raw.githubusercontent.com/numenta/NAB/master"
KEY = "realKnownCause/machine_temperature_system_failure.csv"


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "aspen-ai-eval"})
    with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310 (fixed https URL)
        return r.read()


def main() -> None:
    df = pd.read_csv(io.BytesIO(fetch(f"{BASE}/data/{KEY}")), parse_dates=["timestamp"])
    windows = [(pd.Timestamp(a), pd.Timestamp(b)) for a, b in json.loads(fetch(f"{BASE}/labels/combined_windows.json"))[KEY]]
    ts = df["timestamp"]
    in_win = np.zeros(len(df), bool)
    for a, b in windows:
        in_win |= ((ts >= a) & (ts <= b)).to_numpy()

    def score(flags: np.ndarray, name: str) -> dict:
        per = []
        for a, b in windows:
            m = ((ts >= a) & (ts <= b)).to_numpy()
            hit = np.flatnonzero(flags & m)
            per.append({"window": f"{a:%Y-%m-%d %H:%M} – {b:%Y-%m-%d %H:%M}", "detected": bool(len(hit)), "first_detection": str(ts.iloc[hit[0]]) if len(hit) else None, "lead_time_h_before_window_end": round((b - ts.iloc[hit[0]]).total_seconds() / 3600, 1) if len(hit) else None})
        return {"method": name, "windows_detected": f"{sum(p['detected'] for p in per)}/{len(per)}", "false_alarm_rate_outside_windows": round(float(flags[~in_win].mean()), 4), "windows": per}

    uni = analyze(df.copy(), z_threshold=3.5)
    col = next(c for c in uni["columns"] if c["name"] == "value")
    flags_uni = np.zeros(len(df), bool)
    flags_uni[[a["row"] for a in col["anomalies"]]] = True  # analyze() reports up to 200 anomalies
    if col["anomaly_count"] > len(col["anomalies"]):
        z = 0.6745 * (df["value"] - df["value"].median()) / (df["value"] - df["value"].median()).abs().median()
        flags_uni = (z.abs() > 3.5).to_numpy()

    feats = pd.DataFrame({
        "timestamp": ts,
        "value": df["value"],
        "roll_mean_12": df["value"].rolling(12, min_periods=1).mean(),
        "roll_std_12": df["value"].rolling(12, min_periods=2).std().bfill(),
        "diff_1": df["value"].diff().fillna(0),
    })
    baseline = 0.09  # ≈ first week, before the first labeled window (2013-12-10)
    mv = monitor(feats, baseline_fraction=baseline, min_run=3)
    flags_mv = np.zeros(len(df), bool)
    rows = np.array(mv["series"]["row"])
    flags_mv[rows] = np.array(mv["series"]["alarm"])
    if len(rows) < len(df):  # chart series is downsampled; recompute alarms from events
        for e in mv["events"]:
            flags_mv[e["start_row"] : e["end_row"] + 1] = True

    cp = change_point(df["value"].to_numpy())
    report = {
        "dataset": "NAB realKnownCause/machine_temperature_system_failure (public)",
        "rows": len(df),
        "labeled_windows": len(windows),
        "results": [score(flags_uni, "Univariate robust z (|z| > 3.5)"), score(flags_mv, f"Multivariate T²/SPE on engineered features (baseline {baseline:.0%})")],
        "cusum_change_point": {"at": str(ts.iloc[cp["index"]]), "shift": round(cp["shift"], 2), "p_value": cp["p_value"]},
        "note": "Single public series; results show behaviour, not a general accuracy claim.",
    }
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
