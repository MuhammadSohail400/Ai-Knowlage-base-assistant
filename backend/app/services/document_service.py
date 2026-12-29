import hashlib
import logging
import zipfile
from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import UploadFile
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.ingestion.chunker import chunk_pages
from app.ingestion.extractors.docx import DocxExtractor
from app.ingestion.extractors.pdf import PdfExtractor
from app.ingestion.extractors.txt import TxtExtractor
from app.ingestion.types import ExtractedPage
from app.integrations.storage.local import LocalFileStorage
from app.integrations.gemini import GeminiEmbeddingClient
from app.integrations.pinecone import PineconeVectorStore
from app.models.document import Document, DocumentStatus
from app.models.document_chunk import DocumentChunk
from app.models.document_version import DocumentVersion, ProcessingStatus


ALLOWED_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
}
logger = logging.getLogger(__name__)


class DocumentProcessingError(Exception):
    def __init__(self, code: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail


def _validate_extension(filename: str) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_TYPES:
        raise DocumentProcessingError(
            "UNSUPPORTED_FILE_TYPE",
            "Only PDF, DOCX, and TXT files are supported.",
        )
    return suffix


def _validate_signature(extension: str, data: bytes) -> None:
    if extension == ".pdf" and not data.lstrip().startswith(b"%PDF-"):
        raise DocumentProcessingError("INVALID_PDF", "The file is not a valid PDF.")
    if extension == ".txt":
        try:
            data.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            try:
                data.decode("utf-16")
            except UnicodeDecodeError as encoding_error:
                raise DocumentProcessingError(
                    "INVALID_TEXT_ENCODING",
                    "TXT files must use UTF-8 or UTF-16 encoding.",
                ) from encoding_error
    if extension == ".docx":
        try:
            with zipfile.ZipFile(BytesIO(data)) as archive:
                names = set(archive.namelist())
                if "word/document.xml" not in names:
                    raise DocumentProcessingError(
                        "INVALID_DOCX",
                        "The file is not a valid DOCX document.",
                    )
        except zipfile.BadZipFile as exc:
            raise DocumentProcessingError(
                "INVALID_DOCX",
                "The file is not a valid DOCX document.",
            ) from exc


def _extract(extension: str, data: bytes) -> list[ExtractedPage]:
    if extension == ".pdf":
        return PdfExtractor().extract(data)
    if extension == ".docx":
        return DocxExtractor().extract(data)
    return TxtExtractor().extract(data)


def _storage() -> LocalFileStorage:
    settings = get_settings()
    return LocalFileStorage(settings.local_upload_dir)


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


def _namespace(company_id: UUID) -> str:
    return f"{get_settings().pinecone_namespace_prefix}{company_id}"


def _embed_and_upsert(
    db: Session,
    document: Document,
    version: DocumentVersion,
) -> None:
    chunks = list(
        db.scalars(
            select(DocumentChunk)
            .where(DocumentChunk.document_version_id == version.id)
            .order_by(DocumentChunk.chunk_ordinal)
        )
    )
    if not chunks:
        raise DocumentProcessingError(
            "NO_CHUNKS",
            "No chunks are available for embedding.",
        )

    embedding_client = _embedding_client()
    vectors = embedding_client.embed_documents_for_indexing(
        [chunk.content for chunk in chunks]
    )
    vector_store = _vector_store()
    vector_store.ensure_index()

    upserts: list[dict[str, object]] = []
    for chunk, vector in zip(chunks, vectors, strict=True):
        vector_id = f"{version.id}:{chunk.id}"
        chunk.vector_id = vector_id
        upserts.append(
            {
                "id": vector_id,
                "values": vector,
                "metadata": {
                    "company_id": str(document.company_id),
                    "document_id": str(document.id),
                    "document_version_id": str(version.id),
                    "chunk_id": str(chunk.id),
                    "page_number": chunk.page_number,
                    "source_ref": chunk.source_ref,
                    "document_title": document.title,
                    "is_active_version": True,
                },
            }
        )

    vector_store.upsert(_namespace(document.company_id), upserts)
    version.embedding_model = embedding_client.model
    version.embedding_dimensions = embedding_client.dimensions
    document.active_version_id = version.id
    db.commit()


def _new_version(
    db: Session,
    document: Document,
    storage_key: str,
    mime_type: str,
    size_bytes: int,
    sha256: str,
) -> DocumentVersion:
    settings = get_settings()
    version_number = (
        db.scalar(
            select(DocumentVersion.version_number)
            .where(DocumentVersion.document_id == document.id)
            .order_by(DocumentVersion.version_number.desc())
            .limit(1)
        )
        or 0
    ) + 1
    version = DocumentVersion(
        company_id=document.company_id,
        document_id=document.id,
        version_number=version_number,
        storage_key=storage_key,
        mime_type=mime_type,
        size_bytes=size_bytes,
        sha256=sha256,
        chunking_config={
            "chunk_size": settings.chunk_size,
            "overlap": settings.chunk_overlap,
        },
    )
    db.add(version)
    db.flush()
    return version


def _process_version(
    db: Session,
    document: Document,
    version: DocumentVersion,
    data: bytes,
) -> None:
    try:
        version.processing_status = ProcessingStatus.PROCESSING
        db.commit()

        extension = Path(version.storage_key).suffix.lower()
        pages = _extract(extension, data)
        settings = get_settings()
        chunks = chunk_pages(
            pages,
            settings.chunk_size,
            settings.chunk_overlap,
        )
        if not chunks:
            raise DocumentProcessingError(
                "EMPTY_DOCUMENT",
                "No extractable text was found.",
            )

        db.execute(
            delete(DocumentChunk).where(
                DocumentChunk.document_version_id == version.id
            )
        )
        for ordinal, chunk in enumerate(chunks):
            db.add(
                DocumentChunk(
                    company_id=document.company_id,
                    document_id=document.id,
                    document_version_id=version.id,
                    chunk_ordinal=ordinal,
                    page_number=chunk.page_number,
                    page_end=chunk.page_end,
                    source_ref=chunk.source_ref,
                    char_start=chunk.char_start,
                    char_end=chunk.char_end,
                    content_hash=hashlib.sha256(chunk.text.encode("utf-8")).hexdigest(),
                    content=chunk.text,
                )
            )

        db.flush()
        _embed_and_upsert(db, document, version)
        version.processing_status = ProcessingStatus.INDEXED
        version.error_code = None
        version.error_detail = None
        document.status = DocumentStatus.ACTIVE
        db.commit()
    except DocumentProcessingError as exc:
        version.processing_status = ProcessingStatus.FAILED
        version.error_code = exc.code
        version.error_detail = exc.detail
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.exception(
            "Document processing failed",
            extra={"document_version_id": str(version.id)},
        )
        version.processing_status = ProcessingStatus.FAILED
        version.error_code = "PROCESSING_FAILED"
        version.error_detail = "The document could not be processed."
        db.commit()
        return


async def upload_document(
    db: Session,
    company_id: UUID,
    user_id: UUID,
    upload: UploadFile,
    title: str | None,
) -> Document:
    settings = get_settings()
    extension = _validate_extension(upload.filename or "")
    data = await upload.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise DocumentProcessingError("FILE_TOO_LARGE", "The file exceeds the size limit.")
    _validate_signature(extension, data)

    document = Document(
        company_id=company_id,
        title=(title or Path(upload.filename or "Untitled").stem).strip(),
        original_filename=Path(upload.filename or "Untitled").name,
        created_by_user_id=user_id,
    )
    db.add(document)
    db.flush()

    storage_key = f"{uuid4().hex}{extension}"
    _storage().save(company_id, storage_key, data)
    version = _new_version(
        db,
        document,
        storage_key,
        upload.content_type or ALLOWED_TYPES[extension],
        len(data),
        hashlib.sha256(data).hexdigest(),
    )
    db.commit()
    db.refresh(document)
    db.refresh(version)

    _process_version(db, document, version, data)
    db.refresh(document)
    db.refresh(version)
    return document


def reindex_document(db: Session, document: Document) -> Document:
    latest = db.scalar(
        select(DocumentVersion)
        .where(DocumentVersion.document_id == document.id)
        .order_by(DocumentVersion.version_number.desc())
        .limit(1)
    )
    if latest is None:
        raise DocumentProcessingError("DOCUMENT_VERSION_NOT_FOUND", "No source file exists.")
    data = _storage().read(document.company_id, latest.storage_key)
    extension = Path(latest.storage_key).suffix.lower()
    _validate_signature(extension, data)
    version = _new_version(
        db,
        document,
        latest.storage_key,
        latest.mime_type,
        latest.size_bytes,
        latest.sha256,
    )
    db.commit()
    db.refresh(version)
    _process_version(db, document, version, data)
    db.refresh(document)
    db.refresh(version)
    return document


def retry_document(db: Session, document: Document) -> Document:
    latest = db.scalar(
        select(DocumentVersion)
        .where(DocumentVersion.document_id == document.id)
        .order_by(DocumentVersion.version_number.desc())
        .limit(1)
    )
    if latest is None or latest.processing_status != ProcessingStatus.FAILED:
        raise DocumentProcessingError("RETRY_NOT_ALLOWED", "Only failed versions can be retried.")
    data = _storage().read(document.company_id, latest.storage_key)
    _process_version(db, document, latest, data)
    db.refresh(document)
    db.refresh(latest)
    return document


def delete_document(db: Session, document: Document) -> None:
    document.status = DocumentStatus.DELETING
    db.commit()

    versions = list(
        db.scalars(
            select(DocumentVersion).where(DocumentVersion.document_id == document.id)
        )
    )
    for version in versions:
        _storage().delete(document.company_id, version.storage_key)
        vector_store = _vector_store()
        vector_store.delete_by_filter(
            _namespace(document.company_id),
            {
                "$and": [
                    {"company_id": {"$eq": str(document.company_id)}},
                    {"document_id": {"$eq": str(document.id)}},
                ]
            },
        )

    db.execute(
        delete(DocumentChunk).where(DocumentChunk.document_id == document.id)
    )
    db.delete(document)
    db.commit()
