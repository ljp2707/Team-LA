"""jobs.authorize_gmail uses a separate Desktop app client (GMAIL_CLIENT_ID and
GMAIL_CLIENT_SECRET), so the sign-in client needs no http://localhost redirect link and the
Google app can be published.

Google itself is not contacted: these tests check what the script would send it.
"""

from urllib.parse import parse_qs, urlsplit

import pytest
from google_auth_oauthlib.flow import InstalledAppFlow

from jobs import authorize_gmail

DESKTOP_ID = "123-desktop.apps.googleusercontent.com"
SIGN_IN_ID = "456-web.apps.googleusercontent.com"


class Credentials:
    refresh_token = "1//refresh-token"


@pytest.fixture
def google(monkeypatch):
    """Instead of opening a browser, record the sign-in link the script would open."""
    seen = {}

    def fake_run_local_server(self, port, **kwargs):
        # What run_local_server does before opening the browser
        self.redirect_uri = f"http://localhost:{port}/"
        url, _ = self.authorization_url(access_type=kwargs.get("access_type"), prompt=kwargs.get("prompt"))
        seen.update(flow=self, url=url, query=parse_qs(urlsplit(url).query))
        return Credentials()

    monkeypatch.setattr(InstalledAppFlow, "run_local_server", fake_run_local_server)
    return seen


def test_it_uses_the_desktop_app_client(settings, google, capsys):
    settings(GMAIL_CLIENT_ID=DESKTOP_ID, GMAIL_CLIENT_SECRET="desktop-secret", GOOGLE_CLIENT_ID=SIGN_IN_ID)
    assert authorize_gmail.main() == 0
    assert google["flow"].client_type == "installed"
    assert google["query"]["client_id"] == [DESKTOP_ID]  # Not the sign-in client
    assert "GMAIL_REFRESH_TOKEN=1//refresh-token" in capsys.readouterr().out


def test_it_asks_only_to_send_email_and_for_a_refresh_token(settings, google):
    settings(GMAIL_CLIENT_ID=DESKTOP_ID, GMAIL_CLIENT_SECRET="desktop-secret")
    authorize_gmail.main()
    assert google["query"]["scope"] == ["https://www.googleapis.com/auth/gmail.send"]
    assert google["query"]["access_type"] == ["offline"]
    assert google["query"]["prompt"] == ["consent"]


def test_google_sends_the_browser_back_to_this_computer(settings, google):
    """A Desktop app client may return to any http://localhost port without registering it."""
    settings(GMAIL_CLIENT_ID=DESKTOP_ID, GMAIL_CLIENT_SECRET="desktop-secret")
    authorize_gmail.main()
    assert google["query"]["redirect_uri"] == [f"http://localhost:{authorize_gmail.PORT}/"]
    assert authorize_gmail.client_config("id", "secret")["installed"]["redirect_uris"] == ["http://localhost"]


@pytest.mark.parametrize("missing", ["GMAIL_CLIENT_ID", "GMAIL_CLIENT_SECRET"])
def test_it_needs_the_desktop_client_not_the_sign_in_client(settings, google, capsys, missing):
    values = {"GMAIL_CLIENT_ID": DESKTOP_ID, "GMAIL_CLIENT_SECRET": "desktop-secret", missing: ""}
    settings(GOOGLE_CLIENT_ID=SIGN_IN_ID, GOOGLE_CLIENT_SECRET="web-secret", **values)
    assert authorize_gmail.main() == 1
    assert "GMAIL_CLIENT_ID and GMAIL_CLIENT_SECRET" in capsys.readouterr().out
    assert google == {}  # Google was never asked
