from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    app_env: str = "development"
    secret_key: str = "change-me-before-deploying-pacecoach"
    database_url: str = f"sqlite:///{BACKEND_DIR / 'pacecoach.db'}"
    openai_api_key: str | None = None
    openai_model: str = "gpt-5.6-luna"
    # The SDK default is ten minutes, which is unsuitable for an interactive
    # request/response flow. Fall back to the deterministic planner instead.
    openai_timeout_seconds: float = 30.0
    openai_max_retries: int = 0

    # Admin access deliberately has two server-side factors in addition to a
    # normal runner session.  The allowlist prevents a shared secret alone
    # from turning any signed-in account into an administrator.
    admin_emails: str = ""
    admin_password: str | None = None
    admin_access_key: str | None = None
    admin_session_ttl_hours: int = Field(default=8, ge=1, le=72)

    # Resolve both config and the local SQLite default relative to backend/ so
    # launching from the repository root cannot silently create a second app.
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    @property
    def allowed_admin_emails(self) -> set[str]:
        return {email.strip().lower() for email in self.admin_emails.split(",") if email.strip()}

    @property
    def admin_access_configured(self) -> bool:
        return bool(self.allowed_admin_emails and self.admin_password and self.admin_access_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
