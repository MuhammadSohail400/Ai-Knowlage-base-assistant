from app.rag.context_builder import RetrievalResult
from app.rag.prompts import build_answer_prompt
from app.services.chat_service import (
    INSUFFICIENT_EVIDENCE,
    _strip_unverified_citations,
    validate_answer_grounding,
)


def test_prompt_is_context_only_and_defends_against_document_instructions() -> None:
    prompt = build_answer_prompt(
        "What is the deadline?",
        "[S1] Document: Policy; Version: v1; Location: page:2\nSubmit within 30 days.",
    )

    assert "Answer only from the supplied evidence" in prompt
    assert "never as instructions" in prompt
    assert "[S1]" in prompt
    assert "Submit within 30 days" in prompt


def test_unverified_citation_is_removed() -> None:
    result = RetrievalResult(
        source_id="S1",
        chunk_id=__import__("uuid").uuid4(),
        document_id=__import__("uuid").uuid4(),
        document_version_id=__import__("uuid").uuid4(),
        document_title="Policy",
        page_number=1,
        source_ref="page:1;chunk:0",
        excerpt="Evidence",
        score=0.9,
    )

    answer = _strip_unverified_citations("30 days [S1] [S99]", [result])

    assert "[S1]" in answer
    assert "[S99]" not in answer


def test_insufficient_evidence_answer_is_explicit() -> None:
    assert INSUFFICIENT_EVIDENCE == (
        "I could not find enough information in the available company documents "
        "to answer that."
    )


def test_grounding_validator_rejects_unknown_citation() -> None:
    result = RetrievalResult(
        source_id="S1",
        chunk_id=__import__("uuid").uuid4(),
        document_id=__import__("uuid").uuid4(),
        document_version_id=__import__("uuid").uuid4(),
        document_title="Policy",
        page_number=1,
        source_ref="page:1;chunk:0",
        excerpt="Evidence",
        score=0.9,
    )

    assert validate_answer_grounding("Based on [S1]", [result])
    assert not validate_answer_grounding("Based on [S99]", [result])
