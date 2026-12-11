"""Sign in and sign out: /auth/login, /auth/callback, /auth/reauth, /auth/logout, /auth/denied.

Any Google account may try to sign in. The Airtable Users table alone decides who
gets in: there must be an Active row with that email. The only exception is
BOOTSTRAP_ADMIN_EMAILS, which creates a first Admin row when none exists yet.
"""

import logging

from authlib.integrations.base_client import OAuthError
from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import RedirectResponse
from requests import RequestException

from app import permissions
from app.airtable import client
from app.airtable.schema import ACTIVE, Users
from app.auth import reauth, revocation
from app.auth.deps import current_user
from app.auth.google import allowed_domain, callback_url, email_allowed, oauth
from app.auth.session import (
    clear_session,
    get_session_user,
    regenerate_session,
    set_auth_time,
    set_session_user,
    set_stored_view,
    start_session_clock,
)
from app.config import get_settings
from app.log_redaction import mask_email
from app.security_events import security_event
from app.services import clock
from app.models.user import find_active_user_by_email, find_user_record_by_email

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])

DENIED_EMAIL_KEY = "denied_email"


def _to_frontend(path: str) -> RedirectResponse:
    base = get_settings().FRONTEND_URL.rstrip("/")
    return RedirectResponse(f"{base}{path}", status_code=302)


def warn_if_bootstrap_not_needed() -> bool:
    """At startup: say so if BOOTSTRAP_ADMIN_EMAILS is set although an Active Admin exists.

    The list is only for the very first sign in. Left in place, it would recreate an Admin
    for any of those addresses whose Users row was later deleted (findings F33). Logs no
    emails. Returns True if it warned.
    """
    if not get_settings().bootstrap_admins:
        return False
    try:
        rows = client.all_records(Users.TABLE)
    except RequestException as error:
        logger.warning("Could not check BOOTSTRAP_ADMIN_EMAILS: %s", type(error).__name__)
        return False
    if any(
        r["fields"].get(Users.STATUS) == ACTIVE and r["fields"].get(Users.ACCESS_LEVEL) in permissions.ADMIN_ACCESS_LEVELS
        for r in rows
    ):
        security_event("bootstrap_admins_still_set", level=logging.WARNING)
        logger.warning(
            "BOOTSTRAP_ADMIN_EMAILS is set, but an Active Admin already exists. "
            "Remove BOOTSTRAP_ADMIN_EMAILS from the environment; it is only for the first sign in."
        )
        return True
    return False


def ensure_bootstrap_admin(email: str, first_name: str = "", last_name: str = "") -> None:
    """Create an Active Admin row for a bootstrap email that has no row at all.

    An existing row is never changed, because Airtable stays the source of truth.
    """
    wanted = email.strip().lower()
    if wanted not in get_settings().bootstrap_admins:
        return
    existing = find_user_record_by_email(wanted)
    if existing is None:
        client.create_record(
            Users.TABLE,
            {
                Users.EMAIL: wanted,
                Users.FIRST_NAME: first_name,
                Users.LAST_NAME: last_name,
                Users.STATUS: ACTIVE,
                Users.ACCESS_LEVEL: "Admin",
            },
        )
        logger.info("Created a bootstrap Admin row for a BOOTSTRAP_ADMIN_EMAILS address.")
        return
    fields = existing["fields"]
    if fields.get(Users.STATUS) != ACTIVE or fields.get(Users.ACCESS_LEVEL) != "Admin":
        logger.warning(
            "A BOOTSTRAP_ADMIN_EMAILS address already has a Users row that is not an "
            "Active Admin. Following the row, as Airtable is the source of truth."
        )


def _denied(reason: str, email: str | None, **fields) -> None:
    """A refused sign in (findings F36). The address is masked: m***@example.org."""
    security_event("sign_in_denied", level=logging.WARNING, reason=reason, email=mask_email(email), **fields)


async def _finish_sign_in(
    request: Request,
    email: str,
    hosted_domain: str | None,
    first_name: str = "",
    last_name: str = "",
    auth_time: float | None = None,
) -> RedirectResponse:
    """Check an email against the rules and Airtable, then start the session."""
    if not email_allowed(email, hosted_domain):
        _denied("wrong_domain", email)
        return _to_frontend("/not-authorized?reason=domain")

    try:
        await run_in_threadpool(ensure_bootstrap_admin, email, first_name, last_name)
        user = await run_in_threadpool(find_active_user_by_email, email)
    except RequestException as error:
        logger.warning("Airtable lookup failed: %s", type(error).__name__)
        _denied("airtable_unreachable", email)
        return _to_frontend("/not-authorized?reason=airtable")
    if user is None:
        _denied("not_an_active_user", email)
        clear_session(request)
        request.session[DENIED_EMAIL_KEY] = email.strip()
        return _to_frontend("/not-authorized")

    # Start from a clean session so nothing carries over from before sign in.
    clear_session(request)
    set_session_user(request, user)
    start_session_clock(request)
    set_auth_time(request, reauth.sign_in_time(auth_time))  # F44
    view = permissions.base_view(user.access_level)
    set_stored_view(request, view)
    regenerate_session(request)  # A new session ID for every sign in (F31)
    security_event("sign_in", user=user.airtable_record_id, access_level=user.access_level)
    return _to_frontend(permissions.home_path(view))


async def _signed_in_user(request: Request):
    """The person this session belongs to, if it is still valid, else None."""
    if get_session_user(request) is None:
        return None
    try:
        return await run_in_threadpool(current_user, request)
    except HTTPException:
        return None


def _reauthenticated(request: Request, user_id: str, auth_time: float, next_path: str) -> RedirectResponse:
    """Mark the session fresh after a new sign-in, with a new session ID (F31, F44)."""
    set_auth_time(request, auth_time)
    regenerate_session(request)
    security_event("reauth_success", user=user_id)
    return _to_frontend(reauth.safe_next_path(next_path))


async def _finish_reauth(
    request: Request, email: str, hosted_domain: str | None, auth_time: float | None, pending: dict
) -> RedirectResponse:
    """The callback of /auth/reauth: the same person, freshly signed in with Google."""
    user = await _signed_in_user(request)
    if user is None:
        # The session ended while they were at Google: this is an ordinary sign-in.
        return await _finish_sign_in(request, email, hosted_domain, auth_time=auth_time)
    if not email_allowed(email, hosted_domain):
        _denied("wrong_domain", email, user=user.id)
        return _to_frontend("/not-authorized?reason=reauth")
    if email.strip().lower() != user.email.strip().lower():
        # Signed in to Google as someone else. Their own session stays as it was.
        _denied("reauth_wrong_account", email, user=user.id)
        return _to_frontend("/not-authorized?reason=reauth")
    if not reauth.is_fresh(auth_time, pending["started"]):
        # Google did not ask again (no auth_time, or an older sign-in).
        _denied("reauth_not_fresh", email, user=user.id)
        return _to_frontend("/not-authorized?reason=reauth")
    return _reauthenticated(request, user.id, auth_time, pending.get("next"))


@router.get("/login")
async def login(request: Request):
    settings = get_settings()
    request.session.pop(reauth.REAUTH_KEY, None)  # An ordinary sign-in replaces a re-auth
    # Local testing without Google. config.py refuses this outside localhost.
    if settings.DEV_LOGIN_EMAIL:
        # No Google here, so treat the address's own domain as its hosted domain.
        dev_domain = settings.DEV_LOGIN_EMAIL.rsplit("@", 1)[-1]
        return await _finish_sign_in(request, settings.DEV_LOGIN_EMAIL, dev_domain)
    if not settings.google_configured:
        return _to_frontend("/not-authorized?reason=not-configured")
    # select_account lets people signed in to several Google accounts pick one.
    extra = {}
    if allowed_domain():
        # Only a hint so Google offers the work account first; the callback checks "hd" (F32).
        extra["hd"] = allowed_domain()
    return await oauth.google.authorize_redirect(
        request, callback_url(), prompt="select_account", **extra
    )


@router.get("/reauth")
async def reauthenticate(request: Request, next: str = "/"):
    """Sign in again before a sensitive admin action (findings F44).

    Sends the signed-in person to Google with prompt=login and max_age=0, so Google asks
    for their password again, then back to `next`, a page inside the app. Signed out,
    it goes to the home page, which offers an ordinary sign-in.
    """
    user = await _signed_in_user(request)
    if user is None:
        return _to_frontend("/")
    settings = get_settings()
    # Local testing without Google: the dev login counts as a fresh sign-in.
    if settings.DEV_LOGIN_EMAIL:
        return _reauthenticated(request, user.id, clock.now().timestamp(), next)
    if not settings.google_configured:
        return _to_frontend("/not-authorized?reason=not-configured")
    reauth.start(request, next)
    extra = {"hd": allowed_domain()} if allowed_domain() else {}
    return await oauth.google.authorize_redirect(
        request, callback_url(), prompt="login", max_age=0, login_hint=user.email, **extra
    )


@router.get("/callback")
async def callback(request: Request):
    pending = reauth.take_pending(request)
    try:
        token = await oauth.google.authorize_access_token(request)
    except OAuthError as error:
        logger.warning("Google sign in failed: %s", error.error)
        _denied("google_error", None, google_error=error.error)
        return _to_frontend("/not-authorized?reason=google")

    google_user = token.get("userinfo") or {}
    email = google_user.get("email", "")
    if not email or not google_user.get("email_verified"):
        _denied("email_not_verified", email)
        return _to_frontend("/not-authorized?reason=google")
    auth_time = reauth.google_auth_time(google_user)
    if pending is not None:
        return await _finish_reauth(request, email, google_user.get("hd"), auth_time, pending)
    return await _finish_sign_in(
        request,
        email,
        google_user.get("hd"),
        google_user.get("given_name", "") or "",
        google_user.get("family_name", "") or "",
        auth_time=auth_time,
    )


@router.get("/denied")
async def denied(request: Request):
    """The email of the last refused sign in, shown once on Not Authorized."""
    email = request.session.pop(DENIED_EMAIL_KEY, None)
    return {"email": email}


@router.post("/logout")
async def logout(request: Request):
    """Sign out. POST only: the SameSite cookie is never sent with another site's POST,
    so no other website can sign people out (findings F8)."""
    user_id = (request.session.get("user") or {}).get("airtable_record_id")
    if user_id:
        security_event("sign_out", user=user_id)
    clear_session(request)
    # 303 so the browser follows with a GET to the home page. "/" rather than
    # FRONTEND_URL: the form is always posted from our own site, and the CSP's
    # form-action 'self' would block a redirect to any other address.
    return RedirectResponse("/", status_code=303)


@router.post("/logout-everywhere")
def logout_everywhere(request: Request):
    """Sign out on this device and every other one (F30). POST only, like /logout.

    Only a session that is still valid can do this, so an old copied cookie cannot be
    used to keep signing its owner out.
    """
    try:
        user = current_user(request)
    except HTTPException:
        user = None
    if user is not None:
        revocation.sign_out_everywhere(user.id, user.session_version)
        security_event("sign_out_everywhere", user=user.id)
    clear_session(request)
    return RedirectResponse("/", status_code=303)


@router.get("/logout")
async def old_logout_link(request: Request):
    """Old bookmarks: go home without signing out, since any site could link here."""
    return _to_frontend("/")
