"""Voice input: what is sent to Gemini and what comes back (no API calls)."""
from __future__ import annotations

import array
import io
import json
import sys
import wave
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "android" / "app" / "src" / "main" / "python"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import gemini  # noqa: E402
import mobile_bridge  # noqa: E402
import prompts  # noqa: E402
import research  # noqa: E402
from test_research import fake_services  # noqa: E402


def recording(level: int = 3000, seconds: float = 1.0) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(16000)
        f.writeframes(array.array("h", [level, -level] * int(8000 * seconds)).tobytes())
    return buffer.getvalue()


@pytest.fixture
def replies(monkeypatch):
    """Answers from a fake Gemini; the calls it got are in .calls."""
    class Fake:
        text = ""
        calls: list[dict] = []

    fake = Fake()
    fake.calls = []

    def generate(api_key, candidates, prompt, **kwargs):
        fake.calls.append({"prompt": prompt, **kwargs})
        return gemini.GenerationResult(fake.text, candidates[0], candidates[0], "STOP")

    monkeypatch.setattr(gemini, "generate", generate)
    return fake


def test_recording_is_sent_next_to_the_prompt():
    parts = gemini._payload("p", None, True, 100, b"RIFF")["contents"][0]["parts"]
    assert parts == [{"text": "p"}, {"inlineData": {"mimeType": "audio/wav", "data": "UklGRg=="}}]
    assert gemini._payload("p", None, False, 100)["contents"][0]["parts"] == [{"text": "p"}]


def test_recording_counts_by_its_length_for_rate_limits():
    plain = gemini._payload_tokens(gemini._payload("p", None, True, 100))
    spoken = gemini._payload_tokens(gemini._payload("p", None, True, 100, recording(seconds=10)))
    assert 300 <= spoken - plain <= 340  # as text it would be 200,000 and wait for minutes


def test_silent_recording_is_not_sent(replies):
    assert not gemini.has_sound(recording(0)) and not gemini.has_sound(recording(10))
    assert gemini.has_sound(recording(300)) and gemini.has_sound(b"not a recording")
    with pytest.raises(research.ResearchError, match="소리가 없습니다"):
        research.transcribe(recording(0), "topic", "k", services=fake_services())
    with pytest.raises(research.ResearchError, match="너무 깁니다"):
        research.transcribe(recording(seconds=125), "topic", "k", services=fake_services())
    with pytest.raises(research.ResearchError, match="키"):
        research.transcribe(recording(), "topic", "", services=fake_services())
    assert replies.calls == []


def test_parse_voice():
    heard = prompts.parse_voice('```json\n{"topic": " 삼척  해변 맛집 ", "request": null}\n```', "topic", "request")
    assert heard == {"topic": "삼척 해변 맛집", "request": ""}
    # Silence must not fill the form, not even with a request alone.
    for reply in ('{"topic": "", "request": "주차"}', '{"request": "주차"}', '["삼척"]', "삼척 해변 맛집", ""):
        assert prompts.parse_voice(reply, "topic", "request") is None


def test_transcribe(replies):
    replies.text = '{"topic": "삼척 해변 맛집", "request": "주차 편한 곳"}'
    wav = recording()
    assert research.transcribe(wav, "topic", "k", services=fake_services()) == {"topic": "삼척 해변 맛집", "request": "주차 편한 곳"}
    assert replies.calls[0]["wav"] == wav and replies.calls[0]["system"] == prompts.VOICE_RULES
    replies.text = '{"question": ""}'
    with pytest.raises(research.ResearchError, match="알아듣지 못했습니다"):
        research.transcribe(wav, "question", "k", services=fake_services())


def test_bridge_transcribe(replies, monkeypatch):
    monkeypatch.setattr(mobile_bridge, "_services", lambda keys: fake_services())
    keys = json.dumps({"gemini_key": "k"})
    replies.text = '{"question": "주차는 어때"}'
    assert json.loads(mobile_bridge.transcribe(bytearray(recording()), "question", keys)) == {"type": "ok", "question": "주차는 어때"}
    assert json.loads(mobile_bridge.transcribe(recording(0), "question", keys))["type"] == "error"
