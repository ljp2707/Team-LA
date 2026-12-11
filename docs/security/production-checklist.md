# Production checklist

Work through this before NMU staff and partners rely on the app, and again after any big
change to accounts or settings. Each line says where to do it. Details are in the linked docs.

## Accounts (all owned by NMU, with 2-step verification)

- [ ] NMU's own GitHub repository, imported with GitHub's import tool (README, step 1), not a
      transfer; maintainers have their own accounts.
- [ ] Railway project on an NMU account with billing.
- [ ] Google Cloud project owned by an NMU Google account; the app is **In production** on the
      Audience page (otherwise the Gmail authorization expires every 7 days).
- [ ] The Gmail sender is a separate account used only for sending app email.
- [ ] Airtable token made from an NMU-owned Airtable account.
- [ ] In NMU's Google Workspace, 2-Step Verification is enforced for staff.

## Railway: web service variables

- [ ] `ENV=production`.
- [ ] `APP_URL` and `FRONTEND_URL` are the `https://` address (the app refuses `http://`).
- [ ] `SESSION_SECRET`: a new random value of 48+ characters, used nowhere else.
- [ ] `AIRTABLE_TOKEN`: scopes `data.records:read` and `data.records:write` only, this base only.
- [ ] `AIRTABLE_MIGRATION_TOKEN` is **not** set (the app refuses to start with it).
- [ ] `DEV_LOGIN_EMAIL` is not set; `DEV_ALLOW_VIEW_SWITCH` is `false` (a blank value stops the
      app).
- [ ] `CSP_MODE` is not set (enforced is the default). Remove `CSP_MODE=report-only` if present.
- [ ] `REMINDERS_DRY_RUN=false` only once the Gmail settings are all set and the test email works.
- [ ] `BOOTSTRAP_ADMIN_EMAILS` is not set. The first admin was added to the Users table by hand
      (README, step 13).
- [ ] `ALLOWED_EMAIL_DOMAIN` is blank, so partners with their own Google accounts can sign in.
- [ ] `GMAIL_CLIENT_ID` and `GMAIL_CLIENT_SECRET` are the Desktop app email client.
- [ ] **Settings > Deploy**: Healthcheck Path `/api/health`, restart policy On Failure (typed in
      by hand: Railway stops reading `railway.json` on January 1, 2027).
- [ ] `ORG_NAME`, `CONTACT_EMAIL` (an inbox someone reads), `ORG_ADDRESS`.
- [ ] `SECURITY_ALERT_EMAIL`: an NMU inbox that someone reads every working day (for example a
      shared IT or security address). Leave the `ALERT_` settings at their defaults.
- [ ] `REAUTH_MAX_AGE_MINUTES` not set (15 is the default) unless NMU decided otherwise.
## Railway: cron service variables

- [ ] Only the variables in the README, step 12, with its **own** `SESSION_SECRET`.
- [ ] **Settings > Deploy**, typed in by hand (not from `railway.cron.json`): Custom Start
      Command `python -m jobs.send_reminders`, Cron Schedule `0 15 * * *`, restart policy Never,
      no health check, no domain.

## Google Cloud

- [ ] The sign-in client (Web application) has exactly one redirect URI,
      `https://YOUR-APP-DOMAIN/auth/callback`. No client in the project has an `http://` link
      (such as localhost), or Google will not publish the app.
- [ ] The email client is a separate **Desktop app** client, with no redirect links.
- [ ] Branding has the home, `/privacy` and `/terms` links, and the app is **Published** (In
      production).
- [ ] Gmail authorized with `jobs.authorize_gmail` and the Desktop client (send-only).

## GitHub

- [ ] **Settings > Branches**: `main` protected, pull request required, the six CI checks
      required.
- [ ] **Settings > Actions > General**: workflow permissions read-only; actions must be pinned
      to a full commit SHA.
- [ ] **Settings > Code security**: Dependabot alerts and security updates, secret scanning,
      push protection, private vulnerability reporting.

## Airtable

- [ ] The **Session Version** field on Users and the **Audit Log** table exist (they do in the
      current base; for a new base run `jobs.migrate_airtable` with a migration token).
- [ ] Only the people who look after the app are collaborators on the base.
- [ ] A manual snapshot taken before go-live (`backups.md`).

## Monitoring

- [ ] The alerts in `monitoring.md` are set up, sending to an inbox someone reads.
- [ ] A log drain to NMU-controlled storage, if NMU wants logs kept longer than Railway does.

## After deploying: check

Replace `APP` with the live address.

- [ ] `curl -s -D - -o /dev/null https://APP/` shows `Strict-Transport-Security`, `Content-Security-Policy`
      (not `-Report-Only`), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
      `Cross-Origin-Opener-Policy`, and no `Server` header.
- [ ] `curl -s https://APP/api/health` answers `{"status":"ok"}`.
- [ ] `curl -s https://APP/openapi.json | head -c 15` shows `<!doctype html>` (the website's
      page), not JSON: the API description is off in production.
- [ ] `curl -s -o /dev/null -w "%{http_code}" https://APP/api/projects` gives `401`.
- [ ] `curl -s -o /dev/null -w "%{http_code}" -X POST -H "Origin: https://evil.example" https://APP/auth/logout`
      gives `403`.
- [ ] Sign in with Google works; the cookie in the browser's dev tools is named
      `__Host-nmu_session`, Secure and HttpOnly.
- [ ] As an admin, `/api/health/airtable` shows `connected: true`, and the log has no
      `airtable_token_too_broad`.
- [ ] The **Audit** page shows the sign-in day's admin actions.
- [ ] A test reminder email arrives.
- [ ] Security alerts reach `SECURITY_ALERT_EMAIL`: with `REMINDERS_DRY_RUN=false`, sign in as a
      Staff member and open `/api/users` 20 times in a few minutes; one "Access denied" alert
      arrives. The log has no `alert_send_failed`.
- [ ] As an admin, wait 15 minutes after signing in, then export a program: the app asks you to
      sign in again, Google asks for your password, and the export works after.
- [ ] Everyone signs in again once (the cookie name changed in F29).
- [ ] After the first deploy with the SHA-256 session cookie (F45), everyone signs in again once,
      as after rotating `SESSION_SECRET`. A few `session_old_signature` events in the log are
      expected that day.

## Every year

- [ ] Rotate `SESSION_SECRET`, the Airtable token and the Google client secrets
      (`secrets-runbook.md`).
- [ ] Practise a restore (`backups.md`).
- [ ] Review who has access to GitHub, Railway, Google Cloud and Airtable.
- [ ] Re-read `asvs-checklist.md` and close what you can of its open items.
