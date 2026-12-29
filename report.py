"""Citation linking and exports (Markdown / CSV / JSON)."""
from __future__ import annotations

import csv
import io
import json
import re
from typing import Any

from naver import AD_LABELS, format_date

# [3], [3, 7], [출처 3] — but not markdown links like [3](...)
CITE_RE = re.compile(r"\[(?:출처\s*)?(\d{1,3}(?:\s*[,，]\s*(?:출처\s*)?\d{1,3})*)\](?!\()")
_MD_SPECIAL = re.compile(r"([\\`*_\[\]{}<>#|~$])")


def escape_md(text: str) -> str:
    return _MD_SPECIAL.sub(r"\\\1", text or "")


def _safe_url(url: str) -> str:
    # Also encode ~ and $ so for_display() never escapes characters inside a link target.
    for char, code in ((" ", "%20"), ("(", "%28"), (")", "%29"), ("~", "%7E"), ("$", "%24")):
        url = url.replace(char, code)
    return url


def link_citations(text: str, results: list[dict[str, Any]]) -> tuple[str, list[int], list[int]]:
    """Turn [n] into clickable links. Returns (text, cited ids, ids that don't exist)."""
    cited: list[int] = []
    invalid: list[int] = []

    def replace(match: re.Match[str]) -> str:
        out = []
        for number in (int(n) for n in re.findall(r"\d+", match.group(1))):
            if 1 <= number <= len(results):
                if number not in cited:
                    cited.append(number)
                out.append(f"[\\[{number}\\]]({_safe_url(results[number - 1]['url'])})")
            else:
                if number not in invalid:
                    invalid.append(number)
                out.append(f"\\[{number}?\\]")
        return "".join(out)

    return CITE_RE.sub(replace, text or ""), sorted(cited), invalid


def for_display(markdown_text: str) -> str:
    """Streamlit renders single ~ as strikethrough and $..$ as math: '1~2시간' breaks. Escape both."""
    text = re.sub(r"(?<!\\)~", r"\\~", markdown_text)
    return re.sub(r"(?<!\\)\$", r"\\$", text)


def source_meta(item: dict[str, Any]) -> list[str]:
    """Kind, author, date, '본문' (full text read) and ad label of one source."""
    parts = [item["source_label"], item["author"], format_date(item["date"])]
    if item.get("body"):
        parts.append("본문")
    flag = AD_LABELS.get(item["ad_flag"])
    if flag:
        parts.append(flag)
    return [p for p in parts if p]


def source_line(number: int, item: dict[str, Any]) -> str:
    sponsored = AD_LABELS.get("sponsored")
    meta = " · ".join(f"**{escape_md(p)}**" if p == sponsored else escape_md(p) for p in source_meta(item))
    return f"- **[{number}]** [{escape_md(item['title']) or '제목 없음'}]({_safe_url(item['url'])}) · {meta}"


def cited_sources_markdown(results: list[dict[str, Any]], cited: list[int]) -> str:
    return "\n".join(source_line(n, results[n - 1]) for n in cited)


def places_markdown(places: list[dict[str, str]]) -> str:
    lines = []
    for place in places:
        meta = " · ".join(escape_md(x) for x in (place.get("category"), place.get("address"), place.get("telephone")) if x)
        lines.append(f"- **[{escape_md(place['name'])}]({_safe_url(place['map_url'])})** · {meta}")
    return "\n".join(lines)


def to_markdown(run: dict[str, Any]) -> str:
    results = run["results"]
    linked, cited, _ = link_citations(run.get("summary", ""), results)
    plan = run["plan"]
    lines = [
        f"# 네이버 AI 조사 보고서: {run['topic']}",
        "",
        f"- 조사 시각: {run['created']}",
        f"- 목적: {run.get('mode_label', '자동')}",
        f"- 조사 요청: {run['research_question']}",
        *( [f"- 추가 요청: {run['request']}"] if run.get("request") else [] ),
        f"- 검색어: {', '.join(run['queries'])}",
        f"- 검색한 곳: {', '.join(run['source_labels'])}",
        f"- 기간: {run['recency_label']} (기간 밖 제외 {run['removed_by_recency']}개)",
        f"- 분석 모델: {run.get('model_version', '')}",
        f"- 확인 항목: {', '.join(plan['checklist'])}",
        "",
        "## AI 분석",
        "",
        linked,
        "",
        "## 인용된 출처",
        "",
        cited_sources_markdown(results, cited) or "(인용 없음)",
        "",
    ]
    if run.get("places"):
        lines += ["## 지도 정보", "", places_markdown(run["places"]), ""]
    if run.get("extracts"):
        lines += ["## 1차 추출 자료", ""]
        for i, text in enumerate(run["extracts"], start=1):
            lines += [f"### 묶음 {i}", "", link_citations(text, results)[0], ""]
    lines += [
        f"## 수집 자료 전체 ({len(results)}개, 앞쪽 {run['analyzed_count']}개를 AI 분석에 사용)",
        "",
        "요약문은 원문 전체가 아니라 네이버 검색 API가 제공한 패시지입니다.",
        "",
    ]
    for i, item in enumerate(results, start=1):
        lines.append(source_line(i, item))
        lines.append(f"  - 검색어: {', '.join(item['matched_queries'])}")
        lines.append(f"  - 요약: {escape_md(item['description'])}")
    if run.get("chat"):
        lines += ["", "## 추가 질문", ""]
        for msg in run["chat"]:
            who = "질문" if msg["role"] == "user" else "답변"
            lines += [f"**{who}:** {link_citations(msg['content'], results)[0]}", ""]
    return "\n".join(lines)


def to_csv(run: dict[str, Any]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["번호", "종류", "제목", "작성자", "작성일", "광고 표시", "AI 분석 포함", "본문 확보", "검색어", "URL", "요약"])
    for i, item in enumerate(run["results"], start=1):
        writer.writerow([
            i, item["source_label"], item["title"], item["author"], format_date(item["date"]),
            AD_LABELS.get(item["ad_flag"], ""), "O" if i <= run["analyzed_count"] else "",
            "O" if item.get("body") else "",
            " / ".join(item["matched_queries"]), item["url"], item["description"],
        ])
    return buffer.getvalue().encode("utf-8-sig")  # BOM so Excel opens Korean correctly


def to_json(run: dict[str, Any]) -> bytes:
    return json.dumps(run, ensure_ascii=False, indent=2).encode("utf-8")
