"""Experimental predictive maintenance: degradation trend, time-to-threshold and level-shift detection.

- Trend: least-squares line (or exponential, fitted on log values) over a recent window, with the slope's
  p-value (scipy.stats.linregress). No prediction is made when the trend is not significant or points the
  wrong way.
- Time to threshold: where the fitted trend crosses the alarm threshold. The range uses the fit's ±2σ residual
  band. This is a linear/exponential extrapolation, not a validated remaining-useful-life model.
- Level shift: single change point from the CUSUM of deviations from the mean, tested by permutation.
"""

import numpy as np
import pandas as pd

from app.services.analytics import DataError, _time_column

MAX_CHART_POINTS = 1500


def change_point(y: np.ndarray, permutations: int = 200, seed: int = 0) -> dict | None:
    """Most likely single mean shift (max |CUSUM|) and its permutation p-value."""
    n = len(y)
    if n < 20:
        return None
    c = np.cumsum(y - y.mean())
    k = int(np.argmax(np.abs(c[:-1])))
    stat = float(np.abs(c[k]))
    rng = np.random.default_rng(seed)
    exceed = 0
    for _ in range(permutations):
        yp = rng.permutation(y)
        if np.abs(np.cumsum(yp - yp.mean())[:-1]).max() >= stat:
            exceed += 1
    before, after = float(y[: k + 1].mean()), float(y[k + 1 :].mean())
    return {"index": k + 1, "p_value": (exceed + 1) / (permutations + 1), "mean_before": before, "mean_after": after, "shift": after - before}


def predict(
    df: pd.DataFrame,
    *,
    column: str,
    threshold: float,
    direction: str = "rising",
    window_fraction: float = 0.5,
    model: str = "linear",
) -> dict:
    from scipy import stats

    tcol = _time_column(df)
    if column not in df.columns or not pd.api.types.is_numeric_dtype(df[column]):
        raise DataError(f"'{column}' is not a numeric column.")
    if tcol:
        df = df.sort_values(tcol).reset_index(drop=True)
    data = df[[tcol, column]].dropna() if tcol else df[[column]].dropna()
    if len(data) < 20:
        raise DataError("At least 20 valid values are needed.")
    y = data[column].to_numpy(dtype=float)
    if tcol:
        t0 = data[tcol].iloc[0]
        x = ((data[tcol] - t0).dt.total_seconds() / 3600.0).to_numpy()
        x_unit = "h"
    else:
        x = np.arange(len(y), dtype=float)
        x_unit = "samples"
    n = len(y)
    start = int(n * (1 - window_fraction))
    xw, yw = x[start:], y[start:]
    if len(xw) < 10:
        raise DataError("The fitting window has fewer than 10 points; increase the window.")
    if model == "exponential":
        if (yw <= 0).any() or threshold <= 0:
            raise DataError("The exponential model needs positive values and a positive threshold.")
        fit_y = np.log(yw)
    else:
        fit_y = yw
    lr = stats.linregress(xw, fit_y)
    resid = fit_y - (lr.intercept + lr.slope * xw)
    sigma = float(resid.std(ddof=2)) if len(resid) > 2 else 0.0

    def g(v: float) -> float:
        return float(np.exp(v)) if model == "exponential" else float(v)

    thr_fit = float(np.log(threshold)) if model == "exponential" else threshold
    now_x = float(x[-1])
    now_fit = lr.intercept + lr.slope * now_x
    rising = direction == "rising"
    good_direction = lr.slope > 0 if rising else lr.slope < 0
    significant = lr.pvalue < 0.05
    already = (y[-1] >= threshold) if rising else (y[-1] <= threshold)

    result: dict = {
        "column": column,
        "x_unit": x_unit,
        "model": model,
        "direction": direction,
        "threshold": threshold,
        "window_start": float(xw[0]),
        "points_in_window": int(len(xw)),
        "slope": float(lr.slope),
        "slope_unit": f"{'ln-units' if model == 'exponential' else column} per {x_unit}",
        "r_squared": float(lr.rvalue**2),
        "p_value": float(lr.pvalue),
        "residual_sigma": sigma,
        "current_value": float(y[-1]),
        "status": "",
        "time_to_threshold": None,
        "range": None,
        "experimental": True,
    }
    if already:
        result["status"] = "Threshold already reached by the latest value."
        result["time_to_threshold"] = 0.0
    elif not significant:
        result["status"] = f"No statistically significant trend in the window (p = {lr.pvalue:.2g}); no prediction is made."
    elif not good_direction:
        result["status"] = f"The trend is {'falling' if rising else 'rising'}, away from the threshold; no crossing is predicted."
    else:
        ttt = (thr_fit - now_fit) / lr.slope
        lo_off, hi_off = (thr_fit - (now_fit + 2 * sigma)) / lr.slope, (thr_fit - (now_fit - 2 * sigma)) / lr.slope
        rng_ = sorted([max(0.0, lo_off), max(0.0, hi_off)])
        result["time_to_threshold"] = float(max(0.0, ttt))
        result["range"] = rng_
        result["status"] = f"At the current trend the threshold is reached in about {ttt:.3g} {x_unit} (range {rng_[0]:.3g}–{rng_[1]:.3g} {x_unit} from the ±2σ band)."

    cp = change_point(y)
    if cp:
        cp["at"] = str(data[tcol].iloc[cp["index"]]) if tcol else cp["index"]
        cp["x"] = float(x[cp["index"]])
        cp["significant"] = cp["p_value"] < 0.01
    result["change_point"] = cp

    idx = np.arange(n) if n <= MAX_CHART_POINTS else np.linspace(0, n - 1, MAX_CHART_POINTS).astype(int)
    result["series"] = {"x": [float(x[i]) for i in idx], "y": [float(y[i]) for i in idx]}
    end_x = now_x + (result["time_to_threshold"] or 0) * 1.1 if result["time_to_threshold"] else now_x
    fx = np.linspace(float(xw[0]), max(end_x, now_x), 50)
    result["fit"] = {"x": [float(v) for v in fx], "y": [g(lr.intercept + lr.slope * v) for v in fx]}
    if tcol:
        result["time_origin"] = str(data[tcol].iloc[0])
    return result
