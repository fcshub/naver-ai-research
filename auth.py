"""Google login rules for the web app (the Android app has no login and does not use this file).

Streamlit's st.login() handles the Google side; it needs an [auth] section in the secrets.
Anyone with a Google account can finish that login, so ALLOWED_EMAILS decides who gets in.
"""
from __future__ import annotations

import re
from typing import Any, Mapping

import config


def google_login_required() -> bool:
    """True when either half of the setup exists, so a half-finished setup locks the app instead of opening it."""
    return config.has_section("auth") or bool(config.get_setting("ALLOWED_EMAILS"))


def allowed_emails() -> set[str]:
    """ALLOWED_EMAILS as a set; accepts "a@x.com, b@x.com" and a TOML list."""
    return {email.lower() for email in re.findall(r"[^\s,;'\"\[\]]+@[^\s,;'\"\[\]]+", config.get_setting("ALLOWED_EMAILS"))}


def is_allowed(user: Mapping[str, Any]) -> bool:
    """Whether this logged-in user (st.user) may use the app."""
    email = str(user.get("email") or "").strip().lower()
    return user.get("email_verified") is True and email in allowed_emails()
