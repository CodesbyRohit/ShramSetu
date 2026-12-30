"""Provider contracts. Swap implementations through environment variables only."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from app.extraction import Fact, FieldName


class ProviderErrorKind(StrEnum):
    UNAVAILABLE = "provider_unavailable"
    QUOTA = "provider_quota"
    REJECTED = "provider_rejected"
    BAD_RESPONSE = "provider_bad_response"


class ProviderError(Exception):
    def __init__(self, kind: ProviderErrorKind, detail: str):
        super().__init__(detail)
        self.kind = kind


@dataclass(frozen=True)
class AudioClip:
    data: bytes
    mime: str  # sniffed, not the client's claim
    language: str  # "hi" | "mr"


@dataclass(frozen=True)
class Transcription:
    text: str  # empty means no speech was found
    language: str | None  # what the provider detected, if it says


class SpeechToText(Protocol):
    name: str
    model: str
    simulated: bool
    max_seconds: int
    sends_audio_to: str | None  # named in the consent text

    def transcribe(self, clip: AudioClip, scenario: str | None, target: FieldName | None) -> Transcription: ...


class FactExtractor(Protocol):
    name: str
    model: str
    sends_text_to: str | None

    def extract(self, transcript: str, language: str, target: FieldName | None) -> list[Fact]: ...
