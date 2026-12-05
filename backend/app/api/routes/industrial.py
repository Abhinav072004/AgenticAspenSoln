"""Industrial Intelligence (Phase 4): multivariate monitoring, experimental predictive maintenance,
equipment knowledge base and troubleshooting trees. Uploaded data is analyzed in memory and never stored."""

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from starlette.concurrency import run_in_threadpool

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.ratelimit import limiter
from app.models import User
from app.services.analytics import DataError, load_table
from app.services.industrial.benchmark import demo_csv, demo_vibration_csv
from app.services.industrial.knowledge import EQUIPMENT, EQUIPMENT_INDEX, TREE_INDEX, TREES
from app.services.industrial.maintenance import predict
from app.services.industrial.multivariate import monitor

router = APIRouter(prefix="/industrial", tags=["industrial"])


async def _read(file: UploadFile, user: User) -> bytes:
    s = get_settings()
    limiter.check(f"upload:{user.id}", s.rate_limit_upload_per_min)
    max_bytes = s.max_upload_mb * 1024 * 1024
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(413, f"The file exceeds the {s.max_upload_mb} MB limit.")
    return data


@router.post("/multivariate")
async def multivariate(
    file: UploadFile = File(...),
    columns: str = Form(default=""),
    baseline_fraction: float = Form(default=0.35),
    variance: float = Form(default=0.95),
    alpha: float = Form(default=0.99),
    contamination: float = Form(default=0.01),
    min_run: int = Form(default=3),
    user: User = Depends(get_current_user),
):
    if not (0.1 <= baseline_fraction <= 0.9 and 0.5 <= variance <= 0.999 and 0.9 <= alpha <= 0.9999 and 0.001 <= contamination <= 0.2 and 1 <= min_run <= 100):
        raise HTTPException(422, "Parameters out of range: baseline 0.1–0.9, variance 0.5–0.999, confidence 0.9–0.9999, contamination 0.001–0.2, min run 1–100.")
    data = await _read(file, user)
    cols = [c.strip() for c in columns.split(",") if c.strip()] or None
    try:
        df = await run_in_threadpool(load_table, data, file.filename or "", get_settings().max_data_rows)
        result = await run_in_threadpool(lambda: monitor(df, columns=cols, baseline_fraction=baseline_fraction, variance=variance, alpha=alpha, contamination=contamination, min_run=min_run))
    except DataError as exc:
        raise HTTPException(422, str(exc)) from exc
    result["filename"] = file.filename
    return result


@router.post("/maintenance")
async def maintenance(
    file: UploadFile = File(...),
    column: str = Form(...),
    threshold: float = Form(...),
    direction: str = Form(default="rising"),
    window_fraction: float = Form(default=0.5),
    model: str = Form(default="linear"),
    user: User = Depends(get_current_user),
):
    if direction not in ("rising", "falling") or model not in ("linear", "exponential") or not 0.05 <= window_fraction <= 1:
        raise HTTPException(422, "direction must be rising/falling, model linear/exponential, window 0.05–1.")
    data = await _read(file, user)
    try:
        df = await run_in_threadpool(load_table, data, file.filename or "", get_settings().max_data_rows)
        result = await run_in_threadpool(lambda: predict(df, column=column, threshold=threshold, direction=direction, window_fraction=window_fraction, model=model))
    except DataError as exc:
        raise HTTPException(422, str(exc)) from exc
    result["filename"] = file.filename
    return result


@router.get("/demo-dataset")
def demo_dataset(kind: str = "monitoring"):
    """Synthetic datasets: 'monitoring' (heat-exchanger loop with three injected faults) or 'maintenance' (bearing vibration trend)."""
    if kind == "maintenance":
        return Response(demo_vibration_csv(), media_type="text/csv", headers={"content-disposition": 'attachment; filename="synthetic_demo_pump_vibration.csv"'})
    return Response(demo_csv(), media_type="text/csv", headers={"content-disposition": 'attachment; filename="synthetic_demo_hx_loop.csv"'})


@router.get("/equipment")
def equipment_list():
    return [{k: e[k] for k in ("id", "name", "category", "summary")} | {"failure_modes": len(e["failure_modes"])} for e in EQUIPMENT]


@router.get("/equipment/{eid}")
def equipment_detail(eid: str):
    e = EQUIPMENT_INDEX.get(eid)
    if e is None:
        raise HTTPException(404, "Equipment not found")
    return e | {"trees": [{"id": t["id"], "title": t["title"]} for t in TREES if t["equipment"] == eid]}


@router.get("/troubleshooting")
def tree_list():
    return [{"id": t["id"], "title": t["title"], "equipment": t["equipment"]} for t in TREES]


@router.get("/troubleshooting/{tid}")
def tree_detail(tid: str):
    t = TREE_INDEX.get(tid)
    if t is None:
        raise HTTPException(404, "Troubleshooting tree not found")
    return t
