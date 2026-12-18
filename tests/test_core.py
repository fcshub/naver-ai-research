"""Offline tests (no API calls). Run: .venv\\Scripts\\python -m pytest -q"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import gemini  # noqa: E402
import naver  # noqa: E402
import prompts  # noqa: E402
import report  # noqa: E402


def make_item(url, query="q", rank=1, source="blog", date_="20261201", ad=""):
    return {
        "source": source, "source_label": naver.SOURCES[source]["label"], "title": f"t {url}",
        "description": "d", "author": "a", "date": date_, "url": url, "matched_queries": [query],
        "best_rank": rank, "ad_flag": ad, "raw": {},
    }


# ---- naver
def test_normalize_url_merges_mobile_and_trailing_slash():
    assert naver.normalize_url("https://m.blog.naver.com/abc/123/") == naver.normalize_url("http://blog.naver.com/abc/123")


def test_normalize_url_keeps_query_for_kin():
    a = naver.normalize_url("https://kin.naver.com/qna/detail.naver?d1id=1&docId=10")
    b = naver.normalize_url("https://kin.naver.com/qna/detail.naver?d1id=1&docId=11")
    assert a != b


def test_parse_date_blog_and_news():
    assert naver.parse_date({"postdate": "20261203"}) == "20261203"
    assert naver.parse_date({"pubDate": "Tue, 15 Dec 2026 10:00:00 +0900"}) == "20261215"
    assert naver.parse_date({}) == ""


def test_detect_ad():
    assert naver.detect_ad("업체로부터 제품을 제공받아 작성") == "sponsored"
    assert naver.detect_ad("소정의 원고료를 받았습니다") == "sponsored"
    assert naver.detect_ad("내돈내산 솔직 후기") == "self_paid"
    assert naver.detect_ad("그냥 다녀온 후기") == ""


def test_collect_survives_one_failure_and_merges(monkeypatch):
    def fake_search(source, query, *args, **kwargs):
        if query == "bad":
            raise RuntimeError("429")
        return [make_item("https://blog.naver.com/x/1", query, rank=3 if query == "b" else 5),
                make_item(f"https://blog.naver.com/{query}/2", query)], 100

    monkeypatch.setattr(naver, "search_source", fake_search)
    results, stats, errors = naver.collect_results(["a", "bad", "b"], ["blog"], "id", "s", 10, ["sim"])
    assert len(errors) == 1 and "bad" in errors[0]
    assert len(results) == 3
    shared = next(r for r in results if r["url"].endswith("/x/1"))
    assert shared["matched_queries"] == ["a", "b"]
    assert shared["best_rank"] == 3
    assert [s["query"] for s in stats] == ["a", "b"]


def test_collect_raises_when_everything_fails(monkeypatch):
    def fake_search(*args, **kwargs):
        raise naver.NaverAuthError("401")

    monkeypatch.setattr(naver, "search_source", fake_search)
    with pytest.raises(RuntimeError):
        naver.collect_results(["a"], ["blog", "kin"], "id", "s", 10, ["sim"])


def test_collect_mixed_sorts_merges_stats(monkeypatch):
    def fake_search(source, query, cid, sec, display, sort, api_base):
        return [make_item(f"https://blog.naver.com/{sort}/1", query)], 50

    monkeypatch.setattr(naver, "search_source", fake_search)
    results, stats, errors = naver.collect_results(["a"], ["blog"], "id", "s", 10, ["sim", "date"])
    assert len(results) == 2 and errors == []
    assert stats == [{"source_label": "블로그", "query": "a", "total": 50, "collected": 2}]


def test_stratify_balances_by_age():
    today = date(2026, 12, 18)
    recent = [make_item(f"r{i}", date_="20261201", rank=i) for i in range(10)]
    mid = [make_item(f"m{i}", date_="20260601", rank=i) for i in range(10)]
    old = [make_item(f"o{i}", date_="20200101", rank=i) for i in range(10)]
    picked, dist = naver.stratify(recent + mid + old, 10, today)
    assert len(picked) == 10
    assert dist == {"recent": 4, "mid": 4, "old": 2, "undated": 0}


def test_stratify_fills_from_other_buckets():
    today = date(2026, 12, 18)
    items = [make_item(f"r{i}", date_="20261201") for i in range(3)] + [make_item(f"u{i}", date_="") for i in range(5)]
    picked, dist = naver.stratify(items, 6, today)
    assert len(picked) == 6 and dist["recent"] == 3 and dist["undated"] == 3


def test_filter_by_recency_keeps_undated():
    items = [make_item("u1", date_="20261201"), make_item("u2", date_="20200101"), make_item("u3", date_="")]
    kept, removed = naver.filter_by_recency(items, 12, today=date(2026, 12, 18))
    assert [i["url"] for i in kept] == ["u1", "u3"]
    assert removed == 1


def test_rank_prefers_multi_query_and_demotes_sponsored():
    a = make_item("a", rank=1, ad="sponsored")
    b = make_item("b", rank=2)
    c = make_item("c", rank=9)
    c["matched_queries"] = ["q1", "q2"]
    assert [i["url"] for i in naver.rank_for_analysis([a, b, c])] == ["c", "b", "a"]


# ---- crawler / config
def test_to_mobile_url():
    import crawler

    assert crawler.to_mobile_url("https://blog.naver.com/abc/223") == "https://m.blog.naver.com/abc/223"
    assert crawler.to_mobile_url("https://blog.naver.com/PostView.naver?blogId=abc&logNo=223") == "https://m.blog.naver.com/abc/223"
    assert crawler.to_mobile_url("https://cafe.naver.com/x/1") is None


def test_extract_body_and_ad_zone():
    import crawler

    page = "<html><div class='se-main-container'><script>x()</script>" + "맛있어요 " * 20 + "<p>소정의 원고료를 받았습니다</p></div></html>"
    body = crawler.extract_body(page)
    assert body and "x()" not in body
    assert naver.detect_ad(crawler.ad_zone(body)) == "sponsored"
    assert crawler.extract_body("<div>no container</div>") is None


def test_config_accepts_v9_secret_names(monkeypatch):
    import config

    monkeypatch.setattr(config, "_read", lambda name: {"NAVER_CLIENT_ID": "old-id"}.get(name, ""))  # no real env used
    assert config.get_setting("NAVER_API_KEY_ID") == "old-id"
    assert config.get_setting("NAVER_API_KEY", "dflt") == "dflt"


def test_config_finds_keys_in_sections_and_any_case(monkeypatch):
    import config

    for name in ("NAVER_API_KEY_ID", "NAVER_CLIENT_ID", "GEMINI_API_KEY"):
        monkeypatch.delenv(name, raising=False)  # ignore the developer's real .env values
    fake = {"naver": {"NAVER_CLIENT_ID": "id1"}, "gemini_api_key": "g-key", "empty": ""}
    monkeypatch.setattr(config, "_secrets", lambda: (lambda out: (config._flatten(fake, out), out)[1])({}))
    assert config.get_setting("NAVER_API_KEY_ID") == "id1"
    assert config.get_setting("GEMINI_API_KEY") == "g-key"
    assert config.secret_names() == ["GEMINI_API_KEY", "NAVER_CLIENT_ID"]


# ---- prompts
def test_mode_queries_and_checklist():
    assert prompts.suggest_search_queries("삼척 맛집", "food") == [
        "삼척 맛집", "삼척 맛집 후기", "삼척 맛집 웨이팅", "삼척 맛집 가격", "삼척 맛집 메뉴", "삼척 맛집 주차"]
    assert prompts.fallback_plan("x", "travel")["checklist"][0] == "입장료·비용"


def test_final_prompt_has_extracts_places_and_request():
    plan = prompts.fallback_plan("삼척 맛집", "food")
    place = {"name": "가게", "category": "한식", "address": "강원 삼척", "telephone": "", "map_url": "u"}
    text = prompts.build_final_prompt(
        "삼척 맛집", "q", plan, [make_item("u")], ["- 가격 1만원 [1]"], date(2026, 12, 18),
        {"recent": 1}, mode="food", request="주차 편한 곳", places=[place],
    )
    assert "가격 1만원 [1]" in text and "강원 삼척" in text and "주차 편한 곳" in text and "추천 장소" in text


def test_extract_prompt_keeps_numbering_offset():
    items = [make_item("a"), make_item("b")]
    chunk = prompts.format_sources(items, offset=15)
    assert chunk.startswith("[16]") and "[17]" in chunk


def test_suggest_queries_by_category():
    assert prompts.suggest_search_queries("스타벅스 쿠폰")[2:] == ["스타벅스 쿠폰 실제 사용 사례", "스타벅스 쿠폰 사용 조건"]
    assert prompts.suggest_search_queries("  ") == []


def test_base_rules_are_topic_neutral():
    # v7 hard-coded one store and one coupon into every analysis.
    assert "석촌호수" not in prompts.BASE_RULES
    assert "30분" not in prompts.BASE_RULES


def test_parse_plan_valid_and_invalid():
    plan = prompts.parse_plan(
        '```json\n{"category":"쿠폰","queries":["x 후기","x 조건"],"checklist":["주말 사용"],"scope_note":"A점"}\n```',
        "x",
    )
    assert plan["queries"][0] == "x" and plan["checklist"] == ["주말 사용"] and plan["source"] == "ai"
    assert prompts.parse_plan("not json", "x") is None
    direct = prompts.parse_plan('{"searchable": false, "reply": "Gemini를 씁니다.", "queries": []}', "무슨 모델?")
    assert direct == {"searchable": False, "reply": "Gemini를 씁니다."}
    # searchable=false without a reply is treated as a normal (invalid) plan, never a silent stop
    assert prompts.parse_plan('{"searchable": false, "queries": [], "checklist": []}', "x") is None
    assert "gemini-x" in prompts.build_plan_prompt("t", date(2026, 12, 18), model_name="gemini-x")
    assert prompts.parse_plan('{"queries": [], "checklist": []}', "x") is None


def test_summary_prompt_uses_plan_checklist():
    plan = prompts.fallback_plan("강남 맛집")
    text = prompts.build_summary_prompt("강남 맛집", "q", plan, [make_item("u")], date(2026, 12, 18))
    assert "웨이팅·예약" in text and "[1] (블로그" in text


# ---- report
def test_link_citations():
    results = [make_item("https://blog.naver.com/a/1"), make_item("https://blog.naver.com/b/2")]
    text, cited, invalid = report.link_citations("가격은 만원 [2][1]. 주말 불가 [1, 2]. 이상 [9]. 링크 [3](x)", results)
    assert cited == [1, 2]
    assert invalid == [9]
    assert "[\\[2\\]](https://blog.naver.com/b/2)" in text
    assert "[3](x)" in text  # existing markdown links untouched


def test_for_display_escapes_tilde_and_dollar():
    assert report.for_display("1~2시간 $5") == "1\\~2시간 \\$5"


def test_csv_has_bom_and_rows():
    run = {"results": [make_item("u")], "analyzed_count": 1}
    data = report.to_csv(run)
    assert data.startswith("﻿".encode("utf-8")) and b"u" in data


# ---- gemini
def test_build_candidates():
    available = [{"id": "gemini-a"}, {"id": "gemini-b"}]
    assert gemini.build_candidates("auto-free", available, ["gemini-x", "gemini-b", "gemini-a"]) == ["gemini-b", "gemini-a"]
    assert gemini.build_candidates("gemini-a", available, ["gemini-b"]) == ["gemini-a", "gemini-b"]
    with pytest.raises(gemini.GeminiError):
        gemini.build_candidates("gemini-z", available, [])


def test_parse_chunk_skips_thoughts_and_reads_finish():
    data = {"candidates": [{"content": {"parts": [{"text": "생각", "thought": True}, {"text": "답"}]},
                            "finishReason": "MAX_TOKENS"}], "modelVersion": "gemini-a-001"}
    assert gemini.parse_chunk(data) == ("답", "MAX_TOKENS", "gemini-a-001")


class FakeStream:
    def __init__(self, lines):
        self.lines = lines
        self.encoding = None

    def iter_lines(self, decode_unicode=True):
        yield from self.lines

    def close(self):
        pass


def test_stream_falls_back_when_first_chunk_is_error(monkeypatch):
    busy = 'data: {"error": {"message": "high demand"}}'
    ok = 'data: {"candidates": [{"content": {"parts": [{"text": "안녕"}]}, "finishReason": "STOP"}]}'
    calls = []

    def fake_open(api_key, remaining, payload, stream, waiter=None):
        calls.append(remaining[0])
        return (FakeStream([busy]) if remaining[0] == "gemini-a" else FakeStream([ok])), remaining[0]

    monkeypatch.setattr(gemini, "_open", fake_open)
    monkeypatch.setattr(gemini, "_backoff", lambda attempt: None)
    meta = {}
    text = "".join(gemini.generate_stream("k", ["gemini-a", "gemini-b"], "p", meta))
    assert text == "안녕"
    assert calls == ["gemini-a", "gemini-a", "gemini-b"]  # one retry, then next model
    assert meta["model_id"] == "gemini-b" and meta["finish_reason"] == "STOP"


def test_output_token_budget():
    available = [{"id": "a", "output_limit": 65536}, {"id": "b", "output_limit": 8192}]
    assert gemini.output_token_budget(available, ["a"]) == gemini.MAX_OUTPUT_TOKENS_CAP
    assert gemini.output_token_budget(available, ["a", "b"]) == 8192


def test_question_intent_plan_and_fallback():
    plan = prompts.parse_plan(
        '{"intent":"question","subject":"올림픽파크텔","queries":["올림픽파크텔 위치"],"checklist":["주소"]}',
        "지금 올림픽파크텔은 어디있지?",
    )
    assert plan["intent"] == "question" and plan["queries"][0] == "올림픽파크텔"
    broad = prompts.parse_plan('{"queries":["x 후기"],"checklist":["가격"]}', "x")
    assert broad["intent"] == "research" and broad["queries"][0] == "x"
    assert prompts.fallback_plan("올림픽파크텔 어디야")["intent"] == "question"
    assert prompts.fallback_plan("삼척 맛집")["intent"] == "research"
    assert prompts.fallback_plan("올림픽파크텔", request="주소만 알려줘")["intent"] == "question"
