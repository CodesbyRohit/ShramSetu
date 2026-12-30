from functools import lru_cache

from app.config import get_settings
from app.providers.base import FactExtractor, SpeechToText
from app.providers.fixture import FixtureSpeechToText
from app.providers.live import GeminiFactExtractor, GeminiSpeechToText, SarvamSpeechToText
from app.providers.offline_rules import OfflineRulesExtractor


@lru_cache
def get_speech_to_text() -> SpeechToText:
    s = get_settings()
    if s.asr_provider == "gemini":
        return GeminiSpeechToText(s.gemini_api_key.get_secret_value(), s.gemini_asr_model, base_url=s.gemini_base_url)
    if s.asr_provider == "sarvam":
        return SarvamSpeechToText(s.sarvam_api_key.get_secret_value(), s.sarvam_model)
    return FixtureSpeechToText()


@lru_cache
def get_extractor() -> FactExtractor:
    s = get_settings()
    if s.extraction_provider == "gemini":
        key = s.gemini_api_key.get_secret_value()
        return GeminiFactExtractor(key, s.gemini_extraction_model, base_url=s.gemini_base_url)
    return OfflineRulesExtractor()


def recipients(asr: SpeechToText, extractor: FactExtractor) -> list[str]:
    """Outside companies that receive worker data in this configuration."""
    return sorted({r for r in (asr.sends_audio_to, extractor.sends_text_to) if r})
