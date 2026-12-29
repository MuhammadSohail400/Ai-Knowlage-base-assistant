from types import SimpleNamespace
from uuid import uuid4

from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.document_version import DocumentVersion
from app.services import retrieval_service


class FakeDb:
    def __init__(self, values: list[object]) -> None:
        self.values = iter(values)

    def scalar(self, statement):
        del statement
        return next(self.values)


def test_retrieval_filters_by_company_and_builds_context(monkeypatch) -> None:
    company_id = uuid4()
    document_id = uuid4()
    version_id = uuid4()
    chunk_id = uuid4()

    chunk = SimpleNamespace(
        id=chunk_id,
        company_id=company_id,
        document_id=document_id,
        document_version_id=version_id,
        vector_id=f"{version_id}:{chunk_id}",
        page_number=3,
        source_ref="page:3;chunk:0",
        content="Employees submit expenses within 30 days.",
    )
    document = SimpleNamespace(
        id=document_id,
        company_id=company_id,
        active_version_id=version_id,
        title="Expense Policy",
    )
    version = SimpleNamespace(id=version_id, company_id=company_id)
    db = FakeDb([chunk, document, version])

    monkeypatch.setattr(
        retrieval_service,
        "_embedding_client",
        lambda: SimpleNamespace(
            embed_query=lambda question: [0.1, 0.2, 0.3]
        ),
    )
    monkeypatch.setattr(
        retrieval_service,
        "_vector_store",
        lambda: SimpleNamespace(
            query=lambda **kwargs: [
                {
                    "id": f"{version_id}:{chunk_id}",
                    "score": 0.91,
                    "metadata": {
                        "company_id": str(company_id),
                        "document_id": str(document_id),
                        "document_version_id": str(version_id),
                        "chunk_id": str(chunk_id),
                        "is_active_version": True,
                    },
                }
            ]
        ),
    )

    normalized, context, results, namespace = retrieval_service.retrieve(
        db,
        company_id,
        "  When must expenses be submitted? ",
    )

    assert normalized == "When must expenses be submitted?"
    assert namespace == f"company-{company_id}"
    assert len(results) == 1
    assert results[0].document_title == "Expense Policy"
    assert "30 days" in context


def test_retrieval_rejects_cross_tenant_match(monkeypatch) -> None:
    company_id = uuid4()
    other_company_id = uuid4()
    db = FakeDb([])

    monkeypatch.setattr(
        retrieval_service,
        "_embedding_client",
        lambda: SimpleNamespace(embed_query=lambda question: [0.1]),
    )
    monkeypatch.setattr(
        retrieval_service,
        "_vector_store",
        lambda: SimpleNamespace(
            query=lambda **kwargs: [
                {
                    "score": 0.95,
                    "metadata": {
                        "company_id": str(other_company_id),
                        "document_id": str(uuid4()),
                        "document_version_id": str(uuid4()),
                        "chunk_id": str(uuid4()),
                    },
                }
            ]
        ),
    )

    _, context, results, _ = retrieval_service.retrieve(
        db,
        company_id,
        "private policy",
    )

    assert context == ""
    assert results == []
