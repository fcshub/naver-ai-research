"""Local research history: history/<id>.json plus a small <id>.meta.json for the list.

On Streamlit Community Cloud the disk is reset on restart, so history there is temporary.
The Android app points HISTORY_DIR at its private files folder (mobile_bridge.setup).
"""
from __future__ import annotations

import json
from typing import Any

from config import BASE_DIR

HISTORY_DIR = BASE_DIR / "history"


def save(run: dict[str, Any]) -> None:
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    run_id = run["id"]
    (HISTORY_DIR / f"{run_id}.json").write_text(json.dumps(run, ensure_ascii=False), encoding="utf-8")
    meta = {"id": run_id, "created": run["created"], "topic": run["topic"], "count": len(run["results"])}
    (HISTORY_DIR / f"{run_id}.meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")


def list_records(limit: int = 15) -> list[dict[str, Any]]:
    if not HISTORY_DIR.exists():
        return []
    records = []
    for path in sorted(HISTORY_DIR.glob("*.meta.json"), reverse=True)[:limit]:
        try:
            records.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return records


def load(run_id: str) -> dict[str, Any] | None:
    path = HISTORY_DIR / f"{run_id}.json"
    if path.parent != HISTORY_DIR or not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def delete(run_id: str) -> None:
    for name in (f"{run_id}.json", f"{run_id}.meta.json"):
        path = HISTORY_DIR / name
        if path.parent == HISTORY_DIR and path.exists():
            path.unlink()
