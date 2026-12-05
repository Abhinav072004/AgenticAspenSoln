"""Sketch-to-simulation: flowsheet image -> reviewed flowsheet -> Aspen HYSYS / Aspen Plus Python script.

Nothing is stored: the image is processed in memory and the result goes back to the browser. The script is
generated, never executed, on the server; the user runs it on a machine with a licensed simulator.
"""

from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.plans import enforce
from app.core.ratelimit import limiter
from app.db.session import get_db
from app.models import UsageRecord, User
from app.services.llm import LLMNotConfigured, LLMProvider, OpenAICompatProvider, get_llm
from app.services.sketch.flowsheet import KINDS, PROPERTY_PACKAGES, SIMULATORS, Flowsheet, build
from app.services.sketch.pipeline import SketchError, analyze

router = APIRouter(prefix="/sketch", tags=["sketch"])

MAX_IMAGE_MB = 8


def get_vision_llm() -> LLMProvider:
    """Vision model for reading the sketch. Uses the chat model's openai_compat endpoint and key."""
    s = get_settings()
    if s.llm_provider != "openai_compat" or not s.sketch_vision_model:
        raise LLMNotConfigured()
    return OpenAICompatProvider(s.sketch_vision_model, s.llm_api_key, s.llm_base_url, timeout=s.llm_timeout_seconds)


def _models(user: User = Depends(get_current_user), llm: LLMProvider = Depends(get_llm), vision: LLMProvider = Depends(get_vision_llm)) -> tuple[LLMProvider, LLMProvider]:
    """Resolved after authentication, so anonymous callers get 401, not configuration details."""
    return llm, vision


@router.get("/options")
def options(user: User = Depends(get_current_user)):
    s = get_settings()
    return {
        "simulators": SIMULATORS,
        "kinds": KINDS,
        "property_packages": PROPERTY_PACKAGES,
        "vision_configured": s.llm_provider == "openai_compat" and bool(s.sketch_vision_model),
        "max_image_mb": MAX_IMAGE_MB,
    }


@router.post("/analyze")
async def analyze_sketch(
    file: UploadFile = File(...),
    simulator: Literal["hysys", "aspenplus"] = Form("hysys"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    models: tuple[LLMProvider, LLMProvider] = Depends(_models),
):
    s = get_settings()
    limiter.check(f"upload:{user.id}", s.rate_limit_upload_per_min)
    limiter.check(f"chat:{user.id}", s.rate_limit_chat_per_min)
    enforce(db, user, "ai")
    max_bytes = min(s.max_upload_mb, MAX_IMAGE_MB) * 1024 * 1024
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(413, f"The image exceeds the {min(s.max_upload_mb, MAX_IMAGE_MB)} MB limit.")
    llm, vision = models
    try:
        out = await analyze(vision, llm, data, simulator)
    except SketchError as exc:
        raise HTTPException(422, str(exc)) from exc
    v, t = out["usage"]["vision"], out["usage"]["extraction"]
    db.add(UsageRecord(user_id=user.id, kind="sketch", provider=llm.name, model=f"{v.get('model', '')} + {t.get('model', '')}"[:120], tokens_in=v["tokens_in"] + t["tokens_in"], tokens_out=v["tokens_out"] + t["tokens_out"]))
    db.commit()
    return out


class GenerateIn(BaseModel):
    flowsheet: Flowsheet
    simulator: Literal["hysys", "aspenplus"] = "hysys"


@router.post("/generate")
def generate(body: GenerateIn, user: User = Depends(get_current_user)):
    """Regenerate the script from an edited flowsheet. Deterministic, no AI call."""
    return build(body.flowsheet, body.simulator)
