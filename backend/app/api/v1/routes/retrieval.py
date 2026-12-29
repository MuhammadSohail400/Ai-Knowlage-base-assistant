from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_membership
from app.db.session import get_db
from app.models.membership import Membership
from app.schemas.retrieval import (
    RetrievalRequest,
    RetrievalResponse,
    RetrievalResultResponse,
)
from app.services import retrieval_service

router = APIRouter(prefix="/companies", tags=["retrieval"])


@router.post("/{company_id}/retrieval", response_model=RetrievalResponse)
def retrieve(
    company_id: UUID,
    payload: RetrievalRequest,
    membership: Annotated[Membership, Depends(get_membership)],
    db: Annotated[Session, Depends(get_db)],
) -> RetrievalResponse:
    del membership
    try:
        normalized, context, results, _ = retrieval_service.retrieve(
            db,
            company_id,
            payload.question,
            payload.top_k,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "INVALID_QUERY"},
        ) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "RETRIEVAL_UNAVAILABLE"},
        ) from exc

    return RetrievalResponse(
        question=payload.question,
        normalized_question=normalized,
        source_count=len(results),
        context=context,
        results=[
            RetrievalResultResponse(
                source_id=result.source_id,
                document_id=result.document_id,
                document_version_id=result.document_version_id,
                document_title=result.document_title,
                page_number=result.page_number,
                source_ref=result.source_ref,
                excerpt=result.excerpt,
                score=result.score,
            )
            for result in results
        ],
    )
