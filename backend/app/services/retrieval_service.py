from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.integrations.gemini import GeminiEmbeddingClient
from app.integrations.pinecone import PineconeVectorStore
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.document_version import DocumentVersion
from app.rag.context_builder import RetrievalResult, build_context
from app.rag.query import preprocess_query


class RetrievalError(RuntimeError):
    pass


def _embedding_client() -> GeminiEmbeddingClient:
    settings = get_settings()
    return GeminiEmbeddingClient(
        settings.gemini_api_key,
        settings.gemini_embedding_model,
        settings.gemini_embedding_dimensions,
        settings.embedding_batch_size,
        settings.embedding_max_retries,
    )


def _vector_store() -> PineconeVectorStore:
    settings = get_settings()
    return PineconeVectorStore(
        settings.pinecone_api_key,
        settings.pinecone_index_name,
        settings.pinecone_dimension,
    )


def retrieve(
    db: Session,
    company_id: UUID,
    question: str,
    top_k: int | None = None,
) -> tuple[str, str, list[RetrievalResult], str]:
    settings = get_settings()
    normalized_question = preprocess_query(question)
    if not normalized_question:
        raise ValueError("Question cannot be empty")

    query_vector = _embedding_client().embed_query(normalized_question)
    namespace = f"{settings.pinecone_namespace_prefix}{company_id}"
    filter_ = {
        "$and": [
            {"company_id": {"$eq": str(company_id)}},
            {"is_active_version": {"$eq": True}},
        ]
    }
    matches = _vector_store().query(
        namespace=namespace,
        vector=query_vector,
        top_k=top_k or settings.rag_top_k,
        filter_=filter_,
    )

    candidates: list[tuple[dict[str, object], float]] = []
    for match in matches:
        metadata = match.get("metadata")
        if not isinstance(metadata, dict):
            continue
        try:
            score = float(match.get("score", 0.0))
        except (TypeError, ValueError):
            continue
        if score < settings.rag_similarity_threshold:
            continue
        candidates.append((metadata, score))

    results: list[RetrievalResult] = []
    seen_chunk_ids: set[UUID] = set()
    for metadata, score in candidates:
        try:
            metadata_company_id = UUID(str(metadata["company_id"]))
            chunk_id = UUID(str(metadata["chunk_id"]))
            document_id = UUID(str(metadata["document_id"]))
            document_version_id = UUID(str(metadata["document_version_id"]))
        except (KeyError, TypeError, ValueError):
            continue
        if metadata_company_id != company_id:
            continue

        chunk = db.scalar(
            select(DocumentChunk).where(
                DocumentChunk.id == chunk_id,
                DocumentChunk.company_id == company_id,
                DocumentChunk.document_id == document_id,
                DocumentChunk.document_version_id == document_version_id,
                DocumentChunk.vector_id == match_vector_id(metadata, chunk_id),
            )
        )
        document = db.scalar(
            select(Document).where(
                Document.id == document_id,
                Document.company_id == company_id,
                Document.active_version_id == document_version_id,
            )
        )
        version = db.scalar(
            select(DocumentVersion).where(
                DocumentVersion.id == document_version_id,
                DocumentVersion.company_id == company_id,
                DocumentVersion.document_id == document_id,
            )
        )
        if chunk is None or document is None or version is None:
            continue
        if chunk_id in seen_chunk_ids:
            continue

        seen_chunk_ids.add(chunk_id)
        results.append(
            RetrievalResult(
                source_id=f"S{len(results) + 1}",
                chunk_id=chunk.id,
                document_id=document.id,
                document_version_id=version.id,
                document_title=document.title,
                page_number=chunk.page_number,
                source_ref=chunk.source_ref,
                excerpt=chunk.content,
                score=score,
            )
        )

    context, selected = build_context(
        results,
        settings.rag_max_context_characters,
    )
    return normalized_question, context, selected, namespace


def match_vector_id(metadata: dict[str, object], chunk_id: UUID) -> str:
    document_version_id = metadata.get("document_version_id")
    if not document_version_id:
        return f"{chunk_id}"
    return f"{document_version_id}:{chunk_id}"
