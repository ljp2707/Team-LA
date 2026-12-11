"""F45: the session cookie is signed with HMAC-SHA256, not itsdangerous' default SHA-1.

A cookie signed the old way is treated as no session (sign in again), never as an
error and never accepted, and one session_old_signature event is logged without it.
"""

import hashlib
import json
import logging
from base64 import b64decode, b64encode

import itsdangerous

from app.config import get_settings

COOKIE = "nmu_session"


def _sha256_signer(secret: str) -> itsdangerous.TimestampSigner:
    return itsdangerous.TimestampSigner(secret, digest_method=hashlib.sha256, key_derivation="hmac")


def _sha1_signer(secret: str) -> itsdangerous.TimestampSigner:
    # What Starlette's SessionMiddleware used before F45
    return itsdangerous.TimestampSigner(secret)


def _signed_in_session(client, sign_in) -> dict:
    """Sign in for real and return the session the app stored in its cookie."""
    sign_in("admin@example.org")
    cookie = client.cookies.get(COOKIE)
    payload = _sha256_signer(get_settings().SESSION_SECRET).unsign(cookie.encode())
    return json.loads(b64decode(payload))


def _cookie(signer: itsdangerous.TimestampSigner, session: dict) -> str:
    return signer.sign(b64encode(json.dumps(session).encode())).decode()


def _me_with(client, cookie: str):
    client.cookies.clear()
    client.cookies.set(COOKIE, cookie)
    return client.get("/api/me")


def _events(caplog, name):
    return [r for r in caplog.records if getattr(r, "event", None) == name]


def test_the_app_signs_its_cookie_with_sha256(client, sign_in):
    session = _signed_in_session(client, sign_in)
    assert session["user"]["airtable_record_id"]


def test_a_sha256_signed_cookie_is_accepted(client, sign_in):
    session = _signed_in_session(client, sign_in)
    response = _me_with(client, _cookie(_sha256_signer(get_settings().SESSION_SECRET), session))
    assert response.status_code == 200


def test_a_sha1_signed_cookie_is_treated_as_signed_out(client, sign_in, caplog):
    session = _signed_in_session(client, sign_in)
    old = _cookie(_sha1_signer(get_settings().SESSION_SECRET), session)
    with caplog.at_level(logging.INFO, logger="app.security.events"):
        response = _me_with(client, old)
    assert response.status_code == 401  # Signed out, not an error page

    [event] = _events(caplog, "session_old_signature")
    assert old not in event.getMessage() and old not in json.dumps(event.event_fields)
    # The dead cookie is deleted, so the event is logged once, not on every request.
    set_cookie = response.headers["set-cookie"]
    assert set_cookie.startswith(f"{COOKIE}=null;") and "1970" in set_cookie
    assert "httponly" in set_cookie.lower() and "samesite=lax" in set_cookie.lower()


def test_a_sha1_cookie_is_refused_on_every_page(client, sign_in):
    session = _signed_in_session(client, sign_in)
    old = _cookie(_sha1_signer(get_settings().SESSION_SECRET), session)
    client.cookies.clear()
    client.cookies.set(COOKIE, old)
    assert client.get("/api/users").status_code == 401


def test_signing_in_with_an_old_cookie_keeps_the_new_session(client, sign_in):
    """The old cookie is only deleted when the answer does not set a new session."""
    session = _signed_in_session(client, sign_in)
    client.cookies.clear()
    client.cookies.set(COOKIE, _cookie(_sha1_signer(get_settings().SESSION_SECRET), session))
    response = sign_in("admin@example.org")
    cookies = response.headers.get_list("set-cookie")
    assert len([c for c in cookies if c.startswith(f"{COOKIE}=")]) == 1
    assert not cookies[0].startswith(f"{COOKIE}=null")
    assert client.get("/api/me").status_code == 200


def test_a_tampered_cookie_is_refused(client, sign_in, caplog):
    session = _signed_in_session(client, sign_in)
    good = _cookie(_sha256_signer(get_settings().SESSION_SECRET), session)
    payload, timestamp, signature = good.rsplit(".", 2)
    session["user"]["airtable_record_id"] = "recSomeoneElse"
    forged_payload = b64encode(json.dumps(session).encode()).decode()
    with caplog.at_level(logging.INFO, logger="app.security.events"):
        assert _me_with(client, f"{forged_payload}.{timestamp}.{signature}").status_code == 401
        # Change the FIRST character. The last one only carries 4 of its 6 bits (32 bytes is 43
        # base64 characters), so swapping "A" and "B" there leaves the signature bytes the same.
        flipped = ("A" if signature[0] != "A" else "B") + signature[1:]
        assert _me_with(client, f"{payload}.{timestamp}.{flipped}").status_code == 401
    assert not _events(caplog, "session_old_signature")


def test_a_cookie_signed_with_another_secret_is_refused(client, sign_in, caplog):
    session = _signed_in_session(client, sign_in)
    with caplog.at_level(logging.INFO, logger="app.security.events"):
        assert _me_with(client, _cookie(_sha256_signer("another-secret-" * 3), session)).status_code == 401
        assert _me_with(client, _cookie(_sha1_signer("another-secret-" * 3), session)).status_code == 401
    assert not _events(caplog, "session_old_signature")
