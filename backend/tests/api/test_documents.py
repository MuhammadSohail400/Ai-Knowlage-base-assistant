import os
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import fitz
import httpx
import pytest
from sqlalchemy import delete

from app.core.security import create_access_token
from app.db.session import SessionLocal
from app.main import app
from app.models.company import Company
from app.models.document import Document
from app.models.membership import Membership, MembershipRole
from app.models.user import User
from app.services import document_service


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(autouse=True)
def require_postgres() -> None:
    if os.getenv("RUN_POSTGRES_INTEGRATION_TESTS") != "1":
        pytest.skip("Set RUN_POSTGRES_INTEGRATION_TESTS=1 for database-backed API tests")


@pytest.fixture
def test_context(tmp_path: Path):
    with SessionLocal() as db:
        user = User(
            email=f"docs-{uuid4().hex}@example.com",
            password_hash="test-only-not-used",
            display_name="Document Test",
        )
        db.add(user)
        db.flush()
        company = Company(
            name=f"Document Company {uuid4().hex[:8]}",
            slug=f"document-company-{uuid4().hex}",
            created_by_user_id=user.id,
        )
        db.add(company)
        db.flush()
        membership = Membership(
            company_id=company.id,
            user_id=user.id,
            role=MembershipRole.ADMIN,
        )
        db.add(membership)
        db.commit()
        user_id = user.id
        company_id = company.id

    access_token, _ = create_access_token(user_id)
    original_settings = document_service.get_settings
    document_service.get_settings = lambda: SimpleNamespace(
        max_upload_bytes=20_971_520,
        local_upload_dir=str(tmp_path),
        chunk_size=120,
        chunk_overlap=20,
        gemini_api_key=None,
        gemini_embedding_model="gemini-embedding-2",
        gemini_embedding_dimensions=768,
        embedding_batch_size=16,
        embedding_max_retries=1,
        pinecone_api_key=None,
        pinecone_index_name="test",
        pinecone_namespace_prefix="company-",
        pinecone_dimension=768,
    )
    original_embedding_client = document_service._embedding_client
    original_vector_store = document_service._vector_store
    document_service._embedding_client = lambda: SimpleNamespace(
        model="gemini-embedding-2",
        dimensions=768,
        embed_documents_for_indexing=lambda texts: [[0.1] * 768 for _ in texts],
    )
    document_service._vector_store = lambda: SimpleNamespace(
        ensure_index=lambda: None,
        upsert=lambda namespace, vectors: None,
        delete_by_filter=lambda namespace, filter_: None,
    )

    yield {
        "access_token": access_token,
        "company_id": company_id,
        "user_id": user_id,
    }

    document_service.get_settings = original_settings
    document_service._embedding_client = original_embedding_client
    document_service._vector_store = original_vector_store
    with SessionLocal() as db:
        db.execute(delete(Membership).where(Membership.user_id == user_id))
        db.execute(delete(Document).where(Document.company_id == company_id))
        db.execute(delete(Company).where(Company.id == company_id))
        db.execute(delete(User).where(User.id == user_id))
        db.commit()


def make_pdf() -> bytes:
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), "This is a page-level source passage.")
    data = document.tobytes()
    document.close()
    return data


@pytest.mark.anyio
async def test_upload_lists_retrieves_chunks_and_deletes_document(
    test_context: dict,
) -> None:
    headers = {
        "Authorization": f"Bearer {test_context['access_token']}"
    }
    company_id = test_context["company_id"]

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        upload = await client.post(
            f"/api/v1/companies/{company_id}/documents",
            headers=headers,
            params={"title": "Policy"},
            files={
                "file": (
                    "policy.pdf",
                    make_pdf(),
                    "application/pdf",
                )
            },
        )
        assert upload.status_code == 201
        document = upload.json()
        assert document["latest_version"]["processing_status"] == "indexed"
        assert document["active_version_id"] is not None

        reindexed = await client.post(
            f"/api/v1/companies/{company_id}/documents/{document['id']}/reindex",
            headers=headers,
        )
        assert reindexed.status_code == 200
        assert reindexed.json()["latest_version"]["version_number"] == 2
        assert reindexed.json()["latest_version"]["processing_status"] == "indexed"
        assert reindexed.json()["latest_version"]["embedding_model"] == "gemini-embedding-2"
        assert reindexed.json()["latest_version"]["embedding_dimensions"] == 768

        chunks = await client.get(
            f"/api/v1/companies/{company_id}/documents/{document['id']}/chunks",
            headers=headers,
        )
        assert chunks.status_code == 200
        assert chunks.json()[0]["page_number"] == 1
        assert "page-level source" in chunks.json()[0]["content"]

        deleted = await client.delete(
            f"/api/v1/companies/{company_id}/documents/{document['id']}",
            headers=headers,
        )
        assert deleted.status_code == 204


@pytest.mark.anyio
async def test_upload_rejects_unsupported_and_oversized_files(
    test_context: dict,
) -> None:
    headers = {
        "Authorization": f"Bearer {test_context['access_token']}"
    }
    company_id = test_context["company_id"]

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        unsupported = await client.post(
            f"/api/v1/companies/{company_id}/documents",
            headers=headers,
            files={"file": ("notes.csv", b"a,b", "text/csv")},
        )
        assert unsupported.status_code == 400
        assert unsupported.json()["detail"]["code"] == "UNSUPPORTED_FILE_TYPE"

        oversized = await client.post(
            f"/api/v1/companies/{company_id}/documents",
            headers=headers,
            files={"file": ("notes.txt", b"x" * 20_971_521, "text/plain")},
        )
        assert oversized.status_code == 400
        assert oversized.json()["detail"]["code"] == "FILE_TOO_LARGE"


@pytest.mark.anyio
async def test_corrupt_pdf_is_recorded_as_failed(
    test_context: dict,
) -> None:
    headers = {
        "Authorization": f"Bearer {test_context['access_token']}"
    }
    company_id = test_context["company_id"]

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        upload = await client.post(
            f"/api/v1/companies/{company_id}/documents",
            headers=headers,
            files={
                "file": (
                    "broken.pdf",
                    b"%PDF-1.7\nbroken document",
                    "application/pdf",
                )
            },
        )
        assert upload.status_code == 201
        assert upload.json()["latest_version"]["processing_status"] == "failed"
        assert upload.json()["latest_version"]["error_code"] == "PROCESSING_FAILED"
