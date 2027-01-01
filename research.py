"""Research pipeline shared by the Streamlit web app (app.py) and the Android app (android/).

AI plan → Naver search (+ map) → date-balanced sampling → blog body reading →
per-chunk fact extraction → streamed final analysis. No UI code here: each UI
passes a Reporter that shows progress its own way.
"""
from __future__ import annotations

import hashlib
import math
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Any, Callable

import requests

import crawler
import gemini
import naver
import prompts
import report

MAX_SNIPPETS_FOR_AI = 150  # single-stage (no body reading)
CHUNK_SIZE = 15            # stage-1 extraction batch (from v9)
MAX_RECORDING_SECONDS = 120
EXTRACT_WORKERS = 2        # parallel stage-1 calls; with token pacing keeps free-tier TPM/RPM safe
DISPLAY_OPTIONS = [10, 20, 30, 50, 100]
ANALYZE_OPTIONS = [30, 60, 100]
RECENCY_OPTIONS = {"전체 기간": 0, "최근 1개월": 1, "최근 3개월": 3, "최근 6개월": 6, "최근 1년": 12, "최근 2년": 24}
SORT_OPTIONS = {"정확도+최신 혼합 (권장)": ["sim", "date"], "정확도순": ["sim"], "최신순": ["date"]}
DEFAULT_SORT = "정확도+최신 혼합 (권장)"
DEFAULT_RECENCY = "전체 기간"
BUCKET_LABELS = {"recent": "최근 3개월", "mid": "3개월~1년", "old": "1년 이상", "undated": "날짜 없음"}
SOURCE_ORDER = [naver.SOURCES[k]["label"] for k in naver.SOURCES]
RETRY_MESSAGE = "응답이 중간에 끊겨 다시 작성하고 있습니다..."

# Where to see real usage. Limits are counted per key/project by Google and NAVER, so their
# consoles are the only numbers that cover the web app and the Android app together.
USAGE_LINKS = [
    {
        "label": "Gemini 사용량·한도 보기",
        "url": "https://aistudio.google.com/rate-limit",
        "hint": "Google AI Studio에서 모델별 사용량과 분당·일일 한도를 봅니다. 일일 한도는 미국 태평양 시간 자정(한국 오후 4~5시)에 초기화됩니다.",
    },
    {
        "label": "네이버 사용량 보기",
        "url": "https://console.ncloud.com",
        "hint": "로그인 후 Menu → All Services → Application Services → NAVER API HUB → Usage Statistics. "
                "Application 메뉴의 [한도 및 알림]에서 이용 한도와 임계치 알림(메일·문자)도 정할 수 있습니다.",
    },
]


class ResearchError(RuntimeError):
    """A failure to show the user as is (bad key, nothing found, AI unavailable)."""


class Cancelled(Exception):
    """The user stopped the run."""


class Reporter:
    """Progress sink. Each UI overrides what it can show; the defaults do nothing."""

    def stage(self, label: str) -> None:
        """Current step, e.g. '네이버에서 자료를 모으고 있습니다...'."""

    def note(self, text: str, icon: str = "") -> None:
        """A line for the progress log. icon is a Material Symbols name (search, warning, ...)."""

    def progress(self, fraction: float, text: str) -> None:
        """Progress of the extraction step, 0.0–1.0."""

    def answer_delta(self, text: str) -> None:
        """Next piece of the streamed answer."""

    def answer_reset(self, message: str) -> None:
        """The stream broke after some text was shown: drop it, the answer is being redone."""

    def cancelled(self) -> bool:
        return False


@dataclass
class Options:
    topic: str
    mode: str = prompts.AUTO
    request: str = ""
    sources: list[str] = field(default_factory=lambda: ["blog"])
    use_ai_plan: bool = True
    use_body: bool = True
    use_local: bool | None = None  # None: the mode's default
    custom_queries: list[str] = field(default_factory=list)
    display: int = 30
    sort_label: str = DEFAULT_SORT
    analyze_count: int = 100
    recency_label: str = DEFAULT_RECENCY
    question: str = ""  # empty: prompts.default_research_question(topic)
    model: str = gemini.AUTO_FREE_MODEL

    def normalized(self) -> Options:
        topic = self.topic.strip()
        mode = self.mode if self.mode in prompts.MODES else prompts.AUTO
        return Options(
            topic=topic,
            mode=mode,
            request=self.request.strip(),
            sources=[s for s in self.sources if s in naver.SOURCES],
            use_ai_plan=bool(self.use_ai_plan),
            use_body=bool(self.use_body),
            use_local=prompts.MODES[mode]["use_local"] if self.use_local is None else bool(self.use_local),
            custom_queries=[q.strip() for q in self.custom_queries if q and q.strip()],
            display=int(self.display),
            sort_label=self.sort_label if self.sort_label in SORT_OPTIONS else DEFAULT_SORT,
            analyze_count=int(self.analyze_count),
            recency_label=self.recency_label if self.recency_label in RECENCY_OPTIONS else DEFAULT_RECENCY,
            question=self.question.strip() or prompts.default_research_question(topic),
            model=self.model or gemini.AUTO_FREE_MODEL,
        )


@dataclass
class Keys:
    naver_id: str
    naver_secret: str
    gemini_key: str


@dataclass
class Services:
    """Network calls, replaceable so the web app can cache them and tests can fake them."""

    collect: Callable[..., tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]] = naver.collect_results
    search_local: Callable[..., list[dict[str, str]]] = naver.search_local
    list_models: Callable[[str], list[dict[str, Any]]] = gemini.list_models
    fetch_bodies: Callable[[list[dict[str, Any]]], int] = crawler.fetch_bodies
    api_base: str = naver.DEFAULT_API_BASE
    free_models: str = ""  # GEMINI_FREE_MODELS setting, comma separated


def estimated_calls(use_body: bool, use_ai_plan: bool, analyze_count: int) -> int:
    """Gemini calls in one run: plan + extraction batches + final answer."""
    plan = 1 if use_ai_plan else 0
    if not use_body:
        return plan + 1
    return plan + -(-analyze_count // CHUNK_SIZE) + 1


def validate(options: Options, keys: Keys) -> str | None:
    """Message for the first thing that blocks a run, or None."""
    if not options.topic.strip():
        return "먼저 조사 주제를 입력하세요."
    if not options.sources:
        return "검색할 곳을 하나 이상 고르세요."
    if not keys.naver_id or not keys.naver_secret:
        return "NAVER API HUB 키가 없습니다."
    if not keys.gemini_key:
        return "Gemini API 키가 없습니다."
    return None


def short_error(exc: BaseException) -> str:
    return str(exc).splitlines()[0][:160] if str(exc) else type(exc).__name__


def model_candidates(model: str, gemini_key: str, services: Services) -> tuple[list[str], int]:
    """(models to try in order, output token budget)."""
    catalog = services.list_models(gemini_key)
    candidates = gemini.build_candidates(model, catalog, gemini.free_model_priority(services.free_models))
    return candidates, gemini.output_token_budget(catalog, candidates)


def daily_fallback(answer_models: list[str], used: str) -> dict[str, str] | None:
    """When the preferred answer model's daily quota is used up and another model answered:
    {"preferred", "used", "reset"} for a notice, else None."""
    if not answer_models or not used or used == answer_models[0]:
        return None
    if not gemini.quota.is_exhausted(answer_models[0]):
        return None
    return {"preferred": answer_models[0], "used": used, "reset": gemini.reset_label(gemini.quota.reset_time())}


def _check_cancel(reporter: Reporter) -> None:
    if reporter.cancelled():
        raise Cancelled()


class Waits:
    """gemini.Waiter that tells the user why the run pauses (rate limits) and stops on cancel.

    Waits can happen in extraction worker threads; UIs such as Streamlit may only be updated from
    the thread that started the run, so those messages are queued and shown by flush()."""

    def __init__(self, reporter: Reporter):
        self.reporter = reporter
        self._main = threading.get_ident()
        self._lock = threading.Lock()
        self._pending: list[str] = []
        self._last = ""

    def __call__(self, seconds: float, reason: str) -> None:
        text = f"{reason} {math.ceil(seconds)}초 기다렸다가 이어갑니다."
        if threading.get_ident() == self._main:
            self._note(text)
        else:
            with self._lock:
                self._pending.append(text)
        end = time.monotonic() + seconds
        while (left := end - time.monotonic()) > 0:
            if self.reporter.cancelled():
                raise Cancelled()
            time.sleep(min(1.0, left))

    def flush(self) -> None:
        with self._lock:
            pending, self._pending = self._pending, []
        for text in pending:
            self._note(text)

    def _note(self, text: str) -> None:
        if text != self._last:
            self._last = text
            self.reporter.note(text, "hourglass_top")


def write_answer(
    gemini_key: str, candidates: list[str], prompt: str, system: str, max_tokens: int, reporter: Reporter,
    waits: Waits | None = None,
) -> tuple[str, dict[str, str]]:
    """Stream the answer through the reporter. If the stream dies half-way (server busy),
    the partial text is dropped and the answer is redone without streaming, other models first."""
    waits = waits or Waits(reporter)
    meta: dict[str, str] = {}
    parts: list[str] = []
    try:
        stream = gemini.generate_stream(
            gemini_key, candidates, prompt, meta, system=system, max_output_tokens=max_tokens, waiter=waits
        )
        try:
            for chunk in stream:
                _check_cancel(reporter)
                parts.append(chunk)
                reporter.answer_delta(chunk)
        finally:
            stream.close()
        return "".join(parts), meta
    except gemini.StreamInterrupted as exc:
        reporter.answer_reset(RETRY_MESSAGE)
        others = [c for c in candidates if c != exc.model_id]
        result = gemini.generate(
            gemini_key, others + [exc.model_id], prompt, system=system, max_output_tokens=max_tokens, waiter=waits
        )
        return result.text, {
            "model_id": result.model_id, "model_version": result.model_version, "finish_reason": result.finish_reason,
        }


def extract_facts(
    gemini_key: str, candidates: list[str], topic: str, checklist: list[str], items: list[dict[str, Any]],
    reporter: Reporter, waits: Waits | None = None,
) -> tuple[list[str], int]:
    """Stage 1: fact extraction per batch of CHUNK_SIZE, a few batches in parallel.
    gemini paces the batches under the per-minute token budget; waits are shown as notes."""
    waits = waits or Waits(reporter)
    chunks = [items[i:i + CHUNK_SIZE] for i in range(0, len(items), CHUNK_SIZE)]
    total = len(chunks)

    def work(index: int) -> str | None:
        if reporter.cancelled():
            return None
        prompt = prompts.build_extract_prompt(
            topic, checklist, prompts.format_sources(chunks[index], offset=index * CHUNK_SIZE), index + 1, total
        )
        try:
            return gemini.generate(
                gemini_key, candidates, prompt, system=prompts.BASE_RULES, max_output_tokens=8192, waiter=waits
            ).text
        except (gemini.GeminiError, requests.RequestException):
            return None

    reporter.progress(0.0, f"묶음 0/{total}")
    results: list[str | None] = [None] * total
    with ThreadPoolExecutor(max_workers=EXTRACT_WORKERS) as pool:
        futures = {pool.submit(work, i): i for i in range(total)}
        pending = set(futures)
        done = 0
        try:
            while pending:
                finished, pending = wait(pending, timeout=1.0, return_when=FIRST_COMPLETED)
                waits.flush()
                for future in finished:
                    results[futures[future]] = future.result()
                    done += 1
                    reporter.progress(done / total, f"묶음 {done}/{total}")
                if reporter.cancelled():
                    raise Cancelled()
        except Cancelled:
            pool.shutdown(wait=False, cancel_futures=True)
            raise
    extracts = [text for text in results if text]
    return extracts, total - len(extracts)


def run(options: Options, keys: Keys, reporter: Reporter | None = None, services: Services | None = None) -> dict[str, Any]:
    """Run one research. Returns {"type": "direct", "question", "reply"} when the topic is
    not something to search (answered directly), else {"type": "run", "run": run}.
    Raises ResearchError for failures to show, Cancelled when the user stopped it."""
    reporter = reporter or Reporter()
    services = services or Services()
    options = options.normalized()
    problem = validate(options, keys)
    if problem:
        raise ResearchError(problem)
    now = datetime.now().astimezone()
    today = now.date()
    try:
        candidates, max_tokens = model_candidates(options.model, keys.gemini_key, services)
        light = gemini.light_order(candidates)
        answer_models = gemini.answer_order(candidates, keep_first=options.model != gemini.AUTO_FREE_MODEL)
        waits = Waits(reporter)

        # 1) plan: queries + checklist
        plan = prompts.fallback_plan(options.topic, options.mode, options.request)
        if options.use_ai_plan:
            reporter.stage("AI가 검색어와 확인 항목을 만들고 있습니다...")
            try:
                planned = gemini.generate(
                    keys.gemini_key, light,
                    prompts.build_plan_prompt(options.topic, today, options.mode, options.request, answer_models[0]),
                    json_mode=True, max_output_tokens=4096, waiter=waits,
                )
                parsed = prompts.parse_plan(planned.text, options.topic)
                if parsed and not parsed["searchable"]:
                    # Not something to research (e.g. a question about the app): answer, don't search.
                    return {"type": "direct", "question": options.topic, "reply": parsed["reply"]}
                if parsed:
                    plan = parsed
                else:
                    reporter.note("AI 검색 계획을 해석하지 못해 기본 검색어를 씁니다.", "warning")
            except gemini.GeminiError as exc:
                reporter.note(f"AI 검색 계획 실패, 기본 검색어 사용: {short_error(exc)}", "warning")
        if plan["intent"] == prompts.INTENT_QUESTION and options.question == prompts.default_research_question(options.topic):
            # A pointed question ("where is X?"): ask for that answer, not the default full report.
            options = replace(options, question=options.topic)
        _check_cancel(reporter)
        queries = options.custom_queries or plan["queries"]
        reporter.note("검색어: " + " / ".join(queries), "search")

        # 2) search (+ map)
        reporter.stage("네이버에서 자료를 모으고 있습니다...")
        results, stats, errors = services.collect(
            queries, options.sources, keys.naver_id, keys.naver_secret, options.display,
            SORT_OPTIONS[options.sort_label], services.api_base,
        )
        places: list[dict[str, str]] = []
        map_note = ""
        if options.use_local:
            try:
                places = services.search_local(plan.get("subject") or options.topic, keys.naver_id, keys.naver_secret, services.api_base)
                if not places:
                    map_note = "지도 검색 결과가 없습니다."
            except naver.NaverAuthError:
                map_note = "지도(지역) 검색 API 이용 신청이 안 되어 있어 지도 정보 없이 분석했습니다."
            except (requests.RequestException, RuntimeError) as exc:
                map_note = f"지도 검색 실패: {short_error(exc)}"
        filtered, removed = naver.filter_by_recency(results, RECENCY_OPTIONS[options.recency_label], today)
        if options.use_body:
            analyzed, dist = naver.stratify(filtered, options.analyze_count, today)
        else:
            analyzed = naver.rank_for_analysis(filtered)[:MAX_SNIPPETS_FOR_AI]
            dist = {b: sum(1 for i in analyzed if naver.age_bucket(i, today) == b) for b in BUCKET_LABELS}
        chosen = {id(item) for item in analyzed}
        ordered = analyzed + [i for i in naver.rank_for_analysis(filtered) if id(i) not in chosen]
        reporter.note(
            f"{len(results)}개 수집 → 기간 밖 {removed}개 제외 → 분석 {len(analyzed)}개"
            + (f" · 지도 {len(places)}곳" if options.use_local else ""),
            "inventory_2",
        )
        if errors:
            reporter.note(f"일부 검색 실패 {len(errors)}건 (나머지로 계속 진행)", "warning")
        if not analyzed and not places:
            raise ResearchError("조건에 맞는 검색 결과가 없습니다. 기간을 넓히거나 검색할 곳·검색어를 바꿔 보세요.")
        _check_cancel(reporter)

        # 3) body reading + 4) stage-1 extraction
        extracts: list[str] = []
        chunk_failed = 0
        bodies = 0
        if options.use_body and analyzed:
            reporter.stage("블로그 본문을 읽고 있습니다...")
            bodies = services.fetch_bodies(analyzed)
            reporter.note(f"블로그 본문 {bodies}개 확보 (나머지는 검색 요약문 사용)", "article")
            _check_cancel(reporter)
            reporter.stage("AI가 글에서 사실 정보를 뽑고 있습니다...")
            extracts, chunk_failed = extract_facts(
                keys.gemini_key, light, options.topic, plan["checklist"], analyzed, reporter, waits
            )
            if chunk_failed:
                reporter.note(f"{chunk_failed}개 묶음 추출 실패 (해당 글은 분석에서 빠짐)", "warning")
            if not extracts:
                reporter.note("사실 추출이 모두 실패해 요약문 방식으로 분석합니다.", "warning")
        _check_cancel(reporter)

        # 5) final analysis (streamed)
        reporter.stage("AI가 최종 정리를 하고 있습니다...")
        common = {"mode": options.mode, "request": options.request, "places": places}
        if extracts:
            prompt = prompts.build_final_prompt(options.topic, options.question, plan, analyzed, extracts, today, dist, **common)
        else:
            prompt = prompts.build_summary_prompt(
                options.topic, options.question, plan, analyzed[:MAX_SNIPPETS_FOR_AI], today, **common
            )
        summary, meta = write_answer(
            keys.gemini_key, answer_models, prompt, prompts.BASE_RULES, max_tokens, reporter, waits
        )
    except (gemini.GeminiError, naver.NaverAuthError, requests.RequestException) as exc:
        raise ResearchError(str(exc)) from exc
    except RuntimeError as exc:
        if isinstance(exc, ResearchError):
            raise
        raise ResearchError(str(exc)) from exc

    run_record = {
        "id": f"{now:%Y%m%d-%H%M%S}-{hashlib.sha1(options.topic.encode('utf-8')).hexdigest()[:6]}",
        "created": now.strftime("%Y-%m-%d %H:%M"),
        "topic": options.topic,
        "mode": options.mode,
        "mode_label": prompts.MODES[options.mode]["label"],
        "request": options.request,
        "research_question": options.question,
        "plan": plan,
        "queries": queries,
        "source_labels": [naver.SOURCES[s]["label"] for s in options.sources],
        "sort": options.sort_label,
        "recency_label": options.recency_label,
        "removed_by_recency": removed,
        "stats": stats,
        "errors": errors,
        "results": ordered,  # analyzed items first, so [n] numbers match everywhere
        "analyzed_count": len(analyzed),
        "dist": dist,
        "use_body": options.use_body,
        "bodies_fetched": bodies,
        "extracts": extracts,
        "chunk_failed": chunk_failed,
        "places": places,
        "map_note": map_note,
        "summary": summary,
        "requested_model": options.model,
        "model_id": meta.get("model_id", ""),
        "daily_fallback": daily_fallback(answer_models, meta.get("model_id", "")),
        "model_version": meta.get("model_version", ""),
        "finish_reason": meta.get("finish_reason", ""),
        "chat": [],
    }
    return {"type": "run", "run": run_record}


def followup(
    run_record: dict[str, Any], question: str, model: str, gemini_key: str,
    reporter: Reporter | None = None, services: Services | None = None,
) -> str:
    """Answer a follow-up from the collected material only (no new search).
    Appends the question and answer to run_record['chat'] and returns the answer."""
    reporter = reporter or Reporter()
    services = services or Services()
    question = question.strip()
    if not question:
        raise ResearchError("질문을 입력하세요.")
    if not gemini_key:
        raise ResearchError("Gemini API 키가 없습니다.")
    results = run_record["results"]
    try:
        candidates, max_tokens = model_candidates(model, gemini_key, services)
        answer_models = gemini.answer_order(candidates, keep_first=bool(model) and model != gemini.AUTO_FREE_MODEL)
        prompt = prompts.build_followup_prompt(
            run_record["topic"], results[: run_record["analyzed_count"]], run_record["summary"], run_record["chat"],
            question, datetime.now().date(), extracts=run_record.get("extracts"), places=run_record.get("places"),
        )
        answer, _ = write_answer(gemini_key, answer_models, prompt, prompts.FOLLOWUP_RULES, max_tokens, reporter)
    except (gemini.GeminiError, requests.RequestException) as exc:
        raise ResearchError(str(exc)) from exc
    run_record["chat"] += [{"role": "user", "content": question}, {"role": "assistant", "content": str(answer)}]
    return str(answer)


def transcribe(
    wav: bytes, kind: str, gemini_key: str, reporter: Reporter | None = None, services: Services | None = None,
) -> dict[str, Any]:
    """What was said in a recording. kind "topic": {"topic", "request", "heard"}, "question": {"question"};
    both with "clear": False when it may well be wrong and the user should check it first.
    The recording goes to Gemini and is not saved here."""
    build_prompt, fields = prompts.VOICE_KINDS[kind]
    if not gemini_key:
        raise ResearchError("Gemini API 키가 있어야 말로 입력할 수 있습니다.")
    if len(wav) > (MAX_RECORDING_SECONDS + 1) * gemini.WAV_BYTES_PER_SECOND:
        raise ResearchError(f"녹음이 너무 깁니다. {MAX_RECORDING_SECONDS // 60}분 안으로 다시 말해 주세요.")
    if not gemini.has_sound(wav):  # a model may make up words for silence
        raise ResearchError("녹음에 소리가 없습니다. 마이크가 꺼져 있지 않은지 확인하고 다시 말해 주세요.")
    clear = gemini.is_clear(wav)
    wav = gemini.prepare_speech(wav)

    def ask(models: list[str], **how: Any) -> tuple[dict[str, Any] | None, str]:
        reply = gemini.generate(
            gemini_key, models, build_prompt(), system=prompts.VOICE_RULES, json_mode=True,
            max_output_tokens=2048, wav=wav, **how,
        )
        return prompts.parse_voice(reply.text, *fields), reply.model_id

    try:
        # Always the automatic choice: a model picked for the answers may not take sound.
        candidates, _ = model_candidates(gemini.AUTO_FREE_MODEL, gemini_key, services or Services())
        models = gemini.light_order(candidates)
        try:
            heard, used = ask(models, quick=True)
        except (gemini.GeminiError, requests.RequestException):  # all busy: now wait for one
            heard, used = ask(models, waiter=Waits(reporter or Reporter()))
        others = [m for m in models if m != used]
        if heard is None and others:
            clear = False  # one model heard nothing, so what another hears needs a look
            try:
                heard, _ = ask(others, quick=True)
            except (gemini.GeminiError, requests.RequestException):
                pass  # the first answer stands: nothing heard
    except (gemini.GeminiError, requests.RequestException) as exc:
        raise ResearchError(f"음성을 글로 옮기지 못했습니다. 다시 말하거나 직접 입력해 주세요. ({short_error(exc)})") from exc
    if heard is None:
        raise ResearchError("말소리를 알아듣지 못했습니다. 마이크에 조금 더 가까이 대고 다시 말하거나 직접 입력해 주세요.")
    return {**heard, "clear": clear}


# ---------------------------------------------------------------- what a result screen shows
def answer_notices(run_record: dict[str, Any]) -> list[dict[str, str]]:
    """Notices above the AI answer: [{"level": "info"|"warning", "text"}]."""
    notices: list[dict[str, str]] = []
    if run_record.get("chunk_failed"):
        notices.append({"level": "warning", "text": f"{run_record['chunk_failed']}개 묶음의 사실 추출이 실패해 일부 글이 분석에서 빠졌습니다."})
    requested, used = run_record.get("requested_model", ""), run_record.get("model_id", "")
    fallback = run_record.get("daily_fallback")
    if fallback:
        notices.append({"level": "info", "text": (
            f"오늘 {fallback['preferred']}의 하루 한도를 다 써서 {fallback['used']}로 답했습니다. "
            f"한도는 한국 시간 {fallback['reset']}에 초기화됩니다."
        )})
    elif requested and requested != gemini.AUTO_FREE_MODEL and used and used != requested:
        notices.append({"level": "info", "text": f"선택한 {requested} 대신 {used}로 분석했습니다."})
    finish = run_record.get("finish_reason", "")
    if finish == "MAX_TOKENS":
        notices.append({"level": "warning", "text": "답변이 길이 제한에 걸려 끝부분이 잘렸습니다. 분석 글 수를 줄이거나 기간을 좁혀 다시 조사하세요."})
    elif finish not in ("", "STOP"):
        notices.append({"level": "warning", "text": f"답변이 정상적으로 끝나지 않았습니다 (사유: {finish})."})
    return notices


def summary_chips(run_record: dict[str, Any], cited_count: int) -> list[tuple[str, int]]:
    chips = [
        ("수집", len(run_record["results"])), ("분석", run_record["analyzed_count"]),
        ("본문", run_record.get("bodies_fetched", 0)), ("인용", cited_count),
    ]
    chips += [(BUCKET_LABELS[k], v) for k, v in (run_record.get("dist") or {}).items() if v and k in BUCKET_LABELS]
    return chips


def details_markdown(run_record: dict[str, Any]) -> str:
    """The '검색 상세' block."""
    plan = run_record["plan"]
    origin = "AI 생성" if plan.get("source") == "ai" else "기본 규칙"
    blocks = [
        f"**검색어** ({origin}): {report.escape_md(' / '.join(run_record['queries']))}",
        f"**분류:** {report.escape_md(plan['category'])}",
        f"**확인 항목:** {report.escape_md(', '.join(plan['checklist']))}",
    ]
    if plan.get("scope_note"):
        blocks.append(f"**조사 범위:** {report.escape_md(plan['scope_note'])}")
    if run_record.get("request"):
        blocks.append(f"**추가 요청:** {report.escape_md(run_record['request'])}")
    stats = [
        f"- {s['source_label']} · {report.escape_md(s['query'])}: 전체 약 {s['total']:,}건 중 {s['collected']}개"
        for s in run_record["stats"]
    ]
    if stats:
        blocks.append("\n".join(stats))
    if run_record["removed_by_recency"]:
        blocks.append(f"기간 필터로 {run_record['removed_by_recency']}개를 뺐습니다.")
    return "\n\n".join(blocks)


def safe_filename(topic: str) -> str:
    return "".join(ch for ch in topic if ch.isalnum() or ch in " _-").strip()[:30] or "report"
