from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class DocumentVersionResponse(BaseModel):
    id: UUID
    version_number: int
    mime_type: str
    size_bytes: int
    sha256: str
    embedding_model: str | None
    embedding_dimensions: int | None
    processing_status: str
    error_code: str | None
    error_detail: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class DocumentResponse(BaseModel):
    id: UUID
    company_id: UUID
    title: str
    original_filename: str
    status: str
    active_version_id: UUID | None
    created_at: datetime
    updated_at: datetime
    latest_version: DocumentVersionResponse | None = None

    model_config = {"from_attributes": True}


class DocumentChunkResponse(BaseModel):
    id: UUID
    chunk_ordinal: int
    page_number: int | None
    page_end: int | None
    source_ref: str
    char_start: int | None
    char_end: int | None
    content_hash: str
    vector_id: str | None
    content: str

    model_config = {"from_attributes": True}
