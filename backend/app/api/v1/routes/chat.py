from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_membership
from app.db.session import get_db
from app.models.conversation import Conversation
from app.models.membership import Membership
from app.schemas.chat import ChatRequest, ChatResponse, ConversationResponse, MessageResponse
from app.services.chat_service import answer_question

router = APIRouter(prefix="/companies", tags=["chat"])


@router.post("/{company_id}/conversations", response_model=ConversationResponse, status_code=201)
def create_conversation(
    company_id: UUID,
    membership: Annotated[Membership, Depends(get_membership)],
    db: Annotated[Session, Depends(get_db)],
) -> ConversationResponse:
    conversation = Conversation(
        company_id=company_id,
        user_id=membership.user_id,
    )
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return ConversationResponse.model_validate(conversation)


@router.get("/{company_id}/conversations", response_model=list[ConversationResponse])
def list_conversations(
    company_id: UUID,
    membership: Annotated[Membership, Depends(get_membership)],
    db: Annotated[Session, Depends(get_db)],
) -> list[ConversationResponse]:
    conversations = db.scalars(
        select(Conversation)
        .where(
            Conversation.company_id == company_id,
            Conversation.user_id == membership.user_id,
        )
        .order_by(Conversation.updated_at.desc())
    )
    return [
        ConversationResponse.model_validate(conversation)
        for conversation in conversations
    ]


def _conversation(
    db: Session,
    company_id: UUID,
    conversation_id: UUID,
    membership: Membership,
) -> Conversation:
    conversation = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.company_id == company_id,
            Conversation.user_id == membership.user_id,
        )
    )
    if conversation is None:
        raise HTTPException(status_code=404, detail={"code": "CONVERSATION_NOT_FOUND"})
    return conversation


@router.post(
    "/{company_id}/conversations/{conversation_id}/messages",
    response_model=ChatResponse,
)
def ask(
    company_id: UUID,
    conversation_id: UUID,
    payload: ChatRequest,
    membership: Annotated[Membership, Depends(get_membership)],
    db: Annotated[Session, Depends(get_db)],
) -> ChatResponse | StreamingResponse:
    conversation = _conversation(db, company_id, conversation_id, membership)
    if payload.stream:
        from app.services.chat_service import stream_answer

        return StreamingResponse(
            stream_answer(db, company_id, conversation, payload.question),
            media_type="text/event-stream",
        )

    user_message, assistant_message, results = answer_question(
        db,
        company_id,
        conversation,
        payload.question,
    )
    return ChatResponse(
        user_message=MessageResponse.model_validate(user_message),
        assistant_message=MessageResponse.model_validate(assistant_message),
        sources=[
            {
                "source_id": result.source_id,
                "document_id": result.document_id,
                "document_version_id": result.document_version_id,
                "document_title": result.document_title,
                "page_number": result.page_number,
                "source_ref": result.source_ref,
                "excerpt": result.excerpt,
                "score": result.score,
            }
            for result in results
        ],
    )
