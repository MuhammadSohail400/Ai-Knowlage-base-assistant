import re
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.company import Company
from app.models.membership import Membership, MembershipRole, MembershipStatus
from app.models.user import User


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or f"company-{uuid4().hex[:8]}"


def create_company(db: Session, user: User, name: str) -> Company:
    slug = _slugify(name)
    while db.scalar(select(Company).where(Company.slug == slug)):
        slug = f"{slug}-{uuid4().hex[:6]}"
    company = Company(
        name=name.strip(),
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
    db.commit()
    db.refresh(company)
    return company


def list_memberships(db: Session, user: User) -> list[tuple[Company, Membership]]:
    rows = db.execute(
        select(Company, Membership)
        .join(Membership, Membership.company_id == Company.id)
        .where(
            Membership.user_id == user.id,
            Membership.status == MembershipStatus.ACTIVE,
        )
        .order_by(Company.created_at)
    ).all()
    return [(company, membership) for company, membership in rows]


def list_members(db: Session, company_id: UUID) -> list[Membership]:
    return list(
        db.scalars(
            select(Membership)
            .where(Membership.company_id == company_id)
            .order_by(Membership.created_at)
        )
    )
