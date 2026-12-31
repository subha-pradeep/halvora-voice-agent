"""App settings, read from environment variables or the .env file."""

from dataclasses import dataclass
from pathlib import Path

from pydantic import SecretStr, field_validator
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

    # SecretStr shows ***** if the settings are ever printed or logged
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = "gemini-3.8-flash"
    groq_api_key: SecretStr = SecretStr("")
    groq_model: str = "openai/gpt-oss-20b"
    openai_api_key: SecretStr = SecretStr("")
    openai_model: str = ""

    deepgram_api_key: SecretStr = SecretStr("")
    deepgram_stt_model: str = "nova-3"
    deepgram_tts_voice: str = "aura-2-thalia-en"

    # Needed to clear the measurements. Empty means that nobody can.
    admin_token: SecretStr = SecretStr("")

    # How many people can talk to Aria at the same time
    max_sessions: int = 5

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


@dataclass(frozen=True)
class Profile:
    """Settings that trade quality for speed."""

    providers: tuple[str, ...]  # the first is preferred, the rest are fallbacks
    history_turns: int
    snippets: int
    snippet_chars: int
    max_words: int
    max_tokens: int  # a safety net, because reasoning can count towards it
    pause_ms: int  # the silence that ends the guest's turn
    start_with_clause: bool  # speak the first few words before the sentence is complete
    voice_sample_rate: int


PROFILES = {
    "standard": Profile(
        providers=("gemini", "groq", "openai"),
        history_turns=12,
        snippets=4,
        snippet_chars=2400,
        max_words=60,
        max_tokens=600,
        pause_ms=500,
        start_with_clause=False,
        voice_sample_rate=24000,
    ),
    "low": Profile(
        providers=("groq", "gemini", "openai"),
        history_turns=6,
        snippets=2,
        snippet_chars=1100,
        max_words=35,
        max_tokens=300,
        pause_ms=200,
        start_with_clause=True,
        voice_sample_rate=16000,
    ),
}
