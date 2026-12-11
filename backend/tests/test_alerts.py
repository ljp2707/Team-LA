"""F46: security alert emails, fed by security_event.

One email to SECURITY_ALERT_EMAIL (or CONTACT_EMAIL) when an alert's threshold is reached
inside ALERT_WINDOW_MINUTES, at most one per kind of alert per ALERT_REPEAT_MINUTES.
"""

import logging
import threading

import pytest

from app import alerts
from app.email.gmail import EmailError
from app.security_events import security_event

INBOX = "security@example.org"


@pytest.fixture(autouse=True)
def fresh_alerts():
    alerts.reset()
    yield
    alerts.wait_for_sends()
    alerts.reset()


@pytest.fixture
def outbox(settings, monkeypatch):
    """Alerts on, real sending (not dry run), with Gmail replaced by a list."""
    settings(SECURITY_ALERT_EMAIL=INBOX, REMINDERS_DRY_RUN=False)
    sent = []

    def fake_send(to, subject, text, html):
        sent.append({"to": to, "subject": subject, "text": text, "html": html})
        return "msg-id"

    monkeypatch.setattr(alerts.gmail, "send_email", fake_send)

    def emails():
        alerts.wait_for_sends()
        return sent

    return emails


def fire(event, times, **fields):
    for _ in range(times):
        security_event(event, **fields)


def _events(caplog, name):
    return [r for r in caplog.records if getattr(r, "event", None) == name]


# --- Each alert fires at its threshold, not below it ---------------------------------

THRESHOLDS = [
    ("audit_write_failed", 1, {"action": "PATCH /api/users/{user_id}", "actor": "recAdmin"}),
    ("unexpected_error", 5, {"method": "GET", "route": "/api/projects"}),
    ("sign_in_denied", 10, {"reason": "not_an_active_user", "email": "m***@example.org"}),
    ("access_denied", 20, {"status": 403, "route": "/api/users", "user": "recStaff", "client": "203.0.113.9"}),
    ("rate_limited", 50, {"status": 429, "route": "/api/tasks", "user": "recStaff", "client": "203.0.113.9"}),
]


@pytest.mark.parametrize("event,threshold,fields", THRESHOLDS, ids=[t[0] for t in THRESHOLDS])
def test_an_alert_fires_at_its_threshold_and_not_below(outbox, event, threshold, fields):
    fire(event, threshold - 1, **fields)
    assert outbox() == []
    fire(event, 1, **fields)
    [email] = outbox()
    assert email["to"] == INBOX
    assert str(threshold) in email["text"]


def test_thresholds_are_settings(outbox, settings):
    settings(ALERT_UNEXPECTED_ERRORS=2)
    fire("unexpected_error", 1)
    assert outbox() == []
    fire("unexpected_error", 1)
    assert len(outbox()) == 1


def test_only_events_inside_the_window_count(outbox, advance):
    fire("unexpected_error", 4)
    advance(minutes=6)
    fire("unexpected_error", 1)
    assert outbox() == []
    fire("unexpected_error", 4)
    assert len(outbox()) == 1


def test_access_denied_counts_per_person(outbox):
    fire("access_denied", 19, user="recStaff")
    fire("access_denied", 19, user="recViewer")
    fire("access_denied", 19, client="203.0.113.9")  # Signed out: counted by address
    assert outbox() == []
    fire("access_denied", 1, user="recViewer")
    [email] = outbox()
    assert "recViewer" in email["text"]


# --- At most one email per kind per hour ------------------------------------------------


def test_at_most_one_email_per_kind_per_hour(outbox, advance):
    fire("unexpected_error", 5)
    assert len(outbox()) == 1
    fire("unexpected_error", 30)  # Same hour: counted, not sent
    advance(minutes=59)
    fire("unexpected_error", 5)
    assert len(outbox()) == 1

    advance(minutes=6)  # Over an hour since the first email, and past the last window
    fire("unexpected_error", 5)
    first, second = outbox()
    # Every unexpected error since the first email: 30 + 5 in the same hour, 5 now
    assert "40 more since the last alert" in second["text"]
    assert "more since the last alert" not in first["text"]


def test_the_hourly_limit_is_per_kind(outbox):
    fire("unexpected_error", 5)
    fire("audit_write_failed", 1)
    fire("sign_in_denied", 10)
    assert len(outbox()) == 3


# --- What the email says ----------------------------------------------------------------


def test_the_email_names_the_alert_count_window_ids_and_docs(outbox, client, sign_in):
    sign_in("staff@example.org")
    request_ids = [client.get("/api/users").headers["x-request-id"] for _ in range(20)]
    [email] = outbox()
    assert "access denied" in email["subject"].lower()
    for part in ("text", "html"):
        body = email[part]
        assert "20" in body and "5 minutes" in body
        assert "recStaff" in body
        assert all(request_id in body for request_id in request_ids[-10:])
        assert "docs/security/monitoring.md" in body and "docs/security/incident-response.md" in body


def test_the_email_has_no_personal_data(outbox, client, sign_in):
    secret_note = "my private note text"
    fire("sign_in_denied", 10, reason="not_an_active_user", email="s***@gmail.com",
         full_name="Sam Staff", note=secret_note, cookie="nmu_session=abc.def.ghi", token="ya29.token-value",
         client="198.51.100.7", user="recStaff")
    [email] = outbox()
    for part in ("subject", "text", "html"):
        body = email[part]
        for private in ("@", "Sam Staff", secret_note, "nmu_session", "abc.def", "ya29", "198.51.100.7"):
            assert private not in body, f"{private!r} in the {part}"


def test_only_record_ids_are_shown_from_event_fields(outbox):
    fire("audit_write_failed", 1, actor="recAdmin", target="not-a-record <b>x</b>", action="PATCH /api/users/{user_id}")
    [email] = outbox()
    assert "recAdmin" in email["text"]
    assert "not-a-record" not in email["text"] and "<b>" not in email["html"]


# --- Sending never slows down or breaks a request --------------------------------------


def test_a_gmail_failure_does_not_break_the_request(settings, monkeypatch, client, sign_in, caplog):
    settings(SECURITY_ALERT_EMAIL=INBOX, REMINDERS_DRY_RUN=False)
    release = threading.Event()

    def slow_failing_send(to, subject, text, html):
        release.wait(5)
        raise EmailError("Gmail said no")

    monkeypatch.setattr(alerts.gmail, "send_email", slow_failing_send)
    sign_in("staff@example.org")
    with caplog.at_level(logging.INFO, logger="app.security.events"):
        # The 20th refusal starts the alert; the answers do not wait for Gmail.
        statuses = [client.get("/api/users").status_code for _ in range(21)]
        assert statuses == [403] * 21
        assert client.get("/api/me").status_code == 200
        release.set()
        alerts.wait_for_sends()
    [failed] = _events(caplog, "alert_send_failed")
    assert failed.event_fields["alert"] == "access_denied"
    assert "Gmail said no" not in failed.getMessage()  # Only the kind of error


def test_an_alert_error_never_reaches_the_caller(outbox, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("bug in alerts")

    monkeypatch.setattr(alerts, "_observe", broken)
    security_event("unexpected_error")  # Does not raise


# --- Dry run, settings and normal events -------------------------------------------------


def test_dry_run_logs_the_alert_and_sends_nothing(settings, monkeypatch, caplog):
    settings(SECURITY_ALERT_EMAIL=INBOX, REMINDERS_DRY_RUN=True)
    calls = []
    monkeypatch.setattr(alerts.gmail, "send_email", lambda *a: calls.append(a))
    with caplog.at_level(logging.WARNING, logger="app.alerts"):
        fire("audit_write_failed", 1, actor="recAdmin")
        alerts.wait_for_sends()
    assert calls == []
    assert any("not recorded" in r.getMessage() and "recAdmin" in r.getMessage() for r in caplog.records)


def test_alerts_go_to_contact_email_by_default(settings, outbox):
    settings(SECURITY_ALERT_EMAIL="", CONTACT_EMAIL="privacy@example.org")
    fire("audit_write_failed", 1)
    assert outbox()[0]["to"] == "privacy@example.org"


def test_alerts_are_off_without_an_address(settings, outbox):
    settings(SECURITY_ALERT_EMAIL="", CONTACT_EMAIL="")
    fire("audit_write_failed", 3)
    fire("unexpected_error", 50)
    assert outbox() == []


NORMAL_EVENTS = [
    "session_old_signature",
    "reauth_required",
    "reauth_success",
    "sign_in",
    "sign_out",
    "sign_out_everywhere",
    "session_expired",
    "session_revoked",
    "admin_action",
    "csp_violation",
    "request_too_large",
    "alert_send_failed",
]


@pytest.mark.parametrize("event", NORMAL_EVENTS)
def test_normal_events_never_alert(outbox, event):
    fire(event, 200, user="recStaff")
    assert outbox() == []
