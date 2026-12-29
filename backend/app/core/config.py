from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"
    frontend_origin: str = "http://localhost:3000"
    jwt_issuer: str = "knowledgeai"
    jwt_audience: str = "knowledgeai-api"
    jwt_signing_key: str = "development-only-change-me-knowledgeai-local"
    access_token_ttl_seconds: int = 900
    refresh_token_ttl_seconds: int = 1_209_600
    max_upload_bytes: int = 20_971_520
    upload_storage_backend: str = "local"
    local_upload_dir: str = "./data/uploads"
    chunk_size: int = 1_200
    chunk_overlap: int = 150
    gemini_api_key: SecretStr | None = None
    gemini_embedding_model: str = "gemini-embedding-2"
    gemini_embedding_dimensions: int = 768
    embedding_batch_size: int = 16
    embedding_max_retries: int = 3
    rag_top_k: int = 8
    rag_similarity_threshold: float = 0.55
    rag_max_context_characters: int = 12_000
    gemini_generation_model: str = "gemini-2.5-flash"
    gemini_max_output_tokens: int = 1_024
    gemini_request_timeout_seconds: int = 60
    rag_prompt_version: str = "v1"
    database_url: str = (
        "postgresql+psycopg://knowledgeai:"
        "development-only-change-me@localhost:5432/knowledgeai"
    )

    pinecone_api_key: SecretStr | None = None
    pinecone_index_name: str | None = None
    pinecone_namespace_prefix: str = "company-"
    pinecone_cloud: str | None = None
    pinecone_region: str | None = None
    pinecone_dimension: int = 768

    model_config = SettingsConfigDict(
        env_file="../.env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        case_sensitive=False,
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
