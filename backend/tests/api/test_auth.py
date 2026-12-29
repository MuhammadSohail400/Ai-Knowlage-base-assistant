import os
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import delete

from app.db.session import SessionLocal
from app.main import app
from app.models.company import Company
from app.models.membership import Membership
from app.models.refresh_token import RefreshToken
from app.models.user import User


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def test_email() -> str:
    return f"phase2-{uuid4().hex}@example.com"


@pytest.fixture(autouse=True)
def require_postgres() -> None:
    if os.getenv("RUN_POSTGRES_INTEGRATION_TESTS") != "1":
        pytest.skip("Set RUN_POSTGRES_INTEGRATION_TESTS=1 for database-backed API tests")


@pytest.fixture
def cleanup_email(test_email: str):
    yield test_email
    with SessionLocal() as db:
        user = db.query(User).filter(User.email == test_email).first()
        if user:
            db.execute(delete(RefreshToken).where(RefreshToken.user_id == user.id))
            db.execute(delete(Membership).where(Membership.user_id == user.id))
            companies = db.query(Company).filter(
                Company.created_by_user_id == user.id
            ).all()
            for company in companies:
                db.delete(company)
            db.delete(user)
            db.commit()


async def post_json(client: httpx.AsyncClient, path: str, payload: dict) -> httpx.Response:
    return await client.post(path, json=payload)


@pytest.mark.anyio
async def test_registration_login_refresh_logout_and_workspace(
    test_email: str,
    cleanup_email: str,
) -> None:
    password = "A-strong-test-password-123"
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        registration = await post_json(
            client,
            "/api/v1/auth/register",
            {
                "email": test_email,
                "password": password,
                "display_name": "Phase Two Test",
                "company_name": f"Test Company {uuid4().hex[:8]}",
            },
        )
        assert registration.status_code == 201
        registered = registration.json()
        assert registered["company"]["role"] == "admin"
        access_token = registered["access_token"]
        refresh_token = registered["refresh_token"]

        me = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        assert me.status_code == 200
        assert me.json()["email"] == test_email

        workspaces = await client.get(
            "/api/v1/companies",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        assert workspaces.status_code == 200
        assert workspaces.json()[0]["role"] == "admin"

        login = await post_json(
            client,
            "/api/v1/auth/login",
            {"email": test_email, "password": password},
        )
        assert login.status_code == 200

        refreshed = await post_json(
            client,
            "/api/v1/auth/refresh",
            {"refresh_token": refresh_token},
        )
        assert refreshed.status_code == 200
        assert refreshed.json()["refresh_token"] != refresh_token

        logout = await post_json(
            client,
            "/api/v1/auth/logout",
            {"refresh_token": refreshed.json()["refresh_token"]},
        )
        assert logout.status_code == 204

        reused = await post_json(
            client,
            "/api/v1/auth/refresh",
            {"refresh_token": refreshed.json()["refresh_token"]},
        )
        assert reused.status_code == 401


@pytest.mark.anyio
async def test_authentication_and_workspace_boundaries(
    test_email: str,
    cleanup_email: str,
) -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        unauthorized = await client.get("/api/v1/auth/me")
        assert unauthorized.status_code == 401

        registration = await post_json(
            client,
            "/api/v1/auth/register",
            {
                "email": test_email,
                "password": "A-strong-test-password-123",
                "display_name": "Phase Two Test",
                "company_name": f"Test Company {uuid4().hex[:8]}",
            },
        )
        assert registration.status_code == 201
        company_id = registration.json()["company"]["id"]

        unknown_workspace = await client.get(
            f"/api/v1/companies/{uuid4()}/members",
            headers={
                "Authorization": f"Bearer {registration.json()['access_token']}"
            },
        )
        assert unknown_workspace.status_code == 404

        wrong_password = await post_json(
            client,
            "/api/v1/auth/login",
            {"email": test_email, "password": "not-the-password"},
        )
        assert wrong_password.status_code == 401

        admin_members = await client.get(
            f"/api/v1/companies/{company_id}/members",
            headers={
                "Authorization": f"Bearer {registration.json()['access_token']}"
            },
        )
        assert admin_members.status_code == 200


@pytest.mark.anyio
async def test_employee_cannot_manage_members(
    test_email: str,
    cleanup_email: str,
) -> None:
    employee_email = f"employee-{uuid4().hex}@example.com"
    password = "A-strong-test-password-123"
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        admin_registration = await post_json(
            client,
            "/api/v1/auth/register",
            {
                "email": test_email,
                "password": password,
                "display_name": "Phase Two Admin",
                "company_name": f"Test Company {uuid4().hex[:8]}",
            },
        )
        assert admin_registration.status_code == 201
        company_id = admin_registration.json()["company"]["id"]

        employee_registration = await post_json(
            client,
            "/api/v1/auth/register",
            {
                "email": employee_email,
                "password": password,
                "display_name": "Phase Two Employee",
                "company_name": f"Other Company {uuid4().hex[:8]}",
            },
        )
        assert employee_registration.status_code == 201

        add_employee = await client.post(
            f"/api/v1/companies/{company_id}/members",
            json={"email": employee_email, "role": "employee"},
            headers={
                "Authorization": f"Bearer {admin_registration.json()['access_token']}"
            },
        )
        assert add_employee.status_code == 201

        employee_login = await post_json(
            client,
            "/api/v1/auth/login",
            {"email": employee_email, "password": password},
        )
        employee_members = await client.get(
            f"/api/v1/companies/{company_id}/members",
            headers={
                "Authorization": f"Bearer {employee_login.json()['access_token']}"
            },
        )
        assert employee_members.status_code == 403

    with SessionLocal() as db:
        employee = db.query(User).filter(User.email == employee_email).first()
        if employee:
            db.execute(delete(RefreshToken).where(RefreshToken.user_id == employee.id))
            db.execute(delete(Membership).where(Membership.user_id == employee.id))
            companies = db.query(Company).filter(
                Company.created_by_user_id == employee.id
            ).all()
            for company in companies:
                db.delete(company)
            db.delete(employee)
            db.commit()
