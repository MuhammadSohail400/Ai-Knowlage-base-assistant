from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

from app.models.membership import MembershipRole


class CompanyCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=160)


class CompanySummary(BaseModel):
    id: UUID
    name: str
    slug: str
    role: MembershipRole


class CompanyResponse(BaseModel):
    id: UUID
    name: str
    slug: str
    created_at: datetime
    role: MembershipRole

    model_config = {"from_attributes": True}


class MembershipResponse(BaseModel):
    id: UUID
    company_id: UUID
    user_id: UUID
    role: MembershipRole
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class MembershipUpdateRequest(BaseModel):
    role: MembershipRole | None = None
    revoked: bool | None = None


class MembershipAddRequest(BaseModel):
    email: EmailStr
    role: MembershipRole = MembershipRole.EMPLOYEE
