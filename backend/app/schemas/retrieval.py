from uuid import UUID

from pydantic import BaseModel, Field


class RetrievalRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4_000)
    top_k: int | None = Field(default=None, ge=1, le=50)


class RetrievalResultResponse(BaseModel):
    source_id: str
    document_id: UUID
    document_version_id: UUID
    document_title: str
    page_number: int | None
    source_ref: str
    excerpt: str
    score: float


class RetrievalResponse(BaseModel):
    question: str
    normalized_question: str
    source_count: int
    context: str
    results: list[RetrievalResultResponse]
