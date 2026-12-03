import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import audit, get_current_user
from app.api.routes.projects import owned_project
from app.calculators import CALCULATORS, REGISTRY, CalculationError, run
from app.db.session import get_db
from app.models import SavedCalculation, User
from app.schemas import CalcRunIn, CalcSaveIn, SavedCalcOut

router = APIRouter(tags=["calculators"])


def _calc(calc_id: str):
    c = REGISTRY.get(calc_id)
    if c is None:
        raise HTTPException(404, "Calculator not found")
    return c


def _run(calc_id: str, inputs: dict) -> dict:
    try:
        return run(_calc(calc_id), inputs)
    except CalculationError as exc:
        raise HTTPException(422, {"message": str(exc), "field": exc.field}) from exc


@router.get("/calculators")
def list_calculators():
    return {"calculators": [c.public(full=False) for c in CALCULATORS]}


@router.get("/calculators/{calc_id}")
def get_calculator(calc_id: str):
    return _calc(calc_id).public()


@router.post("/calculators/{calc_id}/run")
def run_calculator(calc_id: str, body: CalcRunIn):
    """Public: calculations are deterministic and store nothing."""
    return _run(calc_id, body.inputs)


@router.get("/calculations", response_model=list[SavedCalcOut])
def list_saved(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(select(SavedCalculation).where(SavedCalculation.owner_id == user.id).order_by(SavedCalculation.created_at.desc()).limit(500)).all()


@router.post("/calculations", response_model=SavedCalcOut, status_code=201)
def save_calculation(body: CalcSaveIn, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    owned_project(db, user, body.project_id)
    result = _run(body.calculator_id, body.inputs)  # recompute server-side; never trust client results
    calc = _calc(body.calculator_id)
    sc = SavedCalculation(
        owner_id=user.id,
        project_id=body.project_id,
        calculator_id=body.calculator_id,
        title=body.title.strip() or calc.name,
        inputs=body.inputs,
        result=result,
    )
    db.add(sc)
    db.flush()
    audit(db, request, user.id, "calculation_save", "calculation", str(sc.id), calculator=body.calculator_id)
    db.commit()
    return sc


@router.get("/calculations/{cid}", response_model=SavedCalcOut)
def get_saved(cid: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sc = db.get(SavedCalculation, cid)
    if sc is None or sc.owner_id != user.id:
        raise HTTPException(404, "Calculation not found")
    return sc


@router.delete("/calculations/{cid}", status_code=204)
def delete_saved(cid: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sc = db.get(SavedCalculation, cid)
    if sc is None or sc.owner_id != user.id:
        raise HTTPException(404, "Calculation not found")
    db.delete(sc)
    db.commit()
    return Response(status_code=204)
