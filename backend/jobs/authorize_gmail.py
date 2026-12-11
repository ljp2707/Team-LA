"""Authorize the account that sends NMU Programs email. Run once, on a laptop.

    python -m jobs.authorize_gmail

Before running:
1. Enable the Gmail API in the Google Cloud project (APIs and Services > Library).
2. Create a separate OAuth client of type **Desktop app** (Google Auth Platform >
   Clients > Create client > Desktop app). Put its client ID and secret in .env as
   GMAIL_CLIENT_ID and GMAIL_CLIENT_SECRET. A Desktop app client needs no redirect
   link: Google always allows it to return to this computer (http://localhost), so
   the sign-in client keeps only its https link and the app can be published.

A browser opens. Sign in as the sender, click Advanced, then Go to (the app name) on
the "Google hasn't verified this app" screen, and allow sending email. The refresh
token is printed here: put it in GMAIL_REFRESH_TOKEN, and set GMAIL_SENDER to the
same address you signed in with.
"""

import sys

from app.config import get_settings

SCOPES = ["https://www.googleapis.com/auth/gmail.send"]
# The local port the browser comes back to. Any free port works for a Desktop app client.
PORT = 8765


def client_config(client_id: str, client_secret: str) -> dict:
    """The Desktop app ("installed") client, in the format google-auth-oauthlib reads."""
    return {
        "installed": {
            "client_id": client_id,
            "client_secret": client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": ["http://localhost"],
        }
    }


def main() -> int:
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError:
        print("Run pip install --require-hashes -r requirements-dev.txt first (needs google-auth-oauthlib).")
        return 1

    settings = get_settings()
    client_id, client_secret = settings.GMAIL_CLIENT_ID.strip(), settings.GMAIL_CLIENT_SECRET.strip()
    if not client_id or not client_secret:
        print("Set GMAIL_CLIENT_ID and GMAIL_CLIENT_SECRET in .env first: the ID and secret")
        print("of the Desktop app client in Google Auth Platform > Clients.")
        return 1

    flow = InstalledAppFlow.from_client_config(client_config(client_id, client_secret), SCOPES)
    credentials = flow.run_local_server(
        port=PORT,
        access_type="offline",
        prompt="consent",
        open_browser=True,
        success_message="NMU Programs can now send email. You can close this tab.",
    )
    if not credentials.refresh_token:
        print("Google did not return a refresh token. Run this again.")
        return 1
    print("\nGMAIL_REFRESH_TOKEN=" + credentials.refresh_token)
    print("\nPut that line in .env and on both Railway services, with the same")
    print("GMAIL_CLIENT_ID and GMAIL_CLIENT_SECRET, and set GMAIL_SENDER to the")
    print("address you just signed in with.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
