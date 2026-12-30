"""Decide what a recording is from its bytes, not from what the client says."""

from app.errors import AppError

MIN_BYTES = 200


def sniff_audio(data: bytes) -> str:
    if len(data) < MIN_BYTES:
        raise AppError(422, "empty_audio", "The recording is empty.")
    head = data[:16]
    if head[:4] == b"\x1aE\xdf\xa3":
        return "audio/webm"
    if head[:4] == b"OggS":
        return "audio/ogg"
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return "audio/wav"
    if head[4:8] == b"ftyp":
        return "audio/m4a"  # Safari's audio/mp4 is the same container
    if head[:3] == b"ID3" or (head[0] == 0xFF and head[1] & 0xE6 in (0xE2, 0xE4, 0xE6)):
        return "audio/mp3"
    raise AppError(415, "unsupported_audio", "This audio format is not supported.")
