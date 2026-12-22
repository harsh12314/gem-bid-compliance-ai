from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "postgresql+psycopg://bidcheck:change_me_locally@localhost:5433/bidcheck"
    redis_url: str = "redis://localhost:6379/0"

    storage_backend: str = "local"
    upload_dir: str = "./data/uploads"

    jwt_secret: str = "change_me_to_a_long_random_string"
    jwt_expire_minutes: int = 60
    conf_threshold: float = 0.80

    mock_gov_url: str = "http://localhost:8001"
    mock_gov_timeout_seconds: float = 3.0

    seed_admin_password: str = "change_me"
    seed_officer_password: str = "change_me"
    seed_reviewer_password: str = "change_me"

    cors_origins: list[str] = ["http://localhost:5173"]


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
