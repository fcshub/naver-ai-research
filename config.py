"""Settings: Streamlit secrets (cloud) first, then local environment / .env."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

# Other names the same setting may be stored under (older v9 secrets, common spellings).
ALIASES = {
    "NAVER_API_KEY_ID": ("NAVER_CLIENT_ID",),
    "NAVER_API_KEY": ("NAVER_CLIENT_SECRET",),
    "GEMINI_API_KEY": ("GOOGLE_API_KEY", "GEMINI_KEY", "GOOGLE_GEMINI_API_KEY"),
}


def _flatten(node: Any, out: dict[str, str]) -> None:
    for key, value in node.items():
        if hasattr(value, "items"):
            _flatten(value, out)  # keys inside [sections] count too
        elif value is not None and str(value).strip():
            out.setdefault(str(key).upper(), str(value).strip())


def _secrets() -> dict[str, str]:
    """All Streamlit secrets as {UPPERCASE_NAME: value}; empty when none are configured."""
    try:
        import streamlit as st

        flat: dict[str, str] = {}
        _flatten(st.secrets, flat)
        return flat
    except Exception:
        # st.secrets raises when no secrets.toml exists locally.
        return {}


def secret_names() -> list[str]:
    """Names (never values) of configured secrets, for troubleshooting."""
    return sorted(_secrets())


def has_section(name: str) -> bool:
    """Whether the Streamlit secrets contain a [name] section."""
    try:
        import streamlit as st

        return name in st.secrets
    except Exception:
        # st.secrets raises when no secrets.toml exists locally.
        return False


def _read(name: str) -> str:
    value = _secrets().get(name.upper())
    if value:
        return value
    return os.getenv(name, "").strip()


def get_setting(name: str, default: str = "") -> str:
    for candidate in (name, *ALIASES.get(name, ())):
        value = _read(candidate)
        if value:
            return value
    return default.strip()
