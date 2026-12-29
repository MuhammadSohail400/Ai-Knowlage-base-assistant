import os

import pytest

from app.core.config import get_settings
from app.integrations.gemini import GeminiEmbeddingClient
from app.integrations.pinecone import PineconeVectorStore


@pytest.mark.integration
@pytest.mark.skipif(
    not (
        os.getenv("RUN_EXTERNAL_INTEGRATION_TESTS") == "1"
        and get_settings().gemini_api_key
        and get_settings().pinecone_api_key
        and get_settings().pinecone_index_name
    ),
    reason="External Gemini/Pinecone credentials are not enabled",
)
def test_real_gemini_and_pinecone_configuration() -> None:
    settings = get_settings()
    embedding = GeminiEmbeddingClient(
        settings.gemini_api_key,
        settings.gemini_embedding_model,
        settings.gemini_embedding_dimensions,
    )
    vectors = embedding.embed_documents(["KnowledgeAI integration smoke test"])
    assert len(vectors) == 1
    assert len(vectors[0]) == settings.gemini_embedding_dimensions

    store = PineconeVectorStore(
        settings.pinecone_api_key,
        settings.pinecone_index_name,
        settings.pinecone_dimension,
    )
    store.ensure_index()
    stats = store.describe_index()
    assert stats["index_name"] == settings.pinecone_index_name
