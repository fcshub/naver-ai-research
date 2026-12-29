"""Rate-limit handling: daily quota fallback, per-minute waits, token pacing, per-stage model order."""
from __future__ import annotations

import json
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import gemini  # noqa: E402
import research  # noqa: E402
from test_research import KEYS, FakeGemini, Recorder, fake_services  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_quota():
    gemini.quota.clear()
    yield
    gemini.quota.clear()


class FakeResponse:
    def __init__(self, status: int, body: dict | None = None):
        self.status_code = status
        self._body = body or {}
        self.text = json.dumps(self._body)

    def json(self):
        return self._body

    def close(self):
        pass


def quota_error(quota_id: str, retry: str | None = None) -> FakeResponse:
    details = [{"@type": "type.googleapis.com/google.rpc.QuotaFailure", "violations": [{"quotaId": quota_id}]}]
    if retry:
        details.append({"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": retry})
    return FakeResponse(429, {"error": {"code": 429, "message": "quota", "status": "RESOURCE_EXHAUSTED", "details": details}})


OK = FakeResponse(200, {"candidates": [{"content": {"parts": [{"text": "답"}]}, "finishReason": "STOP"}]})


def script_posts(monkeypatch, responses: list[FakeResponse]) -> list[str]:
    """requests.post returns the given responses in order; returns the list of models called."""
    called: list[str] = []
    queue = list(responses)

    def fake_post(url, **kwargs):
        called.append(url.split("/models/")[1].split(":")[0])
        return queue.pop(0)

    monkeypatch.setattr(gemini.requests, "post", fake_post)
    return called


def test_daily_reset_is_pacific_midnight():
    winter = datetime(2026, 12, 18, 1, 0, tzinfo=timezone.utc).timestamp()   # 10:00 KST
    reset = gemini.next_daily_reset(winter)
    assert datetime.fromtimestamp(reset, tz=timezone.utc) == datetime(2026, 12, 18, 8, 0, tzinfo=timezone.utc)
    assert gemini.reset_label(reset) == "오후 5시"
    summer = datetime(2026, 7, 1, 12, 0, tzinfo=timezone.utc).timestamp()
    assert gemini.reset_label(gemini.next_daily_reset(summer)) == "오후 4시"


def test_daily_429_skips_model_until_reset(monkeypatch):
    called = script_posts(monkeypatch, [quota_error("GenerateRequestsPerDayPerProjectPerModel-FreeTier"), OK, OK])
    first = gemini.generate("k", ["gemini-flash", "gemini-lite"], "질문")
    assert first.model_id == "gemini-lite" and gemini.quota.is_exhausted("gemini-flash")
    second = gemini.generate("k", ["gemini-flash", "gemini-lite"], "질문")
    assert second.model_id == "gemini-lite"
    assert called == ["gemini-flash", "gemini-lite", "gemini-lite"]  # no second try on the used-up model


def test_all_models_used_up_says_when_it_resets(monkeypatch):
    day = "GenerateRequestsPerDayPerProjectPerModel-FreeTier"
    script_posts(monkeypatch, [quota_error(day), quota_error(day)])
    with pytest.raises(gemini.GeminiError, match="하루 한도를 모두") as info:
        gemini.generate("k", ["gemini-a", "gemini-b"], "질문")
    assert "한국 시간" in str(info.value)


def test_minute_429_waits_as_asked_and_retries_same_model(monkeypatch):
    called = script_posts(monkeypatch, [quota_error("GenerateRequestsPerMinutePerProjectPerModel-FreeTier", "7s"), OK])
    waits: list[tuple[float, str]] = []
    result = gemini.generate("k", ["gemini-a", "gemini-b"], "질문", waiter=lambda s, r: waits.append((s, r)))
    assert result.model_id == "gemini-a" and called == ["gemini-a", "gemini-a"]
    assert waits[0][0] == 7.0 and "분당" in waits[0][1]
    assert not gemini.quota.is_exhausted("gemini-a")


def test_token_pacing_waits_for_the_minute_window():
    now = [0.0]
    tracker = gemini.QuotaTracker(clock=lambda: now[0])
    waited: list[float] = []

    def waiter(seconds, reason):
        waited.append(seconds)
        now[0] += seconds

    tracker.reserve("m", 60, waiter, budget=100)
    now[0] = 10.0
    tracker.reserve("m", 60, waiter, budget=100)  # 120 > 100: wait until the first send is a minute old
    assert waited == [50.0]
    tracker.reserve("m", 500, waiter, budget=100)  # larger than the budget: sent once the window is empty
    assert waited[-1] == 60.0


def test_stage_model_order():
    candidates = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.1-flash-lite"]
    # auto: the stronger models answer first, lite models are the fallback
    assert gemini.answer_order(candidates) == [
        "gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"
    ]
    # a model the user picked stays first
    assert gemini.answer_order(candidates, keep_first=True)[:2] == ["gemini-3.5-flash-lite", "gemini-3.8-flash"]
    assert gemini.light_order(["gemini-3.8-flash", "gemini-3.5-flash-lite"]) == ["gemini-3.5-flash-lite", "gemini-3.8-flash"]


def test_run_uses_lite_for_extraction_and_flash_for_answer(monkeypatch):
    seen: dict[str, list[list[str]]] = {"generate": [], "stream": []}
    fake = FakeGemini()

    def generate(api_key, candidates, prompt, **kw):
        seen["generate"].append(list(candidates))
        return fake.generate(api_key, candidates, prompt, **kw)

    def stream(api_key, candidates, prompt, meta, **kw):
        seen["stream"].append(list(candidates))
        return fake.generate_stream(api_key, candidates, prompt, meta, **kw)

    monkeypatch.setattr(gemini, "generate", generate)
    monkeypatch.setattr(gemini, "generate_stream", stream)
    catalog = [{"id": m, "display_name": m, "output_limit": 8192} for m in ("gemini-b-flash", "gemini-a-flash-lite")]
    services = fake_services(list_models=lambda key: catalog, free_models="gemini-a-flash-lite,gemini-b-flash")
    outcome = research.run(research.Options(topic="삼척 맛집", analyze_count=30), KEYS, Recorder(), services)
    assert all(c[0] == "gemini-a-flash-lite" for c in seen["generate"])  # plan + extraction
    assert seen["stream"][0][0] == "gemini-b-flash"                       # final answer
    assert outcome["run"]["daily_fallback"] is None


def test_daily_fallback_notice():
    gemini.quota.mark_exhausted("gemini-b-flash")
    fallback = research.daily_fallback(["gemini-b-flash", "gemini-a-flash-lite"], "gemini-a-flash-lite")
    assert fallback and fallback["used"] == "gemini-a-flash-lite"
    notices = research.answer_notices({"daily_fallback": fallback, "requested_model": "auto-free"})
    assert "하루 한도를 다 써서" in notices[0]["text"] and "한국 시간" in notices[0]["text"]
    assert research.daily_fallback(["gemini-x", "gemini-y"], "gemini-y") is None  # not exhausted: no notice


def test_waits_from_worker_threads_are_queued_and_cancel():
    recorder = Recorder()
    waits = research.Waits(recorder)
    worker = threading.Thread(target=waits, args=(0.01, "gemini-a 분당 한도에 걸려"))
    worker.start()
    worker.join()
    assert not any(kind == "note" for kind, _ in recorder.events)  # not shown from the worker thread
    waits.flush()
    assert any("기다렸다가" in text for kind, text in recorder.events if kind == "note")
    recorder._cancel = True
    with pytest.raises(research.Cancelled):
        waits(5, "대기")


def test_extraction_shows_waits_from_worker_threads(monkeypatch):
    """A rate-limit wait inside an extraction worker reaches the reporter (on the run's thread)."""
    fake = FakeGemini()
    main = threading.get_ident()
    note_threads: list[int] = []

    def generate(api_key, candidates, prompt, *, waiter=None, **kw):
        if not kw.get("json_mode") and waiter:
            waiter(0.05, f"{candidates[0]} 분당 한도에 걸려")
        return fake.generate(api_key, candidates, prompt, **kw)

    class ThreadRecorder(Recorder):
        def note(self, text, icon=""):
            note_threads.append(threading.get_ident())
            super().note(text, icon)

    monkeypatch.setattr(gemini, "generate", generate)
    monkeypatch.setattr(gemini, "generate_stream", fake.generate_stream)
    recorder = ThreadRecorder()
    research.run(research.Options(topic="삼척 맛집", analyze_count=30), KEYS, recorder, fake_services())
    assert any("기다렸다가" in text for kind, text in recorder.events if kind == "note")
    assert set(note_threads) == {main}
