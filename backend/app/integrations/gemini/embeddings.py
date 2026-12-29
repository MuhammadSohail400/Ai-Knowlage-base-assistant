import math
import time
from collections.abc import Sequence

from google import genai
from google.genai import types
from pydantic import SecretStr


class EmbeddingConfigurationError(RuntimeError):
    pass


class GeminiEmbeddingClient:
    def __init__(
        self,
        api_key: SecretStr | str,
        model: str,
        dimensions: int,
        batch_size: int = 16,
        max_retries: int = 3,
    ) -> None:
        secret = api_key.get_secret_value() if isinstance(api_key, SecretStr) else api_key
        if not secret:
            raise EmbeddingConfigurationError("Gemini API key is not configured")
        self.model = model
        self.dimensions = dimensions
        self.batch_size = batch_size
        self.max_retries = max_retries
        self.client = genai.Client(api_key=secret)

    def embed_document(self, text: str, title: str | None = None) -> list[float]:
        prepared = f"title: {title or 'none'} | text: {text}"
        return self.embed_documents([prepared])[0]

    def embed_query(self, query: str) -> list[float]:
        prepared = f"task: search result | query: {query}"
        return self.embed_documents([prepared])[0]

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        vectors: list[list[float]] = []
        for start in range(0, len(texts), self.batch_size):
            batch = list(texts[start : start + self.batch_size])
            vectors.extend(self._embed_batch(batch))
        return vectors

    def embed_documents_for_indexing(
        self,
        texts: Sequence[str],
    ) -> list[list[float]]:
        prepared = [
            f"title: none | text: {text}"
            for text in texts
        ]
        return self.embed_documents(prepared)

    def _embed_batch(self, texts: Sequence[str]) -> list[list[float]]:
        for attempt in range(self.max_retries):
            try:
                response = self.client.models.embed_content(
                    model=self.model,
                    contents=list(texts),
                    config=types.EmbedContentConfig(
                        output_dimensionality=self.dimensions,
                    ),
                )
                embeddings = [
                    [float(value) for value in item.values]
                    for item in response.embeddings
                ]
                if len(embeddings) != len(texts):
                    raise EmbeddingConfigurationError(
                        "Embedding provider returned an unexpected number of vectors"
                    )
                for vector in embeddings:
                    if len(vector) != self.dimensions:
                        raise EmbeddingConfigurationError(
                            f"Embedding vector dimension was {len(vector)}, "
                            f"expected {self.dimensions}"
                        )
                    if not all(math.isfinite(value) for value in vector):
                        raise EmbeddingConfigurationError(
                            "Embedding provider returned a non-finite value"
                        )
                return embeddings
            except Exception:
                if attempt == self.max_retries - 1:
                    raise
                time.sleep(2**attempt)
        return []
