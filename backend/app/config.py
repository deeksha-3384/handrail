"""Settings loaded from environment variables (see Section 3 of the team contract)."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "local"
    mock_mode: bool = True
    # Local default is a SQLite file; deployed environments set a PostgreSQL URL.
    database_url: str = "sqlite:///./handrail_dev.db"
    allowed_origins: str = "http://localhost:3000"
    session_secret: str = "dev-only-change-me"
    token_encryption_key: str = ""
    agent_service_key: str = "dev-agent-key"
    agent_service_url: str = "http://localhost:8100"
    sandbox_user_email: str = ""
    inject_rate_limit: int = 5
    real_gateway: bool = False  # True = real routes replace the mock stubs (env REAL_GATEWAY)
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/v1/auth/google/callback"

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()