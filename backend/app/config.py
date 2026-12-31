"""Settings come from the environment (or backend/.env, which git ignores)."""

from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEVELOPMENT_SECRET = "development-only-secret"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    # production refuses to start with any insecure default (see _production_is_safe)
    app_env: Literal["development", "production"] = "development"
    app_secret: SecretStr = SecretStr(DEVELOPMENT_SECRET)  # keys the hashes of session tokens and codes
    # Set only after docs/M1.1_REPORT.md records a measured live evaluation. Release gate.
    live_voice_validated: bool = False

    database_url: str = "postgresql+psycopg://shramsetu:shramsetu@127.0.0.1:5432/shramsetu"
    asr_provider: Literal["fixture", "gemini", "sarvam"] = "fixture"
    extraction_provider: Literal["offline_rules", "gemini"] = "offline_rules"

    gemini_base_url: str = GEMINI_URL  # changed only by tests
    gemini_api_key: SecretStr = SecretStr("")
    gemini_asr_model: str = "gemini-3.8-flash"
    gemini_extraction_model: str = "gemini-3.8-flash"
    sarvam_api_key: SecretStr = SecretStr("")
    sarvam_model: str = "saaras:v4"

    cookie_secure: bool = False  # set true behind HTTPS
    session_days: int = 30
    max_audio_bytes: int = 3_000_000
    max_notes_per_day: int = 40  # caps provider use per worker
    max_notes_per_day_total: int = 400  # caps provider use for the whole installation
    # Every attempt at a paid service counts, including failures and silence.
    max_provider_calls_per_day: int = 100  # per worker
    max_provider_calls_per_day_total: int = 800
    max_new_workers_per_hour: int = 200
    max_wrong_codes_per_15_min: int = 30

    @model_validator(mode="after")
    def _production_is_safe(self) -> "Settings":
        if self.app_env != "production":
            return self
        live = self.asr_provider != "fixture" or self.extraction_provider != "offline_rules"
        problems = [text for wrong, text in (
            (len(self.app_secret.get_secret_value()) < 32 or self.app_secret.get_secret_value() == DEVELOPMENT_SECRET,
             "APP_SECRET must be a random value of at least 32 characters"),
            (not self.cookie_secure, "COOKIE_SECURE must be true"),
            (":shramsetu@" in self.database_url, "DATABASE_URL still has the development password"),
            (live and not self.live_voice_validated, "live providers need LIVE_VOICE_VALIDATED=true after evaluation"),
            (self.gemini_base_url != GEMINI_URL, "GEMINI_BASE_URL must not be changed"),
        ) if wrong]
        if problems:
            raise ValueError("refusing to start in production: " + "; ".join(problems))
        return self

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
