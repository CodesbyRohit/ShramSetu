"""Measure speech transcription and field extraction, separately.

    python -m app.evaluate eval/clips.jsonl                    extraction only, from the written scripts
    python -m app.evaluate eval/clips.jsonl --audio DIR --yes  also transcribe DIR/<id>.* with the live provider

Three numbers that must not be mixed up:
  transcription           word and character error rate, live audio only
  extraction (script)     fields found from a perfect transcript
  extraction (heard)      fields found from what the provider actually heard: the end-to-end figure
Sources (script, acted, real_consented) are always reported separately.
A clip the provider fails on counts against the end-to-end figure. Latency is per provider call,
from this computer. Worker confirmation is a manual step: see docs/M4_REVIEW.md.
"""

import argparse
import json
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from app.audio import sniff_audio
from app.extraction import FieldName
from app.grounding import Proposal, ground
from app.language.text import WORD, norm
from app.providers.base import AudioClip, ProviderError
from app.providers.registry import get_extractor, get_speech_to_text

CRITICAL = (FieldName.SKILLS, FieldName.EXPERIENCE, FieldName.LOCATION, FieldName.WAGE)
RIGHT = {"correct", "correct_but_asked", "correctly_empty"}


def edit_distance(a, b) -> int:
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        previous, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            previous, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, previous + (x != y))
    return row[-1]


def words(text: str) -> list[str]:
    return re.findall(rf"[{WORD}]+", norm(text))


def outcome(expected, got: Proposal | None) -> str:
    """`wrong` is the dangerous one: a clear value that is not what was said."""
    if got is None:
        return "correctly_empty" if expected is None else "missing"
    value = got.value
    if got.field is FieldName.SKILLS:
        value, expected = sorted({s["code"] for s in value}), sorted(expected) if expected else expected
    elif isinstance(value, str) and expected is not None:
        value, expected = norm(value), norm(expected)
    if value == expected:
        return "correct" if got.certain else "correct_but_asked"
    return "wrong" if got.certain else "wrong_but_asked"


def score(expected: dict, proposals: list[Proposal]) -> dict[str, str]:
    got = {p.field: p for p in proposals}
    return {f.value: outcome(expected[f.value], got.get(f)) for f in CRITICAL}


def summary(rows: list[dict[str, str]]) -> dict:
    counts = Counter(o for row in rows for o in row.values())
    total = sum(counts.values())
    return {
        "clips": len(rows), "fields": total, "right": sum(counts[o] for o in RIGHT),
        "accuracy": round(sum(counts[o] for o in RIGHT) / total, 3) if total else None,
        "outcomes": dict(sorted(counts.items())),
        "by_field": {f.value: dict(Counter(row[f.value] for row in rows)) for f in CRITICAL},
    }


def timed(into: list[int], call, *args):
    start = time.perf_counter()
    result = call(*args)
    into.append(round((time.perf_counter() - start) * 1000))
    return result


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--audio", type=Path)
    parser.add_argument("--yes", action="store_true", help="clips are acted, and may be sent to the provider")
    parser.add_argument("--misses", action="store_true", help="list each field that was not right")
    args = parser.parse_args(argv)
    clips = [json.loads(line) for line in args.manifest.read_text(encoding="utf-8").splitlines() if line.strip()]
    extractor, asr = get_extractor(), get_speech_to_text()
    if args.audio and (asr.simulated or not args.yes):
        print("Audio needs a live ASR_PROVIDER and --yes. The simulated provider cannot be evaluated.")
        return 2

    script, heard = defaultdict(list), defaultdict(list)
    errors: dict[str, list[tuple[int, int, int, int]]] = defaultdict(list)
    failed, misses, silent = [], [], []
    took: dict[str, list[int]] = {"transcribe": [], "extract": []}
    for clip in clips:
        def extract(text, table, group, clip=clip):
            facts = timed(took["extract"], extractor.extract, text, clip["language"], None) if text else []
            row = score(clip["expected"], ground(facts, text, clip["language"]))
            table[group].append(row)
            misses.extend(f"{group} {clip['id']} {f}: {o}" for f, o in row.items() if o not in RIGHT)

        try:
            extract(clip["transcript"], script, f"script/{clip['language']}")
        except ProviderError as error:
            failed.append(f"{clip['id']} (script): {error.kind}")
        if not args.audio:
            continue
        found = sorted(args.audio.glob(f"{clip['id']}.*"))
        if not found:
            silent.append(clip["id"])
            continue
        group = f"{clip['source']}/{clip['language']}"
        try:
            data = found[0].read_bytes()
            audio = AudioClip(data, sniff_audio(data), clip["language"])
            text = timed(took["transcribe"], asr.transcribe, audio, None, None).text
            said, got = words(clip["transcript"]), words(text)
            errors[group].append((edit_distance(said, got), len(said),
                                  edit_distance("".join(said), "".join(got)), len("".join(said))))
            extract(text, heard, group)
        except ProviderError as error:
            failed.append(f"{clip['id']}: {error.kind}")
            heard[group].append({f.value: "provider_failed" for f in CRITICAL})

    print(json.dumps({
        "extractor": f"{extractor.name}/{extractor.model}",
        "reviewed_clips": sum(bool(c.get("reviewed_by")) for c in clips), "all_clips": len(clips),
        "transcription": {g: {
            "clips": len(r), "word_error_rate": round(sum(x[0] for x in r) / sum(x[1] for x in r), 3),
            "character_error_rate": round(sum(x[2] for x in r) / sum(x[3] for x in r), 3),
        } for g, r in errors.items()} or "NOT MEASURED: no audio given",
        "extraction_from_script": {g: summary(r) for g, r in script.items()},
        "extraction_from_heard": {g: summary(r) for g, r in heard.items()} or "NOT MEASURED: no audio given",
        "provider_failures": failed,
        "clips_without_audio": silent if args.audio else "NOT MEASURED",
        "latency_ms": {k: {"calls": len(v), "median": median(v), "max": max(v)} for k, v in took.items() if v}
        if args.audio else "NOT MEASURED: no audio given",
    }, ensure_ascii=False, indent=2))
    if args.misses:
        print("\n".join(misses) or "no misses")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
