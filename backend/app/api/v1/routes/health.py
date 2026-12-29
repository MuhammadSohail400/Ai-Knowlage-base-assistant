import logging
from typing import Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from app.db.session import check_database

logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: Literal["ok"]


class ReadinessResponse(BaseModel):
    status: Literal["ready"]
    dependencies: dict[str, Literal["ok"]]


@router.get("/health/live", response_model=HealthResponse)
def liveness() -> HealthResponse:
    return HealthResponse(status="ok")


@router.get("/health/ready", response_model=ReadinessResponse)
def readiness() -> ReadinessResponse:
    try:
        check_database()
    except SQLAlchemyError as exc:
        logger.warning("PostgreSQL readiness check failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "status": "not_ready",
                "dependencies": {"postgres": "unavailable"},
            },
        ) from exc

    return ReadinessResponse(
        status="ready",
        dependencies={"postgres": "ok"},
    )
