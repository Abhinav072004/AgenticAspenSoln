from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from starlette.concurrency import run_in_threadpool

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.ratelimit import limiter
from app.models import User
from app.services.simulation_report import ReportError, analyze_report

router = APIRouter(prefix="/simulation", tags=["simulation"])

MAX_REPORT_MB = 10


@router.post("/analyze")
async def analyze_simulation(file: UploadFile = File(...), user: User = Depends(get_current_user)):
    """Analyze an Aspen Plus report (.rep) or an exported stream table (.csv/.xlsx). Nothing is stored."""
    s = get_settings()
    limiter.check(f"upload:{user.id}", s.rate_limit_upload_per_min)
    max_bytes = min(s.max_upload_mb, MAX_REPORT_MB) * 1024 * 1024
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(413, f"The file exceeds the {min(s.max_upload_mb, MAX_REPORT_MB)} MB limit.")
    try:
        return await run_in_threadpool(analyze_report, data, file.filename or "")
    except ReportError as exc:
        raise HTTPException(422, str(exc)) from exc
