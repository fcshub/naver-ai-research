"""Google Gemini REST client: live model discovery, free-model fallback, streaming."""
from __future__ import annotations

import array
import base64
import io
import json
import math
import random
import re
import threading
import time
import wave
from collections import deque
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import requests

API_VERSION = "v1beta"  # keep discovery and generation on the same API version
API_BASE = f"https://generativelanguage.googleapis.com/{API_VERSION}"
AUTO_FREE_MODEL = "auto-free"
RETRIABLE_CODES = {408, 429, 500, 502, 503, 504}
MAX_RETRIES_PER_MODEL = 3
MAX_OUTPUT_TOKENS_CAP = 16384
WAV_BYTES_PER_SECOND = 16_000 * 2  # recordings are 16 kHz, 16 bit, mono
AUDIO_TOKENS_PER_SECOND = 32
SILENCE_LEVEL = 40  # mean loudness out of 32768; quiet speech is in the hundreds
SPEECH_PEAK = 16_000  # quiet recordings are made this loud: models drop words of quiet speech
MAX_GAIN = 30
CLEAR_RATIO = 5  # speech this many times louder than the background; measured: 6 is written down right, 4 is not

# Free-tier limits are per model per project: requests per minute, input tokens per minute and
# requests per day. TPM is 250K for the free text models, so stay a little under it and wait
# instead of bursting into 429s (which made whole extraction batches fail).
TOKENS_PER_MINUTE_BUDGET = 200_000
CHARS_PER_TOKEN = 1.5      # rough and on the safe side for Korean text
MAX_MINUTE_WAITS = 3       # per model per call, then try the next model
MAX_WAIT_SECONDS = 65
DEFAULT_RETRY_SECONDS = 20

# (seconds, reason) -> None. Called before sleeping so the UI can say why it is waiting; it does
# the sleeping itself (and may raise to cancel).
Waiter = Callable[[float, str], None]

# Fallback order when GEMINI_FREE_MODELS is not set in .env / secrets.
# Edit the setting instead of this list when Google changes its free tier.
DEFAULT_FREE_MODEL_PRIORITY = [
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "gemini-3.6-flash",
    "gemini-4-hydrogen",
    "gemini-3.1-flash-lite",
]
EXCLUDED_MODEL_TERMS = (
    "-tts", "-live", "-image", "embedding", "transcribe", "translate",
    "robotics", "veo", "nano-banana", "audio", "imagegen", "image-gen",
)


class GeminiError(RuntimeError):
    pass


class StreamInterrupted(GeminiError):
    """The answer stopped after part of it was already shown."""

    def __init__(self, message: str, model_id: str):
        super().__init__(message)
        self.model_id = model_id


@dataclass
class GenerationResult:
    text: str
    model_id: str
    model_version: str
    finish_reason: str


def _sleep_waiter(seconds: float, reason: str) -> None:
    time.sleep(seconds)


def estimate_tokens(*texts: str | None) -> int:
    return math.ceil(sum(len(t or "") for t in texts) / CHARS_PER_TOKEN)


# ---------------------------------------------------------------- daily reset (Pacific time)
def _pacific_offset(now_utc: datetime) -> timedelta:
    """UTC offset of US Pacific time: daylight time from the 2nd Sunday of March to the 1st Sunday of November."""
    year = now_utc.year

    def nth_sunday(month: int, n: int) -> int:
        first = datetime(year, month, 1).weekday()  # Monday = 0
        return 1 + (6 - first) % 7 + 7 * (n - 1)

    dst_start = datetime(year, 3, nth_sunday(3, 2), 10, tzinfo=timezone.utc)  # 02:00 PST
    dst_end = datetime(year, 11, nth_sunday(11, 1), 9, tzinfo=timezone.utc)   # 02:00 PDT
    return timedelta(hours=-7 if dst_start <= now_utc < dst_end else -8)


def next_daily_reset(now: float | None = None) -> float:
    """Epoch seconds of the next midnight in US Pacific time, when daily (RPD) quotas reset."""
    now_utc = datetime.fromtimestamp(time.time() if now is None else now, tz=timezone.utc)
    local = now_utc + _pacific_offset(now_utc)
    midnight_local = datetime(local.year, local.month, local.day, tzinfo=timezone.utc) + timedelta(days=1)
    guess = midnight_local - _pacific_offset(now_utc)
    return (midnight_local - _pacific_offset(guess)).timestamp()


def reset_label(reset_at: float) -> str:
    """'오후 5시' style label of a reset time in Korea (UTC+9)."""
    kst = datetime.fromtimestamp(reset_at, tz=timezone(timedelta(hours=9)))
    hour = kst.hour % 12 or 12
    return f"{'오전' if kst.hour < 12 else '오후'} {hour}시" + (f" {kst.minute}분" if kst.minute else "")


class QuotaTracker:
    """Shared across calls in this process: models whose daily quota is used up (skipped until the
    reset) and the input tokens sent per model in the last minute (paced under the TPM budget)."""

    def __init__(self, clock: Callable[[], float] = time.monotonic, wall: Callable[[], float] = time.time):
        self._clock = clock
        self._wall = wall
        self._lock = threading.Lock()
        self._exhausted: dict[str, float] = {}
        self._sent: dict[str, deque[tuple[float, int]]] = {}

    def mark_exhausted(self, model_id: str) -> None:
        with self._lock:
            self._exhausted[model_id] = next_daily_reset(self._wall())

    def is_exhausted(self, model_id: str) -> bool:
        with self._lock:
            until = self._exhausted.get(model_id)
            if until is not None and self._wall() >= until:
                del self._exhausted[model_id]
                until = None
            return until is not None

    def exhausted_models(self) -> list[str]:
        return [m for m in list(self._exhausted) if self.is_exhausted(m)]

    def reset_time(self) -> float:
        return next_daily_reset(self._wall())

    def reserve(self, model_id: str, tokens: int, waiter: Waiter, budget: int | None = None) -> None:
        """Wait until sending `tokens` more to this model keeps the last minute under budget, then record it."""
        budget = budget or TOKENS_PER_MINUTE_BUDGET
        while True:
            with self._lock:
                now = self._clock()
                sent = self._sent.setdefault(model_id, deque())
                while sent and now - sent[0][0] >= 60:
                    sent.popleft()
                used = sum(n for _, n in sent)
                if not sent or used + tokens <= budget:
                    sent.append((now, tokens))
                    return
                # wait until enough of the oldest sends leave the one-minute window
                freed, wait = 0, 0.0
                for at, n in sent:
                    freed += n
                    wait = 60 - (now - at)
                    if used - freed + tokens <= budget:
                        break
            waiter(max(1.0, wait), f"{model_id} 분당 토큰 한도에 가까워")

    def clear(self) -> None:
        with self._lock:
            self._exhausted.clear()
            self._sent.clear()


quota = QuotaTracker()


def answer_order(candidates: list[str], keep_first: bool = False) -> list[str]:
    """For the final answer: stronger (non-lite) models first; lite models stay as the fallback.
    keep_first: the user chose candidates[0] explicitly, so it stays first."""
    head, rest = (candidates[:1], candidates[1:]) if keep_first else ([], candidates)
    return [*head, *[m for m in rest if "lite" not in m], *[m for m in rest if "lite" in m]]


def light_order(candidates: list[str]) -> list[str]:
    """For planning and fact extraction (most of the calls): lite models first, they have far
    larger daily limits; the rest stay as the fallback."""
    return [*[m for m in candidates if "lite" in m], *[m for m in candidates if "lite" not in m]]


def free_model_priority(setting: str) -> list[str]:
    models = [m.strip() for m in (setting or "").split(",") if m.strip()]
    return models or list(DEFAULT_FREE_MODEL_PRIORITY)


def _model_sort_key(model_id: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", model_id)) or (0,)


def list_models(api_key: str) -> list[dict[str, Any]]:
    """Models that support generateContent for this key, newest version first."""
    models: dict[str, dict[str, Any]] = {}
    page_token: str | None = None
    for _ in range(10):
        params: dict[str, Any] = {"pageSize": 100}
        if page_token:
            params["pageToken"] = page_token
        response = requests.get(
            f"{API_BASE}/models", headers={"x-goog-api-key": api_key}, params=params, timeout=30
        )
        if response.status_code in (401, 403):
            raise GeminiError(
                "Gemini 모델 목록 조회가 거부됐습니다. API 키와 Gemini API 활성화 여부를 확인하세요. "
                f"HTTP {response.status_code}: {_api_error_message(response)}"
            )
        if response.status_code != 200:
            raise GeminiError(f"Gemini 모델 목록 조회 실패: HTTP {response.status_code}: {_api_error_message(response)}")
        payload = response.json()
        for item in payload.get("models", []):
            methods = item.get("supportedGenerationMethods", []) or []
            if "generateContent" not in methods:
                continue
            model_id = (item.get("baseModelId") or item.get("name", "").removeprefix("models/")).strip()
            if not model_id.startswith("gemini-"):
                continue
            if any(term in model_id.lower() for term in EXCLUDED_MODEL_TERMS):
                continue
            models[model_id] = {
                "id": model_id,
                "display_name": item.get("displayName", model_id),
                "input_limit": item.get("inputTokenLimit"),
                "output_limit": item.get("outputTokenLimit"),
            }
        page_token = payload.get("nextPageToken")
        if not page_token:
            break
    return sorted(models.values(), key=lambda m: _model_sort_key(m["id"]), reverse=True)


def build_candidates(requested: str, available: list[dict[str, Any]], priority: list[str]) -> list[str]:
    """Explicit choice first (if it exists), then the free-tier priority list."""
    available_ids = {m["id"] for m in available}
    candidates: list[str] = []
    if requested and requested != AUTO_FREE_MODEL:
        if requested not in available_ids:
            raise GeminiError(
                f"선택한 모델 '{requested}'을(를) 현재 API 키의 모델 목록에서 찾지 못했습니다. "
                "모델 목록을 새로고침한 뒤 다시 선택하세요."
            )
        candidates.append(requested)
    for model_id in priority:
        if model_id in available_ids and model_id not in candidates:
            candidates.append(model_id)
    if not candidates:
        raise GeminiError(
            "자동 사용 목록(GEMINI_FREE_MODELS)에 있는 모델이 현재 API 키에서 하나도 확인되지 않았습니다. "
            "상세 설정에서 모델을 직접 고르거나 .env의 GEMINI_FREE_MODELS를 갱신하세요."
        )
    return candidates


def output_token_budget(available: list[dict[str, Any]], candidates: list[str]) -> int:
    """Largest budget every candidate supports, capped. Thinking tokens share this budget."""
    limits = [m.get("output_limit") for m in available if m["id"] in candidates]
    known = [int(x) for x in limits if isinstance(x, int) and x > 0]
    return min([MAX_OUTPUT_TOKENS_CAP, *known]) if known else 8192


def _quota_kind(response: requests.Response) -> tuple[str, float | None]:
    """For a 429: ("day" | "minute", seconds Google asks to wait or None)."""
    try:
        error = response.json().get("error", {})
    except (ValueError, AttributeError):
        return "minute", None
    kind, delay = "minute", None
    for detail in error.get("details") or []:
        if not isinstance(detail, dict):
            continue
        for violation in detail.get("violations") or []:
            if "PerDay" in str(violation.get("quotaId", "")):
                kind = "day"
        retry = detail.get("retryDelay")
        if isinstance(retry, str) and retry.endswith("s"):
            try:
                delay = float(retry[:-1])
            except ValueError:
                pass
    if delay is None:
        match = re.search(r"retry in ([\d.]+)s", str(error.get("message", "")))
        delay = float(match.group(1)) if match else None
    return kind, delay


def _all_exhausted_message(candidates: list[str]) -> str:
    return (
        "오늘 쓸 수 있는 Gemini 모델의 하루 한도를 모두 썼습니다.\n"
        f"다 쓴 모델: {', '.join(candidates)}\n"
        f"하루 한도는 한국 시간 {reset_label(quota.reset_time())}에 초기화됩니다. "
        "더 쓰려면 설정의 자동 선택 순서(GEMINI_FREE_MODELS)에 다른 모델을 추가하세요.\n"
        "사용량·한도 확인: https://aistudio.google.com/rate-limit"
    )


def _api_error_message(response: requests.Response) -> str:
    try:
        error = response.json().get("error", {})
        message = error.get("message", response.text)
        status = error.get("status", "")
        return f"{message} ({status})" if status else str(message)
    except (ValueError, AttributeError):
        return response.text[:800]


def _payload(
    prompt: str, system: str | None, json_mode: bool, max_tokens: int, wav: bytes | None = None,
) -> dict[str, Any]:
    parts: list[dict[str, Any]] = [{"text": prompt}]
    if wav:
        parts.append({"inlineData": {"mimeType": "audio/wav", "data": base64.b64encode(wav).decode("ascii")}})
    payload: dict[str, Any] = {
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {"maxOutputTokens": max_tokens},
    }
    if system:
        payload["systemInstruction"] = {"parts": [{"text": system}]}
    if json_mode:
        payload["generationConfig"]["responseMimeType"] = "application/json"
    return payload


def _payload_tokens(payload: dict[str, Any]) -> int:
    """Estimated input tokens. A recording counts by its length and not by its characters."""
    seconds = 0.0
    texts: list[Any] = [{k: v for k, v in payload.items() if k != "contents"}]
    for content in payload.get("contents", []):
        for part in content.get("parts", []):
            if "inlineData" in part:
                seconds += len(part["inlineData"]["data"]) * 3 / 4 / WAV_BYTES_PER_SECOND
            else:
                texts.append(part)
    return estimate_tokens(json.dumps(texts, ensure_ascii=False)) + round(seconds * AUDIO_TOKENS_PER_SECOND)


def has_sound(wav: bytes) -> bool:
    """False for a silent recording (muted or wrong microphone): a model may make up words for it."""
    try:
        with wave.open(io.BytesIO(wav)) as recording:
            if recording.getsampwidth() != 2:
                return True
            samples = array.array("h", recording.readframes(recording.getnframes()))
    except (wave.Error, EOFError):
        return True  # not ours to judge; the service will say
    step = 1600  # a tenth of a second at 16 kHz
    return any(
        sum(map(abs, samples[i:i + step])) > SILENCE_LEVEL * step for i in range(0, len(samples) - step + 1, step)
    )


def _read_wav(wav: bytes) -> tuple[Any, array.array] | None:
    """(format, samples) of a 16 bit recording, or None when it is something else."""
    try:
        with wave.open(io.BytesIO(wav)) as recording:
            if recording.getsampwidth() != 2:
                return None
            return recording.getparams(), array.array("h", recording.readframes(recording.getnframes()))
    except (wave.Error, EOFError):
        return None


def is_clear(wav: bytes) -> bool:
    """False when the background is about as loud as the speech. Models then write down words nobody
    said and still call them certain, so this is measured and not asked."""
    read = _read_wav(wav)
    if read is None:
        return True
    params, samples = read
    step = params.framerate * params.nchannels // 50  # 20 ms: short enough to catch the gaps between syllables
    levels = sorted(sum(map(abs, samples[i:i + step])) / step for i in range(0, len(samples) - step + 1, step))
    if not levels:
        return True
    return levels[int(len(levels) * 0.9)] >= CLEAR_RATIO * levels[int(len(levels) * 0.1)]


def prepare_speech(wav: bytes) -> bytes:
    """The recording with quiet speech made louder and a little silence around it, so that a model
    does not miss the first word."""
    read = _read_wav(wav)
    if read is None or not read[1]:
        return wav
    params, samples = read
    second = params.framerate * params.nchannels
    step = second // 10
    peaks = sorted(max(map(abs, samples[i:i + step])) for i in range(0, len(samples), step))
    peak = peaks[-3] if len(peaks) > 10 else peaks[-1]  # a click or two must not count as the speech
    gain = min(MAX_GAIN, SPEECH_PEAK / max(1, peak))
    if gain > 1:
        samples = array.array("h", [max(-32768, min(32767, int(x * gain))) for x in samples])
    silence = array.array("h", bytes(2 * params.nchannels * (params.framerate // 2)))
    out = io.BytesIO()
    with wave.open(out, "wb") as recording:
        recording.setnchannels(params.nchannels)
        recording.setsampwidth(2)
        recording.setframerate(params.framerate)
        recording.writeframes((silence + samples + silence).tobytes())
    return out.getvalue()


class _Busy(Exception):
    """A quick call would have to wait for this model."""


def _no_waiting(seconds: float, reason: str) -> None:
    raise _Busy(reason)


def _backoff(attempt: int) -> None:
    time.sleep(min(2 ** (attempt - 1), 8) + random.uniform(0, 0.4))


def _open(
    api_key: str, candidates: list[str], payload: dict[str, Any], stream: bool, waiter: Waiter | None = None,
    quick: bool = False,
) -> tuple[requests.Response, str]:
    """POST to the first candidate that answers 200.

    Models whose daily quota is used up are skipped. A per-minute 429 waits as long as Google asks
    and retries the same model; a daily 429 marks the model used up until the reset and moves on.
    Input tokens are paced per model so a burst of calls stays under the per-minute budget.
    quick: someone is waiting for a short answer; try each model once, without waiting for any."""
    waiter = _no_waiting if quick else waiter or _sleep_waiter
    headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}
    tokens = _payload_tokens(payload)
    failures: list[str] = []
    for candidate in candidates:
        if quota.is_exhausted(candidate):
            failures.append(f"{candidate}: 오늘 하루 한도 소진")
            continue
        method = "streamGenerateContent?alt=sse" if stream else "generateContent"
        url = f"{API_BASE}/models/{candidate}:{method}"
        attempt = minute_waits = 0
        while True:
            try:
                quota.reserve(candidate, tokens, waiter)
                response = requests.post(
                    url, headers=headers, json=payload, timeout=(10, 25) if quick else (20, 180), stream=stream,
                )
            except _Busy as exc:
                failures.append(f"{candidate}: {exc}")
                break
            except requests.RequestException as exc:
                failures.append(f"{candidate}: 네트워크 오류 - {exc}")
                attempt += 1
                if attempt < MAX_RETRIES_PER_MODEL and not quick:
                    _backoff(attempt)
                    continue
                break
            if response.status_code == 200:
                return response, candidate
            detail = _api_error_message(response)
            kind, delay = _quota_kind(response) if response.status_code == 429 else ("", None)
            response.close()
            failures.append(f"{candidate}: HTTP {response.status_code} - {detail}")
            if response.status_code == 429:
                if kind == "day":
                    quota.mark_exhausted(candidate)
                    break  # next model; this one is skipped until the daily reset
                minute_waits += 1
                if minute_waits <= MAX_MINUTE_WAITS and not quick:
                    waiter(min(MAX_WAIT_SECONDS, delay or DEFAULT_RETRY_SECONDS), f"{candidate} 분당 한도에 걸려")
                    continue
                break
            if response.status_code in RETRIABLE_CODES:
                attempt += 1
                if attempt < MAX_RETRIES_PER_MODEL and not quick:
                    _backoff(attempt)
                    continue
                break  # try the next model
            if response.status_code == 404:
                break
            if response.status_code in (400, 401, 403):
                raise GeminiError(
                    f"Gemini 요청이 거부됐습니다. HTTP {response.status_code}: {detail}\n"
                    "API 키, 프로젝트 권한, 모델 접근 권한을 확인하세요."
                )
            break
    if candidates and all(quota.is_exhausted(c) for c in candidates):
        raise GeminiError(_all_exhausted_message(candidates))
    raise GeminiError(
        "Gemini 모델로 응답을 받지 못했습니다.\n"
        f"시도한 모델: {', '.join(candidates)}\n" + "\n".join(failures[-8:]) +
        "\n\n503은 서버 혼잡, 429는 분당/일일 한도 초과일 수 있습니다. 잠시 후 다시 시도하세요."
        "\n사용량·한도 확인: https://aistudio.google.com/rate-limit"
    )


def parse_chunk(data: dict[str, Any]) -> tuple[str, str, str]:
    """(text, finish_reason, model_version) from one response or stream chunk."""
    if "error" in data:
        raise GeminiError(f"Gemini 오류: {data['error'].get('message', data['error'])}")
    candidates = data.get("candidates") or []
    version = data.get("modelVersion") or ""
    if not candidates:
        block = (data.get("promptFeedback") or {}).get("blockReason")
        if block:
            raise GeminiError(f"Gemini가 요청을 차단했습니다: {block}")
        return "", "", version
    first = candidates[0]
    parts = (first.get("content") or {}).get("parts") or []
    text = "".join(
        p.get("text", "") for p in parts if isinstance(p, dict) and p.get("text") and not p.get("thought")
    )
    return text, first.get("finishReason") or "", version


def generate(
    api_key: str,
    candidates: list[str],
    prompt: str,
    *,
    system: str | None = None,
    json_mode: bool = False,
    max_output_tokens: int = 8192,
    waiter: Waiter | None = None,
    wav: bytes | None = None,
    quick: bool = False,
) -> GenerationResult:
    """One whole answer. `wav` is a recording that the prompt refers to; quick: see _open."""
    response, model_id = _open(
        api_key, candidates, _payload(prompt, system, json_mode, max_output_tokens, wav), stream=False, waiter=waiter,
        quick=quick,
    )
    text, finish, version = parse_chunk(response.json())
    if not text.strip():
        raise GeminiError(f"{model_id}: 빈 응답 (finishReason={finish or '없음'})")
    return GenerationResult(text.strip(), model_id, version or model_id, finish)


def generate_stream(
    api_key: str,
    candidates: list[str],
    prompt: str,
    meta: dict[str, str],
    *,
    system: str | None = None,
    max_output_tokens: int = 8192,
    waiter: Waiter | None = None,
) -> Iterator[str]:
    """Yield text as it arrives. `meta` receives model_id, model_version, finish_reason.

    Gemini can accept the request (HTTP 200) and then send an error event such as
    "high demand" as the first chunk. If that happens before any text was shown,
    retry the same model once more, then move on to the next candidate.
    """
    payload = _payload(prompt, system, False, max_output_tokens)
    remaining = list(candidates)
    early_failures: dict[str, int] = {}
    messages: list[str] = []
    while remaining:
        response, model_id = _open(api_key, remaining, payload, stream=True, waiter=waiter)
        meta.update(model_id=model_id, model_version=model_id, finish_reason="")
        response.encoding = "utf-8"
        produced = False
        failure = ""
        try:
            for line in response.iter_lines(decode_unicode=True):
                if not line or not line.startswith("data:"):
                    continue
                try:
                    text, finish, version = parse_chunk(json.loads(line[5:].strip()))
                except (GeminiError, ValueError) as exc:
                    if produced:
                        raise StreamInterrupted(f"답변 도중 오류로 중단됐습니다: {exc}", model_id) from exc
                    failure = str(exc)
                    break
                if version:
                    meta["model_version"] = version
                if finish:
                    meta["finish_reason"] = finish
                if text:
                    produced = True
                    yield text
        except requests.RequestException as exc:
            if produced:
                raise StreamInterrupted(f"답변 도중 연결이 끊겼습니다: {exc}", model_id) from exc
            failure = f"네트워크 오류 - {exc}"
        finally:
            response.close()
        if produced:
            return
        messages.append(f"{model_id}: {failure or '빈 응답 (finishReason=' + (meta.get('finish_reason') or '없음') + ')'}")
        early_failures[model_id] = early_failures.get(model_id, 0) + 1
        if early_failures[model_id] >= 2:
            remaining.remove(model_id)
        _backoff(sum(early_failures.values()))
    raise GeminiError(
        "모든 모델이 응답하지 못했습니다. 잠시 후 다시 시도하세요.\n" + "\n".join(messages[-8:])
    )
