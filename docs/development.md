# Developing NMU Programs

This page is for whoever changes the code. It covers running the app on your own computer,
testing without Google, demo data, the tests, and how the security controls work inside. The
[README](../README.md) covers how the system is built and how to deploy it.

## Running the app on your computer

There are two ways. Use one at a time.

| Way | Use it when | Open this address |
|---|---|---|
| Docker | You just want to run or try the app | http://localhost:8080 |
| Two terminals | You are changing the code and want to see edits right away | http://localhost:5173 |

Both need a `.env` file first. Copy `.env.example` to a new file named `.env` in the top folder,
then fill it in (see **Your own .env** below). Never commit this file.

### Docker (one command)

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/), and it must be open.

1. From the top folder, run:

   ```
   docker compose up --build
   ```

2. Open http://localhost:8080.
3. Press `Ctrl+C` to stop.

After changing code or `.env`, run the command again.

### Two terminals (for changing code)

You need [Python 3.12](https://www.python.org/downloads/) and [Node.js 24](https://nodejs.org/), the
versions the Dockerfile and CI use.

1. Start the backend in one terminal:

   ```
   cd backend
   python -m venv .venv
   .venv\Scripts\activate          (Windows)
   source .venv/bin/activate       (Mac)
   pip install --require-hashes -r requirements-dev.txt
   uvicorn app.main:app --reload --port 8000
   ```

   The `python -m venv` and `pip install` lines are only needed the first time.

2. Start the frontend in a second terminal:

   ```
   cd frontend
   npm install
   npm run dev
   ```

   The `npm install` line is only needed the first time.

3. Open http://localhost:5173. Do not open port 8000 in your browser.
4. Press `Ctrl+C` in each terminal to stop.

Frontend edits appear right away, and the backend restarts itself when its code changes. After
changing `.env`, restart the backend yourself.

### If something else is using a port

Port 8000 must be free for the two terminals way, and port 8080 for Docker. If you see
`{"detail":"Not Found"}` or a different app, run `docker ps` to see what else is running, then stop
it with `docker stop NAME`.

## Your own .env

- **Airtable token.** Each developer makes their own token for their own `.env`, the same way as
  in the README (step 3): only `data.records:read` and `data.records:write`, and only the base you
  work on. A token belongs to the person who made it and has that person's access. Do not pass
  tokens around. `.env` is never saved to GitHub, so teammates create their own copy. Staff using
  the app never need a token or an Airtable seat.
- **Use a copy of the base** (Airtable: base name menu > **Duplicate base**) for development, not
  NMU's real one.
- **Base ID.** The part of the base's address starting with `app`, stopping before the next `/`.
  If you include the `tbl...` part after it, the app cannot connect.

## Testing without Google

Google sign in needs a Google OAuth client. Until you have one, you can test locally with just
Airtable:

1. In `.env`, set `DEV_LOGIN_EMAIL` to an email from the Airtable Users table. That person must be
   Active.
2. Restart the app.
3. Click **Sign in with Google**. It skips Google and signs you in as that person.

To test as someone else, change the email and restart the app, then sign out and back in. Setting
`DEV_ALLOW_VIEW_SWITCH=true` also lets you flip between admin and staff views.

This only works on localhost. The app refuses to start if `DEV_LOGIN_EMAIL` is set in production,
so never add it to Railway. With `DEV_LOGIN_EMAIL`, signing in again for sensitive actions (below)
is instant.

## Real Google sign in on your computer

NMU's production Google project must have **no** `http://` links on any client, or Google will not
publish the app (README, step 7). So for real Google sign in on a laptop, make a **separate Google
Cloud project for development**, left in **Testing**, with yourself as a test user and a Web
application client with these redirect URIs:

- `http://localhost:8000/auth/callback` for the two-terminal setup
- `http://localhost:8080/auth/callback` for Docker

Put that project's client ID and secret in your `.env`. When the backend starts, it prints the
redirect URI it uses, for example `Google sign in redirect URI: http://localhost:8000/auth/callback`.
That exact address must be on the client. In developer mode, admins can also see it on **Users and
roles > System**.

Always open `http://localhost:5173` (or `:8080`), never `127.0.0.1`. A sign in that starts on one
and finishes on the other fails with `mismatching_state`, and changes are refused by the Origin
check (below).

## BOOTSTRAP_ADMIN_EMAILS

NMU's deployment does not use this; the README has the first admin added straight to the Users
table instead. It is still in the code:

- `BOOTSTRAP_ADMIN_EMAILS` (comma separated) makes sure a first admin can get in: if one of those
  emails has no row in the Users table, signing in creates an Active Admin row for it. An existing
  row is never changed.
- **Remove it once that admin has signed in.** The app logs `bootstrap_admins_still_set` at every
  start while it is set and an Active Admin exists (findings F33).
- Production refuses to start if a `BOOTSTRAP_ADMIN_EMAILS` address is outside
  `ALLOWED_EMAIL_DOMAIN`.
- Leave it off the reminder service.

## ALLOWED_EMAIL_DOMAIN

NMU leaves it blank: any Google account can try to sign in, and the Airtable Users table decides
who gets in. Partners use their own Google accounts, so a domain would lock them out. If it is ever
set (for example `nomoreunder.org`), only accounts that NMU's Google Workspace manages can sign in:
the email must end in that domain **and** Google must say the account belongs to that Workspace
(its `hd` claim), so a personal Google account made with a work address is refused (findings F32).

## The view switch and developer mode

For demos, `DEV_ALLOW_VIEW_SWITCH=true` lets **anyone** signed in use admin view, with real admin
permissions. It also shows the **What each level can do** table and the **System** box on **Users
and roles**, which are hidden otherwise. It must be `false` in production (the app refuses to start
otherwise).

**Send me a test email.** Run the app on your computer with `DEV_ALLOW_VIEW_SWITCH=true`, go to
**Users and roles**, then **System**, then **Send me a test email**. It runs against whatever
values are in your `.env`, so to check production's Gmail settings, put them there first.

## Demo data

On a test base only, `python -m jobs.seed_demo --yes-this-is-a-test-base` (from `backend`) adds demo
people, sites, templates and programs, all with `@example.org` emails. It refuses to run in
production, and refuses to run twice.

## Trying the reminder job

From `backend`, `python -m jobs.send_reminders --dry-run --date 2026-11-09` prints every email that
would go out that day. `--only weekly`, `--only auto` or `--only custom` limits it to one kind. The
job writes a Reminders row for every email it sends, fails or skips, so running it twice never
sends anything twice. It exits with an error if any email failed.

## API routes without buttons

The API has a stricter **remove access** (`DELETE /api/users/{id}`), which sets Status to Inactive
but is refused while the person still has open tasks, and `POST /api/tasks/reassign` to move chosen
open tasks to one active person. These came from the user management prototype and have no buttons
in the app yet.

## Tests

From `backend`, with `.venv` activated: `python -m pytest`. This runs every backend test, the
access matrix (`tests/test_access_matrix.py`, every route for every role) and `ruff check .` (the
lint and security rules in `backend/ruff.toml`).

From `frontend`: `npm run build` (type check and build) and `npm run test:e2e` (the browser test,
below).

**Browser test.** `cd frontend && npm run test:e2e` builds the app and opens every page in Chromium
as an admin, a staff member and a partner, with the policy enforced, including the Nudge and Delete
task dialogs, the My Tasks filters and the "sign in again" dialog. It fails on any CSP violation,
console error, uncaught error or failed request, and checks the self-hosted fonts load. It uses the
fake Airtable from the backend tests (`backend/tests/e2e_server.py`), so it never touches real
data. The first time, run `npx playwright install chromium`. Run it after any frontend change that
loads something new.

CI runs all of these plus dependency, secret and code scans on every push and pull request
(`.github/workflows/ci.yml`, described in the README).

## Security internals

The README has a short summary; `docs/security/` has the full story, finding by finding.

### Production mode and the session cookie

An `https` `APP_URL` always runs in production mode, even if `ENV` is missing, so the secret check
and the Secure cookie cannot be turned off by accident.

In production the session cookie is called `__Host-nmu_session`: browsers only accept that name on
a Secure cookie with `Path=/` and no Domain, so no other site on a shared domain such as
`up.railway.app` can set or replace it. On localhost it stays `nmu_session`. **The first deploy
with this change signs everyone out once**; the old `nmu_session` cookie is deleted the next time a
browser sends it.

The cookie is signed with HMAC-SHA256 (findings F45). **The first deploy with SHA-256 signing also
signs everyone out once**, just like changing `SESSION_SECRET`: a cookie signed the old SHA-1 way
counts as signed out, the person signs in again with Google, and the log shows one
`session_old_signature` event per browser.

In production the interactive API docs (`/docs`, `/redoc`, `/openapi.json`) are turned off; they
stay on for local development.

**Sessions** end after `SESSION_IDLE_HOURS` (default 24) without use, and 7 days after sign in
however active they are. **Sign out** is a POST from the sidebar button. An old `/auth/logout` link
only goes to the home page, so no other website can sign people out.

### Signing in again for sensitive actions (findings F44)

Adding, changing, removing or erasing a person, signing someone out everywhere, adding or changing
a role, and every CSV export need a Google sign-in from the last `REAUTH_MAX_AGE_MINUTES` (default
15). If the sign-in is older, the app shows "For your security, please sign in again to do this";
the button goes to Google, which asks for the password again, and comes back to the same page.
Nothing changes until then. It uses the same `/auth/callback`, so the Google OAuth client needs no
new redirect URI.

### Security headers

Every response carries `nosniff`, `X-Frame-Options: DENY`, a Referrer-Policy, a Permissions-Policy,
`Cross-Origin-Opener-Policy: same-origin` (other sites' windows cannot reach into ours),
`Cross-Origin-Resource-Policy: same-origin` (other sites cannot load our answers or files into
their pages) and `X-Permitted-Cross-Domain-Policies: none`. The Dockerfile starts uvicorn with
`--no-server-header`, so answers do not name the web server or its version (Railway's own proxy
may still add a `server: railway-edge` header, which says nothing about the app). Production also
sends `Strict-Transport-Security: max-age=31536000; includeSubDomains`, so browsers only ever use
https. API and sign-in answers carry `Cache-Control: no-store`, so browsers and proxies keep no
copy of people's data (`/api/health` and `/api/public/*` are the exceptions). The headers are on
every answer, errors included.

### Content-Security-Policy

Controlled by `CSP_MODE`:

- `enforce` (the default) makes browsers block anything outside the policy.
- `report-only` sends it as `Content-Security-Policy-Report-Only`, so browsers only report what it
  would block. Use it briefly to try a policy change on the live site, then go back to `enforce`.
- `off` sends nothing.

The policy allows only the app's own scripts, styles, fonts and images (plus `data:` images for the
drop-down arrow), no inline scripts or styles and no `eval`, nothing from any other site, and forms
that post to the app itself or to Google sign-in. Production adds `upgrade-insecure-requests`.
Fonts (Bricolage Grotesque and Figtree) are self-hosted in `/fonts` under the SIL Open Font License
1.1, whose text ships next to them, so pages never contact Google Fonts. If the app ever has to load
something from another site, add that site to `CSP_DIRECTIVES` in `backend/app/security.py` and
update `backend/tests/test_csp_policy.py`, which fails on any change to the policy.

**CSP reports.** The policy tells browsers to report anything it blocks (or, in report-only mode,
would block) to `POST /api/security/csp-report`. Each report becomes one Railway log line such as
`CSP violation: directive=script-src-elem blocked=https://evil.example page=/tasks/recT2`: the
rule, only the site or kind of thing blocked, and only the page path. Nothing else from the report
is kept, so no names, emails, query strings or code samples reach the log. The endpoint accepts
both report formats browsers use, takes up to 64 KB and 20 reports per request, and is limited to
30 requests a minute per address. It is the one change route without the Origin check below,
because browsers send reports on their own and it changes nothing.

### Changes must come from this site (CSRF)

POST, PUT, PATCH and DELETE on `/api` and `/auth` are refused with a 403 unless the browser's
`Origin` header (or `Referer`, if there is no `Origin`) is `APP_URL` or `FRONTEND_URL`. Browsers
always send one of these, so this only stops other websites and scripts that send neither. In local
development, open the app at the exact `FRONTEND_URL` (`http://localhost:5173`, not `127.0.0.1`),
or changes are refused.

### Errors, request sizes and logs

Every response has an `X-Request-ID` header. If something crashes, the person sees "Something went
wrong" and that ID, never a stack trace, and the Railway log has the full error under the same ID.
Ask for the ID when someone reports a problem.

Request bodies are capped at 6 MB on the two file upload routes and 2 MB everywhere else. Bigger
requests get a 413 before anything reads them. The access log replaces calendar feed tokens and
Google sign-in codes with `[redacted]`. Dry-run and reminder-job logs show addresses shortened, such
as `m***@example.org`.

In production the app writes one JSON object per log line, each with the request's ID, and marks
security events (refused sign ins, 403s, rate limits, revoked sessions, CSP reports, admin actions)
with an `event` field. `docs/security/monitoring.md` lists every event, what it means and which
alerts to set up in Railway. Locally the lines stay plain text.

### Rate limits

Per person when signed in, otherwise per internet address. They keep any one script from pushing
Airtable past its 5-requests-a-second limit. Going over gets a 429 with a `Retry-After` header:

| What | Limit |
|---|---|
| Sign in (`/auth/login`, `/auth/callback`, `/auth/reauth`) | 10 a minute per address |
| File uploads | 20 an hour per person |
| Nudges (`POST /api/tasks/{id}/nudge`) | 20 an hour per admin. Each person gets at most one nudge per task a day and 3 nudges a day in total, from all admins (these two are read from the Reminders table, so they survive a restart) |
| Any other change (POST, PUT, PATCH, DELETE under `/api/`) | 60 a minute per person |
| Calendar feeds and `/api/public/*` | 60 a minute per address |
| CSP reports (`POST /api/security/csp-report`) | 30 a minute per address |

The counts live in memory, which is right for one Railway instance. If the app is ever scaled to
several instances, each counts separately, and the lock that stops two nudges from sending at once
(`reminders.NUDGE_LOCK`) would also need to become a shared one.

### Security alert emails (findings F46)

`backend/app/alerts.py` emails `SECURITY_ALERT_EMAIL` (or `CONTACT_EMAIL` if that is blank; with
both blank, alerts are off) when something looks wrong:

| Alert | Sent when (settings and defaults) |
|---|---|
| An admin action was not recorded (`audit_write_failed`) | Any one |
| Unexpected errors (`unexpected_error`) | `ALERT_UNEXPECTED_ERRORS`, 5 in the window |
| Sign-in failures (`sign_in_denied`) | `ALERT_SIGN_IN_FAILURES`, 10 in the window |
| Access denied (`access_denied`, 403) | `ALERT_ACCESS_DENIED_PER_PERSON`, 20 from one person or address in the window |
| Rate limit hits (`rate_limited`, 429) | `ALERT_RATE_LIMITED`, 50 in the window |

The window is `ALERT_WINDOW_MINUTES` (5). Each kind sends at most one email every
`ALERT_REPEAT_MINUTES` (60), and the next one says how many more happened since. The email has the
count, the times, request IDs and record IDs, and links to `docs/security/monitoring.md` and
`incident-response.md`: never emails, names, notes, cookies or tokens. It is sent in the background
with the Gmail settings, so it never slows down a request; if Gmail fails, the log shows
`alert_send_failed`. While `REMINDERS_DRY_RUN=true` alerts are only written to the log. Like the
rate limits, the counts live in memory: one Railway instance is fine, but several instances would
each count separately (they sit behind `AlertStore` so they can move to a shared store), and a
restart forgets them.

### Hosts and proxy

The app only answers to the host names in `APP_URL`, `FRONTEND_URL` and `ALLOWED_HOSTS`, plus
Railway's health check (`healthcheck.railway.app`), and `localhost` outside production. Anything
else gets a 400. If you add a custom domain, update `APP_URL` and `FRONTEND_URL` to it (or add it to
`ALLOWED_HOSTS`), or requests to the new domain are refused. The Dockerfile runs uvicorn with
`--proxy-headers --forwarded-allow-ips` set from `FORWARDED_ALLOW_IPS` (`*` if unset), so the app
sees each visitor's real address and https through Railway's proxy.

### Uploads and notes

**Uploads** must match their extension: a file named `.pdf` has to start like a PDF, a `.png` like
a PNG, and so on. Text and CSV files must not contain binary data.

**Notes:** only a note's author or an admin can switch an Internal note to Shared with partners.

### The Airtable token's scopes

The app's token has only `data.records:read` and `data.records:write`. Without the schema scopes, a
leaked token cannot add, rename or delete fields or tables (findings F37). In production the app
checks at startup and logs an `airtable_token_too_broad` warning if its token can read the base's
structure.
