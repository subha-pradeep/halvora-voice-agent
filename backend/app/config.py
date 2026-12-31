"""App settings, read from environment variables or the .env file."""

from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SQLITE_FILE = PROJECT_ROOT / "backend" / "storage" / "halvora.db"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_ignore_empty=True,
        extra="ignore",
    )

    # The address visitors open in the browser
    public_base_url: str = "http://localhost:5173"

    # A local SQLite file, unless a PostgreSQL address is given
    database_url: str = f"sqlite:///{SQLITE_FILE}"

    @field_validator("public_base_url")
    @classmethod
    def remove_trailing_slash(cls, value: str) -> str:
        # Browsers send the Origin header without a trailing slash,
        # so the two would never match if we kept it.
        return value.rstrip("/")

    @field_validator("database_url")
    @classmethod
    def use_psycopg_driver(cls, value: str) -> str:
        # Hosting services leave out the driver name, which SQLAlchemy needs
        for prefix in ("postgres://", "postgresql://"):
            if value.startswith(prefix):
                return "postgresql+psycopg://" + value.removeprefix(prefix)
        return value


settings = Settings()
