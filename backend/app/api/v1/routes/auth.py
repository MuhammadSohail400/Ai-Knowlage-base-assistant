from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import (
    LoginRequest,
    LoginResponse,
    RefreshRequest,
    RefreshResponse,
    RegisterRequest,
    RegisterResponse,
    UserResponse,
)
from app.schemas.company import CompanySummary
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=RegisterResponse, status_code=201)
def register(
    payload: RegisterRequest,
    db: Annotated[Session, Depends(get_db)],
) -> RegisterResponse:
    try:
        user, company, access, refresh, expires = auth_service.register(
            db,
            payload.email,
            payload.password,
            payload.display_name,
            payload.company_name,
        )
    except ValueError as exc:
        if str(exc) == "EMAIL_EXISTS":
            raise HTTPException(
                status_code=409,
                detail={"code": "EMAIL_EXISTS"},
            ) from exc
        raise

    return RegisterResponse(
        user=UserResponse.model_validate(user),
        company=CompanySummary(
            id=company.id,
            name=company.name,
            slug=company.slug,
            role="admin",
        ),
        access_token=access,
        refresh_token=refresh,
        expires_in=expires,
    )


@router.post("/login", response_model=LoginResponse)
def login(
    payload: LoginRequest,
    db: Annotated[Session, Depends(get_db)],
) -> LoginResponse:
    try:
        user, access, refresh, expires = auth_service.login(
            db,
            payload.email,
            payload.password,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_CREDENTIALS"},
        ) from exc

    return LoginResponse(
        user=UserResponse.model_validate(user),
        access_token=access,
        refresh_token=refresh,
        expires_in=expires,
    )


@router.post("/refresh", response_model=RefreshResponse)
def refresh(
    payload: RefreshRequest,
    db: Annotated[Session, Depends(get_db)],
) -> RefreshResponse:
    try:
        access, refresh_token, expires = auth_service.refresh(db, payload.refresh_token)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_REFRESH_TOKEN"},
        ) from exc

    return RefreshResponse(
        access_token=access,
        refresh_token=refresh_token,
        expires_in=expires,
    )


@router.post("/logout", status_code=204)
def logout(
    payload: RefreshRequest,
    db: Annotated[Session, Depends(get_db)],
) -> None:
    auth_service.logout(db, payload.refresh_token)


@router.get("/me", response_model=UserResponse)
def me(current_user: Annotated[User, Depends(get_current_user)]) -> UserResponse:
    return UserResponse.model_validate(current_user)
