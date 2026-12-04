"""Multivariate statistical process monitoring (MSPC), Phase 4.

Method (MacGregor & Kourti 1995; Nomikos & MacGregor 1995; Liu, Ting & Zhou 2008):
1. A baseline period of normal operation is chosen (first fraction of the data by default).
2. Variables are standardized with baseline mean / std; PCA on the baseline keeps k components
   explaining the chosen variance.
3. Hotelling's T² (variation inside the model) with the F-distribution limit
   T²_lim = k(n²−1)/(n(n−k)) · F_α(k, n−k); SPE/Q (variation the model cannot explain) with Box's
   limit g·χ²_α(h), g = θ₂/θ₁, h = θ₁²/θ₂ over the discarded eigenvalues.
4. Isolation Forest (scikit-learn) fitted on the baseline as a non-linear cross-check; its threshold is the
   baseline score quantile at the chosen contamination.
5. Consecutive alarms form events; variable contributions to SPE and T² point to likely causes.

Screening tool: alarms indicate the process differs from the baseline, not that it is unsafe or faulty.
"""

import numpy as np
import pandas as pd

from app.services.analytics import DataError, _time_column

MAX_VARIABLES = 40
MAX_CHART_POINTS = 2000
MAX_TRAIN_ROWS = 5000


def _clean(df: pd.DataFrame, columns: list[str] | None) -> tuple[pd.DataFrame, str | None, list[str]]:
    tcol = _time_column(df)
    if tcol:
        df = df.sort_values(tcol).reset_index(drop=True)
    numeric = [c for c in df.columns if c != tcol and pd.api.types.is_numeric_dtype(df[c])]
    if columns:
        missing = [c for c in columns if c not in numeric]
        if missing:
            raise DataError(f"Not numeric or not found: {', '.join(missing[:5])}")
        numeric = columns
    if len(numeric) < 2:
        raise DataError("Multivariate monitoring needs at least two numeric variables.")
    if len(numeric) > MAX_VARIABLES:
        raise DataError(f"Select at most {MAX_VARIABLES} variables.")
    notes = []
    x = df[numeric].astype(float)
    n_missing = int(x.isna().sum().sum())
    if n_missing:
        x = x.ffill().bfill()
        notes.append(f"{n_missing} missing values were filled with the previous valid value.")
    keep = x.notna().all(axis=1)
    data = pd.concat([df[[tcol]], x], axis=1) if tcol else x
    return data[keep].reset_index(drop=True), tcol, notes


def _events(alarm: np.ndarray, min_run: int, gap: int = 2) -> list[tuple[int, int]]:
    """Runs of alarms of length ≥ min_run, merging runs separated by ≤ gap normal samples."""
    runs: list[list[int]] = []
    i, n = 0, len(alarm)
    while i < n:
        if alarm[i]:
            j = i
            while j + 1 < n and alarm[j + 1]:
                j += 1
            if runs and i - runs[-1][1] - 1 <= gap:
                runs[-1][1] = j
            else:
                runs.append([i, j])
            i = j + 1
        else:
            i += 1
    return [(a, b) for a, b in runs if b - a + 1 >= min_run]


def monitor(
    df: pd.DataFrame,
    *,
    columns: list[str] | None = None,
    baseline_fraction: float = 0.3,
    variance: float = 0.95,
    alpha: float = 0.99,
    contamination: float = 0.01,
    min_run: int = 3,
) -> dict:
    from scipy import stats  # lazy: keeps API memory low until monitoring is used
    from sklearn.ensemble import IsolationForest

    data, tcol, notes = _clean(df, columns)
    names = [c for c in data.columns if c != tcol]
    x = data[names].to_numpy(dtype=float)
    n, p = x.shape
    nb = int(n * baseline_fraction)
    if nb < max(30, 3 * p):
        raise DataError(f"The baseline has {nb} rows; it needs at least {max(30, 3 * p)} (≥ 30 and ≥ 3 × variables). Use more data or a larger baseline fraction.")
    base = x[:nb]
    mu, sd = base.mean(axis=0), base.std(axis=0, ddof=1)
    const = [names[j] for j in range(p) if not sd[j] > 1e-12 * max(1.0, abs(mu[j]))]
    if const:
        keep = [j for j in range(p) if names[j] not in const]
        notes.append(f"Constant in the baseline, so excluded: {', '.join(const)}.")
        names = [names[j] for j in keep]
        x, mu, sd = x[:, keep], mu[keep], sd[keep]
        base = x[:nb]
        p = len(names)
        if p < 2:
            raise DataError("Fewer than two variables vary in the baseline period.")
    z = (x - mu) / sd
    zb = z[:nb]

    _, s, vt = np.linalg.svd(zb, full_matrices=False)
    lam = s**2 / (nb - 1)
    explained = lam / lam.sum()
    k = int(np.searchsorted(np.cumsum(explained), variance) + 1)
    k = max(1, min(k, p - 1))
    pk = vt[:k].T  # p × k loadings
    t = z @ pk
    t2 = np.sum(t**2 / lam[:k], axis=1)
    resid = z - t @ pk.T
    spe = np.sum(resid**2, axis=1)

    t2_lim = float(k * (nb**2 - 1) / (nb * (nb - k)) * stats.f.ppf(alpha, k, nb - k))
    lam_res = lam[k:]
    th1, th2 = float(lam_res.sum()), float((lam_res**2).sum())
    spe_lim = float(th2 / th1 * stats.chi2.ppf(alpha, th1**2 / th2)) if th1 > 0 and th2 > 0 else float("inf")

    rng = np.random.default_rng(0)
    train = zb if nb <= MAX_TRAIN_ROWS else zb[rng.choice(nb, MAX_TRAIN_ROWS, replace=False)]
    forest = IsolationForest(n_estimators=200, max_samples=min(256, len(train)), random_state=0).fit(train)
    score = -forest.score_samples(z)  # higher = more anomalous
    if_lim = float(np.quantile(score[:nb], 1 - contamination))

    alarm_t2, alarm_spe, alarm_if = t2 > t2_lim, spe > spe_lim, score > if_lim
    alarm = alarm_t2 | alarm_spe
    times = data[tcol].dt.strftime("%Y-%m-%d %H:%M:%S").tolist() if tcol else list(range(n))

    # contributions (Westerhuis et al. 2000): SPE_j = e_j²;  T²_j = z_j · Σ_a (t_a/λ_a) p_ja  (negative parts set to 0)
    spe_c = resid**2
    t2_c = np.clip(z * ((t / lam[:k]) @ pk.T), 0, None)

    events = []
    for a, b in _events(alarm[nb:], min_run):
        a, b = a + nb, b + nb
        sc = spe_c[a : b + 1].mean(axis=0)
        tc = t2_c[a : b + 1].mean(axis=0)
        sc_share = sc / sc.sum() if sc.sum() > 0 else sc
        tc_share = tc / tc.sum() if tc.sum() > 0 else tc
        order = np.argsort(-(sc_share + tc_share))[:5]
        events.append(
            {
                "start_row": int(a),
                "end_row": int(b),
                "start": times[a],
                "end": times[b],
                "samples": int(b - a + 1),
                "max_t2_ratio": float(t2[a : b + 1].max() / t2_lim),
                "max_spe_ratio": float(spe[a : b + 1].max() / spe_lim) if np.isfinite(spe_lim) else None,
                "kind": "correlation break (SPE)" if alarm_spe[a : b + 1].mean() >= alarm_t2[a : b + 1].mean() else "magnitude shift within the model (T²)",
                "contributors": [
                    {"variable": names[j], "spe_share": float(sc_share[j]), "t2_share": float(tc_share[j]), "mean_z": float(z[a : b + 1, j].mean())}
                    for j in order
                ],
            }
        )

    idx = np.arange(n) if n <= MAX_CHART_POINTS else np.unique(np.concatenate([np.linspace(0, n - 1, MAX_CHART_POINTS).astype(int), np.flatnonzero(alarm)[:500]]))

    def f(v: float) -> float | None:
        return float(v) if np.isfinite(v) else None

    return {
        "rows": n,
        "variables": names,
        "time_column": tcol,
        "notes": notes,
        "baseline_rows": nb,
        "components": k,
        "explained_variance": [float(v) for v in explained[: min(p, 10)]],
        "limits": {"alpha": alpha, "t2": t2_lim, "spe": f(spe_lim), "isolation_forest": if_lim},
        "baseline_false_alarm_rate": {"t2": float(alarm_t2[:nb].mean()), "spe": float(alarm_spe[:nb].mean()), "isolation_forest": float(alarm_if[:nb].mean())},
        "alarm_rate_after_baseline": {
            "t2": float(alarm_t2[nb:].mean()) if n > nb else 0.0,
            "spe": float(alarm_spe[nb:].mean()) if n > nb else 0.0,
            "isolation_forest": float(alarm_if[nb:].mean()) if n > nb else 0.0,
        },
        "events": events[:50],
        "event_count": len(events),
        "series": {
            "x": [times[i] for i in idx],
            "row": [int(i) for i in idx],
            "t2": [f(t2[i]) for i in idx],
            "spe": [f(spe[i]) for i in idx],
            "if_score": [f(score[i]) for i in idx],
            "alarm": [bool(alarm[i]) for i in idx],
            "if_alarm": [bool(alarm_if[i]) for i in idx],
        },
        "method": f"PCA on standardized baseline ({k} components, {variance:.0%} variance); Hotelling T² (F limit) and SPE (Box χ² limit) at {alpha:.0%}; Isolation Forest (200 trees) at {contamination:.1%} baseline contamination; events need ≥ {min_run} consecutive alarms.",
    }
