"""
Application configuration.

Centralizes all environment-driven settings using pydantic-settings.
This avoids scattering `os.getenv()` calls throughout the codebase and
gives us validation + type-safety for configuration values.

All values are read from environment variables / a `.env` file at the
project root. See `.env.example` for the required variables.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # --- General ---
    PROJECT_NAME: str = "Flight Reservation Backend"
    API_V1_PREFIX: str = "/api/v1"
    ENVIRONMENT: str = "development"  # development | staging | production

    # --- Database ---
    # Example: postgresql+psycopg2://user:password@localhost:5432/flight_db
    DATABASE_URL: str

    # --- JWT / Security ---
    SECRET_KEY: str  # used to sign JWT tokens - keep this secret in production
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60  # short-lived access token
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7  # longer-lived refresh token

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
    )


@lru_cache
def get_settings() -> Settings:
    """
    Returns a cached Settings instance.

    Using lru_cache ensures the .env file is parsed only once and the
    same Settings object is reused across the app (singleton-like behavior),
    which is cheap and avoids re-reading environment variables repeatedly.
    """
    return Settings()


# Convenience module-level instance for simple imports: `from app.config import settings`
settings = get_settings()
