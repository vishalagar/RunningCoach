from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    secret_key: str = "change-me-before-deploying-pacecoach"
    database_url: str = "sqlite:///./pacecoach.db"
    openai_api_key: str | None = None
    openai_model: str = "gpt-5.6"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()

