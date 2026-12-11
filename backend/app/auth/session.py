"""Reading and writing the signed in user in the signed session cookie."""

import secrets

from fastapi import Request

from app.config import get_settings
from app.models.user import SessionUser
from app.permissions import View
from app.services import clock

USER_KEY = "user"
VIEW_KEY = "view"
SIGNED_IN_AT_KEY = "signed_in_at"
SEEN_AT_KEY = "seen_at"
# When the person last proved who they are to Google: Google's auth_time, or the time of
# sign-in if Google did not send one (findings F44). Sensitive admin actions check it.
AUTH_AT_KEY = "auth_at"
# A random value, new at sign in and at every change of view, so the cookie is a new one (F31).
SESSION_ID_KEY = "sid"
# The only keys a signed-in session keeps when it is regenerated.
KEPT_KEYS = (USER_KEY, VIEW_KEY, SIGNED_IN_AT_KEY, SEEN_AT_KEY, AUTH_AT_KEY)

# A session ends this long after sign in, however active it is (findings F15).
MAX_SESSION_DAYS = 7
# Only rewrite the "last seen" time this often, to keep the cookie from changing on every request.
SEEN_AT_STEP_SECONDS = 5 * 60


def get_session_user(request: Request) -> SessionUser | None:
    data = request.session.get(USER_KEY)
    return SessionUser(**data) if data else None


def set_session_user(request: Request, user: SessionUser) -> None:
    request.session[USER_KEY] = user.model_dump()


def get_stored_view(request: Request) -> str | None:
    return request.session.get(VIEW_KEY)


def set_stored_view(request: Request, view: View) -> None:
    request.session[VIEW_KEY] = view


def clear_session(request: Request) -> None:
    request.session.clear()


def regenerate_session(request: Request) -> None:
    """Start a new session that keeps only who the person is, their view and its times.

    Called at sign in and when someone changes view (findings F31). Anything else in the
    session, such as leftover Google sign-in state, is dropped, and a new random session
    ID makes the cookie a new value. A signed cookie cannot be cancelled on the server,
    so ending older copies is done by Session Version (F30), not here.
    """
    kept = {key: request.session[key] for key in KEPT_KEYS if key in request.session}
    request.session.clear()
    request.session.update(kept)
    request.session[SESSION_ID_KEY] = secrets.token_urlsafe(16)


def start_session_clock(request: Request) -> None:
    """Record when someone signed in. Called right after sign in."""
    now = clock.now().timestamp()
    request.session[SIGNED_IN_AT_KEY] = now
    request.session[SEEN_AT_KEY] = now


def set_auth_time(request: Request, when: float) -> None:
    """Record when the person last signed in with Google (F44)."""
    request.session[AUTH_AT_KEY] = when


def signed_in_within(request: Request, seconds: float) -> bool:
    """True if the person signed in with Google in the last `seconds`.

    A session from before F44 has no time, so it counts as old.
    """
    auth_at = request.session.get(AUTH_AT_KEY)
    if isinstance(auth_at, bool) or not isinstance(auth_at, (int, float)):
        return False
    return clock.now().timestamp() - auth_at <= seconds


def session_expired(request: Request) -> bool:
    """True if the session was idle too long, or is older than MAX_SESSION_DAYS.

    The signed cookie cannot be cancelled on the server, so a copied cookie would
    otherwise keep working for as long as its owner stays active (findings F15).
    Otherwise this notes that the person was just seen.
    """
    now = clock.now().timestamp()
    # Sessions from before this check have no times yet: start their clock now.
    signed_in_at = request.session.setdefault(SIGNED_IN_AT_KEY, now)
    seen_at = request.session.setdefault(SEEN_AT_KEY, now)
    idle_limit = get_settings().SESSION_IDLE_HOURS * 60 * 60
    if now - seen_at > idle_limit or now - signed_in_at > MAX_SESSION_DAYS * 24 * 60 * 60:
        return True
    if now - seen_at > SEEN_AT_STEP_SECONDS:
        request.session[SEEN_AT_KEY] = now
    return False
