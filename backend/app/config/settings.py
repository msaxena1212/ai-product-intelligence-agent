from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "AI Product Intelligence Agent API"
    app_version: str = "0.1.0"
    environment: str = "development"

    database_url: str
    database_url_pooled: str

    database_pool_size: int = 5
    database_max_overflow: int = 10
    database_pool_timeout: int = 30
    database_pool_recycle: int = 1800

    api_v1_prefix: str = "/api/v1"

    frontend_url: str = "http://localhost:3000"

    llm_enabled: bool = False
    llm_provider: str = "ollama"
    ollama_base_url: str = ""
    ollama_api_key: str = ""
    ollama_model: str = ""

    web_research_enabled: bool = False
    search_provider: str = ""
    search_api_key: str = ""

    secret_key: str = ""
    log_level: str = "INFO"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()