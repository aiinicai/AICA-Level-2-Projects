from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

from tax_core.models import JobStatus, JobType, UserRole


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    id: UUID
    email: EmailStr
    full_name: str
    role: UserRole
    org_id: UUID

    model_config = {"from_attributes": True}


class ClientCreate(BaseModel):
    name: str
    pan: str | None = None
    gstin: str | None = None
    fy_start: date | None = None
    settings: dict = Field(default_factory=dict)


class ClientOut(BaseModel):
    id: UUID
    name: str
    pan: str | None
    gstin: str | None
    settings: dict

    model_config = {"from_attributes": True}


class JobOut(BaseModel):
    id: UUID
    job_type: JobType
    status: JobStatus
    progress: int
    message: str | None
    params: dict = Field(default_factory=dict)
    result: dict
    created_at: datetime

    model_config = {"from_attributes": True}