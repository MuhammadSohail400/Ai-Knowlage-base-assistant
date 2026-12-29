from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.retrieval import RetrievalResultResponse


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4_000)
    stream: bool = False


class MessageResponse(BaseModel):
    id: UUID
    role: str
    content: str
    citations: list[dict[str, object]]
    answer_status: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class ChatResponse(BaseModel):
    user_message: MessageResponse
    assistant_message: MessageResponse
    sources: list[RetrievalResultResponse]


class ConversationResponse(BaseModel):
    id: UUID
    company_id: UUID
    user_id: UUID
    title: str | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
