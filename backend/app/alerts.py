"""Security alert emails (findings F46).

security_event (security_events.py) hands every event to observe(). A few kinds of event
mean something is wrong, and when enough of them happen inside ALERT_WINDOW_MINUTES, one
email goes to SECURITY_ALERT_EMAIL (or CONTACT_EMAIL; with neither, alerts are off):

    audit_write_failed  any one     an admin change was made but not recorded
    unexpected_error    5 or more   crashes (a bug, or someone probing)
    sign_in_denied      10 or more  sign-in failures (password guessing, a broken setting)
    access_denied       20 or more  from one person or address (someone trying pages)
    rate_limited        50 or more  requests refused for being too many (a script)

Every other event (session_old_signature, reauth_required, sign-ins...) is normal and
never alerts. Each kind sends at most one email per ALERT_REPEAT_MINUTES; the next one
says how many more happened since.

The email holds only the alert, the count, the window, request IDs and record IDs (rec...):
never emails, names, notes, addresses, cookies or tokens. It is sent on a background
thread with the Gmail module, so it never slows down or fails a request. If sending fails,
alert_send_failed is logged. With REMINDERS_DRY_RUN the alert is logged, not sent.

Counts live in memory, like the rate limiter (rate_limit.py): the app runs as one process
on Railway. AlertStore is the small interface to replace if it ever runs on more than one.
"""

import html
import logging
import re
import threading
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone

from app.config import Settings, get_settings
from app.email import gmail
from app.logging_setup import request_id_var
from app.services import clock

logger = logging.getLogger("app.alerts")

DOCS = "https://github.com/ljp2707/Team-LA/blob/main/"  # Change if the repository moves
MONITORING_DOC = "docs/security/monitoring.md"
INCIDENT_DOC = "docs/security/incident-response.md"
# Only these values from an event reach the email: Airtable record IDs and request IDs.
RECORD_ID = re.compile(r"^rec[A-Za-z0-9]{1,24}$")
REQUEST_ID = re.compile(r"^[0-9a-f]{32}$")
RECORD_FIELDS = ("user", "actor", "target")
MAX_IDS_SHOWN = 20
# Forget the oldest keys rather than grow without end (access_denied is per address).
MAX_KEYS = 10_000


@dataclass(frozen=True)
class AlertRule:
    kind: str  # Also the event name it counts
    title: str
    meaning: str
    setting: str | None  # The threshold setting, or None for "any one"
    per_person: bool = False

    def threshold(self, settings: Settings) -> int:
        return getattr(settings, self.setting) if self.setting else 1


RULES = {
    rule.kind: rule
    for rule in (
        AlertRule(
            "audit_write_failed",
            "An admin action was not recorded in the Audit Log",
            "An admin change was made, but its Audit Log row could not be written.",
            None,
        ),
        AlertRule(
            "unexpected_error",
            "Unexpected errors",
            "The app crashed on several requests. This is usually a bug or an outage, sometimes someone probing.",
            "ALERT_UNEXPECTED_ERRORS",
        ),
        AlertRule(
            "sign_in_denied",
            "Sign-in failures",
            "Many sign-ins were refused. This can be someone trying accounts, or a broken sign-in setting.",
            "ALERT_SIGN_IN_FAILURES",
        ),
        AlertRule(
            "access_denied",
            "Access denied to one person",
            "One person or address was refused many pages they may not use. This can be someone exploring.",
            "ALERT_ACCESS_DENIED_PER_PERSON",
            per_person=True,
        ),
        AlertRule(
            "rate_limited",
            "Rate limit hits",
            "Many requests were refused for coming too fast. This is usually a script or a stuck page.",
            "ALERT_RATE_LIMITED",
        ),
    )
}


@dataclass(frozen=True)
class Hit:
    at: float
    request_id: str
    record_ids: tuple[str, ...]


class AlertStore:
    """Counts in memory. Swap for a shared store (such as Redis) behind the same methods
    if the app ever runs on more than one instance."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: dict[str, deque[Hit]] = {}
        self._last_sent: dict[str, float] = {}
        self._since: dict[str, int] = {}

    def add(self, key: str, hit: Hit, window: float) -> list[Hit]:
        """Record a hit and return the hits for this key inside the window."""
        with self._lock:
            hits = self._hits.setdefault(key, deque())
            hits.append(hit)
            while hits and hits[0].at <= hit.at - window:
                hits.popleft()
            if len(self._hits) > MAX_KEYS:
                self._hits.pop(next(iter(self._hits)))
            return list(hits)

    def try_send(self, kind: str, key: str, now: float, every: float) -> tuple[bool, int, float | None]:
        """Whether this kind may send now, the count since its last email, and when that was.

        If it may, the window is emptied and the send is recorded, so a burst sends once.
        """
        with self._lock:
            last = self._last_sent.get(kind)
            if last is not None and now - last < every:
                return False, 0, last
            since = self._since.pop(kind, 0)
            self._last_sent[kind] = now
            self._hits.pop(key, None)
            return True, since, last

    def count_after_email(self, kind: str) -> None:
        """Count an event of a kind that has already sent an email."""
        with self._lock:
            if kind in self._last_sent:
                self._since[kind] = self._since.get(kind, 0) + 1

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()
            self._last_sent.clear()
            self._since.clear()


store = AlertStore()
_threads: list[threading.Thread] = []
_threads_lock = threading.Lock()


def recipient(settings: Settings) -> str:
    return (settings.SECURITY_ALERT_EMAIL or settings.CONTACT_EMAIL).strip()


def observe(name: str, fields: dict) -> None:
    """Called by security_event for every event. Never raises."""
    try:
        _observe(name, fields)
    except Exception:
        logger.exception("Security alerts could not handle the event %s", name)


def _record_ids(fields: dict) -> tuple[str, ...]:
    values = (fields.get(name) for name in RECORD_FIELDS)
    return tuple(v for v in values if isinstance(v, str) and RECORD_ID.match(v))


def _observe(name: str, fields: dict) -> None:
    rule = RULES.get(name)
    if rule is None:
        return
    settings = get_settings()
    if not recipient(settings):
        return
    now = clock.now().timestamp()
    store.count_after_email(rule.kind)
    key = rule.kind
    if rule.per_person:
        who = fields.get("user") or fields.get("client") or "unknown"
        key = f"{rule.kind}:{who}"
    request_id = request_id_var.get()
    hit = Hit(now, request_id if REQUEST_ID.match(request_id or "") else "", _record_ids(fields))
    hits = store.add(key, hit, settings.ALERT_WINDOW_MINUTES * 60)
    if len(hits) < rule.threshold(settings):
        return
    allowed, since, last = store.try_send(rule.kind, key, now, settings.ALERT_REPEAT_MINUTES * 60)
    if allowed:
        _send_in_background(rule, hits, since, last, settings)


def _time(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _unique(values) -> list[str]:
    return list(dict.fromkeys(v for v in values if v))[-MAX_IDS_SHOWN:]


def build_alert(rule: AlertRule, hits: list[Hit], since: int, last: float | None, settings: Settings) -> tuple[str, str, str]:
    """The subject, text and HTML of one alert. Only fixed wording, counts, times and IDs."""
    window = settings.ALERT_WINDOW_MINUTES
    request_ids = _unique(h.request_id for h in hits)
    record_ids = _unique(r for h in hits for r in h.record_ids)
    subject = f"NMU Programs security alert: {rule.title}"
    lines = [
        f"Alert: {rule.title}",
        f"What it means: {rule.meaning}",
        f"Count: {len(hits)} in the last {window} minutes ({_time(hits[0].at)} to {_time(hits[-1].at)})",
    ]
    if last is not None:
        lines.append(f"Also: {since} more since the last alert email at {_time(last)}")
    lines += [
        "Request IDs: " + (", ".join(request_ids) or "none"),
        "Record IDs: " + (", ".join(record_ids) or "none"),
        "",
        "Search the logs for these request IDs to see what happened.",
        f"What each event means and when to worry: {DOCS}{MONITORING_DOC}",
        f"What to do if this is an incident: {DOCS}{INCIDENT_DOC}",
        "",
        f"At most one email per kind of alert every {settings.ALERT_REPEAT_MINUTES} minutes.",
    ]
    text = "\n".join(lines)
    body = "".join(f"<p>{html.escape(line)}</p>" for line in lines if line)
    return subject, text, f"<html><body>{body}</body></html>"


def _send_in_background(rule: AlertRule, hits: list[Hit], since: int, last: float | None, settings: Settings) -> None:
    to = recipient(settings)
    subject, text, html_body = build_alert(rule, hits, since, last, settings)
    dry_run = settings.REMINDERS_DRY_RUN

    def send() -> None:
        if dry_run:
            logger.warning("Security alert (dry run, not sent): %s\n%s", subject, text)
            return
        try:
            gmail.send_email(to, subject, text, html_body)
            logger.info("Security alert sent: %s", rule.kind)
        except Exception as error:
            from app.security_events import security_event

            # The kind of error only: its message can hold Gmail's answer.
            security_event("alert_send_failed", level=logging.ERROR, alert=rule.kind, error=type(error).__name__)

    thread = threading.Thread(target=send, name=f"alert-{rule.kind}", daemon=True)
    with _threads_lock:
        _threads[:] = [t for t in _threads if t.is_alive()]
        _threads.append(thread)
    thread.start()


def wait_for_sends(timeout: float = 5) -> None:
    """For tests: wait until alerts started so far have finished sending."""
    with _threads_lock:
        pending = list(_threads)
    for thread in pending:
        thread.join(timeout)


def reset() -> None:
    store.reset()
