# Industrial Intelligence validation

**Synthetic labeled benchmark** (`backend/app/services/industrial/benchmark.py`, runs in CI via `tests/test_industrial.py`):
- 8 correlated sensors on a pumped stream cooled in a heat exchanger, driven by 3 latent variables
- 3 injected faults: a sensor bias, a pump efficiency loss (a correlation break that stays inside every sensor's normal range) and exchanger fouling (a slow drift)

```bash
cd backend && python -c "import json; from app.services.industrial.benchmark import evaluate; print(json.dumps(evaluate(), indent=1))"
```

**Public dataset**: the NAB `realKnownCause/machine_temperature_system_failure` series (Numenta Anomaly Benchmark). It is a real industrial machine temperature with 4 labeled anomaly windows, the last one a catastrophic failure. The data is fetched at run time from github.com/numenta/NAB and is not redistributed.

```bash
cd backend && python ../scripts/industrial_eval/run_nab.py
```

Results on 2026-12-04:
- Univariate robust z: 4/4 windows detected, false-alarm rate 3.0 % outside the windows.
- Multivariate T²/SPE on engineered features: 4/4 windows detected, 3.0 % false alarms.

NAB windows are about 2 days wide and centered on each anomaly, so a detection inside a window is not the same as early warning. This is one public series: it shows behavior, not a general accuracy claim.
