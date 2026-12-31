"""Contract tests against documented response shapes. They do NOT prove the live services work."""

import json

import httpx
import pytest
from pydantic import ValidationError

from app.audio import sniff_audio
from app.config import Settings
from app.providers.base import AudioClip, ProviderError, ProviderErrorKind
from app.providers.live import GeminiFactExtractor, GeminiSpeechToText, SarvamSpeechToText

CLIP = AudioClip(b"\x1aE\xdf\xa3" + b"0" * 300, "audio/webm", "hi")


def client(status=200, body=None, seen=None, error=None):
    def handle(request):
        if error:
            raise error
        if seen is not None:
            seen.append(request)
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        return httpx.Response(status, content=raw)
    return httpx.Client(transport=httpx.MockTransport(handle))


def gemini_says(payload, **extra):
    text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
    return {"candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": "STOP"} | extra]}


def test_gemini_transcription_request_and_response():
    seen = []
    body = gemini_says({"speech_detected": True, "transcript": " मैं मिस्त्री हूँ "})
    out = GeminiSpeechToText("k-123", "gemini-3.8-flash", client(body=body, seen=seen)).transcribe(CLIP, None, None)
    assert out.text == "मैं मिस्त्री हूँ"
    request = seen[0]
    assert str(request.url) == "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent"
    assert request.headers["x-goog-api-key"] == "k-123" and "k-123" not in str(request.url)
    sent = json.loads(request.content)
    assert sent["contents"][0]["parts"][1]["inline_data"]["mime_type"] == "audio/webm"
    assert sent["generationConfig"]["responseMimeType"] == "application/json"
    assert "responseJsonSchema" in sent["generationConfig"]


def test_gemini_no_speech_wins_over_hallucinated_text():
    body = gemini_says({"speech_detected": False, "transcript": "धन्यवाद"})
    assert GeminiSpeechToText("k", "m", client(body=body)).transcribe(CLIP, None, None).text == ""


def test_gemini_facts():
    fact = {"field": "experience", "value": "12", "unit": "years", "skill_code": "none", "evidence": "बारह साल",
            "certain": True}
    got = GeminiFactExtractor("k", "m", client(body=gemini_says({"facts": [fact]}))).extract("बारह साल", "hi", None)
    assert got[0].value == "12"


@pytest.mark.parametrize("body,kind", [
    ({"promptFeedback": {"blockReason": "SAFETY"}}, ProviderErrorKind.REJECTED),
    ({"candidates": []}, ProviderErrorKind.BAD_RESPONSE), ({}, ProviderErrorKind.BAD_RESPONSE),
    ([], ProviderErrorKind.BAD_RESPONSE), (b"<html>", ProviderErrorKind.BAD_RESPONSE),
    (gemini_says("not json"), ProviderErrorKind.BAD_RESPONSE),
    (gemini_says({"facts": [{"field": "caste"}]}), ProviderErrorKind.BAD_RESPONSE),
    (gemini_says({"facts": []}, finishReason="MAX_TOKENS"), ProviderErrorKind.BAD_RESPONSE),
])
def test_gemini_bad_responses(body, kind):
    with pytest.raises(ProviderError) as caught:
        GeminiFactExtractor("k", "m", client(body=body)).extract("x", "hi", None)
    assert caught.value.kind is kind


def test_sarvam_request_and_response():
    seen = []
    body = {"request_id": "r", "transcript": "नमस्ते", "language_code": "hi-IN"}
    out = SarvamSpeechToText("k", "saaras:v4", client(body=body, seen=seen)).transcribe(CLIP, None, None)
    assert (out.text, out.language) == ("नमस्ते", "hi")
    assert seen[0].headers["api-subscription-key"] == "k"
    assert b'name="language_code"' in seen[0].content and b"hi-IN" in seen[0].content


@pytest.mark.parametrize("head,filename,mime", [
    (b"\x00\x00\x00\x20ftypM4A ", "clip.m4a", "audio/mp4"),
    (b"\x1aE\xdf\xa3", "clip.webm", "audio/webm"),
    (b"RIFF\x00\x00\x00\x00WAVE", "clip.wav", "audio/wav"),
    (b"OggS", "clip.ogg", "audio/ogg"),
    (b"ID3", "clip.mp3", "audio/mpeg"),
])
def test_sarvam_upload_names_the_file_by_what_it_contains(head, filename, mime):
    data = head + b"0" * 300
    seen = []
    adapter = SarvamSpeechToText("k", "saaras:v4", client(body={"transcript": "x"}, seen=seen))
    adapter.transcribe(AudioClip(data, sniff_audio(data), "hi"), None, None)
    part = f'name="file"; filename="{filename}"\r\nContent-Type: {mime}\r\n\r\n'.encode()
    assert part + data in seen[0].content


@pytest.mark.parametrize("status,kind", [
    (400, ProviderErrorKind.REJECTED), (402, ProviderErrorKind.QUOTA), (403, ProviderErrorKind.REJECTED),
    (429, ProviderErrorKind.QUOTA), (500, ProviderErrorKind.UNAVAILABLE), (503, ProviderErrorKind.UNAVAILABLE),
])
def test_http_failures(status, kind):
    with pytest.raises(ProviderError) as caught:
        SarvamSpeechToText("secret-key", "m", client(status, {"error": "secret-key"})).transcribe(CLIP, None, None)
    assert caught.value.kind is kind and "secret-key" not in str(caught.value)


def test_network_failure():
    with pytest.raises(ProviderError) as caught:
        SarvamSpeechToText("k", "m", client(error=httpx.ConnectTimeout("x"))).transcribe(CLIP, None, None)
    assert caught.value.kind is ProviderErrorKind.UNAVAILABLE


@pytest.mark.parametrize("chosen", [
    {"asr_provider": "gemini"}, {"extraction_provider": "gemini"}, {"asr_provider": "sarvam"},
])
def test_live_mode_without_a_key_refuses_to_start(chosen):
    with pytest.raises(ValidationError, match="API_KEY is required"):
        Settings(_env_file=None, **chosen)


def test_gemini_extraction_uses_simplified_schema_and_strict_local_validation():
    seen = []
    adapter = GeminiFactExtractor("k", "m", client(body=gemini_says({"facts": []}), seen=seen))
    assert adapter.extract("fictional test", "hi", None) == []
    cfg = json.loads(seen[0].content)["generationConfig"]
    arr = cfg["responseJsonSchema"]["properties"]["facts"]
    assert "maxItems" not in arr
    assert arr["items"]["properties"]["skill_code"] == {"type": "string"}
    bad = {"field": "skill", "value": "x", "unit": "none", "skill_code": "invalid-code",
           "evidence": "x", "certain": True}
    with pytest.raises(ProviderError):
        GeminiFactExtractor("k", "m", client(body=gemini_says({"facts": [bad]}))).extract("x", "hi", None)
