from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from starlette.concurrency import run_in_threadpool

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.ratelimit import limiter
from app.models import User
from app.services.analytics import DataError, analyze, load_table

router = APIRouter(prefix="/analytics", tags=["industrial"])


@router.post("/process-data")
async def process_data(
    file: UploadFile = File(...),
    z_threshold: float = Form(default=3.5),
    window: int = Form(default=50),
    user: User = Depends(get_current_user),
):
    """Analyze an uploaded CSV/XLSX of process data. Nothing is stored."""
    s = get_settings()
    limiter.check(f"upload:{user.id}", s.rate_limit_upload_per_min)
    if not 1.0 <= z_threshold <= 10.0 or not 3 <= window <= 10_000:
        raise HTTPException(422, "z_threshold must be 1–10 and window 3–10000.")
    max_bytes = s.max_upload_mb * 1024 * 1024
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(413, f"The file exceeds the {s.max_upload_mb} MB limit.")
    try:
        df = await run_in_threadpool(load_table, data, file.filename or "", s.max_data_rows)
        result = await run_in_threadpool(analyze, df, z_threshold, window)
    except DataError as exc:
        raise HTTPException(422, str(exc)) from exc
    result["filename"] = file.filename
    return result
