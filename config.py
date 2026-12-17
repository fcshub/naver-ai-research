"""Settings: Streamlit secrets (cloud) first, then local environment / .env."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


# Older deployments (v9) stored the Naver keys under these names in Streamlit Secrets.
ALIASES = {
    "NAVER_API_KEY_ID": ("NAVER_CLIENT_ID",),
    "NAVER_API_KEY": ("NAVER_CLIENT_SECRET",),
}


def _read(name: str) -> str:
    try:
        import streamlit as st

        value = st.secrets.get(name)
        if value is not None and str(value).strip():
            return str(value).strip()
    except Exception:
        # st.secrets raises when no secrets.toml exists locally.
        pass
    return os.getenv(name, "").strip()


def get_setting(name: str, default: str = "") -> str:
    for candidate in (name, *ALIASES.get(name, ())):
        value = _read(candidate)
        if value:
            return value
    return default.strip()
