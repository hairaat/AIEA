from functools import lru_cache
from pathlib import Path
from typing import ClassVar, Optional

from dotenv import load_dotenv
from pydantic import Field, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[3]
ENV_FILE = BASE_DIR / ".env"
BACKEND_ENV_FILE = BASE_DIR / "backend" / ".env"

if ENV_FILE.exists():
    load_dotenv(ENV_FILE)
elif BACKEND_ENV_FILE.exists():
    load_dotenv(BACKEND_ENV_FILE)


class Settings(BaseSettings):
    APP_NAME: str = "AI Inbox Ops Manager API"
    APP_VERSION: str = "0.1.0"

    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str = "postgres"
    POSTGRES_PASSWORD: str = "postgres"
    POSTGRES_DB: str = "ai_inbox_ops_manager"
    DATABASE_URL: Optional[str] = None

    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_OAUTH_REDIRECT_URI: str = "http://localhost:8000/api/v1/oauth/google/callback"

    JWT_SECRET_KEY: str = Field(..., min_length=16)
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    ENCRYPTION_KEY: str = Field(..., min_length=1)

    OPENAI_API_KEY: str = ""
    AI_MODEL_NAME: str = "gpt-4o-mini"

    COOKIE_SECURE: bool = False

    AUTOSYNC_ENABLED: bool = True
    AUTOSYNC_POLL_SECONDS: int = 60
    AUTOSYNC_DEFAULT_FREQUENCY_MINUTES: int = 15
    AUTOSYNC_MIN_FREQUENCY_MINUTES: int = 5
    AUTOSYNC_MAX_FREQUENCY_MINUTES: int = 60
    AUTOSYNC_LOCK_TTL_SECONDS: int = 5 * 60
    AUTOSYNC_MAX_USERS_PER_TICK: int = 50
    AUTOSYNC_FAILURE_WINDOW: int = 3

    env_file_path: ClassVar[Optional[str]] = None
    if ENV_FILE.exists():
        env_file_path = str(ENV_FILE)
    elif BACKEND_ENV_FILE.exists():
        env_file_path = str(BACKEND_ENV_FILE)

    model_config = SettingsConfigDict(
        env_file=env_file_path,
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="allow",
    )

    @property
    def sqlalchemy_database_uri(self) -> str:
        if self.DATABASE_URL:
            return self.DATABASE_URL
        return (
            f"postgresql+psycopg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )


@lru_cache
def get_settings() -> Settings:
    try:
        settings = Settings()  # type: ignore[arg-type]
    except ValidationError as exc:
        missing = []
        for error in exc.errors():
            if error.get("type") == "missing_required_field" and error.get("loc"):
                missing.append(error["loc"][0])
        message = "Required settings are missing"
        if missing:
            message += f": {', '.join(missing)}"
        raise RuntimeError(message) from exc

    if not settings.JWT_SECRET_KEY:
        raise RuntimeError("JWT_SECRET_KEY must be set")

    if not settings.ENCRYPTION_KEY:
        raise RuntimeError("ENCRYPTION_KEY must be set")

    return settings


settings: Settings = get_settings()
