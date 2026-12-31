"""App settings, read from environment variables or the .env file."""

from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_ignore_empty=True,
        extra="ignore",
    )

    # The address visitors open in the browser
    public_base_url: str = "http://localhost:5173"

    @field_validator("public_base_url")
    @classmethod
    def remove_trailing_slash(cls, value: str) -> str:
        # Browsers send the Origin header without a trailing slash,
        # so the two would never match if we kept it.
        return value.rstrip("/")


settings = Settings()
