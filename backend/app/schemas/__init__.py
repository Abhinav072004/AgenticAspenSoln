import uuid
from datetime import UTC
from datetime import datetime as _dt
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, field_validator

# SQLite returns naive datetimes; all stored times are UTC, so make that explicit in the API.
datetime = Annotated[_dt, AfterValidator(lambda d: d if d.tzinfo else d.replace(tzinfo=UTC))]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ----------------------------------------------------------------- auth / users


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=200)
    full_name: str = Field(default="", max_length=200)
    user_type: str = Field(default="", max_length=50)

    @field_validator("password")
    @classmethod
    def strong_enough(cls, v: str) -> str:
        if v.isdigit() or v.isalpha() or len(set(v)) < 4:
            raise ValueError("Use at least 8 characters with a mix of letters and numbers or symbols.")
        return v


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=200)


class ProfileOut(ORM):
    user_type: str = ""
    institution: str = ""
    domains: list[str] = []
    preferences: dict = {}


class UserOut(ORM):
    id: uuid.UUID
    email: str
    full_name: str
    role: str
    plan: str = "free"
    is_admin: bool = False
    email_verified: bool
    created_at: datetime
    profile: ProfileOut | None = None


class AuthOut(BaseModel):
    user: UserOut
    access_token: str
    token_type: str = "bearer"


class ProfileUpdate(BaseModel):
    full_name: str | None = Field(default=None, max_length=200)
    user_type: str | None = Field(default=None, max_length=50)
    institution: str | None = Field(default=None, max_length=200)
    domains: list[str] | None = None
    preferences: dict | None = None


class VerifyEmailIn(BaseModel):
    token: str = Field(max_length=200)


# ----------------------------------------------------------------- projects


class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=5000)
    domain: str = Field(default="", max_length=80)


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    domain: str | None = Field(default=None, max_length=80)


class ProjectOut(ORM):
    id: uuid.UUID
    name: str
    description: str
    domain: str
    created_at: datetime
    updated_at: datetime


# ----------------------------------------------------------------- conversations

Mode = Literal["general", "research", "review", "simulation", "troubleshooting", "agent"]


class ConversationIn(BaseModel):
    title: str = Field(default="New conversation", max_length=200)
    mode: Mode = "general"
    project_id: uuid.UUID | None = None
    document_ids: list[uuid.UUID] = Field(default_factory=list, max_length=50)


class ConversationUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    mode: Mode | None = None
    project_id: uuid.UUID | None = None
    document_ids: list[uuid.UUID] | None = Field(default=None, max_length=50)


class ConversationOut(ORM):
    id: uuid.UUID
    title: str
    mode: str
    project_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class MessageOut(ORM):
    id: uuid.UUID
    role: str
    content: str
    citations: dict
    model: str
    created_at: datetime


class ConversationDetail(ConversationOut):
    messages: list[MessageOut]
    document_ids: list[uuid.UUID] = []


class MessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=20_000)
    document_ids: list[uuid.UUID] | None = Field(default=None, max_length=50)


# ----------------------------------------------------------------- documents


class DocumentOut(ORM):
    id: uuid.UUID
    filename: str
    size_bytes: int
    status: str
    error: str
    title: str
    authors: list[str]
    abstract: str
    keywords: list[str]
    doi: str
    year: int | None
    page_count: int
    venue: str = ""
    metadata_source: str = "pdf"
    summary: dict
    project_id: uuid.UUID | None
    created_at: datetime


class DocumentUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=1000)
    project_id: uuid.UUID | None = None


class ChunkOut(ORM):
    chunk_index: int
    page_start: int
    page_end: int
    section: str
    text: str


class SearchIn(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    document_ids: list[uuid.UUID] | None = None
    top_k: int = Field(default=8, ge=1, le=30)


# ----------------------------------------------------------------- research intelligence


class ExtractIn(BaseModel):
    document_ids: list[uuid.UUID] = Field(min_length=1, max_length=20)
    template: str = Field(min_length=1, max_length=40)
    force: bool = False


class ExtractionOut(ORM):
    id: uuid.UUID
    document_id: uuid.UUID
    template: str
    status: str
    error: str
    data: dict
    model: str
    updated_at: datetime


class CompareIn(BaseModel):
    document_ids: list[uuid.UUID] = Field(min_length=1, max_length=20)
    template: str = Field(min_length=1, max_length=40)
    include_unverified: bool = False


class CompareExportIn(CompareIn):
    format: Literal["csv", "md"] = "md"


# ----------------------------------------------------------------- calculators


class CalcRunIn(BaseModel):
    inputs: dict[str, Any]


class SweepIn(BaseModel):
    inputs: dict[str, Any] = Field(default_factory=dict)
    vary: str = Field(min_length=1, max_length=40)
    start: float
    stop: float
    unit: str = Field(default="", max_length=40)
    points: int = Field(default=21, ge=2, le=41)


class UnitConvertIn(BaseModel):
    value: float
    from_unit: str = Field(min_length=1, max_length=40)
    to_unit: str = Field(min_length=1, max_length=40)


class CalcSaveIn(BaseModel):
    calculator_id: str = Field(max_length=80)
    title: str = Field(default="", max_length=200)
    inputs: dict[str, Any]
    project_id: uuid.UUID | None = None


class SavedCalcOut(ORM):
    id: uuid.UUID
    calculator_id: str
    title: str
    inputs: dict
    result: dict
    project_id: uuid.UUID | None
    created_at: datetime
