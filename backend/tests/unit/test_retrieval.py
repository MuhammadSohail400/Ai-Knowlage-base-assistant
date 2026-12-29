from uuid import uuid4

from app.rag.context_builder import RetrievalResult, build_context
from app.rag.query import preprocess_query


def test_query_preprocessing_normalizes_whitespace() -> None:
    assert preprocess_query("  What   is the policy? \n") == "What is the policy?"


def test_context_builder_uses_source_ids_and_respects_budget() -> None:
    results = [
        RetrievalResult(
            source_id="S1",
            chunk_id=uuid4(),
            document_id=uuid4(),
            document_version_id=uuid4(),
            document_title="Policy",
            page_number=1,
            source_ref="page:1;chunk:0",
            excerpt="A" * 50,
            score=0.9,
        ),
        RetrievalResult(
            source_id="S2",
            chunk_id=uuid4(),
            document_id=uuid4(),
            document_version_id=uuid4(),
            document_title="Policy",
            page_number=2,
            source_ref="page:2;chunk:0",
            excerpt="B" * 50,
            score=0.8,
        ),
    ]

    context, selected = build_context(results, max_characters=1_000)

    assert len(selected) == 2
    assert "[S1]" in context
    assert "[S2]" in context
