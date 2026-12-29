from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_membership
from app.db.session import get_db
from app.models.membership import Membership, MembershipRole, MembershipStatus
from app.models.user import User
from app.schemas.company import (
    CompanyCreateRequest,
    CompanyResponse,
    CompanySummary,
    MembershipResponse,
    MembershipUpdateRequest,
    MembershipAddRequest,
)
from app.services import company_service

router = APIRouter(prefix="/companies", tags=["companies"])


@router.post("", response_model=CompanyResponse, status_code=201)
def create_company(
    payload: CompanyCreateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> CompanyResponse:
    company = company_service.create_company(db, current_user, payload.name)
    return CompanyResponse(
        id=company.id,
        name=company.name,
        slug=company.slug,
        created_at=company.created_at,
        role=MembershipRole.ADMIN,
    )


@router.get("", response_model=list[CompanySummary])
def list_companies(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[CompanySummary]:
    return [
        CompanySummary(
            id=company.id,
            name=company.name,
            slug=company.slug,
            role=membership.role,
        )
        for company, membership in company_service.list_memberships(db, current_user)
    ]


@router.get("/{company_id}/members", response_model=list[MembershipResponse])
def list_members(
    company_id: UUID,
    membership: Annotated[Membership, Depends(get_membership)],
    db: Annotated[Session, Depends(get_db)],
) -> list[MembershipResponse]:
    if membership.role != MembershipRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "ADMIN_REQUIRED"},
        )
    return [
        MembershipResponse.model_validate(item)
        for item in company_service.list_members(db, company_id)
    ]


@router.post("/{company_id}/members", response_model=MembershipResponse, status_code=201)
def add_member(
    company_id: UUID,
    payload: MembershipAddRequest,
    membership: Annotated[Membership, Depends(get_membership)],
    db: Annotated[Session, Depends(get_db)],
) -> MembershipResponse:
    if membership.role != MembershipRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "ADMIN_REQUIRED"},
        )

    user = db.scalar(select(User).where(User.email == str(payload.email).strip().lower()))
    if user is None:
        raise HTTPException(status_code=404, detail={"code": "USER_NOT_FOUND"})

    existing = db.scalar(
        select(Membership).where(
            Membership.company_id == company_id,
            Membership.user_id == user.id,
        )
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail={"code": "MEMBERSHIP_EXISTS"})

    target = Membership(
        company_id=company_id,
        user_id=user.id,
        role=payload.role,
        status=MembershipStatus.ACTIVE,
    )
    db.add(target)
    db.commit()
    db.refresh(target)
    return MembershipResponse.model_validate(target)


@router.patch("/{company_id}/members/{user_id}", response_model=MembershipResponse)
def update_member(
    company_id: UUID,
    user_id: UUID,
    payload: MembershipUpdateRequest,
    membership: Annotated[Membership, Depends(get_membership)],
    db: Annotated[Session, Depends(get_db)],
) -> MembershipResponse:
    if membership.role != MembershipRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "ADMIN_REQUIRED"},
        )
    if membership.user_id == user_id and payload.role is not None:
        raise HTTPException(
            status_code=409,
            detail={"code": "CANNOT_CHANGE_OWN_ROLE"},
        )

    target = db.scalar(
        select(Membership).where(
            Membership.company_id == company_id,
            Membership.user_id == user_id,
        )
    )
    if target is None:
        raise HTTPException(status_code=404, detail={"code": "MEMBERSHIP_NOT_FOUND"})

    if payload.role is not None:
        target.role = payload.role
    if payload.revoked is True:
        target.status = MembershipStatus.REVOKED
    elif payload.revoked is False:
        target.status = MembershipStatus.ACTIVE
    db.commit()
    db.refresh(target)
    return MembershipResponse.model_validate(target)
