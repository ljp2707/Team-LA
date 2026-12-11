# NMU Programs

NMU Programs is where No More Under plans and tracks every new swim program site. An admin picks a template and a Day 1, and the app creates every task with a due date and an owner, so staff only need to look at their own list.

Airtable holds all the data. Staff never need Airtable seats, because only this app's server talks to Airtable.

## Running the app

There are two ways to run the app on your computer. Use one at a time.

| Way | Use it when | Open this address |
|---|---|---|
| Docker | You just want to run or try the app | http://localhost:8080 |
| Two terminals | You are changing the code and want to see edits right away | http://localhost:5173 |

Both need a `.env` file first. Copy `.env.example` to a new file named `.env` in the top folder, then fill it in using the sections below. Never commit this file.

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

You need [Python 3.12](https://www.python.org/downloads/) and [Node.js 22](https://nodejs.org/).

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

Frontend edits appear right away, and the backend restarts itself when its code changes. After changing `.env`, restart the backend yourself.

### If something else is using a port

Port 8000 must be free for the two terminals way, and port 8080 for Docker. If you see `{"detail":"Not Found"}` or a different app, run `docker ps` to see what else is running, then stop it with `docker stop NAME`.

### Running the tests

From the `backend` folder, with `.venv` activated, run `pytest`.

## Testing without Google

Google sign in needs a Google OAuth client. Until you have one, you can test locally with just Airtable:

1. In `.env`, set `DEV_LOGIN_EMAIL` to an email from the Airtable Users table. That person must be Active.
2. Restart the app.
3. Click **Sign in with Google**. It skips Google and signs you in as that person.

To test as someone else, change the email and restart the app, then sign out and back in. Setting `DEV_ALLOW_VIEW_SWITCH=true` also lets you flip between admin and staff views.

This only works on localhost. The app refuses to start if `DEV_LOGIN_EMAIL` is set in production, so never add it to Railway.

## Create the Airtable token

1. Go to https://airtable.com/create/tokens and choose **Create token**.
2. Add only two scopes: `data.records:read` and `data.records:write`. That is all the app needs. Without the schema scopes, a leaked token cannot add, rename or delete fields or tables (findings F37). In production the app checks at startup and logs an `airtable_token_too_broad` warning if its token can read the base's structure.
3. Under **Access**, add the NMU base.
4. Copy the token into `AIRTABLE_TOKEN`.

A token belongs to the person who made it and has that person's access, so:

- Each developer should make their own token for their own `.env`. Do not pass tokens around. `.env` is never saved to GitHub, so teammates need to create their own copy.
- The live app needs one token, set in Railway. Make it from an NMU-owned account, not a person's or a student's, because it stops working if that person loses access to the base.
- Staff using the app never need a token or an Airtable seat.

To find the base ID, open the base in your browser. The address looks like `airtable.com/appXXXXXXXXXXXXXX/...`. The part starting with `app` goes in `AIRTABLE_BASE_ID`. Copy only that part, and stop before the next `/`. If you include the `tbl...` part after it, the app cannot connect.

## Create the Google sign in client

Google now calls this part of the console **Google Auth Platform**.

1. Sign in to https://console.cloud.google.com with the Google account that will own the app (for now avanthi.arun@gmail.com, and an NMU-owned account at handoff). Create a project named **NMU Launches**.
2. Open **Google Auth Platform**, then **Branding**. Set the app name to **NMU Launches** and choose a support email. Leave the logo empty, because a logo triggers brand verification. Once the app is deployed, also fill in **Application home page** (`https://YOUR-APP-DOMAIN/`), **Application privacy policy link** (`https://YOUR-APP-DOMAIN/privacy`) and **Application terms of service link** (`https://YOUR-APP-DOMAIN/terms`). Google expects these for an app that is In production.
3. **Audience:** choose **External**.
4. **Data Access:** add the `openid`, `.../auth/userinfo.email` and `.../auth/userinfo.profile` scopes.
5. **Clients**, then **Create client**, then **Web application**. Under **Authorized redirect URIs**, add these, matching exactly with no trailing slash except on the last one:
   - `http://localhost:8000/auth/callback` for the two-terminal setup
   - `http://localhost:8080/auth/callback` for Docker
   - `https://YOUR-RAILWAY-DOMAIN/auth/callback` for production
   - `http://localhost:8765/` for the one-time Gmail authorization in **Set up email**, where the trailing slash is required
6. Copy the client ID and the secret right away, because the secret is only shown in full once. Put them in `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`.
7. **Audience**, then **Publish app**, to set the status to **In production**. Sign in only uses basic scopes, so no verification is needed. In Testing mode only listed test users can sign in. Publishing also stops the Gmail refresh token from expiring every 7 days.
8. Leave `ALLOWED_EMAIL_DOMAIN` blank. Any Google account can try to sign in, and the Airtable Users table decides who gets in. Partners use their own Google accounts, so a domain would lock them out. If you ever do set it (for example `nomoreunder.org`), only accounts that NMU's Google Workspace manages can sign in: the email must end in that domain **and** Google must say the account belongs to that Workspace (its `hd` claim), so a personal Google account made with a work address is refused (findings F32).

When the backend starts, it prints the redirect URI it uses, for example `Google sign in redirect URI: http://localhost:8000/auth/callback`. That exact address must be on the client. In developer mode, admins can also see it on **Users and roles > System**.

`BOOTSTRAP_ADMIN_EMAILS` makes sure the first admin can get in: if one of those emails has no row in the Users table, signing in creates an Active Admin row for it. An existing row is never changed.

| What you see | Fix |
|---|---|
| `Error 400: redirect_uri_mismatch` | The URI the server logged on startup is not on the client. Add it exactly. Changes can take a few minutes to apply. |
| `Error 401: invalid_client` | The client ID or secret is wrong or still the placeholder. |
| `Access blocked: app has not completed verification` or `access_denied` | The app is still in Testing. Publish it, or add the person as a test user. |
| `mismatching_state` / sent back to Not Authorized with `reason=google` | The sign in started on `127.0.0.1` and finished on `localhost`, or the other way round. Always open `http://localhost:5173` (or `:8080`). |
| "You do not have access yet" | That Google email has no Active row in Users. Add the row, or sign in with the right account. |

## Set up email

All email (reminders, the weekly digest, assignment and welcome emails) goes through the Gmail API. Railway blocks outbound SMTP below its Pro plan, and the Gmail API works over HTTPS on any plan.

1. In the same Google Cloud project, open **APIs and Services**, then **Library**, then **Gmail API**, and click **Enable**.
2. Make sure `http://localhost:8765/` is on the OAuth client's redirect URIs, and that the app is **In production** (Audience page).
3. On your computer, with `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in `.env`, run `python -m jobs.authorize_gmail` from `backend`. Sign in as the account that should send the emails (for now avanthi.arun@gmail.com, and later an NMU-owned account), then click through the unverified-app screen (**Advanced**, then **Go to NMU Launches**). This screen appears once, only for the sender, because `gmail.send` is a sensitive scope. Staff signing in never see it.
4. Put the printed token in `GMAIL_REFRESH_TOKEN`, set `GMAIL_SENDER` to that same address, and set `REMINDERS_DRY_RUN=false`.
5. Run the app on your computer in developer mode (`DEV_ALLOW_VIEW_SWITCH=true`), go to **Users and roles**, then **System**, then **Send me a test email**. The System box only shows in developer mode, never in production.
6. When the app is deployed later, set these variables on the Railway web service. The cron service needs only some of them, with its own `SESSION_SECRET` (see **The reminder cron service** below).
7. To change the sender later, run step 3 again with the new account and replace both variables.
8. The refresh token stops working if the sender changes their Google password, revokes access, or does not use it for 6 months. The daily job uses it, so the last case should not happen.

**Trying the reminder job.** From `backend`, `python -m jobs.send_reminders --dry-run --date 2026-11-09` prints every email that would go out that day. `--only weekly`, `--only auto` or `--only custom` limits it to one kind. The job writes a Reminders row for every email it sends, fails or skips, so running it twice never sends anything twice. It exits with an error if any email failed.

**Decision for NMU: overdue follow-up.** The midterm left open what happens after a task goes overdue. For now, overdue tasks are listed first in the Monday weekly digest, and there is no separate overdue email. This is the `OVERDUE_FOLLOW_UP` constant in `backend/app/services/reminders.py`.

## Updating the Airtable base

The app needs some fields and tables the original base did not have: the Links, Reminders, Template Versions and Audit Log tables, and fields such as Due Date Override and One-off on tasks, Program Name and Duration on sessions, and Session Version on Users (it lets the app sign someone out on every device; findings F30). A script adds them. It only adds; it never changes or deletes existing fields or rows.

This script, and `jobs.dump_schema`, need a **separate, short-lived token**, never the app's own (findings F37):

1. At https://airtable.com/create/tokens, create a token named something like "NMU migration, delete after use" with `schema.bases:read` and `schema.bases:write` (add `data.records:read` too), and only the NMU base under **Access**.
2. Put it in `AIRTABLE_MIGRATION_TOKEN` in your own `.env` on your computer. Never on Railway: production refuses to start if it is set there. The scripts refuse to run without it, and refuse the app's own `AIRTABLE_TOKEN` even if it has the scopes.
3. From `backend`, run `python -m jobs.migrate_airtable` to see what it would add. Nothing changes yet.
4. Run `python -m jobs.migrate_airtable --apply` to add them. Running it again prints "Nothing to add".
5. `python -m jobs.dump_schema` rewrites `docs/airtable-schema.md` from the live base, so you can check the result.
6. **Delete the migration token** in Airtable and remove it from `.env`.

On a test base only, `python -m jobs.seed_demo --yes-this-is-a-test-base` adds demo people, sites, templates and programs, all with `@example.org` emails. It refuses to run in production, and refuses to run twice.

`docs/data-model.md` explains every table and field the app uses.

## Checks before a commit

From `backend`: `python -m pytest` (includes the access matrix and `ruff check .`, the lint and security rules in `backend/ruff.toml`). From `frontend`: `npm run build` (type check and build) and `npm run test:e2e` (every page in a real browser under the enforced CSP). CI runs all of these plus dependency, secret and code scans on every push and pull request (`.github/workflows/ci.yml`).

## Updating dependencies

Every dependency is pinned to an exact version, and the Python ones to exact file hashes too, so a build always installs exactly what was tested and a tampered package fails the install (findings F39).

- **Python.** Edit the exact version in `backend/requirements.in` (what the app needs to run) or `backend/requirements-dev.in` (tests and tools). Then, from `backend`, regenerate both locks with [uv](https://docs.astral.sh/uv/):

  ```
  uv pip compile requirements.in --universal --generate-hashes --python-version 3.12 --no-header -o requirements.txt
  uv pip compile requirements-dev.in --universal --generate-hashes --python-version 3.12 --no-header -o requirements-dev.txt
  pip install --require-hashes -r requirements-dev.txt
  ```

  `--universal` makes one lock that works on Windows, Mac and Linux. Never edit the `.txt` files by hand. The Docker image installs only `requirements.txt`, so test tools never reach the server.
- **Frontend.** `npm install some-package@1.2.3` saves the exact version (`frontend/.npmrc` has `save-exact=true`). Commit `package.json` and `package-lock.json` together; the Docker build and CI use `npm ci`, which installs exactly the lock file.
- Dependabot opens a pull request when an update is out (`.github/dependabot.yml`). CI must pass before merging.
- **Python pull requests from Dependabot.** `.github/dependabot.yml` leaves Python out, but GitHub's **Dependabot security updates** setting still opens a pull request when a locked Python package has a known vulnerability (for example #12, filelock). Do not merge it: Dependabot rewrites the lock without the per-platform markers (it drops colorama and the cffi marker), so it no longer installs on Windows. Instead:
  1. On a new branch, make the same update with uv: `uv pip compile requirements-dev.in --universal --generate-hashes --python-version 3.12 --no-header -o requirements-dev.txt --upgrade-package name==version` (or `requirements.in` and `requirements.txt` for a package the app runs). Check that the diff only changes that package's version and hashes.
  2. Run `pip-audit` on both locks, the backend tests and the access matrix, then open a pull request.
  3. Close Dependabot's pull request with a comment linking to yours (for example #13).

## How the app reads Airtable

Airtable answers at most 5 requests a second per base and sends 100 rows per request, so loading every table straight from Airtable takes several seconds. To keep pages quick, the server keeps a copy of each table in memory. All of this is in `backend/app/airtable/client.py`.

- **On start,** the server fetches every table in the background, so the first sign in does not wait.
- **A copy under 30 seconds old** is used as is.
- **A copy between 30 seconds and 5 minutes old** is shown straight away, and a fresh one is fetched in the background for the next page. After 5 minutes with nobody using the app, the next page waits for Airtable (a few seconds).
- **Only one download of a table runs at a time.** Other requests for it wait for that one.
- **Every request to Airtable waits its turn,** at most 4 a second, so the base is never locked out for going over the limit.

**Edits made in the app show right away.** After a write, the rows Airtable sends back go straight into that table's copy, and the tables that were changed are fetched again in the background a second later.

**Edits made directly in Airtable** show within about 30 seconds. Sometimes the first page after that still shows the old copy, and the page after it shows the change.

**Fields that come from another table.** Some fields are filled in by Airtable from a different table. For example, a task's due date follows its program's Day 1, and a site's name includes its region. So when one table is edited, the app also throws away its copy of any table that takes fields from it. `DEPENDS_ON_WRITES_TO` in `client.py` lists these, for example "after editing Session, fetch Work again". If you make the app read a new formula, lookup or linked field that comes from another table, add that pair to the list. Otherwise that field can show its old value for about a second after an edit, until the background refresh catches up.

## Adding and removing people

Admins add people on **Users and roles > Add a person**. The new person gets a welcome email and can then click **Sign in with Google**, with no password to set. **Edit > Deactivate** stops someone signing in. Before deactivating someone, use **Hand off tasks** to move their open tasks to someone else.

The API also has a stricter **remove access** (`DELETE /api/users/{id}`), which sets Status to Inactive but is refused while the person still has open tasks, and `POST /api/tasks/reassign` to move chosen open tasks to one active person. These came from the user management prototype and have no buttons in the app yet.

You can also do this straight in the Airtable **Users** table: a row with their Google email as Email Address, First Name, Last Name, Status **Active** and an Access Level lets them in, and Status **Inactive** keeps them out. Changes apply within about 30 seconds (see **How the app reads Airtable**).

## Deploy on Railway

Once this is set up, every push to the `main` branch on GitHub updates the live site automatically, usually within a few minutes. Changes on your own computer do not go live until they are pushed.

The live site needs real Google sign in, because the test login only works on your own computer. Nobody can sign in there until `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` are set.

**The web app**

1. In Railway, choose **New Project > Deploy from GitHub repo** and pick this repo. Railway reads `railway.json` and builds the `Dockerfile`.
2. Under **Variables**, add everything from `.env.example`, with these production values:
   - `ENV=production`
   - `SESSION_SECRET`: a new random string of at least 32 characters. The app will not start without one. You can make one with `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
   - `DEV_ALLOW_VIEW_SWITCH=false`. The app refuses to start with it `true` in production.
   - `DEV_LOGIN_EMAIL`: leave this out or blank

   An `https` `APP_URL` always runs in production mode, even if `ENV` is missing, so the secret check and the Secure cookie cannot be turned off by accident. In production the session cookie is called `__Host-nmu_session`: browsers only accept that name on a Secure cookie with `Path=/` and no Domain, so no other site on a shared domain such as `up.railway.app` can set or replace it. On localhost it stays `nmu_session`. **The first deploy with this change signs everyone out once**; the old `nmu_session` cookie is deleted the next time a browser sends it. The cookie is signed with HMAC-SHA256 (findings F45). **The first deploy with SHA-256 signing also signs everyone out once**, just like changing `SESSION_SECRET`: a cookie signed the old SHA-1 way counts as signed out, the person signs in again with Google, and the log shows one `session_old_signature` event per browser. In production the interactive API docs (`/docs`, `/redoc`, `/openapi.json`) are turned off; they stay on for local development.

   **Security headers and limits.** Every response carries `nosniff`, `X-Frame-Options: DENY`, a Referrer-Policy, a Permissions-Policy, `Cross-Origin-Opener-Policy: same-origin` (other sites' windows cannot reach into ours), `Cross-Origin-Resource-Policy: same-origin` (other sites cannot load our answers or files into their pages) and `X-Permitted-Cross-Domain-Policies: none`. The Dockerfile starts uvicorn with `--no-server-header`, so answers do not name the web server or its version (Railway's own proxy may still add a `server: railway-edge` header, which says nothing about the app). Production also sends `Strict-Transport-Security: max-age=31536000; includeSubDomains`, so browsers only ever use https. API and sign-in answers carry `Cache-Control: no-store`, so browsers and proxies keep no copy of people's data (`/api/health` and `/api/public/*` are the exceptions). The headers are on every answer, errors included. A Content-Security-Policy is controlled by `CSP_MODE`:
   - `enforce` (the default) makes browsers block anything outside the policy.
   - `report-only` sends it as `Content-Security-Policy-Report-Only`, so browsers only report what it would block. Use it briefly to try a policy change on the live site, then go back to `enforce`.
   - `off` sends nothing.

   The policy allows only the app's own scripts, styles, fonts and images (plus `data:` images for the drop-down arrow), no inline scripts or styles and no `eval`, nothing from any other site, and forms that post to the app itself or to Google sign-in. Production adds `upgrade-insecure-requests`. Fonts (Bricolage Grotesque and Figtree) are self-hosted in `/fonts` under the SIL Open Font License 1.1, whose text ships next to them, so pages never contact Google Fonts. If the app ever has to load something from another site, add that site to `CSP_DIRECTIVES` in `backend/app/security.py` and update `backend/tests/test_csp_policy.py`, which fails on any change to the policy.

   **CSP reports.** The policy tells browsers to report anything it blocks (or, in report-only mode, would block) to `POST /api/security/csp-report`. Each report becomes one Railway log line such as `CSP violation: directive=script-src-elem blocked=https://evil.example page=/tasks/recT2`: the rule, only the site or kind of thing blocked, and only the page path. Nothing else from the report is kept, so no names, emails, query strings or code samples reach the log. The endpoint accepts both report formats browsers use, takes up to 64 KB and 20 reports per request, and is limited to 30 requests a minute per address. It is the one change route without the Origin check below, because browsers send reports on their own and it changes nothing.

   **Browser test.** `cd frontend && npm run test:e2e` builds the app and opens every page in Chromium as an admin, a staff member and a partner, with the policy enforced, including the Nudge and Delete task dialogs and the My Tasks filters. It fails on any CSP violation, console error, uncaught error or failed request, and checks the self-hosted fonts load. It uses the fake Airtable from the backend tests (`backend/tests/e2e_server.py`), so it never touches real data. The first time, run `npx playwright install chromium`. Run it after any frontend change that loads something new.

   **Changes must come from this site (CSRF).** POST, PUT, PATCH and DELETE on `/api` and `/auth` are refused with a 403 unless the browser's `Origin` header (or `Referer`, if there is no `Origin`) is `APP_URL` or `FRONTEND_URL`. Browsers always send one of these, so this only stops other websites and scripts that send neither. In local development, open the app at the exact `FRONTEND_URL` (`http://localhost:5173`, not `127.0.0.1`), or changes are refused.

   **Errors.** Every response has an `X-Request-ID` header. If something crashes, the person sees "Something went wrong" and that ID, never a stack trace, and the Railway log has the full error under the same ID. Ask for the ID when someone reports a problem.

   Request bodies are capped at 6 MB on the two file upload routes and 2 MB everywhere else. Bigger requests get a 413 before anything reads them. The access log replaces calendar feed tokens and Google sign-in codes with `[redacted]`. Dry-run and reminder-job logs show addresses shortened, such as `m***@example.org`.

   **Rate limits** (per person when signed in, otherwise per internet address) keep any one script from pushing Airtable past its 5-requests-a-second limit. Going over gets a 429 with a `Retry-After` header:

   | What | Limit |
   |---|---|
   | Sign in (`/auth/login`, `/auth/callback`) | 10 a minute per address |
   | File uploads | 20 an hour per person |
   | Nudges (`POST /api/tasks/{id}/nudge`) | 20 an hour per admin. Each person gets at most one nudge per task a day and 3 nudges a day in total, from all admins (these two are read from the Reminders table, so they survive a restart) |
   | Any other change (POST, PUT, PATCH, DELETE under `/api/`) | 60 a minute per person |
   | Calendar feeds and `/api/public/*` | 60 a minute per address |
   | CSP reports (`POST /api/security/csp-report`) | 30 a minute per address |

   The counts live in memory, which is right for one Railway instance. If the app is ever scaled to several instances, each counts separately, and the lock that stops two nudges from sending at once (`reminders.NUDGE_LOCK`) would also need to become a shared one.

   **Hosts and proxy.** The app only answers to the host names in `APP_URL`, `FRONTEND_URL` and `ALLOWED_HOSTS`, plus Railway's health check (`healthcheck.railway.app`), and `localhost` outside production. Anything else gets a 400. **If you add a custom domain, update `APP_URL` and `FRONTEND_URL` to it** (or add it to `ALLOWED_HOSTS`), or requests to the new domain are refused. The Dockerfile runs uvicorn with `--proxy-headers --forwarded-allow-ips` set from `FORWARDED_ALLOW_IPS` (`*` if unset), so the app sees each visitor's real address and https through Railway's proxy.

   **Sessions** end after `SESSION_IDLE_HOURS` (default 24) without use, and 7 days after sign in however active they are. **Sign out** is a POST from the sidebar button. An old `/auth/logout` link only goes to the home page, so no other website can sign people out.

   **Security alert emails** (findings F46, `backend/app/alerts.py`). The app emails `SECURITY_ALERT_EMAIL` (or `CONTACT_EMAIL` if that is blank; with both blank, alerts are off) when something looks wrong:

   | Alert | Sent when (settings and defaults) |
   |---|---|
   | An admin action was not recorded (`audit_write_failed`) | Any one |
   | Unexpected errors (`unexpected_error`) | `ALERT_UNEXPECTED_ERRORS`, 5 in the window |
   | Sign-in failures (`sign_in_denied`) | `ALERT_SIGN_IN_FAILURES`, 10 in the window |
   | Access denied (`access_denied`, 403) | `ALERT_ACCESS_DENIED_PER_PERSON`, 20 from one person or address in the window |
   | Rate limit hits (`rate_limited`, 429) | `ALERT_RATE_LIMITED`, 50 in the window |

   The window is `ALERT_WINDOW_MINUTES` (5). Each kind sends at most one email every `ALERT_REPEAT_MINUTES` (60), and the next one says how many more happened since. The email has the count, the times, request IDs and record IDs, and links to `docs/security/monitoring.md` and `incident-response.md`: never emails, names, notes, cookies or tokens. It is sent in the background with the Gmail settings, so it never slows down a request; if Gmail fails, the log shows `alert_send_failed`. While `REMINDERS_DRY_RUN=true` alerts are only written to the log. Like the rate limits, the counts live in memory: one Railway instance is fine, but several instances would each count separately (they sit behind `AlertStore` so they can move to a shared store), and a restart forgets them.

   **Signing in again for sensitive actions** (findings F44). Adding, changing, removing or erasing a person, signing someone out everywhere, adding or changing a role, and every CSV export need a Google sign-in from the last `REAUTH_MAX_AGE_MINUTES` (default 15). If the sign-in is older, the app shows "For your security, please sign in again to do this"; the button goes to Google, which asks for the password again, and comes back to the same page. Nothing changes until then. It uses the same `/auth/callback`, so the Google OAuth client needs no new redirect URI. With `DEV_LOGIN_EMAIL` on a laptop, signing in again is instant.

   **Uploads** must match their extension: a file named `.pdf` has to start like a PDF, a `.png` like a PNG, and so on. Text and CSV files must not contain binary data.

   **Notes:** only a note's author or an admin can switch an Internal note to Shared with partners.
   - `BOOTSTRAP_ADMIN_EMAILS`: the first admin's Google email. **Remove it once that admin has signed in**; the app logs a warning at every start while it is set and an Active Admin exists.
   - `CONTACT_EMAIL` and `ORG_ADDRESS`: NMU's contact inbox and mailing address, shown on the Privacy page and in every email
3. Under **Settings > Networking**, choose **Generate Domain**.
4. Set both `APP_URL` and `FRONTEND_URL` to that domain, starting with `https://`.

   **Production refuses to start** (findings F33) if `APP_URL` or `FRONTEND_URL` is not `https://`, if `REMINDERS_DRY_RUN=false` but `GMAIL_SENDER`, `GMAIL_REFRESH_TOKEN` or a Google client ID and secret is missing, if `CSP_MODE` is not `enforce`, `report-only` or `off`, or if a `BOOTSTRAP_ADMIN_EMAILS` address is outside `ALLOWED_EMAIL_DOMAIN`. The deploy log names the setting to fix.
5. Add `https://YOUR-APP-DOMAIN/auth/callback` to the Google OAuth client's redirect URIs.

After changing a variable in Railway, click **Deploy** if it asks you to apply the change, so the app picks up the new value.

**The reminder cron service**

1. In the same Railway project, add a second service from the same GitHub repo.
2. Under **Settings > Config-as-code**, set the config file path to `/railway.cron.json`. This runs `python -m jobs.send_reminders` on the schedule `0 15 * * *`, and leaves out the web health check.
3. Give it only the variables it uses (least privilege, findings F37), not a copy of everything:

   | Variable | Value |
   |---|---|
   | `ENV` | `production` |
   | `APP_URL`, `FRONTEND_URL` | The same `https://` addresses as the web app (links in emails) |
   | `SESSION_SECRET` | **Its own** random value, not the web app's. The job never signs a cookie; the production check just needs one, and a separate value means a leak from this service cannot be used to forge sign ins |
   | `AIRTABLE_TOKEN`, `AIRTABLE_BASE_ID` | The same as the web app |
   | `APP_TIMEZONE` | The same as the web app |
   | `GMAIL_SENDER`, `GMAIL_REFRESH_TOKEN` | The same as the web app |
   | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` (or `GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET`) | The client the refresh token was made with |
   | `REMINDERS_DRY_RUN` | `true` until the test email works, then `false` |
   | `ORG_NAME`, `CONTACT_EMAIL`, `ORG_ADDRESS` | The same as the web app (the footer of every email) |

   Leave out `ALLOWED_EMAIL_DOMAIN`, `BOOTSTRAP_ADMIN_EMAILS`, `ALLOWED_HOSTS`, `CSP_MODE`, `FORWARDED_ALLOW_IPS`, `SESSION_IDLE_HOURS`, `REAUTH_MAX_AGE_MINUTES`, `SECURITY_ALERT_EMAIL` and the `ALERT_` settings, every `DEV_` variable and `AIRTABLE_MIGRATION_TOKEN`.

Railway schedules in UTC, so `0 15 * * *` is 8 AM Pacific during daylight time and 7 AM in winter. While `REMINDERS_DRY_RUN=true` the job only prints. Set it to `false` once the test email works.

**Logs and monitoring.** In production the app writes one JSON object per log line, each with the request's ID, and marks security events (refused sign ins, 403s, rate limits, revoked sessions, CSP reports, admin actions) with an `event` field. `docs/security/monitoring.md` lists every event, what it means and which alerts to set up in Railway. Locally the lines stay plain text.

## Roles and the view switch

Each person's **Access Level** in the Airtable Users table sets what they can do:

| Access Level | Starts in | Notes |
|---|---|---|
| Admin | Admin view | Full access |
| Staff | Staff view | Can update their own tasks |
| Viewer | Staff view | Read only |
| Partner | Partner view | Sees only the programs they are added to, and updates their own tasks. Never sees internal notes or history |
| Blank or anything else | Staff view | Read only |

Admins can use the switch in the sidebar to see the app exactly as staff do. While in staff view they have staff permissions, on the server as well as on screen.

Changes to someone's Status or Access Level in Airtable apply within about 30 seconds (see **How the app reads Airtable**), with no need to sign in again.

For demos, setting `DEV_ALLOW_VIEW_SWITCH=true` lets **anyone** signed in use admin view, with real admin permissions. It also shows the **What each level can do** table and the **System** box on **Users and roles**, which are hidden otherwise. Keep it `false` in production.

## Project structure

| Folder | What is in it |
|---|---|
| `backend/app/` | The FastAPI app. `main.py` starts it, and `permissions.py` holds every role rule |
| `backend/app/airtable/` | The Airtable connection and its cache (`client.py`), and `schema.py` with every table and field name |
| `backend/app/auth/` | Google sign in, sessions, and the checks that protect routes |
| `backend/app/models/` | The shapes of users, projects, tasks and templates |
| `backend/app/routers/` | The URLs the app answers |
| `backend/app/services/` | The rules: timelines and Day 1 moves, history, reminders, templates, dates in Pacific time |
| `backend/app/email/` | Sending email through the Gmail API, and the wording of every email |
| `backend/jobs/` | The daily reminder job, Gmail authorization, the Airtable migration, the schema dump and demo data |
| `backend/tests/` | Automated tests |
| `frontend/src/api/` | How the website calls the backend |
| `frontend/src/auth/` | Who is signed in, and the page guards |
| `frontend/src/components/` | The sidebar and shared pieces: status menu, task rows, project cards, dialogs, form fields, toasts |
| `frontend/src/pages/` | One file per page |
| `frontend/src/styles/` | Colors, fonts and spacing (`tokens.css`) and page styles |
| `docs/` | The user guide, admin runbook, data model, decisions and next steps to production |
| `docs/design/` | The wireframes |
