from functools import lru_cache
from pathlib import Path
import os

from pydantic_settings import BaseSettings, SettingsConfigDict


def resolve_env_file() -> Path | None:
    here = Path(__file__).resolve()
    own = here.parents[1] / ".env"
    if own.is_file():
        return own
    override = os.environ.get("HUB_ENV_FILE", "").strip()
    if override and Path(override).is_file():
        return Path(override)
    return None


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=resolve_env_file(), extra="ignore")

    database_url: str = ""
    qdrant_url: str = "http://127.0.0.1:6333"
    qdrant_collection: str = "hub_knowledge"
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = "qwen3.7-plus"
    llm_fallback_model: str = "qwen3.8-flash"
    llm_hemat_model: str = ""
    llm_precise_model: str = ""
    embedding_base_url: str = ""
    embedding_api_key: str = ""
    embedding_model: str = "text-embedding-v3"
    ai_service_key: str = ""
    midcsi_base_url: str = "http://127.0.0.1:7047"
    petty_cash_base_url: str = ""
    jwt_secret: str = ""
    jwt_secret_refresh: str = ""
    ad_host: str = ""
    ad_port: str = "389"
    ad_domain: str = "CSI"
    ad_search_base: str = ""
    tool_callback_url: str = ""
    app_url: str = ""
    top_k: int = 5


@lru_cache
def get_settings() -> Settings:
    return Settings()
