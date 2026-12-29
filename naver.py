"""NAVER API HUB search: blog / cafe / 지식iN / news (+ local map), merged and de-duplicated."""
from __future__ import annotations

import html
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import quote, urlsplit, urlunsplit

import requests

DEFAULT_API_BASE = "https://naverapihub.apigw.ntruss.com/search/v1"

SOURCES: dict[str, dict[str, str]] = {
    "blog": {"label": "블로그", "path": "blog"},
    "cafearticle": {"label": "카페", "path": "cafearticle"},
    "kin": {"label": "지식iN", "path": "kin"},
    "news": {"label": "뉴스", "path": "news"},
    "webkr": {"label": "웹문서", "path": "webkr"},
}

AD_LABELS = {"sponsored": "광고·협찬 의심", "self_paid": "내돈내산 표기"}
_AD_RE = re.compile(
    r"소정의|원고료|협찬|제공\s*받|지원\s*받|무상으로|대가성|체험단|서포터즈|앰배서더|업체로부터"
    r"|광고\s*(포함|글)|유료\s*광고|파트너스|수수료를\s*제공"
)
_SELF_PAID_RE = re.compile(r"내돈내산|내\s*돈\s*주고|직접\s*구매|자비로")

# Date-balanced sampling (from v9): recent 3 months / 3–12 months / older.
RECENT_DAYS = 90
MID_DAYS = 365
STRATA_RATIO = {"recent": 0.4, "mid": 0.4, "old": 0.2}


class NaverAuthError(RuntimeError):
    pass


def clean_markup(value: str | None) -> str:
    """Remove Naver's <b> keyword highlights and HTML entities."""
    value = re.sub(r"<[^>]+>", "", value or "")
    return html.unescape(value).strip()


def normalize_url(url: str) -> str:
    """Key for de-duplication: same post on m./www., http/https, trailing slash."""
    parts = urlsplit(url.strip())
    host = parts.netloc.lower()
    for prefix in ("m.", "www."):
        if host.startswith(prefix):
            host = host[len(prefix):]
    return urlunsplit(("https", host, parts.path.rstrip("/"), parts.query, ""))


def parse_date(raw: dict[str, Any]) -> str:
    """Return YYYYMMDD, or '' when the source has no date (cafe, 지식iN)."""
    postdate = re.sub(r"\D", "", str(raw.get("postdate") or ""))
    if len(postdate) >= 8:
        return postdate[:8]
    if raw.get("pubDate"):
        try:
            return parsedate_to_datetime(raw["pubDate"]).strftime("%Y%m%d")
        except (TypeError, ValueError, IndexError):
            return ""
    return ""


def format_date(yyyymmdd: str) -> str:
    if len(yyyymmdd) == 8 and yyyymmdd.isdigit():
        return f"{yyyymmdd[:4]}-{yyyymmdd[4:6]}-{yyyymmdd[6:]}"
    return "날짜 없음"


def detect_ad(text: str) -> str:
    if _AD_RE.search(text):
        return "sponsored"
    if _SELF_PAID_RE.search(text):
        return "self_paid"
    return ""


def normalize_item(raw: dict[str, Any], source: str, query: str, rank: int) -> dict[str, Any]:
    title = clean_markup(raw.get("title"))
    description = clean_markup(raw.get("description"))
    return {
        "source": source,
        "source_label": SOURCES[source]["label"],
        "title": title,
        "description": description,
        "author": raw.get("bloggername") or raw.get("cafename") or "",
        "date": parse_date(raw),
        "url": (raw.get("link") or raw.get("originallink") or "").strip(),
        "matched_queries": [query],
        "best_rank": rank,
        "ad_flag": detect_ad(f"{title} {description}"),
        "body": "",
        "raw": raw,
    }


def _headers(client_id: str, client_secret: str) -> dict[str, str]:
    return {"X-NCP-APIGW-API-KEY-ID": client_id, "X-NCP-APIGW-API-KEY": client_secret}


def _check(response: requests.Response, label: str) -> None:
    if response.status_code in (401, 403):
        raise NaverAuthError(
            f"{label} 검색 인증 실패(HTTP {response.status_code}). "
            f"NAVER API HUB에서 '{label}' 검색 API 이용 신청이 되어 있는지 확인하세요."
        )
    if response.status_code == 429:
        raise RuntimeError(
            f"{label} 검색 호출 한도 초과(429). 잠시 후 다시 시도하세요. "
            "사용량은 네이버 클라우드 콘솔(console.ncloud.com) → NAVER API HUB → Usage Statistics에서 확인합니다."
        )
    if response.status_code == 404:
        raise RuntimeError(f"{label} 검색 API를 찾을 수 없습니다(404). API HUB에서 이용 신청 여부를 확인하세요.")
    if response.status_code != 200:
        raise RuntimeError(f"{label} 검색 실패: HTTP {response.status_code} {response.text[:300]}")


def search_source(
    source: str,
    query: str,
    client_id: str,
    client_secret: str,
    display: int,
    sort: str,
    api_base: str = DEFAULT_API_BASE,
) -> tuple[list[dict[str, Any]], int]:
    response = requests.get(
        f"{api_base.rstrip('/')}/{SOURCES[source]['path']}",
        headers=_headers(client_id, client_secret),
        params={"query": query, "display": max(1, min(display, 100)), "start": 1, "sort": sort, "format": "json"},
        timeout=30,
    )
    _check(response, SOURCES[source]["label"])
    payload = response.json()
    items = [
        normalize_item(raw, source, query, rank)
        for rank, raw in enumerate(payload.get("items", []) or [], start=1)
    ]
    return items, int(payload.get("total", 0) or 0)


def search_local(
    query: str, client_id: str, client_secret: str, api_base: str = DEFAULT_API_BASE, display: int = 5
) -> list[dict[str, str]]:
    """Naver map (지역) search: place name, category, address. Max 5 results per the API."""
    response = requests.get(
        f"{api_base.rstrip('/')}/local",
        headers=_headers(client_id, client_secret),
        params={"query": query, "display": max(1, min(display, 5)), "format": "json"},
        timeout=15,
    )
    _check(response, "지도(지역)")
    places = []
    for raw in response.json().get("items", []) or []:
        name = clean_markup(raw.get("title"))
        address = clean_markup(raw.get("roadAddress") or raw.get("address"))
        places.append({
            "name": name,
            "category": clean_markup(raw.get("category")),
            "address": address,
            "telephone": clean_markup(raw.get("telephone")),
            "homepage": (raw.get("link") or "").strip(),
            "map_url": "https://map.naver.com/p/search/" + quote(f"{name} {address}".strip()),
        })
    return places


def collect_results(
    queries: list[str],
    sources: list[str],
    client_id: str,
    client_secret: str,
    display: int,
    sorts: list[str],
    api_base: str = DEFAULT_API_BASE,
    max_workers: int = 6,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    """Search every (source, query, sort) combination in parallel.

    One failing search does not abort the run: failures are returned as
    messages and the rest are merged. Raises only when nothing succeeded.
    Returns (results, stats, errors).
    """
    tasks = [(source, query, sort) for source in sources for query in queries for sort in sorts]
    outcomes: dict[tuple[str, str, str], tuple[list[dict[str, Any]], int]] = {}
    errors: list[str] = []
    if not tasks:
        return [], [], []

    with ThreadPoolExecutor(max_workers=max(1, min(max_workers, len(tasks)))) as pool:
        futures = {
            pool.submit(search_source, s, q, client_id, client_secret, display, o, api_base): (s, q, o)
            for s, q, o in tasks
        }
        for future in as_completed(futures):
            source, query, sort = futures[future]
            try:
                outcomes[(source, query, sort)] = future.result()
            except (requests.RequestException, RuntimeError, ValueError) as exc:
                errors.append(f"[{SOURCES[source]['label']}] '{query}': {exc}")

    if not outcomes:
        raise RuntimeError("모든 검색이 실패했습니다.\n" + "\n".join(sorted(set(errors))))

    by_key: dict[str, dict[str, Any]] = {}
    stats: dict[tuple[str, str], dict[str, Any]] = {}
    for task in tasks:  # merge in a fixed order so numbering is stable
        if task not in outcomes:
            continue
        source, query, _ = task
        items, total = outcomes[task]
        stat = stats.setdefault(
            (source, query), {"source_label": SOURCES[source]["label"], "query": query, "total": 0, "collected": 0}
        )
        stat["total"] = max(stat["total"], total)
        stat["collected"] += len(items)
        for item in items:
            if not item["url"]:
                continue
            key = normalize_url(item["url"])
            existing = by_key.get(key)
            if existing is None:
                by_key[key] = item
                continue
            if query not in existing["matched_queries"]:
                existing["matched_queries"].append(query)
            existing["best_rank"] = min(existing["best_rank"], item["best_rank"])
    return list(by_key.values()), list(stats.values()), sorted(set(errors))


def filter_by_recency(
    results: list[dict[str, Any]], months: int, today: date | None = None
) -> tuple[list[dict[str, Any]], int]:
    """Drop dated items older than `months`. Undated items (cafe, 지식iN) are kept."""
    if months <= 0:
        return list(results), 0
    cutoff = ((today or date.today()) - timedelta(days=int(months * 30.44))).strftime("%Y%m%d")
    kept = [item for item in results if not item["date"] or item["date"] >= cutoff]
    return kept, len(results) - len(kept)


def relevance_key(item: dict[str, Any]) -> tuple:
    """Found by more queries first, then sponsored-suspect last within ties, then Naver rank."""
    return (-len(item["matched_queries"]), item["ad_flag"] == "sponsored", item["best_rank"])


def rank_for_analysis(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(results, key=relevance_key)


def age_bucket(item: dict[str, Any], today: date) -> str:
    if len(item["date"]) != 8:
        return "undated"
    try:
        days = (today - date(int(item["date"][:4]), int(item["date"][4:6]), int(item["date"][6:]))).days
    except ValueError:
        return "undated"
    if days <= RECENT_DAYS:
        return "recent"
    return "mid" if days <= MID_DAYS else "old"


def stratify(
    results: list[dict[str, Any]], total: int, today: date | None = None
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Pick `total` items balanced across age buckets (40/40/20), most relevant first in each.

    Unused quota and undated items fill the remainder by relevance. Returns
    (picked in relevance order, counts per bucket).
    """
    today = today or date.today()
    buckets: dict[str, list[dict[str, Any]]] = {"recent": [], "mid": [], "old": [], "undated": []}
    for item in rank_for_analysis(results):
        buckets[age_bucket(item, today)].append(item)

    picked: list[dict[str, Any]] = []
    for name, ratio in STRATA_RATIO.items():
        picked.extend(buckets[name][: int(total * ratio)])
    chosen = {id(item) for item in picked}
    for item in rank_for_analysis(results):
        if len(picked) >= total:
            break
        if id(item) not in chosen:
            picked.append(item)
            chosen.add(id(item))

    picked = rank_for_analysis(picked)
    dist = {name: sum(1 for item in picked if age_bucket(item, today) == name) for name in buckets}
    return picked, dist
