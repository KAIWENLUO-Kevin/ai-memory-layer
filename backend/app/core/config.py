import json
import re
from ipaddress import ip_address
from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[3] / ".env",
        extra="ignore",
        hide_input_in_errors=True,
    )
    cors_allow_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]

    @field_validator("cors_allow_origins", mode="before")
    @classmethod
    def parse_origins(cls, value):
        if isinstance(value, str):
            value = json.loads(value) if value.lstrip().startswith("[") else value.split(",")
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise ValueError("Expected a list of origins")
        return [v.strip() for v in value if v.strip()]

    @field_validator("cors_allow_origins")
    @classmethod
    def validate_origins(cls, origins: list[str]) -> list[str]:
        for origin in origins:
            if re.fullmatch(r"chrome-extension://[a-p]{32}", origin):
                continue
            if not re.fullmatch(
                r"https?://(?:[a-zA-Z0-9.-]+|\[[0-9a-fA-F:.]+\])(?::[0-9]+)?", origin
            ):
                raise ValueError("Expected an exact HTTP(S) or extension origin")
            parts = urlsplit(origin)
            host = parts.hostname or ""
            if parts.port == 0 or len(host) > 253:
                raise ValueError("Invalid port or hostname")
            if ":" in host or re.fullmatch("[0-9.]+", host):
                ip_address(host)
            elif not all(
                re.fullmatch("[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                for label in host.split(".")
            ):
                raise ValueError("Invalid hostname")
        return origins

    database_url: SecretStr = SecretStr(
        "postgresql+psycopg://memory:memory_local@127.0.0.1:55432/memory"
    )
    use_fake_providers: bool = True
    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: SecretStr = SecretStr("")
    llm_model: str = "gpt-4o-mini"
    llm_max_content_chars: int = Field(default=24_000, ge=1)
    embedding_base_url: str = "https://api.openai.com/v1"
    embedding_api_key: SecretStr = SecretStr("")
    embedding_model: str = "text-embedding-3-small"
    embedding_dim: int = Field(default=1536, ge=1, le=16000)

    llm_timeout_seconds: float = Field(default=60.0, gt=0, le=300)
    recall_min_age_days: int = Field(default=3, ge=0, le=36500)
    recall_recent_window_days: int = Field(default=7, ge=0, le=36500)
    recall_min_score: float = Field(default=0.15, ge=0)
    recall_min_dense_similarity: float = Field(default=0.55, ge=0, le=1)

    search_min_dense_similarity: float = Field(default=0.30, ge=-1, le=1)
    search_min_sparse_score: float = Field(default=0.15, ge=0, le=1)
    search_rrf_k: int = Field(default=60, ge=1)
    link_min_candidate_similarity: float = Field(default=0.35, ge=-1, le=1)
    link_candidate_k: int = Field(default=8, ge=1)
    link_min_strength: float = Field(default=0.5, ge=0, le=1)
    link_max_edges: int = Field(default=5, ge=1)


settings = Settings()
