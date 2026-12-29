"""Offline tests for the shared pipeline (research.py) and the Android bridge (mobile_bridge.py)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "android" / "app" / "src" / "main" / "python"))

import gemini  # noqa: E402
import history  # noqa: E402
import mobile_bridge  # noqa: E402
import naver  # noqa: E402
import research  # noqa: E402


def raw_blog(n: int, postdate: str = "20261201") -> dict:
    return {"title": f"<b>글</b> {n}", "description": f"설명 {n}", "bloggername": f"작성자{n}",
            "postdate": postdate, "link": f"https://blog.naver.com/u{n}/{n}"}


def fake_collect(queries, sources, client_id, client_secret, display, sorts, api_base):
    items = [naver.normalize_item(raw_blog(i), "blog", queries[0], i) for i in range(1, 21)]
    stats = [{"source_label": "블로그", "query": queries[0], "total": 20, "collected": 20}]
    return items, stats, []


def fake_services(**overrides) -> research.Services:
    base = {
        "collect": fake_collect,
        "search_local": lambda *a, **k: [],
        "list_models": lambda key: [{"id": "gemini-test", "display_name": "Test", "output_limit": 8192}],
        "fetch_bodies": lambda items: 0,
        "free_models": "gemini-test",
    }
    base.update(overrides)
    return research.Services(**base)


class FakeGemini:
    """Stands in for gemini.generate / generate_stream."""

    def __init__(self, plan: dict | None = None, answer: str = "정리 [1] 그리고 [2]."):
        self.plan = plan if plan is not None else {
            "searchable": True, "category": "맛집·장소", "queries": ["삼척 맛집", "삼척 맛집 후기"],
            "checklist": ["가격", "주차"], "scope_note": "",
        }
        self.answer = answer
        self.calls: list[str] = []

    def generate(self, api_key, candidates, prompt, *, system=None, json_mode=False, max_output_tokens=8192, waiter=None):
        self.calls.append("plan" if json_mode else "extract")
        text = json.dumps(self.plan, ensure_ascii=False) if json_mode else "- 사실 [1]"
        return gemini.GenerationResult(text, candidates[0], candidates[0], "STOP")

    def generate_stream(self, api_key, candidates, prompt, meta, *, system=None, max_output_tokens=8192, waiter=None):
        self.calls.append("stream")
        meta.update(model_id=candidates[0], model_version=candidates[0], finish_reason="STOP")
        for word in self.answer.split(" "):
            yield word + " "


class Recorder(research.Reporter):
    def __init__(self, cancel_after_stage: str = ""):
        self.events: list[tuple[str, str]] = []
        self.cancel_after_stage = cancel_after_stage
        self._cancel = False

    def stage(self, label):
        self.events.append(("stage", label))
        if self.cancel_after_stage and self.cancel_after_stage in label:
            self._cancel = True

    def note(self, text, icon=""):
        self.events.append(("note", text))

    def progress(self, fraction, text):
        self.events.append(("progress", text))

    def answer_delta(self, text):
        self.events.append(("delta", text))

    def cancelled(self):
        return self._cancel


@pytest.fixture
def fake_gemini(monkeypatch):
    fake = FakeGemini()
    monkeypatch.setattr(gemini, "generate", fake.generate)
    monkeypatch.setattr(gemini, "generate_stream", fake.generate_stream)
    return fake


KEYS = research.Keys("id", "secret", "gkey")


def test_options_normalized_fills_defaults():
    options = research.Options(topic="  삼척 맛집 ", mode="food", sources=["blog", "nope"], sort_label="?").normalized()
    assert options.topic == "삼척 맛집"
    assert options.sources == ["blog"]
    assert options.use_local is True  # food mode default
    assert options.sort_label == research.DEFAULT_SORT
    assert "삼척 맛집" in options.question


def test_validate_messages():
    assert research.validate(research.Options(topic=""), KEYS)
    assert research.validate(research.Options(topic="x", sources=[]), KEYS)
    assert "NAVER" in research.validate(research.Options(topic="x"), research.Keys("", "", "g"))
    assert "Gemini" in research.validate(research.Options(topic="x"), research.Keys("a", "b", ""))
    assert research.validate(research.Options(topic="x"), KEYS) is None


def test_estimated_calls():
    assert research.estimated_calls(True, True, 100) == 1 + 7 + 1
    assert research.estimated_calls(False, True, 100) == 2
    assert research.estimated_calls(False, False, 30) == 1


def test_run_full_pipeline(fake_gemini):
    recorder = Recorder()
    outcome = research.run(research.Options(topic="삼척 맛집", analyze_count=30), KEYS, recorder, fake_services())
    assert outcome["type"] == "run"
    run = outcome["run"]
    assert run["queries"] == ["삼척 맛집", "삼척 맛집 후기"]
    assert run["analyzed_count"] == 20
    assert run["extracts"] and run["chunk_failed"] == 0
    assert run["summary"].startswith("정리 [1]")
    assert run["model_id"] == "gemini-test"
    assert fake_gemini.calls[0] == "plan" and fake_gemini.calls[-1] == "stream"
    assert any(kind == "delta" for kind, _ in recorder.events)
    assert any(kind == "progress" for kind, _ in recorder.events)


def test_run_direct_reply(monkeypatch):
    fake = FakeGemini(plan={"searchable": False, "reply": "저는 네이버 리서치 앱입니다."})
    monkeypatch.setattr(gemini, "generate", fake.generate)
    outcome = research.run(research.Options(topic="무슨 모델 써?"), KEYS, None, fake_services())
    assert outcome == {"type": "direct", "question": "무슨 모델 써?", "reply": "저는 네이버 리서치 앱입니다."}


def test_run_no_results_raises(fake_gemini):
    services = fake_services(collect=lambda *a: ([], [], []))
    with pytest.raises(research.ResearchError, match="검색 결과가 없습니다"):
        research.run(research.Options(topic="x", use_local=False), KEYS, None, services)


def test_run_cancel(fake_gemini):
    with pytest.raises(research.Cancelled):
        research.run(research.Options(topic="삼척 맛집"), KEYS, Recorder(cancel_after_stage="모으고"), fake_services())


def test_gemini_error_becomes_research_error(monkeypatch):
    def boom(key):
        raise gemini.GeminiError("키가 거부됐습니다")
    with pytest.raises(research.ResearchError, match="키가 거부"):
        research.run(research.Options(topic="x"), KEYS, None, fake_services(list_models=boom))


def test_stream_interrupted_redoes_answer(monkeypatch, fake_gemini):
    def broken_stream(api_key, candidates, prompt, meta, *, system=None, max_output_tokens=8192, waiter=None):
        meta.update(model_id=candidates[0])
        yield "반쯤 "
        raise gemini.StreamInterrupted("끊김", candidates[0])
    monkeypatch.setattr(gemini, "generate_stream", broken_stream)
    events: list[str] = []

    class R(research.Reporter):
        def answer_reset(self, message):
            events.append(message)

    text, meta = research.write_answer("k", ["gemini-test"], "p", "s", 100, R())
    assert text == "- 사실 [1]" and events == [research.RETRY_MESSAGE] and meta["model_id"] == "gemini-test"


def test_followup_appends_chat(fake_gemini):
    run = research.run(research.Options(topic="삼척 맛집", analyze_count=30), KEYS, None, fake_services())["run"]
    answer = research.followup(run, "주차는?", gemini.AUTO_FREE_MODEL, "gkey", None, fake_services())
    assert answer.startswith("정리")
    assert [m["role"] for m in run["chat"]] == ["user", "assistant"]


def test_view_helpers(fake_gemini):
    run = research.run(research.Options(topic="삼척 맛집", analyze_count=30), KEYS, None, fake_services())["run"]
    run["finish_reason"] = "MAX_TOKENS"
    assert any("길이 제한" in n["text"] for n in research.answer_notices(run))
    chips = dict(research.summary_chips(run, 2))
    assert chips["수집"] == 20 and chips["인용"] == 2
    details = research.details_markdown(run)
    assert "**검색어** (AI 생성)" in details and "전체 약 20건 중 20개" in details
    assert research.safe_filename("삼척/맛집?") == "삼척맛집"


# ---- Android bridge (runs the same Python on the phone)
class FakeListener:
    def __init__(self):
        self.events: list[tuple] = []

    def onStage(self, label):
        self.events.append(("stage", label))

    def onNote(self, text, icon):
        self.events.append(("note", text))

    def onProgress(self, fraction, text):
        self.events.append(("progress", fraction))

    def onDelta(self, text):
        self.events.append(("delta", text))

    def onReset(self, message):
        self.events.append(("reset", message))

    def isCancelled(self):
        return False


@pytest.fixture
def bridge(tmp_path, monkeypatch, fake_gemini):
    monkeypatch.setattr(history, "HISTORY_DIR", tmp_path / "history")
    mobile_bridge.setup(str(tmp_path / "files"), str(tmp_path / "cache"))
    monkeypatch.setattr(mobile_bridge, "_services", lambda keys: fake_services())
    return mobile_bridge


def test_bridge_meta_lists_options():
    meta = json.loads(mobile_bridge.options_meta())
    assert [m["key"] for m in meta["modes"]][0] == "auto"
    assert any(s["key"] == "blog" for s in meta["sources"])
    assert meta["defaults"]["sort_label"] == research.DEFAULT_SORT
    links = meta["usage_links"]
    assert [link["url"] for link in links] == ["https://aistudio.google.com/rate-limit", "https://console.ncloud.com"]
    assert all(link["label"] and link["hint"] for link in links)


def test_bridge_run_view_followup_export_delete(bridge, tmp_path):
    keys = json.dumps({"naver_id": "id", "naver_secret": "secret", "gemini_key": "gkey"})
    listener = FakeListener()
    out = json.loads(bridge.run_research(json.dumps({"topic": "삼척 맛집", "analyze_count": 30}), keys, listener))
    assert out["type"] == "run"
    run_id = out["id"]
    view = out["view"]
    assert view["topic"] == "삼척 맛집"
    assert "](https://blog.naver.com/u1/1)" in view["answer_markdown"]
    assert view["sources"][0]["number"] == 1 and view["sources"][0]["analyzed"] is True
    assert any(e[0] == "delta" for e in listener.events)

    records = json.loads(bridge.history_list())
    assert records[0]["id"] == run_id

    after = json.loads(bridge.followup(run_id, "주차는?", keys, FakeListener()))
    assert after["type"] == "ok" and len(after["view"]["chat"]) == 2

    for kind, suffix in (("md", ".md"), ("csv", ".csv"), ("json", ".json")):
        path = Path(bridge.export(run_id, kind))
        assert path.suffix == suffix and path.stat().st_size > 0

    bridge.history_delete(run_id)
    assert json.loads(bridge.history_list()) == []
    assert json.loads(bridge.get_view(run_id))["type"] == "error"


def test_bridge_reports_errors_as_json(bridge):
    keys = json.dumps({"naver_id": "", "naver_secret": "", "gemini_key": ""})
    out = json.loads(bridge.run_research(json.dumps({"topic": "x"}), keys, FakeListener()))
    assert out["type"] == "error" and "NAVER" in out["message"]


def test_pointed_question_gets_direct_answer(monkeypatch):
    """'어디있지?' must search the place name and ask for the answer only, not the full report."""
    fake = FakeGemini(plan={
        "searchable": True, "intent": "question", "subject": "올림픽파크텔", "category": "숙소",
        "queries": ["올림픽파크텔 위치", "올림픽파크텔 가는 법"], "checklist": ["주소", "가까운 역"], "scope_note": "",
    })
    prompts_seen: list[str] = []
    original_stream = fake.generate_stream

    def stream(api_key, candidates, prompt, meta, **kw):
        prompts_seen.append(prompt)
        return original_stream(api_key, candidates, prompt, meta, **kw)

    monkeypatch.setattr(gemini, "generate", fake.generate)
    monkeypatch.setattr(gemini, "generate_stream", stream)
    local_queries: list[str] = []

    def search_local(query, *a, **k):
        local_queries.append(query)
        return [{"name": "올림픽파크텔", "category": "호텔", "address": "서울 송파구 올림픽로 448", "telephone": ""}]

    topic = "지금 올림픽파크텔은 어디있지?"
    outcome = research.run(research.Options(topic=topic, analyze_count=30), KEYS, Recorder(),
                           fake_services(search_local=search_local))
    run = outcome["run"]
    assert run["queries"][0] == "올림픽파크텔"
    assert local_queries == ["올림픽파크텔"]
    assert run["research_question"] == topic
    final = prompts_seen[-1]
    assert "질문에만 답한다" in final
    assert "### 확인 항목표" not in final and "### 한눈에 보는 결론" not in final
    assert "장단점, 가격·이용 조건" not in final


def test_broad_topic_keeps_report_layout(fake_gemini, monkeypatch):
    prompts_seen: list[str] = []
    original = fake_gemini.generate_stream

    def stream(api_key, candidates, prompt, meta, **kw):
        prompts_seen.append(prompt)
        return original(api_key, candidates, prompt, meta, **kw)

    monkeypatch.setattr(gemini, "generate_stream", stream)
    research.run(research.Options(topic="삼척 맛집", analyze_count=30), KEYS, Recorder(), fake_services())
    assert "### 확인 항목표" in prompts_seen[-1]
    assert "### 한눈에 보는 결론" in prompts_seen[-1]
