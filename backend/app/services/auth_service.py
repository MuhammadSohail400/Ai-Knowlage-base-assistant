import re
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.models.company import Company
from app.models.membership import Membership, MembershipRole
from app.models.refresh_token import RefreshToken
from app.models.user import User

def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or f"company-{uuid4().hex[:8]}"


def _create_token_pair(db: Session, user: User) -> tuple[str, str, int]:
    access_token, expires_in = create_access_token(user.id)
    raw_refresh, refresh_hash = create_refresh_token()
    settings = get_settings()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=refresh_hash,
            family_id=uuid4(),
            expires_at=datetime.now(UTC)
            + timedelta(seconds=settings.refresh_token_ttl_seconds),
        )
    )
    db.flush()
    return access_token, raw_refresh, expires_in


def register(
    db: Session,
    email: str,
    password: str,
    display_name: str,
    company_name: str,
) -> tuple[User, Company, str, str, int]:
    normalized_email = email.strip().lower()
    if db.scalar(select(User).where(User.email == normalized_email)):
        raise ValueError("EMAIL_EXISTS")

    user = User(
        email=normalized_email,
        password_hash=hash_password(password),
        display_name=display_name.strip(),
    )
    db.add(user)
    db.flush()

    slug = _slugify(company_name)
    while db.scalar(select(Company).where(Company.slug == slug)):
        slug = f"{slug}-{uuid4().hex[:6]}"

    company = Company(
        name=company_name.strip(),
        slug=slug,
        created_by_user_id=user.id,
    )
    db.add(company)
    db.flush()
    db.add(
        Membership(
            company_id=company.id,
            user_id=user.id,
            role=MembershipRole.ADMIN,
        )
    )
    access_token, refresh_token, expires_in = _create_token_pair(db, user)
    db.commit()
    db.refresh(user)
    db.refresh(company)
    return user, company, access_token, refresh_token, expires_in


def login(db: Session, email: str, password: str) -> tuple[User, str, str, int]:
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None or not user.is_active or not verify_password(password, user.password_hash):
        raise ValueError("INVALID_CREDENTIALS")

    access_token, refresh_token, expires_in = _create_token_pair(db, user)
    db.commit()
    return user, access_token, refresh_token, expires_in


def refresh(db: Session, raw_token: str) -> tuple[str, str, int]:
    token_hash = hash_refresh_token(raw_token)
    stored = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    if stored is not None and stored.revoked_at is not None:
        db.execute(
            RefreshToken.__table__.update()
            .where(RefreshToken.family_id == stored.family_id)
            .values(revoked_at=datetime.now(UTC))
        )
        db.commit()
        raise ValueError("INVALID_REFRESH_TOKEN")
    if (
        stored is None
        or stored.expires_at <= datetime.now(UTC)
    ):
        raise ValueError("INVALID_REFRESH_TOKEN")

    stored.revoked_at = datetime.now(UTC)
    access_token, expires_in = create_access_token(stored.user_id)
    new_raw, new_hash = create_refresh_token()
    settings = get_settings()
    replacement = RefreshToken(
        user_id=stored.user_id,
        token_hash=new_hash,
        family_id=stored.family_id,
        expires_at=datetime.now(UTC)
        + timedelta(seconds=settings.refresh_token_ttl_seconds),
    )
    db.add(replacement)
    db.flush()
    stored.replaced_by_id = replacement.id
    db.commit()
    return access_token, new_raw, expires_in


def logout(db: Session, raw_token: str) -> None:
    stored = db.scalar(
        select(RefreshToken).where(
            RefreshToken.token_hash == hash_refresh_token(raw_token)
        )
    )
    if stored is not None:
        stored.revoked_at = datetime.now(UTC)
        db.commit()
