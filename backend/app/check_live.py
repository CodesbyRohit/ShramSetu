"""Check live providers with your own key from backend/.env. Never prints the key.

    python -m app.check_live models                    is the configured Gemini model available? (metadata only)
    python -m app.check_live clip acted.webm hi --yes  transcribe one clip and extract facts

The clip command sends the recording to the configured companies and uses quota. It cannot
see your billing status: use a key from a project without billing if you must not be charged.
Use acted clips only.
"""

import sys
import time
from pathlib import Path

import httpx

from app.audio import sniff_audio
from app.config import get_settings
from app.grounding import ground
from app.providers.base import AudioClip, ProviderError
from app.providers.registry import get_extractor, get_speech_to_text


def model_status(client: httpx.Client, base_url: str, key: str, model: str) -> str:
    try:
        r = client.get(f"{base_url}/models/{model}", headers={"x-goog-api-key": key})
    except httpx.HTTPError as error:
        return f"cannot reach the service ({type(error).__name__})"
    if r.status_code != 200:
        return f"not available to this key (HTTP {r.status_code})"
    ready = "generateContent" in r.json().get("supportedGenerationMethods", [])
    return "available" if ready else "exists, but does not support generateContent"


def main(args: list[str]) -> int:
    s = get_settings()
    if args == ["models"]:
        key = s.gemini_api_key.get_secret_value()
        print("GEMINI_API_KEY:", "set" if key else "missing")
        print("SARVAM_API_KEY:", "set (Sarvam has no free check; use the clip command)"
              if s.sarvam_api_key.get_secret_value() else "missing")
        if not key:
            return 1
        with httpx.Client(timeout=20) as client:
            results = {m: model_status(client, s.gemini_base_url, key, m)
                       for m in {s.gemini_asr_model, s.gemini_extraction_model}}
        for model, status in results.items():
            print(f"{model}: {status}")
        return 0 if set(results.values()) == {"available"} else 1

    if len(args) != 4 or args[0] != "clip" or args[2] not in ("hi", "mr") or args[3] != "--yes":
        print(__doc__)
        return 2
    asr, extractor = get_speech_to_text(), get_extractor()
    if asr.simulated:
        print("ASR_PROVIDER is 'fixture': nothing live to check.")
        return 1
    data, language = Path(args[1]).read_bytes(), args[2]
    started = time.perf_counter()
    try:
        heard = asr.transcribe(AudioClip(data, sniff_audio(data), language), None, None)
        print(f"{asr.name}/{asr.model} heard: {heard.text!r}")
        transcribed = time.perf_counter()
        facts = extractor.extract(heard.text, language, None)
        done = time.perf_counter()
        print(f"latency: transcribe {transcribed - started:.1f}s, extract {done - transcribed:.1f}s")
    except ProviderError as error:
        print(f"FAILED: {error.kind} ({error})")
        return 1
    for p in ground(facts, heard.text, language):
        print(f"  {p.field}: {p.value!r} {'clear' if p.certain else f'ask ({p.note})'} <- {p.evidence!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
