import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import audit, get_current_user
from app.api.routes.projects import owned_project
from app.calculators import CALCULATORS, REGISTRY, CalculationError, run
from app.calculators.units import UNIT_CATEGORIES, convert
from app.db.session import get_db
from app.models import SavedCalculation, User
from app.schemas import CalcRunIn, CalcSaveIn, SavedCalcOut, SweepIn, UnitConvertIn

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


@router.post("/calculators/{calc_id}/sweep")
def sweep(calc_id: str, body: SweepIn):
    """Sensitivity: runs the calculator across a range of one numeric input. Points that fail validation are null."""
    c = _calc(calc_id)
    f = next((x for x in c.inputs if x.key == body.vary and x.kind == "number"), None)
    if f is None:
        raise HTTPException(422, {"message": "Choose a numeric input to vary.", "field": "vary"})
    unit = body.unit or (f.units[0] if f.units else f.unit)
    if unit not in (f.units or ((f.unit,) if f.unit else ("",))):
        raise HTTPException(422, {"message": f"Unit '{unit}' is not supported for {f.label}.", "field": "unit"})
    xs = [body.start + (body.stop - body.start) * i / (body.points - 1) for i in range(body.points)]
    series: dict[str, dict] = {}
    errors: list[str | None] = []
    for i, x in enumerate(xs):
        inputs = {**body.inputs, body.vary: {"value": x, "unit": unit}}
        try:
            res = run(c, inputs)
            errors.append(None)
        except CalculationError as exc:
            res = {"outputs": []}
            errors.append(str(exc))
        for o in res["outputs"]:
            if isinstance(o["value"], int | float) and not isinstance(o["value"], bool):
                s_ = series.setdefault(o["key"], {"key": o["key"], "label": o["label"], "unit": o["unit"], "primary": o["primary"], "values": [None] * len(xs)})
                s_["values"][i] = o["value"]
    return {"x": xs, "x_label": f.label, "x_unit": unit, "outputs": list(series.values()), "errors": errors}


@router.get("/units")
def unit_categories():
    return {"categories": [{"name": k, "units": list(v)} for k, v in UNIT_CATEGORIES.items()]}


@router.post("/units/convert")
def unit_convert(body: UnitConvertIn):
    try:
        return convert(body.value, body.from_unit, body.to_unit)
    except CalculationError as exc:
        raise HTTPException(422, {"message": str(exc), "field": "to_unit"}) from exc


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
