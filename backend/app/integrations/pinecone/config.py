from dataclasses import dataclass

from pydantic import SecretStr

from app.core.config import Settings, get_settings


@dataclass(frozen=True)
class PineconeConfig:
    api_key: SecretStr | None
    index_name: str | None
    namespace_prefix: str
    cloud: str | None
    region: str | None
    dimension: int

    @classmethod
    def from_settings(cls, settings: Settings | None = None) -> "PineconeConfig":
        configured = settings or get_settings()
        return cls(
            api_key=configured.pinecone_api_key,
            index_name=configured.pinecone_index_name,
            namespace_prefix=configured.pinecone_namespace_prefix,
            cloud=configured.pinecone_cloud,
            region=configured.pinecone_region,
            dimension=configured.pinecone_dimension,
        )
