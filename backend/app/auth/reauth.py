"""Signing in again before a sensitive admin action (findings F44).

/auth/reauth sends the admin to Google with prompt=login and max_age=0, so Google asks
for their password (and second factor) again. The callback then needs Google's auth_time
to show a sign-in made after the re-auth started, by the same person, before the session
counts as fresh. require_recent_login in deps.py checks that time on each sensitive route.
"""

from urllib.parse import urlsplit

from fastapi import Request

from app.services import clock

# The pending re-auth, kept in the session between /auth/reauth and the callback.
REAUTH_KEY = "reauth"
# Allowed difference between our clock and Google's, in seconds.
CLOCK_SKEW_SECONDS = 60
MAX_NEXT_LENGTH = 500
HOME = "/"
# Server routes, not app pages: never a place to send someone back to.
NOT_PAGES = ("/auth/", "/api/", "/calendar/")


def safe_next_path(value: str | None) -> str:
    """The page to return to after re-auth: a relative path inside the app, else home.

    Refuses anything that a browser could read as another site ("//evil", "/\\\\evil",
    "https:..."), control characters and spaces (header injection), and server routes.
    """
    if not value or len(value) > MAX_NEXT_LENGTH:
        return HOME
    if not value.startswith("/") or value.startswith("//") or "\\" in value:
        return HOME
    if any(not ch.isprintable() or ch.isspace() for ch in value):
        return HOME
    parts = urlsplit(value)
    if parts.scheme or parts.netloc:
        return HOME
    if value.startswith(NOT_PAGES):
        return HOME
    return value


def google_auth_time(userinfo: dict) -> float | None:
    """Google's auth_time claim (seconds since 1970), or None if missing or not a number."""
    value = userinfo.get("auth_time")
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        return None
    return float(value)


def sign_in_time(auth_time: float | None) -> float:
    """The time to record at an ordinary sign-in: Google's auth_time, else now."""
    now = clock.now().timestamp()
    return now if auth_time is None else min(auth_time, now)


def start(request: Request, next_path: str) -> None:
    request.session[REAUTH_KEY] = {"started": clock.now().timestamp(), "next": safe_next_path(next_path)}


def take_pending(request: Request) -> dict | None:
    """The re-auth this callback finishes, if any. Removed from the session either way."""
    pending = request.session.pop(REAUTH_KEY, None)
    if not isinstance(pending, dict) or not isinstance(pending.get("started"), (int, float)):
        return None
    return pending


def is_fresh(auth_time: float | None, started: float) -> bool:
    """True if Google says the person signed in after the re-auth started."""
    if auth_time is None:
        return False
    now = clock.now().timestamp()
    return started - CLOCK_SKEW_SECONDS <= auth_time <= now + CLOCK_SKEW_SECONDS
