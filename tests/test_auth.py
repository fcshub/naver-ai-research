"""Who may open the web app: Google login with an allow-list, or APP_PASSWORD. Offline."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import auth  # noqa: E402
import config  # noqa: E402

AUTH = {
    "redirect_uri": "http://localhost:8501/oauth2callback", "cookie_secret": "c" * 40,
    "client_id": "id.apps.googleusercontent.com", "client_secret": "s",
    "server_metadata_url": "https://accounts.google.com/.well-known/openid-configuration",
}
ME = {"is_logged_in": True, "email": "Me@Gmail.com", "email_verified": True}


@pytest.fixture(autouse=True)
def no_real_env(monkeypatch):
    for name in ("ALLOWED_EMAILS", "APP_PASSWORD"):
        monkeypatch.delenv(name, raising=False)


def open_app(monkeypatch, secrets, user=None):
    import streamlit as st

    monkeypatch.setattr(st, "user", user or {"is_logged_in": False})
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30)
    for key, value in secrets.items():
        app.secrets[key] = value
    app.run()
    assert not app.exception
    return app


def is_open(app) -> bool:
    return any(field.label == "조사 주제" for field in app.text_input)


@pytest.mark.parametrize("value", ["me@gmail.com, You@x.com", "['me@gmail.com', 'You@x.com']", "me@gmail.com;you@x.com"])
def test_allowed_emails_formats(monkeypatch, value):
    monkeypatch.setattr(config, "_read", lambda name: value if name == "ALLOWED_EMAILS" else "")
    assert auth.allowed_emails() == {"me@gmail.com", "you@x.com"}


def test_only_listed_verified_accounts_are_allowed(monkeypatch):
    monkeypatch.setattr(auth, "allowed_emails", lambda: {"me@gmail.com"})
    assert auth.is_allowed(ME)
    assert not auth.is_allowed({**ME, "email_verified": False})
    assert not auth.is_allowed({**ME, "email": "notme@gmail.com"})
    assert not auth.is_allowed({"is_logged_in": True})


def test_google_login_opens_only_for_listed_account(monkeypatch):
    secrets = {"ALLOWED_EMAILS": "me@gmail.com", "auth": AUTH}
    visitor = open_app(monkeypatch, secrets)
    assert not is_open(visitor)
    assert [b.label for b in visitor.button] == ["Google 계정으로 로그인"]
    stranger = open_app(monkeypatch, secrets, {**ME, "email": "stranger@gmail.com"})
    assert not is_open(stranger)
    assert "stranger@gmail.com" in stranger.error[0].value
    assert is_open(open_app(monkeypatch, secrets, ME))


def test_half_finished_google_setup_stays_locked(monkeypatch):
    assert not is_open(open_app(monkeypatch, {"auth": AUTH}, ME))  # no ALLOWED_EMAILS
    assert not is_open(open_app(monkeypatch, {"ALLOWED_EMAILS": "me@gmail.com"}))  # no [auth]


def test_password_still_works_without_google(monkeypatch):
    app = open_app(monkeypatch, {"APP_PASSWORD": "river"})
    assert not is_open(app)
    app.text_input[0].set_value("river")
    app.button[0].click().run()
    assert is_open(app)
    assert is_open(open_app(monkeypatch, {}))  # nothing configured: no lock, as before
