import json
import re
from collections.abc import AsyncIterator
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.integrations.gemini.generation import GeminiGenerationClient
from app.models.conversation import Conversation
from app.models.message import Message, MessageRole
from app.rag.context_builder import RetrievalResult
from app.rag.prompts import build_answer_prompt
from app.services.retrieval_service import retrieve

INSUFFICIENT_EVIDENCE = (
    "I could not find enough information in the available company documents "
    "to answer that."
)


def _generation_client() -> GeminiGenerationClient:
    settings = get_settings()
    return GeminiGenerationClient(
        settings.gemini_api_key,
        settings.gemini_generation_model,
        settings.gemini_max_output_tokens,
        settings.gemini_request_timeout_seconds,
    )


def _history(db: Session, conversation_id: UUID) -> str:
    messages = list(
        db.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.desc())
            .limit(6)
        )
    )
    return "\n".join(
        f"{message.role.value}: {message.content}"
        for message in reversed(messages)
    )


def _citations(results: list[RetrievalResult]) -> list[dict[str, object]]:
    return [result.to_dict() for result in results]


def _strip_unverified_citations(answer: str, results: list[RetrievalResult]) -> str:
    allowed = {f"[{result.source_id}]" for result in results}
    return re.sub(
        r"\[(S\d+)\]",
        lambda match: match.group(0) if match.group(0) in allowed else "",
        answer,
    )


def validate_answer_grounding(answer: str, results: list[RetrievalResult]) -> bool:
    if not results:
        return answer.strip() == INSUFFICIENT_EVIDENCE
    cited_ids = set(re.findall(r"\[(S\d+)\]", answer))
    allowed_ids = {result.source_id for result in results}
    return cited_ids.issubset(allowed_ids)


def answer_question(
    db: Session,
    company_id: UUID,
    conversation: Conversation,
    question: str,
) -> tuple[Message, Message, list[RetrievalResult]]:
    normalized, context, results, _ = retrieve(db, company_id, question)
    user_message = Message(
        company_id=company_id,
        conversation_id=conversation.id,
        role=MessageRole.USER,
        content=question,
        citations=[],
        answer_status="question",
    )
    db.add(user_message)
    db.flush()

    if not results:
        answer = INSUFFICIENT_EVIDENCE
        answer_status = "insufficient_evidence"
        citations: list[dict[str, object]] = []
    else:
        prompt = build_answer_prompt(
            normalized,
            context,
            _history(db, conversation.id),
        )
        answer = _strip_unverified_citations(
            _generation_client().generate(prompt),
            results,
        )
        answer_status = "grounded"
        citations = _citations(results)

    assistant_message = Message(
        company_id=company_id,
        conversation_id=conversation.id,
        role=MessageRole.ASSISTANT,
        content=answer,
        citations=citations,
        answer_status=answer_status,
        model_name=get_settings().gemini_generation_model,
    )
    db.add(assistant_message)
    db.commit()
    db.refresh(user_message)
    db.refresh(assistant_message)
    return user_message, assistant_message, results


async def stream_answer(
    db: Session,
    company_id: UUID,
    conversation: Conversation,
    question: str,
) -> AsyncIterator[str]:
    user_message = Message(
        company_id=company_id,
        conversation_id=conversation.id,
        role=MessageRole.USER,
        content=question,
        citations=[],
        answer_status="question",
    )
    db.add(user_message)
    db.flush()
    normalized, context, results, _ = retrieve(db, company_id, question)
    if not results:
        assistant_message = Message(
            company_id=company_id,
            conversation_id=conversation.id,
            role=MessageRole.ASSISTANT,
            content=INSUFFICIENT_EVIDENCE,
            citations=[],
            answer_status="insufficient_evidence",
            model_name=get_settings().gemini_generation_model,
        )
        db.add(assistant_message)
        db.commit()
        yield f"event: message_complete\ndata: {json.dumps({'answer_status': 'insufficient_evidence', 'content': INSUFFICIENT_EVIDENCE, 'citations': []})}\n\n"
        return

    prompt = build_answer_prompt(normalized, context, _history(db, conversation.id))
    full_answer: list[str] = []
    for chunk in _generation_client().stream(prompt):
        full_answer.append(chunk)
        yield f"event: token\ndata: {json.dumps({'text': chunk})}\n\n"

    answer = _strip_unverified_citations(
        "".join(full_answer),
        results,
    )
    citations = _citations(results)
    assistant_message = Message(
        company_id=company_id,
        conversation_id=conversation.id,
        role=MessageRole.ASSISTANT,
        content=answer,
        citations=citations,
        answer_status="grounded",
        model_name=get_settings().gemini_generation_model,
    )
    db.add(assistant_message)
    db.commit()
    yield f"event: message_complete\ndata: {json.dumps({'answer_status': 'grounded', 'content': answer, 'citations': citations})}\n\n"
