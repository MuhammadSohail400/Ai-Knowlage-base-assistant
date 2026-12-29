from types import SimpleNamespace

import pytest

from app.integrations.gemini.embeddings import (
    EmbeddingConfigurationError,
    GeminiEmbeddingClient,
)
from app.integrations.pinecone.client import PineconeVectorStore


def test_gemini_embedding_client_validates_api_key() -> None:
    with pytest.raises(EmbeddingConfigurationError):
        GeminiEmbeddingClient("", "gemini-embedding-2", 768)


def test_gemini_embedding_client_validates_response(monkeypatch) -> None:
    client = GeminiEmbeddingClient(
        "test-key",
        "gemini-embedding-2",
        3,
        batch_size=2,
        max_retries=1,
    )
    client.client = SimpleNamespace(
        models=SimpleNamespace(
            embed_content=lambda **kwargs: SimpleNamespace(
                embeddings=[
                    SimpleNamespace(values=[0.1, 0.2, 0.3]),
                    SimpleNamespace(values=[0.2, 0.3, 0.4]),
                ]
            )
        )
    )

    result = client.embed_documents(["one", "two"])

    assert len(result) == 2
    assert len(result[0]) == 3


def test_pinecone_store_validates_index_dimension(monkeypatch) -> None:
    store = PineconeVectorStore("test-key", "test-index", 768)
    store.client = SimpleNamespace(
        list_indexes=lambda: [
            SimpleNamespace(name="test-index", dimension=3072)
        ]
    )

    with pytest.raises(RuntimeError, match="dimension"):
        store.ensure_index()


def test_gemini_query_embedding_uses_search_prefix(monkeypatch) -> None:
    client = GeminiEmbeddingClient(
        "test-key",
        "gemini-embedding-2",
        3,
        max_retries=1,
    )
    captured: list[str] = []

    def embed_documents(texts):
        captured.extend(texts)
        return [[0.1, 0.2, 0.3]]

    client.embed_documents = embed_documents
    client.embed_query("What is the policy?")

    assert captured == ["task: search result | query: What is the policy?"]
