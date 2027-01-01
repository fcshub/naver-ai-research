"""Entry points the Android app (Kotlin, through Chaquopy) calls.

The research itself is the same research.py / naver.py / gemini.py / prompts.py /
report.py / history.py the Streamlit web app uses; the build copies those files
into the APK. Everything returned to Kotlin is a JSON string, and progress comes
back through a Kotlin listener object (see PythonBridge.kt).
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

import gemini
import history
import naver
import prompts
import report
import research

_EXPORT_DIR: Path | None = None
_RUNS: dict[str, dict[str, Any]] = {}
_RUNS_LOCK = threading.Lock()
_MODEL_CACHE: dict[str, tuple[float, list[dict[str, Any]]]] = {}
MODEL_CACHE_SECONDS = 3600
HISTORY_LIMIT = 50


def setup(files_dir: str, cache_dir: str) -> None:
    """Point history and exports at the app's private folders."""
    global _EXPORT_DIR
    history.HISTORY_DIR = Path(files_dir) / "history"
    _EXPORT_DIR = Path(cache_dir) / "exports"


def _dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def _error(message: str) -> str:
    return _dump({"type": "error", "message": message})


# ---------------------------------------------------------------- options and settings
def options_meta() -> str:
    """Choices for the input screen, so they stay identical to the web app's."""
    return _dump({
        "modes": [
            {"key": key, "label": mode["label"], "hint": mode["hint"], "use_local": mode["use_local"]}
            for key, mode in prompts.MODES.items()
        ],
        "sources": [{"key": key, "label": source["label"]} for key, source in naver.SOURCES.items()],
        "display_options": research.DISPLAY_OPTIONS,
        "analyze_options": research.ANALYZE_OPTIONS,
        "sort_options": list(research.SORT_OPTIONS),
        "recency_options": list(research.RECENCY_OPTIONS),
        "auto_model": gemini.AUTO_FREE_MODEL,
        "usage_links": research.USAGE_LINKS,
        "defaults": {
            "mode": prompts.AUTO, "sources": ["blog"], "display": 30, "analyze_count": 100,
            "sort_label": research.DEFAULT_SORT, "recency_label": research.DEFAULT_RECENCY,
            "use_body": True, "use_ai_plan": True,
        },
    })


def suggest_queries(topic: str, mode: str) -> str:
    return _dump(prompts.suggest_search_queries(topic, mode))


def default_question(topic: str) -> str:
    return prompts.default_research_question(topic)


def estimated_calls(use_body: bool, use_ai_plan: bool, analyze_count: int) -> int:
    return research.estimated_calls(bool(use_body), bool(use_ai_plan), int(analyze_count))


def _cached_models(api_key: str) -> list[dict[str, Any]]:
    hit = _MODEL_CACHE.get(api_key)
    if hit and time.time() - hit[0] < MODEL_CACHE_SECONDS:
        return hit[1]
    models = gemini.list_models(api_key)
    _MODEL_CACHE[api_key] = (time.time(), models)
    return models


def list_models(keys_json: str) -> str:
    keys = json.loads(keys_json)
    try:
        _MODEL_CACHE.pop(keys.get("gemini_key", ""), None)  # explicit refresh
        models = _cached_models(keys.get("gemini_key", ""))
    except Exception as exc:  # noqa: BLE001 - shown to the user
        return _error(str(exc))
    return _dump({"type": "ok", "models": [{"id": m["id"], "display_name": m["display_name"]} for m in models]})


def _keys(data: dict[str, Any]) -> research.Keys:
    return research.Keys(
        str(data.get("naver_id", "")).strip(), str(data.get("naver_secret", "")).strip(),
        str(data.get("gemini_key", "")).strip(),
    )


def _services(keys: dict[str, Any]) -> research.Services:
    return research.Services(
        list_models=_cached_models,
        api_base=str(keys.get("api_base") or naver.DEFAULT_API_BASE),
        free_models=str(keys.get("free_models") or ""),
    )


# ---------------------------------------------------------------- progress
class _ListenerReporter(research.Reporter):
    """Forwards progress to the Kotlin listener (methods onStage, onNote, ...)."""

    def __init__(self, listener: Any):
        self.listener = listener

    def stage(self, label: str) -> None:
        self.listener.onStage(label)

    def note(self, text: str, icon: str = "") -> None:
        self.listener.onNote(text, icon)

    def progress(self, fraction: float, text: str) -> None:
        self.listener.onProgress(float(fraction), text)

    def answer_delta(self, text: str) -> None:
        self.listener.onDelta(text)

    def answer_reset(self, message: str) -> None:
        self.listener.onReset(message)

    def cancelled(self) -> bool:
        return bool(self.listener.isCancelled())


# ---------------------------------------------------------------- runs
def _remember(run: dict[str, Any]) -> None:
    with _RUNS_LOCK:
        _RUNS[run["id"]] = run
        while len(_RUNS) > 5:
            _RUNS.pop(next(iter(_RUNS)))


def _get_run(run_id: str) -> dict[str, Any] | None:
    with _RUNS_LOCK:
        run = _RUNS.get(run_id)
    if run is None:
        run = history.load(run_id)
        if run is not None:
            _remember(run)
    return run


def _save(run: dict[str, Any]) -> str:
    try:
        history.save(run)
        return ""
    except OSError as exc:
        return f"조사 기록 저장 실패: {exc}"


def run_research(options_json: str, keys_json: str, listener: Any) -> str:
    """Run one research. Returns JSON: {"type": "run", "id", "view"} | {"type": "direct", ...}
    | {"type": "cancelled"} | {"type": "error", "message"}."""
    data = json.loads(options_json)
    keys = json.loads(keys_json)
    fields = research.Options.__dataclass_fields__
    options = research.Options(**{k: v for k, v in data.items() if k in fields})
    if not data.get("model"):
        options.model = str(keys.get("model") or gemini.AUTO_FREE_MODEL)
    try:
        outcome = research.run(options, _keys(keys), _ListenerReporter(listener), _services(keys))
    except research.Cancelled:
        return _dump({"type": "cancelled"})
    except research.ResearchError as exc:
        return _error(str(exc))
    except Exception as exc:  # noqa: BLE001 - never crash the app; show what happened
        return _error(f"예상하지 못한 오류: {type(exc).__name__}: {exc}")
    if outcome["type"] == "direct":
        return _dump(outcome)
    run = outcome["run"]
    _remember(run)
    warning = _save(run)
    return _dump({"type": "run", "id": run["id"], "view": build_view(run), "warning": warning})


def followup(run_id: str, question: str, keys_json: str, listener: Any) -> str:
    run = _get_run(run_id)
    if run is None:
        return _error("조사 기록을 찾지 못했습니다.")
    keys = json.loads(keys_json)
    model = str(keys.get("model") or gemini.AUTO_FREE_MODEL)
    try:
        research.followup(run, question, model, _keys(keys).gemini_key, _ListenerReporter(listener), _services(keys))
    except research.Cancelled:
        return _dump({"type": "cancelled"})
    except research.ResearchError as exc:
        return _error(str(exc))
    except Exception as exc:  # noqa: BLE001
        return _error(f"예상하지 못한 오류: {type(exc).__name__}: {exc}")
    _save(run)
    return _dump({"type": "ok", "view": build_view(run)})


def transcribe(wav: Any, kind: str, keys_json: str) -> str:
    """What was said in a recording (a Kotlin ByteArray holding a WAV file)."""
    keys = json.loads(keys_json)
    try:
        heard = research.transcribe(bytes(wav), kind, _keys(keys).gemini_key, services=_services(keys))
    except research.ResearchError as exc:
        return _error(str(exc))
    except Exception as exc:  # noqa: BLE001
        return _error(f"예상하지 못한 오류: {type(exc).__name__}: {exc}")
    return _dump({"type": "ok", **heard})


def get_view(run_id: str) -> str:
    run = _get_run(run_id)
    if run is None:
        return _error("조사 기록을 찾지 못했습니다.")
    return _dump({"type": "ok", "view": build_view(run)})


def history_list() -> str:
    return _dump(history.list_records(HISTORY_LIMIT))


def history_delete(run_id: str) -> None:
    with _RUNS_LOCK:
        _RUNS.pop(run_id, None)
    history.delete(run_id)


def export(run_id: str, kind: str) -> str:
    """Write the report (md), table (csv) or raw data (json) and return its path, '' if not found."""
    run = _get_run(run_id)
    if run is None or _EXPORT_DIR is None:
        return ""
    _EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    for old in _EXPORT_DIR.iterdir():  # keep only the latest export
        old.unlink(missing_ok=True)
    data = {
        "md": lambda: report.to_markdown(run).encode("utf-8"),
        "csv": lambda: report.to_csv(run),
        "json": lambda: report.to_json(run),
    }[kind]()
    path = _EXPORT_DIR / f"{research.safe_filename(run['topic'])}.{kind}"
    path.write_bytes(data)
    return str(path)


# ---------------------------------------------------------------- result screen
def build_view(run: dict[str, Any]) -> dict[str, Any]:
    """Everything the result screen shows, already formatted (Markdown or plain text)."""
    results = run["results"]
    linked, cited, invalid = report.link_citations(run["summary"], results)
    notices = research.answer_notices(run)
    if invalid:
        notices.append({"level": "warning", "text": f"AI가 없는 출처 번호 {invalid}를 썼습니다. 그 문장은 근거가 확인되지 않은 것으로 보세요."})
    present = {item["source_label"] for item in results}
    return {
        "id": run["id"],
        "topic": run["topic"],
        "meta": " · ".join(x for x in (
            run["created"], run.get("mode_label", ""), ", ".join(run["source_labels"]), run["recency_label"]) if x),
        "chips": [{"label": name, "value": value} for name, value in research.summary_chips(run, len(cited))],
        "errors": run["errors"],
        "notices": notices,
        "answer_markdown": report.for_display(linked),
        "model_label": run.get("model_version") or run.get("model_id", ""),
        "cited_count": len(cited),
        "cited_markdown": report.for_display(report.cited_sources_markdown(results, cited)),
        "places_count": len(run.get("places") or []),
        "places_markdown": report.for_display(report.places_markdown(run.get("places") or [])),
        "map_note": run.get("map_note", ""),
        "extracts": [report.for_display(report.link_citations(text, results)[0]) for text in run.get("extracts") or []],
        "details_markdown": report.for_display(research.details_markdown(run)),
        "source_labels": [label for label in research.SOURCE_ORDER if label in present],
        "sources": [
            {
                "number": number,
                "title": item["title"] or "제목 없음",
                "url": item["url"],
                "label": item["source_label"],
                "meta": " · ".join(report.source_meta(item)),
                "description": item["description"],
                "sponsored": item["ad_flag"] == "sponsored",
                "analyzed": number <= run["analyzed_count"],
            }
            for number, item in enumerate(results, start=1)
        ],
        "chat": [
            {"role": m["role"], "markdown": report.for_display(report.link_citations(m["content"], results)[0])}
            for m in run.get("chat") or []
        ],
    }
