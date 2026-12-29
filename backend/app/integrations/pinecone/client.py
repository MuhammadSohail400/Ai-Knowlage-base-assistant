from collections.abc import Sequence
import time
from typing import Any

from pinecone import Pinecone
from pydantic import SecretStr


class PineconeConfigurationError(RuntimeError):
    pass


class PineconeVectorStore:
    def __init__(
        self,
        api_key: SecretStr | str,
        index_name: str,
        dimension: int,
    ) -> None:
        secret = api_key.get_secret_value() if isinstance(api_key, SecretStr) else api_key
        if not secret or not index_name:
            raise PineconeConfigurationError(
                "Pinecone API key and index name must be configured"
            )
        self.index_name = index_name
        self.dimension = dimension
        self.client = Pinecone(api_key=secret)
        self._index = None

    def ensure_index(self) -> None:
        existing = {index.name: index for index in self.client.list_indexes()}
        if self.index_name not in existing:
            raise PineconeConfigurationError(
                f"Pinecone index '{self.index_name}' does not exist"
            )
        actual_dimension = getattr(existing[self.index_name], "dimension", None)
        if actual_dimension is not None and actual_dimension != self.dimension:
            raise PineconeConfigurationError(
                f"Pinecone index dimension {actual_dimension} does not match "
                f"configured dimension {self.dimension}"
            )

    def describe_index(self) -> dict[str, object]:
        index = self._get_index()
        return {
            "index_name": self.index_name,
            "dimension": self.dimension,
            "stats": index.describe_index_stats(),
        }

    def upsert(
        self,
        namespace: str,
        vectors: Sequence[dict[str, Any]],
    ) -> None:
        self._retry(
            lambda: self._get_index().upsert(
                vectors=list(vectors),
                namespace=namespace,
            )
        )

    def query(
        self,
        namespace: str,
        vector: Sequence[float],
        top_k: int,
        filter_: dict[str, Any],
    ) -> list[dict[str, Any]]:
        response = self._retry(
            lambda: self._get_index().query(
                vector=list(vector),
                namespace=namespace,
                top_k=top_k,
                filter=filter_,
                include_metadata=True,
                include_values=False,
            )
        )
        matches = getattr(response, "matches", []) or []
        return [
            {
                "id": getattr(match, "id", None),
                "score": float(getattr(match, "score", 0.0)),
                "metadata": dict(getattr(match, "metadata", {}) or {}),
            }
            for match in matches
        ]

    def delete_by_ids(self, namespace: str, ids: Sequence[str]) -> None:
        if not ids:
            return
        self._retry(
            lambda: self._get_index().delete(
                ids=list(ids),
                namespace=namespace,
            )
        )

    def delete_by_filter(self, namespace: str, filter_: dict[str, Any]) -> None:
        self._retry(
            lambda: self._get_index().delete(
                filter=filter_,
                namespace=namespace,
            )
        )

    def _retry(self, operation):
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                return operation()
            except Exception as exc:
                last_error = exc
                if attempt == 2:
                    break
                time.sleep(2**attempt)
        if last_error is not None:
            raise last_error

    def _get_index(self):
        if self._index is None:
            self._index = self.client.Index(self.index_name)
        return self._index
