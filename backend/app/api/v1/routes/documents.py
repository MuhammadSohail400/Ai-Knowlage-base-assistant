from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_membership
from app.db.session import get_db
from app.models.document import Document, DocumentStatus
from app.models.document_chunk import DocumentChunk
from app.models.document_version import DocumentVersion
from app.models.membership import Membership, MembershipRole
from app.schemas.document import (
    DocumentChunkResponse,
    DocumentResponse,
    DocumentVersionResponse,
)
from app.services.document_service import (
    DocumentProcessingError,
    delete_document,
    reindex_document,
    retry_document,
    upload_document,
)

router = APIRouter(prefix="/companies", tags=["documents"])


def _require_admin(membership: Membership) -> None:
    if membership.role != MembershipRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "ADMIN_REQUIRED"},
        )


def _document(
    company_id: UUID,
    document_id: UUID,
    db: Session,
) -> Document:
    document = db.scalar(
        select(Document).where(
            Document.company_id == company_id,
            Document.id == document_id,
            Document.status != DocumentStatus.DELETED,
        )
    )
    if document is None:
        raise HTTPException(status_code=404, detail={"code": "DOCUMENT_NOT_FOUND"})
    return document


def _latest_version(db: Session, document_id: UUID) -> DocumentVersion | None:
    return db.scalar(
        select(DocumentVersion)
        .where(DocumentVersion.document_id == document_id)
        .order_by(DocumentVersion.version_number.desc())
        .limit(1)
    )


def _document_response(db: Session, document: Document) -> DocumentResponse:
    latest_version = _latest_version(db, document.id)
    return DocumentResponse(
        id=document.id,
        company_id=document.company_id,
        title=document.title,
        original_filename=document.original_filename,
        status=document.status.value,
        active_version_id=document.active_version_id,
        created_at=document.created_at,
        updated_at=document.updated_at,
        latest_version=(
            DocumentVersionResponse.model_validate(latest_version)
            if latest_version
            else None
        ),
    )


@router.post("/{company_id}/documents", response_model=DocumentResponse, status_code=201)
async def upload(
    company_id: UUID,
    file: Annotated[UploadFile, File()],
    membership: Annotated[Membership, Depends(get_membership)],
    db: Annotated[Session, Depends(get_db)],
    title: str | None = None,
) -> DocumentResponse:
    _require_admin(membership)
    try:
        document = await upload_document(
            db,
            company_id,
            membership.user_id,
            file,
            title,
        )
    except DocumentProcessingError as exc:
        raise HTTPException(
            status_code=400,
            detail={"code": exc.code, "message": exc.detail},
        ) from exc
    return _document_response(db, document)


@router.get("/{company_id}/documents", response_model=list[DocumentResponse])
def list_documents(
    company_id: UUID,
    membership: Annotated[Membership, Depends(get_membership)],
    db: Annotated[Session, Depends(get_db)],
) -> list[DocumentResponse]:
    del membership
    documents = db.scalars(
        select(Document)
        .where(
            Document.company_id == company_id,
            Document.status != DocumentStatus.DELETED,
        )
        .order_by(Document.created_at.desc())
    )
    return [_document_response(db, document) for document in documents]


@router.get("/{company_id}/documents/{document_id}", response_model=DocumentResponse)
def get_document(
    company_id: UUID,
    document_id: UUID,
    membership: Annotated[Membership, Depends(get_membership)],
    db: Annotated[Session, Depends(get_db)],
) -> DocumentResponse:
    del membership
    document = _document(company_id, document_id, db)
    return _document_response(db, document)


@router.get(
    "/{company_id}/documents/{document_id}/chunks",
    response_model=list[DocumentChunkResponse],
)
def list_chunks(
    company_id: UUID,
    document_id: UUID,
    membership: Annotated[Membership, Depends(get_membership)],
    db: Annotated[Session, Depends(get_db)],
) -> list[DocumentChunkResponse]:
    del membership
    document = _document(company_id, document_id, db)
    chunks = db.scalars(
        select(DocumentChunk)
        .where(DocumentChunk.document_id == document.id)
        .order_by(DocumentChunk.chunk_ordinal)
    )
    return [DocumentChunkResponse.model_validate(chunk) for chunk in chunks]


@router.post("/{company_id}/documents/{document_id}/retry", response_model=DocumentResponse)
def retry(
    company_id: UUID,
    document_id: UUID,
    membership: Annotated[Membership, Depends(get_membership)],
    db: Annotated[Session, Depends(get_db)],
) -> DocumentResponse:
    _require_admin(membership)
    document = _document(company_id, document_id, db)
    try:
        retry_document(db, document)
    except DocumentProcessingError as exc:
        raise HTTPException(
            status_code=409,
            detail={"code": exc.code, "message": exc.detail},
        ) from exc
    return _document_response(db, document)


@router.post("/{company_id}/documents/{document_id}/reindex", response_model=DocumentResponse)
def reindex(
    company_id: UUID,
    document_id: UUID,
    membership: Annotated[Membership, Depends(get_membership)],
    db: Annotated[Session, Depends(get_db)],
) -> DocumentResponse:
    _require_admin(membership)
    document = _document(company_id, document_id, db)
    try:
        reindex_document(db, document)
    except DocumentProcessingError as exc:
        raise HTTPException(
            status_code=409,
            detail={"code": exc.code, "message": exc.detail},
        ) from exc
    return _document_response(db, document)


@router.delete("/{company_id}/documents/{document_id}", status_code=204)
def delete(
    company_id: UUID,
    document_id: UUID,
    membership: Annotated[Membership, Depends(get_membership)],
    db: Annotated[Session, Depends(get_db)],
) -> None:
    _require_admin(membership)
    document = _document(company_id, document_id, db)
    delete_document(db, document)
