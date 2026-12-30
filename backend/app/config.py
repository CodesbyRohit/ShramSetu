"""Settings come from the environment (or backend/.env, which git ignores)."""

from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://shramsetu:shramsetu@127.0.0.1:5432/shramsetu"
    asr_provider: Literal["fixture", "gemini", "sarvam"] = "fixture"
    extraction_provider: Literal["offline_rules", "gemini"] = "offline_rules"

    gemini_api_key: SecretStr = SecretStr("")
    gemini_asr_model: str = "gemini-3.8-flash"
    gemini_extraction_model: str = "gemini-3.8-flash"
    sarvam_api_key: SecretStr = SecretStr("")
    sarvam_model: str = "saaras:v4"

    cookie_secure: bool = False  # set true behind HTTPS
    session_days: int = 30
    max_audio_bytes: int = 3_000_000
    max_notes_per_day: int = 40  # caps provider spend per worker

    @model_validator(mode="after")
    def _keys_present(self) -> "Settings":
        if "gemini" in (self.asr_provider, self.extraction_provider) and not self.gemini_api_key.get_secret_value():
            raise ValueError("GEMINI_API_KEY is required when a provider is set to gemini")
        if self.asr_provider == "sarvam" and not self.sarvam_api_key.get_secret_value():
            raise ValueError("SARVAM_API_KEY is required when ASR_PROVIDER=sarvam")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
