import httpx
import pytest
from sqlalchemy.exc import OperationalError

from app.api.v1.routes import health
from app.main import app


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.anyio
async def test_liveness_does_not_require_database() -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.anyio
async def test_readiness_reports_database_available(monkeypatch) -> None:
    monkeypatch.setattr(health, "check_database", lambda: None)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "dependencies": {"postgres": "ok"},
    }


@pytest.mark.anyio
async def test_readiness_returns_503_without_leaking_database_error(monkeypatch) -> None:
    def fail_database_check() -> None:
        raise OperationalError("connect", {}, RuntimeError("secret connection detail"))

    monkeypatch.setattr(health, "check_database", fail_database_check)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/health/ready")

    assert response.status_code == 503
    assert response.json()["detail"] == {
        "status": "not_ready",
        "dependencies": {"postgres": "unavailable"},
    }
    assert "secret connection detail" not in response.text
