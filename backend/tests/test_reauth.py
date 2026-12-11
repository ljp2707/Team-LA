"""F44: sensitive admin actions need a Google sign-in from the last REAUTH_MAX_AGE_MINUTES.

The routes themselves are listed, and checked for every one, in test_access_matrix.py
(REAUTH_ROUTES). This file checks the sign-in side: the time kept in the session, the
/auth/reauth round trip to Google, and the "next" page it returns to.
"""

import json
import logging
from base64 import b64decode, b64encode

import pytest
from fastapi.responses import RedirectResponse

from app.auth.google import oauth
from app.auth.reauth import safe_next_path
from app.config import get_settings
from app.security import session_signer
from app.services import clock

EXPORT = "/api/projects/recProj/export.csv"
ADMIN = "admin@example.org"
FRONTEND = "http://localhost:5173"


@pytest.fixture
def project(fake):
    from tests.builders import standard_project

    standard_project(fake)
    return fake


@pytest.fixture
def google(monkeypatch):
    """Fake Google: records what /auth/reauth asked for, and answers the callback."""
    seen = {}

    async def fake_redirect(request, redirect_uri, **kwargs):
        seen.clear()
        seen.update(kwargs)
        return RedirectResponse("https://accounts.google.com/o/oauth2/auth", status_code=302)

    def answer(email=ADMIN, auth_time=None):
        userinfo = {"email": email, "email_verified": True}
        if auth_time is not None:
            userinfo["auth_time"] = auth_time

        async def fake_token(request):
            return {"userinfo": userinfo}

        monkeypatch.setattr(oauth.google, "authorize_access_token", fake_token)

    monkeypatch.setattr(oauth.google, "authorize_redirect", fake_redirect)
    return type("Google", (), {"seen": seen, "answer": staticmethod(answer)})


def _now() -> int:
    return int(clock.now().timestamp())


def _session(client) -> dict:
    cookie = client.cookies.get("nmu_session")
    return json.loads(b64decode(session_signer(get_settings().SESSION_SECRET).unsign(cookie.encode())))


def _set_session(client, session: dict) -> None:
    cookie = session_signer(get_settings().SESSION_SECRET).sign(b64encode(json.dumps(session).encode())).decode()
    client.cookies.clear()
    client.cookies.set("nmu_session", cookie)


def _events(caplog, name):
    return [r for r in caplog.records if getattr(r, "event", None) == name]


def _assert_reauth_required(response):
    assert response.status_code == 401, response.text
    assert response.json()["detail"]["code"] == "reauth_required"


# --- The time of sign-in -----------------------------------------------------------


def test_a_fresh_sign_in_can_export(client, sign_in, project):
    sign_in(ADMIN)
    assert client.get(EXPORT).status_code == 200


def test_a_sign_in_older_than_the_limit_must_sign_in_again(client, sign_in, project, advance, caplog):
    sign_in(ADMIN)
    advance(minutes=16)
    with caplog.at_level(logging.INFO, logger="app.security.events"):
        _assert_reauth_required(client.get(EXPORT))
    [event] = _events(caplog, "reauth_required")
    assert event.event_fields["user"] == "recAdmin"
    assert "@" not in json.dumps(event.event_fields)  # Record IDs only


def test_the_limit_is_a_setting(client, sign_in, project, advance, settings):
    settings(REAUTH_MAX_AGE_MINUTES=60)
    sign_in(ADMIN)
    advance(minutes=59)
    assert client.get(EXPORT).status_code == 200
    advance(minutes=2)
    _assert_reauth_required(client.get(EXPORT))


def test_the_time_comes_from_googles_auth_time_when_present(client, google, project):
    google.answer(auth_time=_now() - 60 * 60)  # Google remembered a sign-in from an hour ago
    client.get("/auth/callback")
    assert client.get("/api/me").status_code == 200
    _assert_reauth_required(client.get(EXPORT))


def test_without_auth_time_sign_in_counts_as_now(client, google, project):
    google.answer()
    client.get("/auth/callback")
    assert client.get(EXPORT).status_code == 200


def test_a_session_from_before_this_change_counts_as_old(client, sign_in, project):
    sign_in(ADMIN)
    session = _session(client)
    session.pop("auth_at")
    _set_session(client, session)
    assert client.get("/api/me").status_code == 200
    _assert_reauth_required(client.get(EXPORT))


def test_other_admin_pages_ignore_the_age_of_the_sign_in(client, sign_in, project, advance):
    sign_in(ADMIN)
    advance(minutes=16)
    assert client.get("/api/users").status_code == 200
    assert client.get("/api/audit").status_code == 200


# --- The round trip to Google --------------------------------------------------------


def test_reauth_sends_the_admin_to_google_to_sign_in_again(client, sign_in, google, project, advance):
    sign_in(ADMIN)
    advance(minutes=16)
    response = client.get("/auth/reauth", params={"next": "/users"})
    assert response.status_code == 302
    assert google.seen["prompt"] == "login"
    assert google.seen["max_age"] == 0
    assert google.seen["login_hint"].lower() == ADMIN  # So Google offers the same account


def test_a_fresh_google_sign_in_unlocks_sensitive_actions(client, sign_in, google, project, advance, caplog):
    sign_in(ADMIN)
    advance(minutes=16)
    old_sid = _session(client)["sid"]
    client.get("/auth/reauth", params={"next": "/projects/recProj?tab=files"})
    google.answer(auth_time=_now())
    with caplog.at_level(logging.INFO, logger="app.security.events"):
        response = client.get("/auth/callback")
    assert response.headers["location"] == f"{FRONTEND}/projects/recProj?tab=files"
    assert _session(client)["sid"] != old_sid  # A new session ID (F31)
    assert "reauth" not in _session(client)
    assert client.get(EXPORT).status_code == 200
    [event] = _events(caplog, "reauth_success")
    assert event.event_fields == {"user": "recAdmin"}


@pytest.mark.parametrize("auth_time", [None, "yesterday", True], ids=["missing", "text", "bool"])
def test_google_without_a_fresh_auth_time_is_refused(client, sign_in, google, project, advance, auth_time, caplog):
    sign_in(ADMIN)
    advance(minutes=16)
    client.get("/auth/reauth", params={"next": "/users"})
    google.answer(auth_time=auth_time)
    with caplog.at_level(logging.INFO, logger="app.security.events"):
        response = client.get("/auth/callback")
    assert response.headers["location"] == f"{FRONTEND}/not-authorized?reason=reauth"
    [event] = _events(caplog, "sign_in_denied")
    assert event.event_fields["reason"] == "reauth_not_fresh"
    _assert_reauth_required(client.get(EXPORT))
    assert client.get("/api/me").status_code == 200  # Still signed in, just not fresh


def test_an_auth_time_from_before_the_reauth_started_is_refused(client, sign_in, google, project, advance):
    sign_in(ADMIN)
    advance(minutes=16)
    client.get("/auth/reauth", params={"next": "/users"})
    google.answer(auth_time=_now() - 5 * 60)  # Google reused a sign-in instead of asking again
    assert client.get("/auth/callback").headers["location"].endswith("/not-authorized?reason=reauth")
    _assert_reauth_required(client.get(EXPORT))


def test_another_google_account_cannot_reauthenticate_this_session(client, sign_in, google, project, advance, caplog):
    sign_in(ADMIN)
    advance(minutes=16)
    client.get("/auth/reauth", params={"next": "/users"})
    google.answer(email="staff@example.org", auth_time=_now())
    with caplog.at_level(logging.INFO, logger="app.security.events"):
        response = client.get("/auth/callback")
    assert response.headers["location"].endswith("/not-authorized?reason=reauth")
    assert _events(caplog, "sign_in_denied")[0].event_fields["reason"] == "reauth_wrong_account"
    assert client.get("/api/me").json()["user"]["id"] == "recAdmin"
    _assert_reauth_required(client.get(EXPORT))


def test_reauth_when_signed_out_goes_to_the_home_page(client, google):
    response = client.get("/auth/reauth", params={"next": "/users"})
    assert response.headers["location"] == f"{FRONTEND}/"
    assert google.seen == {}


def test_an_ordinary_sign_in_drops_an_unfinished_reauth(client, sign_in, google, project, advance):
    sign_in(ADMIN)
    advance(minutes=16)
    client.get("/auth/reauth", params={"next": "/users"})
    client.get("/auth/login")
    google.answer()  # An ordinary sign-in: no auth_time, so it counts as now
    assert "not-authorized" not in client.get("/auth/callback").headers["location"]
    assert client.get(EXPORT).status_code == 200


# --- "next": only a page inside the app ----------------------------------------------


@pytest.mark.parametrize(
    "value",
    [
        "https://evil.example/users",
        "//evil.example/users",
        "/\\evil.example",
        "\\\\evil.example",
        "javascript:alert(1)",
        "users",
        "/users\r\nSet-Cookie: x=1",
        "/users\x00",
        "/ users",
        "/auth/logout",
        "/api/users",
        "",
        None,
        "/" + "a" * 600,
    ],
)
def test_next_rejects_anything_but_a_page_inside_the_app(value):
    assert safe_next_path(value) == "/"


@pytest.mark.parametrize("value", ["/", "/users", "/projects/recProj?tab=files", "/users/recStaff#roles"])
def test_next_keeps_a_page_inside_the_app(value):
    assert safe_next_path(value) == value


def test_an_outside_next_sends_the_admin_home(client, sign_in, google, project, advance):
    sign_in(ADMIN)
    advance(minutes=16)
    client.get("/auth/reauth", params={"next": "https://evil.example/"})
    google.answer(auth_time=_now())
    assert client.get("/auth/callback").headers["location"] == f"{FRONTEND}/"


# --- Local development ----------------------------------------------------------------


def test_dev_login_counts_as_a_fresh_sign_in(client, settings, project, advance):
    settings(DEV_LOGIN_EMAIL=ADMIN)
    client.get("/auth/login")
    assert client.get(EXPORT).status_code == 200
    advance(minutes=16)
    _assert_reauth_required(client.get(EXPORT))
    response = client.get("/auth/reauth", params={"next": "/users"})
    assert response.headers["location"] == f"{FRONTEND}/users"
    assert client.get(EXPORT).status_code == 200
