"""Check the configured providers with one of your own recordings.

    python -m app.check_live path/to/clip.webm hi

This sends the clip to the configured companies and may use your quota. Only use a
recording whose speaker agreed to that.
"""

import sys
from pathlib import Path

from app.audio import sniff_audio
from app.extraction import ground
from app.providers.base import AudioClip
from app.providers.registry import get_extractor, get_speech_to_text


def main() -> None:
    if len(sys.argv) != 3 or sys.argv[2] not in ("hi", "mr"):
        raise SystemExit(__doc__)
    asr, extractor = get_speech_to_text(), get_extractor()
    if asr.simulated:
        raise SystemExit("ASR_PROVIDER is 'fixture': nothing live to check.")
    data, language = Path(sys.argv[1]).read_bytes(), sys.argv[2]
    heard = asr.transcribe(AudioClip(data, sniff_audio(data), language), None, None)
    print(f"{asr.name}/{asr.model} heard: {heard.text!r}")
    for p in ground(extractor.extract(heard.text, language, None), heard.text, language):
        print(f"  {p.field}: {p.value!r} {'clear' if p.certain else f'uncertain ({p.note})'} <- {p.evidence!r}")


if __name__ == "__main__":
    main()
