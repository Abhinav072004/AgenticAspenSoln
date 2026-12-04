import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import audit, get_current_user
from app.db.session import get_db
from app.models import Conversation, Document, Project, SavedCalculation, User
from app.schemas import ConversationOut, DocumentOut, ProjectIn, ProjectOut, ProjectUpdate, SavedCalcOut

router = APIRouter(prefix="/projects", tags=["projects"])


def owned_project(db: Session, user: User, project_id: uuid.UUID | None) -> Project | None:
    """Returns the project if owned by the user; 404 otherwise. None passes through."""
    if project_id is None:
        return None
    p = db.get(Project, project_id)
    if p is None or p.owner_id != user.id:
        raise HTTPException(404, "Project not found")
    return p


@router.get("", response_model=list[ProjectOut])
def list_projects(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(select(Project).where(Project.owner_id == user.id).order_by(Project.updated_at.desc())).all()


@router.post("", response_model=ProjectOut, status_code=201)
def create_project(body: ProjectIn, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = Project(owner_id=user.id, **body.model_dump())
    db.add(p)
    db.flush()
    audit(db, request, user.id, "project_create", "project", str(p.id))
    db.commit()
    return p


@router.get("/{project_id}")
def get_project(project_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = owned_project(db, user, project_id)

    def items(model, order):
        return db.scalars(select(model).where(model.owner_id == user.id, model.project_id == p.id).order_by(order.desc())).all()

    return {
        "project": ProjectOut.model_validate(p),
        "conversations": [ConversationOut.model_validate(c) for c in items(Conversation, Conversation.updated_at)],
        "documents": [DocumentOut.model_validate(d) for d in items(Document, Document.created_at)],
        "calculations": [SavedCalcOut.model_validate(c) for c in items(SavedCalculation, SavedCalculation.created_at)],
    }


@router.patch("/{project_id}", response_model=ProjectOut)
def update_project(project_id: uuid.UUID, body: ProjectUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = owned_project(db, user, project_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(p, k, v)
    db.commit()
    return p


@router.delete("/{project_id}", status_code=204)
def delete_project(project_id: uuid.UUID, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = owned_project(db, user, project_id)
    db.delete(p)  # linked items keep existing (project_id SET NULL)
    audit(db, request, user.id, "project_delete", "project", str(project_id))
    db.commit()
    return Response(status_code=204)
