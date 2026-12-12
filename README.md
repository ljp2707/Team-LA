# NMU Programs

NMU Programs is where No More Under plans and tracks every new swim program site. An admin picks a template and a Day 1, the app creates every task with a due date and an owner, and staff and partners each see only their own list, with email reminders before things are due.

This README is for whoever maintains and deploys the app. Changing the code, running it on your own computer and the security internals are in [docs/development.md](docs/development.md).

## How the system is built

```mermaid
flowchart LR
    people["People using the app<br/>(staff, partners, admins)"]
    subgraph railway["Railway"]
        web["Web service<br/>React front end + FastAPI back end"]
        cron["Reminder service<br/>(runs once a day)"]
    end
    airtable[("Airtable base")]
    google["Google sign in"]
    gmail["Gmail"]
    calendar["Google Calendar"]

    people --> web
    web <--> airtable
    web <--> google
    cron --> gmail
    cron --> airtable
    airtable -. "optional Airtable automations (not built yet)" .-> calendar
```

People only ever talk to the web service. Only the back end talks to Airtable, so staff and partners never need an Airtable seat. The web service also sends email through Gmail (welcome, assignment and nudge emails, and security alerts); the diagram shows the daily reminder emails.

| Part | What it is | Where it lives in the repo |
|---|---|---|
| Front end | React website, built with Vite and served by the back end | `frontend/` |
| Back end | FastAPI (Python) app: the API, sign in, permissions and the built website | `backend/app/` |
| Database | NMU's Airtable base, read and written only by the back end | `backend/app/airtable/` (field names in `schema.py`), tables in `docs/data-model.md` |
| Hosting | Railway: one web service and one reminder service, both built from the `Dockerfile` | `Dockerfile`, `railway.json`, `railway.cron.json` |
| Sign in | Google sign in (OAuth), with the Airtable Users table deciding who gets in | `backend/app/auth/` |
| Email | The Gmail API over HTTPS (Railway blocks outgoing SMTP below its Pro plan) | `backend/app/email/`, `backend/jobs/send_reminders.py` |

### The automations

The daily reminder service is the app's only automation. The handoff Airtable base has no Airtable automations.

- **Daily reminder service.** A second Railway service runs `python -m jobs.send_reminders` once a day. It sends the 7-day and due-today emails and custom reminders, and on Mondays the weekly digest. Every email it sends, fails or skips is written to the Airtable **Reminders** table, so running it twice never sends anything twice.
- **Personal calendar feed** (already works). On **My Tasks**, each person can turn on **Sync all my tasks to Google Calendar**. The app serves them a private calendar link that Google Calendar subscribes to. It needs no Airtable automation.
- **Shared Google Calendar** (optional add-on, not built). Two Airtable automations, "Create calendar event" and "Update calendar event", would put each task on a shared NMU calendar and invite the people on it. They were never built, and are flagged for follow-up. To add them, follow "Google Calendar sync" in [docs/admin-runbook.md](docs/admin-runbook.md).

**Do not use both calendar options for the same person.** The shared calendar invites them as a guest, so with the feed too they would see every task twice. The feed is simpler and more reliable.

**The handoff base has no Airtable automations.** Copying it (step 2) brings no automations with it. The calendar automations do not exist yet; build them from the runbook only if NMU wants the shared calendar.

### Technology versions

Read from `backend/requirements.in`, `backend/requirements-dev.in`, `frontend/package.json`, the `Dockerfile` and CI.

| Area | Versions |
|---|---|
| Languages | Python 3.12, Node.js 24 (for building the front end) |
| Back end | fastapi 0.162.7, uvicorn[standard] 0.54.0, pydantic-settings 2.16.3, pyairtable 3.5.1, authlib 1.9.5, httpx 0.28.1, python-multipart 0.0.33, itsdangerous 2.2.0, tzdata 2026.6 |
| Back end tools (never on the server) | pytest 9.2.0, pytest-cov 7.1.0, google-auth-oauthlib 1.5.0, ruff 0.17.6, pip-audit 2.10.1, zizmor 1.32.0, actionlint-py 1.7.12.25 |
| Front end | react 18.3.1, react-dom 18.3.1, react-router-dom 7.18.7 |
| Front end tools | vite 8.3.8, @vitejs/plugin-react 6.3.0, typescript 7.0.2, @playwright/test 1.65.1, @types/react 18.3.31, @types/react-dom 18.3.7 |

## How we built it with AI

**Tools.**

- **Claude Code** (Claude Opus) wrote the code. The team set the direction, reviewed every change and tested it.
- **Claude** also helped turn NMU's requirements and sponsor feedback into clear prompts for Claude Code.
- **Claude design skills** (Emil Kowalski, Impeccable and Taste) guided the interface.

**The rules we gave the agent.**

1. Plan first, and wait for approval before changing anything.
2. One commit per change.
3. Every change has tests, and every security control has a test that fails without it.
4. Never weaken a test to make it pass.
5. Permissions are enforced on the server, in `backend/app/permissions.py`, and every route is in the access matrix (`backend/tests/test_access_matrix.py`).
6. Only the back end talks to Airtable, and searches never build Airtable formulas from what people type.
7. Never log secrets, notes or full email addresses.
8. Fail closed in production, with every setting in `backend/app/config.py`, `.env.example` and this README.
9. Write simple, commented code that NMU can maintain.
10. Stop and ask about Airtable fields, manual steps and decisions.
11. Work on a branch and open a pull request; never push to `main`.

**How we checked its work.** Every push and pull request runs `.github/workflows/ci.yml`, and a failing job blocks merging. It also runs every Monday, so a newly published vulnerability fails CI even when nothing changed.

| CI job | What it runs |
|---|---|
| Backend tests, access matrix, lint and audit | Installs the hash-locked Python packages, runs every backend test with coverage (at least 85%), the access matrix, ruff lint and security rules, and pip-audit on both lock files |
| Frontend type check, build, audit and browser test | `npm ci`, npm audit, the TypeScript check and build, and the browser test of every page under the enforced Content-Security-Policy |
| Secret scan (whole history) | gitleaks over every commit |
| Code scan (Semgrep) | Semgrep's default rules |
| Docker image build and scan (Trivy) | Builds the image, scans it and the Dockerfile for serious known issues, and checks it starts in production mode and reports healthy |
| Workflow lint (actionlint, zizmor) | Checks the CI files themselves for mistakes and security problems |

## Deploy from nothing

**For clearer instructions, see the [step-by-step deployment guide](https://docs.google.com/document/d/1upzym80ga0ucR0iTJnF3jZbl9tyct9m8kBxv6ORV_b8/edit?usp=sharing).**

These steps set NMU Programs up on NMU's own accounts, starting with nothing. Names in quotes, such as "NMU Programs", are only examples: NMU can name things anything.

### Before you start

**Accounts you need**

| Account | What for |
|---|---|
| GitHub | NMU's own copy of the code (ideally in an NMU organization) |
| Airtable | The base, on a plan with automations if you want the shared calendar |
| An NMU Google account that owns the app | Owns the Google Cloud project (sign in and the Gmail API) |
| A separate Gmail account, just for sending reminders | The address every app email comes from, for example "nmu.programs@gmail.com" |
| Railway, Hobby plan | Runs the web and reminder services |

You also need **Python 3.12** and **Git** on one computer, for step 10.

**Values you will collect**

| Value | Step that gives it |
|---|---|
| `AIRTABLE_BASE_ID` | 2 |
| `AIRTABLE_TOKEN` | 3 |
| `APP_URL` and `FRONTEND_URL` (the Railway address) | 6 |
| `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` | 7 |
| `GMAIL_CLIENT_ID` and `GMAIL_CLIENT_SECRET` | 8 |
| `GMAIL_REFRESH_TOKEN` and `GMAIL_SENDER` | 10 |
| Two `SESSION_SECRET` values | 11 |

Keep every value in a password manager. Never put them in a document, chat or email.

### Step 1: Copy the repository

NMU makes its own new repository by importing this one. We do not transfer ownership.

1. Signed in to GitHub, open https://github.com/new/import.
2. Source repository: `https://github.com/ljp2707/Team-LA`.
3. Owner: NMU's account or organization. Name it anything, for example "nmu-programs". Choose **Private**.
4. Click **Begin import** and wait for GitHub to finish.
5. In the new repository, open **Settings > Code security** (called "Code security and analysis" on some accounts) and turn on **Dependabot alerts**, **Secret scanning** and **Push protection**.
6. Open **Settings > Branches** (or **Rules**) and protect `main`: require a pull request before merging, and require the CI checks to pass. The checks appear in the list once CI has run once.

### Step 2: Copy the Airtable base

1. Open the team's shared handoff base: https://airtable.com/applM8eRsxoSDwpkO/shrSocUUlBU04LhZw. Click **Copy base** and copy it into NMU's workspace.
2. Open the new base in your browser. The address looks like `airtable.com/appXXXXXXXXXXXXXX/tblYYYY/...`. Copy the part starting with `app` and stop before the next `/`. That is `AIRTABLE_BASE_ID`. If you include the `tbl...` part, the app cannot connect.

### Step 3: Make the Airtable token

1. Sign in to Airtable as an NMU-owned account (not a person's, because a token stops working when its owner loses access). Open https://airtable.com/create/tokens and click **Create token**.
2. Name it anything, for example "NMU Programs app".
3. Scopes: add only `data.records:read` and `data.records:write`.
4. Access: add only the base from step 2.
5. Create it and copy the token. That is `AIRTABLE_TOKEN`.

### Step 4: Create the Google Cloud project

1. Sign in to https://console.cloud.google.com with the NMU Google account that will own the app.
2. Create a project, for example "NMU Programs".

### Step 5: Set up Google Auth Platform

In the project, open **Google Auth Platform**.

1. **Branding:** set the app name (for example "NMU Programs") and a support email. Leave the logo empty: a logo makes Google review the brand. You fill in the links in step 9.
2. **Audience:** choose **External**.
3. **Data Access:** add the scopes `openid`, `.../auth/userinfo.email` and `.../auth/userinfo.profile`.
4. Open **APIs and Services > Library**, search for **Gmail API** and click **Enable**.

### Step 6: Create the Railway web service

1. Sign up at https://railway.com with GitHub, and choose the **Hobby** plan.
2. **New > GitHub Repository**, and pick NMU's repository from step 1. Allow Railway to see it if asked.
3. Railway builds the `Dockerfile`. **The first deploy fails**, because no variables are set yet. That is expected.
4. In the service, open **Settings > Networking** and click **Generate Domain**. The address it gives, with `https://` in front, is `APP_URL` and `FRONTEND_URL`.
5. Open **Settings > Deploy**. Set **Healthcheck Path** to `/api/health` and the restart policy to **On Failure**.

**Why these are typed in by hand.** Railway no longer reads `railway.json` or `railway.cron.json` for new services: its "Config as Code" is deprecated, and existing services stop reading those files on January 1, 2027. Both files stay in the repository for now, but the settings in steps 6 and 12 must be entered in Railway itself.

### Step 7: Create the Google sign-in client

1. In **Google Auth Platform > Clients**, click **Create client** and choose **Web application**. Name it anything, for example "NMU Programs sign in".
2. Under **Authorized redirect URIs**, add exactly one: `https://YOUR-APP-ADDRESS/auth/callback`, using the address from step 6, with no slash at the end.
3. Create it and copy the client ID and secret right away (the secret is only shown in full once). They are `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`.

Use only `https://` links. Google will not publish an app while any of its clients has an `http://` link, such as one for `localhost`. Developers use their own separate project for that ([docs/development.md](docs/development.md)).

### Step 8: Create the Google email client

1. In **Clients**, click **Create client** again and choose **Desktop app**. Name it anything, for example "NMU Programs email".
2. Copy its client ID and secret. They are `GMAIL_CLIENT_ID` and `GMAIL_CLIENT_SECRET`.

A Desktop app client needs no redirect link (Google always lets it return to the computer it runs on), so the app can still be published.

### Step 9: Publish the app

1. In **Branding**, fill in, with your Railway address:
   - Application home page: `https://YOUR-APP-ADDRESS/`
   - Application privacy policy link: `https://YOUR-APP-ADDRESS/privacy`
   - Application terms of service link: `https://YOUR-APP-ADDRESS/terms`
2. In **Audience**, click **Publish app**. The status changes to **In production**.

While the app is in **Testing**, only listed test users can sign in, and the Gmail token from step 10 expires every 7 days. Sign in only uses basic scopes, so publishing needs no Google review.

### Step 10: Authorize the sender, on a computer

1. Create the separate Gmail account that will send the app's email, if you have not yet.
2. Clone NMU's repository: `git clone https://github.com/NMU-ACCOUNT/REPO-NAME.git`, then `cd REPO-NAME`.
3. Install the back end:

   ```
   cd backend
   python -m venv .venv
   .venv\Scripts\activate          (Windows)
   source .venv/bin/activate       (Mac)
   pip install --require-hashes -r requirements-dev.txt
   ```

4. In the top folder of the repository, copy `.env.example` to a new file named `.env`, and fill in `GMAIL_CLIENT_ID` and `GMAIL_CLIENT_SECRET` from step 8. (This step only needs those two. `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` can go in too, but are not used here.)
5. From `backend`, run `python -m jobs.authorize_gmail`. A browser opens.
6. Sign in as the **sender** Gmail account. On "Google hasn't verified this app", click **Advanced**, then **Go to** the app name, and allow sending email. This screen appears once, only for the sender, because sending email is a sensitive scope. People signing in to the app never see it.
7. The terminal prints `GMAIL_REFRESH_TOKEN=...`. Save that value as `GMAIL_REFRESH_TOKEN`, and the sender's address as `GMAIL_SENDER`.
8. Delete the `.env` file when you are done, or keep it only on that computer.

The refresh token stops working if the sender changes their password, removes the app's access in their Google account, or does not use it for 6 months (the daily job uses it, so that should not happen). To fix it, or to change the sender, run this step again.

### Step 11: Set the web service variables

1. Make two different `SESSION_SECRET` values, one for each service: run `python -c "import secrets; print(secrets.token_urlsafe(48))"` twice.
2. In Railway, open the web service, then **Variables > Raw Editor**, paste this block and fill in every value:

   ```
   ENV="production"
   APP_URL="https://your-app-name.up.railway.app"
   FRONTEND_URL="https://your-app-name.up.railway.app"
   SESSION_SECRET=""
   AIRTABLE_TOKEN=""
   AIRTABLE_BASE_ID=""
   GOOGLE_CLIENT_ID=""
   GOOGLE_CLIENT_SECRET=""
   ALLOWED_EMAIL_DOMAIN=""
   DEV_ALLOW_VIEW_SWITCH="false"
   GMAIL_SENDER=""
   GMAIL_CLIENT_ID=""
   GMAIL_CLIENT_SECRET=""
   GMAIL_REFRESH_TOKEN=""
   REMINDERS_DRY_RUN="false"
   ORG_NAME="No More Under"
   CONTACT_EMAIL=""
   ORG_ADDRESS=""
   SECURITY_ALERT_EMAIL=""
   ```

3. Save the variables, then click **Deploy**.

- `DEV_ALLOW_VIEW_SWITCH` must say `"false"`. Blank is not a valid true or false, so the app stops.
- `ALLOWED_EMAIL_DOMAIN` stays blank, so partners with their own Google accounts can sign in. The Airtable Users table decides who gets in.
- `CONTACT_EMAIL` is an NMU inbox someone reads (privacy questions, "stop emailing me" replies). `SECURITY_ALERT_EMAIL` is where security alerts go; if blank, they go to `CONTACT_EMAIL`.

**Production refuses to start**, and the deploy log names the setting to fix, if:

- `SESSION_SECRET` is blank, the example placeholder, or shorter than 32 characters
- `APP_URL` or `FRONTEND_URL` does not start with `https://`
- `DEV_LOGIN_EMAIL` is set
- `DEV_ALLOW_VIEW_SWITCH` is `true`
- `AIRTABLE_MIGRATION_TOKEN` is set
- `REMINDERS_DRY_RUN` is `false` but `GMAIL_SENDER`, `GMAIL_REFRESH_TOKEN`, or a Gmail client ID and secret (`GMAIL_CLIENT_ID` and `GMAIL_CLIENT_SECRET`, or else `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`) is missing
- a setting has the wrong kind of value: `CSP_MODE` other than `enforce`, `report-only` or `off`; a number setting that is not a whole number of at least 1; or a true or false setting that is anything else (including blank)

Any `https://` `APP_URL` counts as production, even if `ENV` is missing.

### Step 12: Create the reminder service

1. In the same Railway project, click **Add** (or **Create**) **> GitHub Repository** and pick the same repository.
2. Open the new service's **Settings > Deploy**:
   - **Custom Start Command:** `python -m jobs.send_reminders`
   - **Cron Schedule:** `0 15 * * *`
   - **Restart policy:** **Never**
   - No health check, and do not generate a domain.
3. Open **Variables > Raw Editor**, paste this block, fill it in with the **second** `SESSION_SECRET` and the same other values as the web service, then **Deploy**:

   ```
   ENV="production"
   APP_URL="https://your-app-name.up.railway.app"
   FRONTEND_URL="https://your-app-name.up.railway.app"
   SESSION_SECRET=""
   AIRTABLE_TOKEN=""
   AIRTABLE_BASE_ID=""
   GMAIL_SENDER=""
   GMAIL_CLIENT_ID=""
   GMAIL_CLIENT_SECRET=""
   GMAIL_REFRESH_TOKEN=""
   REMINDERS_DRY_RUN="false"
   ORG_NAME="No More Under"
   CONTACT_EMAIL=""
   ORG_ADDRESS=""
   ```

**The schedule, in plain words.** `0 15 * * *` means minute 0 of hour 15, every day. Railway uses UTC, so that is 3 PM UTC: 8 AM Pacific in summer and 7 AM in winter.

The reminder service gets its own `SESSION_SECRET` and only the variables it uses. It never signs anyone in, so a leak from it cannot be used to forge a sign in. `APP_URL` and `FRONTEND_URL` are there for the links in emails.

### Step 13: First sign in

1. **Before signing in,** open the Airtable **Users** table and check there is a row with your Google email in **Email Address**, **Status** `Active` and **Access Level** `Admin`. The handoff base has two users, catalina@nomoreunder.org and mary@nomoreunder.org, both Admin. You can edit one of these rows to your own email, or add your own row.
2. Open your Railway address and click **Sign in with Google**.
3. Go to **Users and roles > Add a person** and add the team. Each new person gets a welcome email.
4. Check the welcome email arrived. If not, see "When emails stop" in [docs/admin-runbook.md](docs/admin-runbook.md).

Then work through [docs/security/production-checklist.md](docs/security/production-checklist.md).

### Step 14: Calendar sync (optional)

The personal calendar feed works as soon as the app is live, with nothing to set up. The shared calendar needs the two Airtable automations ("Create calendar event" and "Update calendar event") built first, from "Google Calendar sync (Airtable automations)" in [docs/admin-runbook.md](docs/admin-runbook.md). Do not use both for the same people.

## Environment variables

Every variable the app reads (`backend/app/config.py`). Names only: never put values in this repository. **Web** is the web service, **Reminder** is the reminder service, **Laptop** means only on a computer, never on Railway. "Optional" means leave it out to use the default.

| Variable | What it is | Where |
|---|---|---|
| `ENV` | `production` on Railway | Web, Reminder |
| `APP_URL` | The app's https address | Web, Reminder |
| `FRONTEND_URL` | The website's address; the same as `APP_URL` on Railway | Web, Reminder |
| `SESSION_SECRET` | Signs the sign-in cookie. 32+ random characters, different on each service. Changing it signs everyone out | Web, Reminder |
| `SESSION_IDLE_HOURS` | Optional. Sign out after this many hours unused (24) | Web |
| `REAUTH_MAX_AGE_MINUTES` | Optional. How recent a sign in must be for sensitive admin changes and exports (15) | Web |
| `AIRTABLE_TOKEN` | The app's Airtable token: `data.records:read` and `data.records:write` only | Web, Reminder |
| `AIRTABLE_BASE_ID` | The base, starting with `app` | Web, Reminder |
| `AIRTABLE_MIGRATION_TOKEN` | A short-lived token for changing the base's structure. Production refuses to start with it | Laptop |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | The Google sign-in client (step 7) | Web |
| `ALLOWED_EMAIL_DOMAIN` | Leave blank, so partners can sign in | Web |
| `APP_TIMEZONE` | Optional. Time zone for dates and the daily job (`America/Los_Angeles`) | Web, Reminder |
| `CSP_MODE` | Optional. The Content-Security-Policy: `enforce` (default), `report-only` or `off` | Web |
| `ALLOWED_HOSTS` | Optional. Extra host names, comma separated, such as a custom domain | Web |
| `FORWARDED_ALLOW_IPS` | Optional. Which proxies to trust (`*`, right for Railway) | Web |
| `DEV_ALLOW_VIEW_SWITCH` | `false` on Railway. `true` lets anyone use admin view, on a laptop only | Web (`false`), Laptop |
| `DEV_LOGIN_EMAIL` | Signs in without Google. Production refuses to start with it | Laptop |
| `GMAIL_SENDER` | The address emails come from | Web, Reminder |
| `GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET` | The Desktop app email client (step 8) | Web, Reminder, Laptop (step 10) |
| `GMAIL_REFRESH_TOKEN` | Lets the app send as the sender (step 10) | Web, Reminder |
| `REMINDERS_DRY_RUN` | `true` only logs emails; `false` sends them | Web, Reminder |
| `ORG_NAME` | Who runs the app, on the Privacy and Terms pages and every email | Web, Reminder |
| `CONTACT_EMAIL` | Where privacy questions and data requests go | Web, Reminder |
| `ORG_ADDRESS` | NMU's mailing address, one line, in every email | Web, Reminder |
| `SECURITY_ALERT_EMAIL` | Where security alert emails go (blank means `CONTACT_EMAIL`) | Web |
| `ALERT_WINDOW_MINUTES`, `ALERT_REPEAT_MINUTES`, `ALERT_UNEXPECTED_ERRORS`, `ALERT_SIGN_IN_FAILURES`, `ALERT_ACCESS_DENIED_PER_PERSON`, `ALERT_RATE_LIMITED` | Optional. When a security alert is sent (5, 60, 5, 10, 20, 50) | Web |

`.env.example` has the same list with notes, for a laptop.

## If sign in does not work

When the web service starts, its log prints the redirect URI it uses, for example `Google sign in redirect URI: https://your-app-name.up.railway.app/auth/callback`.

| What you see | Fix |
|---|---|
| `Error 400: redirect_uri_mismatch` | The URI in the log is not on the sign-in client. Add it exactly (step 7). Changes can take a few minutes |
| `Error 401: invalid_client` | `GOOGLE_CLIENT_ID` or `GOOGLE_CLIENT_SECRET` is wrong, or still the placeholder |
| `Access blocked: app has not completed verification`, or `access_denied` | The app is still in Testing. Publish it (step 9) |
| `mismatching_state`, or sent back to Not Authorized with `reason=google` | The sign in started on one address and finished on another (for example `127.0.0.1` and `localhost`, or an old domain). Always use the `APP_URL` address |
| "You do not have access yet" | That Google email has no Active row in the Users table. Add the row, or sign in with the right account |

## Maintaining the app

### People and roles

Admins add people on **Users and roles > Add a person**. The new person gets a welcome email and can then click **Sign in with Google**, with no password to set. **Edit > Deactivate** stops someone signing in. Before deactivating someone, use **Hand off tasks** to move their open tasks to someone else.

You can also do this straight in the Airtable **Users** table: a row with their Google email as Email Address, First Name, Last Name, Status **Active** and an Access Level lets them in, and Status **Inactive** keeps them out.

Each person's **Access Level** sets what they can do:

| Access Level | Starts in | Notes |
|---|---|---|
| Admin | Admin view | Full access |
| Staff | Staff view | Can update their own tasks |
| Viewer | Staff view | Read only |
| Partner | Partner view | Sees only the programs they are added to, and updates their own tasks. Never sees internal notes or history |
| Blank or anything else | Staff view | Read only |

Admins can use the switch in the sidebar to see the app exactly as staff do. While in staff view they have staff permissions, on the server as well as on screen. Changes to someone's Status or Access Level in Airtable apply within about 30 seconds, with no need to sign in again.

Adding, changing or removing people, changing roles and exporting ask an admin to sign in with Google again if their sign in is older than 15 minutes. See [docs/admin-runbook.md](docs/admin-runbook.md), "Signing in again".

### How the app reads Airtable

Airtable answers at most 5 requests a second per base and sends 100 rows per request, so loading every table straight from Airtable takes several seconds. To keep pages quick, the server keeps a copy of each table in memory. All of this is in `backend/app/airtable/client.py`.

- **On start,** the server fetches every table in the background, so the first sign in does not wait.
- **A copy under 30 seconds old** is used as is.
- **A copy between 30 seconds and 5 minutes old** is shown straight away, and a fresh one is fetched in the background for the next page. After 5 minutes with nobody using the app, the next page waits for Airtable (a few seconds).
- **Only one download of a table runs at a time.** Other requests for it wait for that one.
- **Every request to Airtable waits its turn,** at most 4 a second, so the base is never locked out for going over the limit.

**Edits made in the app show right away.** After a write, the rows Airtable sends back go straight into that table's copy, and the tables that were changed are fetched again in the background a second later.

**Edits made directly in Airtable** show within about 30 seconds. Sometimes the first page after that still shows the old copy, and the page after it shows the change.

**Fields that come from another table.** Some fields are filled in by Airtable from a different table. For example, a task's due date follows its program's Day 1, and a site's name includes its region. So when one table is edited, the app also throws away its copy of any table that takes fields from it. `DEPENDS_ON_WRITES_TO` in `client.py` lists these, for example "after editing Session, fetch Work again". If you make the app read a new formula, lookup or linked field that comes from another table, add that pair to the list. Otherwise that field can show its old value for about a second after an edit, until the background refresh catches up.

### Updating the Airtable base

The app needs some fields and tables the original base did not have: the Links, Reminders, Template Versions and Audit Log tables, and fields such as Due Date Override and One-off on tasks, Program Name and Duration on sessions, Session Version on Users (it lets the app sign someone out on every device; findings F30) and Calendar Feed Token on Users. A script adds them. It only adds; it never changes or deletes existing fields or rows.

This script, and `jobs.dump_schema`, need a **separate, short-lived token**, never the app's own (findings F37):

1. At https://airtable.com/create/tokens, create a token named something like "NMU migration, delete after use" with `schema.bases:read` and `schema.bases:write` (add `data.records:read` too), and only the NMU base under **Access**.
2. Put it in `AIRTABLE_MIGRATION_TOKEN` in your own `.env` on your computer. Never on Railway: production refuses to start if it is set there. The scripts refuse to run without it, and refuse the app's own `AIRTABLE_TOKEN` even if it has the scopes.
3. From `backend`, run `python -m jobs.migrate_airtable` to see what it would add. Nothing changes yet.
4. Run `python -m jobs.migrate_airtable --apply` to add them. Running it again prints "Nothing to add".
5. `python -m jobs.dump_schema` rewrites `docs/airtable-schema.md` from the live base, so you can check the result.
6. **Delete the migration token** in Airtable and remove it from `.env`.

`docs/data-model.md` explains every table and field the app uses. Renaming or deleting one of them breaks the parts of the app that use it.

### Reminders

The reminder service sends, once a day, the 7-day and due-today emails and custom reminders, and on Mondays the weekly digest. Check the Airtable **Reminders** table for what went out, failed or was skipped. Reading the logs, trying the job and fixing emails that stop: [docs/admin-runbook.md](docs/admin-runbook.md).

**Decision for NMU: overdue follow-up.** The midterm left open what happens after a task goes overdue. For now, overdue tasks are listed first in the Monday weekly digest, and there is no separate overdue email. This is the `OVERDUE_FOLLOW_UP` constant in `backend/app/services/reminders.py`.

### Deploying changes

Every merge to `main` deploys both Railway services automatically, usually within a few minutes. After changing a variable in Railway, click **Deploy** if it asks, so the services pick up the new value. Rolling back is in [docs/admin-runbook.md](docs/admin-runbook.md).

If you add a custom domain, change `APP_URL` and `FRONTEND_URL` to it (or add it to `ALLOWED_HOSTS`), and add its `/auth/callback` link to the sign-in client. The app refuses requests for host names it does not know.

### Security, in short

- Sign in only with Google; the Airtable Users table decides who gets in. Sessions are a signed cookie that ends after 24 idle hours or 7 days. Sensitive admin changes need a recent sign in.
- Every API route checks permissions on the server, and the access matrix test checks every route for every role.
- An enforced Content-Security-Policy, other security headers, checks that changes come from this site, rate limits and request size limits.
- An append-only audit trail of admin changes, JSON security logs, and alert emails when something looks wrong. Every response has an `X-Request-ID`; ask for it when someone reports a problem.

Details: [SECURITY.md](SECURITY.md) (how to report a problem, and the overview), [docs/security/](docs/security/) (threat model, findings, checklists, monitoring, incident response, secrets and backups) and the security section of [docs/development.md](docs/development.md).

### Checks before a commit

From `backend`: `python -m pytest` (every test, the access matrix and `ruff check .`). From `frontend`: `npm run build` (type check and build) and `npm run test:e2e` (the browser test). CI runs all of these plus the scans above. More in [docs/development.md](docs/development.md).

### Updating dependencies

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

## Project structure and other docs

| Folder | What is in it |
|---|---|
| `backend/app/` | The FastAPI app. `main.py` starts it, `config.py` reads the settings, and `permissions.py` holds every role rule |
| `backend/app/airtable/` | The Airtable connection and its cache (`client.py`), and `schema.py` with every table and field name |
| `backend/app/auth/` | Google sign in, sessions, signing in again, and the checks that protect routes |
| `backend/app/models/` | The shapes of users, projects, tasks and templates |
| `backend/app/routers/` | The URLs the app answers |
| `backend/app/services/` | The rules: timelines and Day 1 moves, history, reminders, templates, calendar feeds, dates in Pacific time |
| `backend/app/email/` | Sending email through the Gmail API, and the wording of every email |
| `backend/jobs/` | The daily reminder job, Gmail authorization, the Airtable migration, the schema dump and demo data |
| `backend/tests/` | Automated tests, including the access matrix |
| `frontend/src/api/` | How the website calls the back end |
| `frontend/src/auth/` | Who is signed in, and the page guards |
| `frontend/src/components/` | The sidebar and shared pieces: status menu, task rows, project cards, dialogs, form fields, toasts |
| `frontend/src/pages/` | One file per page |
| `frontend/src/styles/` | Colors, fonts and spacing (`tokens.css`) and page styles |
| `frontend/e2e/` | The browser test |
| `.github/` | CI (`workflows/ci.yml`) and Dependabot settings |
| `docs/` | The documents below |

| Document | What it covers |
|---|---|
| [docs/development.md](docs/development.md) | Running the app on a computer, testing without Google, demo data, tests, security internals |
| [docs/user-guide.md](docs/user-guide.md) | How staff, partners and admins use the app |
| [docs/admin-runbook.md](docs/admin-runbook.md) | Running the app day to day: Gmail, reminders, calendars, privacy requests, rolling back |
| [docs/data-model.md](docs/data-model.md) | Every Airtable table and field the app uses |
| [docs/airtable-schema.md](docs/airtable-schema.md) | The base's structure, written by `jobs.dump_schema` |
| [docs/decisions.md](docs/decisions.md) | Decisions made along the way, and why |
| [docs/next-steps-to-production.md](docs/next-steps-to-production.md) | What is done and what NMU still needs to decide |
| [SECURITY.md](SECURITY.md) | Reporting a vulnerability, and how the app is protected |
| [docs/security/](docs/security/) | Threat model, findings, ASVS and OWASP checklists, production checklist, secrets, monitoring, incident response, backups |
| `docs/design/` | The wireframes |
