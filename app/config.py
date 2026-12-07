from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    gemini_api_key: str = ""
    default_model: str = ""

    firebase_service_account_json: str = ""
    firebase_database_url: str = ""
    firebase_project_id: str = ""
    firestore_database: str = "(default)"
    firebase_api_key: str = ""
    people_path: str = "users"
    instructions_path: str = "ai_instructions"
    cache_ms: int = 20000

    youtube_model: str = ""

    account_book_pdf: str = ""
    computer_book_pdf: str = ""
    economics_book_pdf: str = Field("", validation_alias=AliasChoices("economics_book_pdf", "economic_book_pdf"))
    social_book_pdf: str = ""
    nepali_book_pdf: str = ""
    english_book_pdf: str = ""

    rate_limit_per_minute: int = 15
    cors_origins: str = "*"
    enable_fallback: bool = True
    log_level: str = "INFO"

    upstash_redis_rest_url: str = ""
    upstash_redis_rest_token: str = ""
    kv_rest_api_url: str = ""
    kv_rest_api_token: str = ""

    @property
    def redis_url(self) -> str:
        return (self.upstash_redis_rest_url or self.kv_rest_api_url).rstrip("/")

    @property
    def redis_token(self) -> str:
        return self.upstash_redis_rest_token or self.kv_rest_api_token

    @property
    def cors_origin_list(self) -> list[str]:
        items = [o.strip() for o in self.cors_origins.split(",") if o.strip()]
        return items or ["*"]


@lru_cache
def get_settings() -> Settings:
    return Settings()