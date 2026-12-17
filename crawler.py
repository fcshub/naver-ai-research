"""Fetch the full text of Naver blog posts (mobile page), as v9 did.

Only blog posts are fetched; cafe / 지식iN / news keep the search snippet.
Keep volume modest (personal use): a few workers, short timeout, body capped.
"""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

import requests
from bs4 import BeautifulSoup

from naver import detect_ad

MAX_BODY_CHARS = 4000
WORKERS = 4
TIMEOUT = 8
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
_SELECTORS = ("div.se-main-container", "div#postViewArea", "div.post_ct", "div#viewTypeSelector")


def to_mobile_url(link: str) -> str | None:
    match = re.search(r"blog\.naver\.com/([^/?#]+)/(\d+)", link)
    if match:
        return f"https://m.blog.naver.com/{match.group(1)}/{match.group(2)}"
    match = re.search(r"blogId=([^&]+).*?logNo=(\d+)", link)
    if match:
        return f"https://m.blog.naver.com/{match.group(1)}/{match.group(2)}"
    return None


def clean_text(text: str) -> str:
    text = re.sub(r"[ \t ​]+", " ", text)
    text = re.sub(r"\n\s*\n\s*(\n\s*)+", "\n\n", text)
    return text.strip()


def extract_body(page_html: str) -> str | None:
    soup = BeautifulSoup(page_html, "html.parser")
    node = next((n for n in (soup.select_one(s) for s in _SELECTORS) if n is not None), None)
    if node is None:
        return None
    for tag in node.select("script, style"):
        tag.decompose()
    text = clean_text(node.get_text("\n"))
    return text if len(text) > 50 else None


def fetch_body(link: str) -> str | None:
    url = to_mobile_url(link)
    if not url:
        return None
    try:
        response = requests.get(
            url, headers={"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"}, timeout=TIMEOUT
        )
    except requests.RequestException:
        return None
    if response.status_code != 200:
        return None
    return extract_body(response.text)


def ad_zone(body: str) -> str:
    """Sponsorship notices usually sit at the start or end of a post."""
    return body[:400] + "\n" + body[-1000:]


def fetch_bodies(items: list[dict[str, Any]]) -> int:
    """Fill item['body'] for blog posts in place. Returns how many were fetched."""
    targets = [item for item in items if item["source"] == "blog" and not item.get("body")]
    fetched = 0
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = {pool.submit(fetch_body, item["url"]): item for item in targets}
        for future in as_completed(futures):
            body = future.result()
            if not body:
                continue
            item = futures[future]
            item["body"] = body[:MAX_BODY_CHARS]
            flag = detect_ad(ad_zone(body))
            if flag == "sponsored" or (flag and not item["ad_flag"]):
                item["ad_flag"] = flag
            fetched += 1
    return fetched
