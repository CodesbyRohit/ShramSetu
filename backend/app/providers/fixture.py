"""SIMULATED speech recognition for demos and tests.

The recording is NOT listened to. A scripted, synthetic transcript is returned and
every record created this way is stored and shown as simulated. It is only used when
ASR_PROVIDER=fixture; a live provider failure never falls back to it.
"""

import json
from pathlib import Path

from app.extraction import FieldName
from app.providers.base import AudioClip, ProviderError, ProviderErrorKind, Transcription

SCENARIOS: dict[str, dict] = json.loads(
    (Path(__file__).parent / "fixture_scenarios.json").read_text(encoding="utf-8")
)


class FixtureSpeechToText:
    name = "fixture"
    model = "scripted-v1"
    simulated = True
    max_seconds = 60
    sends_audio_to = None

    def transcribe(self, clip: AudioClip, scenario: str | None, target: FieldName | None) -> Transcription:
        script = SCENARIOS.get(scenario or "")
        if script is None or script["language"] != clip.language:
            raise ProviderError(ProviderErrorKind.REJECTED, "choose a demo scenario for this language")
        text = script["answers"].get(target.value, "") if target else script["intro"]
        return Transcription(text=text, language=clip.language)
