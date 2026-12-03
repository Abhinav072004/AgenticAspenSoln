"""Process-data analytics (Industrial Intelligence, Phase 1): descriptive statistics,
trends and univariate anomaly detection. Deterministic; no data leaves the server.

Anomaly methods: robust z-score (median/MAD, |z| > 3.5, Iglewicz & Hoaglin) and a
rolling z-score for drift. These are screening tools, labeled experimental in the UI.
"""

import io

import numpy as np
import pandas as pd

MAX_SERIES_POINTS = 2000


class DataError(ValueError):
    pass


def load_table(data: bytes, filename: str, max_rows: int) -> pd.DataFrame:
    name = filename.lower()
    try:
        if name.endswith(".csv"):
            df = pd.read_csv(io.BytesIO(data), nrows=max_rows + 1)
        elif name.endswith((".xlsx", ".xlsm")):
            df = pd.read_excel(io.BytesIO(data), nrows=max_rows + 1, engine="openpyxl")
        else:
            raise DataError("Upload a .csv or .xlsx file.")
    except DataError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise DataError("The file could not be read as a table.") from exc
    if df.empty:
        raise DataError("The table is empty.")
    if len(df) > max_rows:
        raise DataError(f"The table has more than {max_rows} rows.")
    df.columns = [str(c).strip() or f"column_{i}" for i, c in enumerate(df.columns)]
    return df


def _time_column(df: pd.DataFrame) -> str | None:
    for col in df.columns:
        if df[col].dtype.kind == "M":
            return col
        if (df[col].dtype == object or pd.api.types.is_string_dtype(df[col])) and any(k in col.lower() for k in ("time", "date", "timestamp")):
            parsed = pd.to_datetime(df[col], errors="coerce")
            if parsed.notna().mean() > 0.9:
                df[col] = parsed
                return col
    return None


def _downsample(n: int) -> np.ndarray:
    if n <= MAX_SERIES_POINTS:
        return np.arange(n)
    return np.linspace(0, n - 1, MAX_SERIES_POINTS).astype(int)


def analyze(df: pd.DataFrame, z_threshold: float = 3.5, window: int = 50) -> dict:
    tcol = _time_column(df)
    numeric = [c for c in df.columns if c != tcol and pd.api.types.is_numeric_dtype(df[c])]
    if not numeric:
        raise DataError("No numeric columns were found.")
    if tcol:
        df = df.sort_values(tcol).reset_index(drop=True)
    idx = _downsample(len(df))
    x_axis = df[tcol].iloc[idx].dt.strftime("%Y-%m-%d %H:%M:%S").tolist() if tcol else idx.tolist()

    columns = []
    for col in numeric:
        s = df[col].astype(float)
        valid = s.dropna()
        med = float(valid.median()) if len(valid) else float("nan")
        mad = float((valid - med).abs().median()) if len(valid) else float("nan")
        if mad and np.isfinite(mad) and mad > 0:
            robust_z = 0.6745 * (s - med) / mad
        else:
            std = valid.std(ddof=0)
            robust_z = (s - valid.mean()) / std if std and std > 0 else s * 0
        anomalies = robust_z.abs() > z_threshold
        w = max(5, min(window, len(s) // 5 or 5))
        roll_mean = s.rolling(w, min_periods=max(3, w // 2), center=True).mean()  # centered: no lag on historical data
        slope = float(np.polyfit(np.arange(len(valid)), valid.to_numpy(), 1)[0]) if len(valid) > 2 else 0.0
        anomaly_rows = np.flatnonzero(anomalies.to_numpy())
        columns.append(
            {
                "name": col,
                "count": int(valid.size),
                "missing": int(s.isna().sum()),
                "mean": _f(valid.mean()),
                "std": _f(valid.std()),
                "min": _f(valid.min()),
                "p05": _f(valid.quantile(0.05)),
                "median": _f(med),
                "p95": _f(valid.quantile(0.95)),
                "max": _f(valid.max()),
                "trend_per_sample": _f(slope),
                "anomaly_count": int(anomalies.sum()),
                "anomaly_fraction": _f(anomalies.mean()),
                "anomalies": [
                    {"row": int(r), "x": (str(df[tcol].iloc[r]) if tcol else int(r)), "value": _f(s.iloc[r]), "z": _f(robust_z.iloc[r])}
                    for r in anomaly_rows[:200]
                ],
                "series": {
                    "x": x_axis,
                    "y": [_f(v) for v in s.iloc[idx]],
                    "rolling_mean": [_f(v) for v in roll_mean.iloc[idx]],
                    "anomaly": [bool(a) for a in anomalies.iloc[idx]],
                },
            }
        )

    corr = df[numeric].corr().round(3) if len(numeric) > 1 else None
    return {
        "rows": int(len(df)),
        "time_column": tcol,
        "numeric_columns": numeric,
        "method": f"Robust z-score (median/MAD), |z| > {z_threshold}; centered rolling mean, window {window}",
        "columns": columns,
        "correlation": {"columns": numeric, "matrix": [[_f(v) for v in row] for row in corr.to_numpy()]} if corr is not None else None,
    }


def _f(v) -> float | None:
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return v if np.isfinite(v) else None
