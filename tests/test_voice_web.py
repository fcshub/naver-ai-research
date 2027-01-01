"""Voice input on the web page: a recording starts the research once (no API calls)."""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402

import auth  # noqa: E402
import config  # noqa: E402
import gemini  # noqa: E402
import research  # noqa: E402

KEYS = {"NAVER_API_KEY_ID": "i", "NAVER_API_KEY": "s", "GEMINI_API_KEY": "g"}


@pytest.fixture
def page(monkeypatch):
    """The page with a fake microphone (.recording) and a fake pipeline (.runs: what was researched)."""
    fake = SimpleNamespace(recording=None, heard={"topic": "삼척 해변 맛집", "request": ""}, runs=[])

    def transcribe(wav, kind, key, **kwargs):
        if fake.heard is None:
            raise research.ResearchError("말소리를 알아듣지 못했습니다.")
        return fake.heard

    def run(options, keys, reporter, services):
        fake.runs.append((options.topic, options.request))
        return {"type": "direct", "question": options.topic, "reply": "답"}

    monkeypatch.setattr(config, "get_setting", lambda name, default="": KEYS.get(name, default))
    monkeypatch.setattr(auth, "google_login_required", lambda: False)
    monkeypatch.setattr(gemini, "list_models", lambda *a, **k: [])
    monkeypatch.setattr(st, "audio_input", lambda *a, **k: fake.recording)
    monkeypatch.setattr(research, "transcribe", transcribe)
    monkeypatch.setattr(research, "run", run)
    fake.app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
    assert not fake.app.exception
    return fake


def record(page, file_id: str) -> None:
    page.recording = SimpleNamespace(file_id=file_id, getvalue=lambda: b"wav")
    page.app.run()
    assert not page.app.exception


def test_recording_starts_the_research_once(page):
    assert page.runs == []
    record(page, "a")
    assert page.runs == [("삼척 해변 맛집", "")]
    assert page.app.text_input(key="topic_input").value == "삼척 해변 맛집"
    page.app.run()  # any other click: the recorder still holds the same recording
    assert len(page.runs) == 1


def test_next_recording_drops_the_last_request(page):
    page.heard = {"topic": "삼척 해변 맛집", "request": "주차 편한 곳"}
    record(page, "a")
    page.heard = {"topic": "무선 청소기 추천", "request": ""}
    record(page, "b")
    assert page.runs == [("삼척 해변 맛집", "주차 편한 곳"), ("무선 청소기 추천", "")]


def test_unclear_recording_fills_the_form_and_waits(page):
    page.heard = {"topic": "합정 카페", "request": "", "heard": "합정 카페 알려줘", "clear": False}
    record(page, "a")
    assert page.runs == [] and "합정 카페 알려줘" in page.app.warning[0].value
    assert page.app.text_input(key="topic_input").value == "합정 카페"


def test_unheard_recording_starts_nothing(page):
    page.heard = None
    record(page, "a")
    assert page.runs == [] and "알아듣지 못했습니다" in page.app.warning[0].value
