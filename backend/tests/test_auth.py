"""Signing in, and what visitors can do without it."""

import re
import secrets
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select, update

from app.api import assistant
from app.api.auth import COOKIE, current_account
from app.main import app
from app.models import Account, LoginSession
from app.services import auth

EMAIL = "owner@example.com"
PASSWORD = secrets.token_urlsafe(16)
API = "/api/v1"


@pytest.fixture(autouse=True)
def fresh_limiter_and_fast_hashes(monkeypatch):
    monkeypatch.setattr(auth, "SCRYPT", (2**8, 8, 1))
    monkeypatch.setattr(auth, "login_attempts", auth.AttemptLimiter())


@pytest.fixture
def account(db_session):
    account = Account(email=EMAIL, password_hash=auth.hash_password(PASSWORD))
    db_session.add(account)
    db_session.commit()
    return account


def _login(client, email=EMAIL, password=PASSWORD, **kwargs):
    return client.post(
        f"{API}/auth/login", json={"email": email, "password": password}, **kwargs
    )


def _can_change(client) -> bool:
    """Deleting a product that doesn't exist: 404 when allowed, 401 when not."""
    return client.delete(f"{API}/products/{NOBODY}").status_code == 404


NOBODY = "00000000-0000-0000-0000-000000000000"


def test_visitors_can_look_but_not_change(anonymous_client):
    open_changes = {f"{API}/auth/login", f"{API}/auth/logout", f"{API}/products/{{product_id}}/ask"}
    looked = refused = 0
    for path, methods in app.openapi()["paths"].items():
        url = re.sub(r"\{[^}]*\}", NOBODY, path)
        for method in methods:
            if method != "get" and path in open_changes:
                continue
            status = anonymous_client.request(method, url).status_code
            if method == "get" and "/jobs" not in path:
                assert status in (200, 404), f"{method} {path}"
                looked += 1
            else:
                assert status == 401, f"{method} {path}"
                refused += 1
    assert looked >= 10 and refused >= 6


def test_visitor_questions_are_limited(anonymous_client, product_id, monkeypatch):
    app.dependency_overrides.pop(current_account)  # product_id signed in
    monkeypatch.setattr(assistant, "visitor_questions", auth.AttemptLimiter())
    monkeypatch.setattr(auth, "MAX_ATTEMPTS", 2)
    monkeypatch.setattr(assistant.ollama, "check_ready", lambda: None)
    reply = {"answer": "ok", "comment": None, "period": None, "facts": [], "withheld": False}
    monkeypatch.setattr(assistant, "answer_question", lambda *args: reply)
    ask = lambda: anonymous_client.post(  # noqa: E731
        f"{API}/products/{product_id}/ask", json={"question": "Who comes back?"}
    ).status_code
    assert [ask(), ask(), ask()] == [200, 200, 429]
    app.dependency_overrides[current_account] = lambda: Account(email=EMAIL)
    assert ask() == 200  # accounts aren't limited


def test_sign_in_and_out(anonymous_client, account, db_session):
    client = anonymous_client
    assert client.get(f"{API}/auth/me").json() is None

    response = _login(client, email=" Owner@Example.com ")
    assert response.status_code == 200
    assert response.json() == {"email": EMAIL}
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    token = client.cookies[COOKIE]

    assert client.get(f"{API}/auth/me").json() == {"email": EMAIL}
    assert _can_change(client)
    # Neither secret is stored as it is.
    assert db_session.scalar(select(LoginSession.token_hash)) != token
    assert PASSWORD not in account.password_hash

    assert client.post(f"{API}/auth/logout").status_code == 204
    assert COOKIE not in client.cookies
    # The old cookie no longer works, even if someone kept a copy.
    client.cookies.set(COOKIE, token)
    assert not _can_change(client)


def test_wrong_details_get_the_same_answer(anonymous_client, account):
    wrong_password = _login(anonymous_client, password="not the password")
    unknown_email = _login(anonymous_client, email="nobody@example.com")
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()
    assert COOKIE not in anonymous_client.cookies


def test_expired_session_is_refused(anonymous_client, account, db_session):
    _login(anonymous_client)
    db_session.execute(
        update(LoginSession).values(
            expires_at=datetime.now(timezone.utc) - timedelta(seconds=1)
        )
    )
    db_session.commit()
    assert not _can_change(anonymous_client)


def test_changing_the_password_signs_out_everywhere(anonymous_client, account, db_session):
    _login(anonymous_client)
    new_password = secrets.token_urlsafe(16)
    auth.set_password(account, new_password, db_session)
    assert not _can_change(anonymous_client)
    assert _login(anonymous_client).status_code == 401
    assert _login(anonymous_client, password=new_password).status_code == 200


def test_removing_an_account_ends_its_sessions(anonymous_client, account, db_session):
    _login(anonymous_client)
    db_session.delete(account)
    db_session.commit()
    assert not _can_change(anonymous_client)


def test_guessing_is_limited(anonymous_client, account, monkeypatch):
    monkeypatch.setattr(auth, "MAX_ATTEMPTS", 3)
    for _ in range(3):
        assert _login(anonymous_client, password="wrong").status_code == 401
    assert _login(anonymous_client).status_code == 429
    assert _login(anonymous_client, email="other@example.com").status_code == 401


def test_success_clears_earlier_failures(anonymous_client, account, monkeypatch):
    monkeypatch.setattr(auth, "MAX_ATTEMPTS", 3)
    for _ in range(2):  # without clearing, the second round would be blocked
        for _ in range(2):
            assert _login(anonymous_client, password="wrong").status_code == 401
        assert _login(anonymous_client).status_code == 200


def test_other_sites_cannot_make_changes(client):
    body = {"name": "Forged", "slug": "forged"}
    evil = {"Origin": "https://evil.example"}
    assert client.post(f"{API}/products", json=body, headers=evil).status_code == 403
    assert _login(client, headers=evil).status_code == 403
    own = {"Origin": "http://localhost:3000"}
    response = client.post(f"{API}/products", json=body, headers=own)
    assert response.status_code == 201
    assert response.headers["access-control-allow-origin"] == own["Origin"]
    assert response.headers["access-control-allow-credentials"] == "true"
