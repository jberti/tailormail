# TailorMail operations guide

How to install, update, back up and restore TailorMail on one VPS with Docker Compose. Kubernetes manifests are in
`deploy/k8s/` as examples only.

## What runs

| Service | Purpose | Reachable from outside |
|---|---|---|
| `caddy` | HTTPS, serves the web app, forwards `/api`, `/u` (unsubscribe) and `/healthz` to the API | ports 80 and 443 |
| `api` | REST API | no |
| `worker` | scheduler, AI generation, SMTP sending, push notifications (exactly one) | no |
| `migrate` | applies database migrations once, before `api` and `worker` start | no |
| `db` | PostgreSQL 16 (volume `pgdata`) | no |
| `backup` | daily `pg_dump` into volume `backups` | no |

## VPS prerequisites
- Linux with Docker Engine and the Compose plugin; 2 vCPU and 2 GB RAM are enough for about 10,000 recipients.
- A DNS name (for example `mail.example.com`) pointing to the VPS. Caddy needs it to get the certificate.
- Firewall: allow inbound 22 (SSH), 80 and 443 only. Nothing else, in particular not 5432.
- An SMTP account (host, port, user, password, a verified sender address) and an API key for the agent: Anthropic, or Google Gemini (from a Google Cloud project with billing).

## First deployment
1. `git clone <repository> && cd tailormail`
2. `cp .env.example .env` and fill it in. Generate the secrets on the VPS:
   - `SECRET_KEY`: `python3 -c "import secrets; print(secrets.token_urlsafe(48))"`
   - `ENCRYPTION_KEY`: `python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`
   - `UNSUBSCRIBE_SECRET`: another `token_urlsafe(48)`
   - `POSTGRES_PASSWORD`, `FIRST_ADMIN_EMAIL`, `FIRST_ADMIN_PASSWORD`, `SMTP_PASSWORD`, `DOMAIN`, `PUBLIC_BASE_URL`
     (`https://<domain>`), `CORS_ORIGINS` (same).
   Keep `.env` out of git (it is ignored) and keep a copy of `ENCRYPTION_KEY` in your password manager. If it is lost, the
   stored agent token cannot be decrypted and an admin must enter it again. `SECRET_KEY` and `UNSUBSCRIBE_SECRET` must also
   stay stable: changing the second one breaks the unsubscribe links of emails already sent.
3. `docker compose up -d --build`. The first build takes a few minutes. Check with `docker compose ps`; every service should
   be `healthy` or `running` (`migrate` exits with code 0 by design).
4. Open `https://<domain>` and sign in with `FIRST_ADMIN_EMAIL` / `FIRST_ADMIN_PASSWORD`. You are asked to change the password.
   Afterwards remove `FIRST_ADMIN_PASSWORD` from `.env` (it is only used when no user exists).
5. In **Settings**:
   - choose the agent provider (`anthropic` or `gemini`) and enter its API key. It is verified before it is saved and then
     stored encrypted. The model is `AGENT_MODEL` for Anthropic and `GEMINI_MODEL` for Gemini (in `.env`);
   - enter the SMTP host, port, security, user and the From name and address. The SMTP password itself is read from the
     `SMTP_PASSWORD` variable and never typed in the browser;
   - review the limits (emails per minute, agent calls per minute, maximum agent calls per run).
6. Create operators in **Users**, then recipients, a segment, a template, a campaign (with its services profile and call to
   action) and the weekly content. Use **Preview** and **Send test email** on the campaign before the first scheduled run.
   Leave the approval mode on "review first" until you trust the emails the agent writes.

### Keeping secrets out of `.env`
Every secret variable also accepts a file: set `SECRET_KEY_FILE=/run/secrets/secret_key` (and the same for `DATABASE_URL`,
`ENCRYPTION_KEY`, `UNSUBSCRIBE_SECRET`, `SMTP_PASSWORD`, `FIRST_ADMIN_PASSWORD`) and mount the file with a Compose `secrets:`
entry (see the commented example in `docker-compose.yml`).

## Updating
```
git pull
docker compose build
docker compose up -d
```
`migrate` runs again before the new `api` and `worker` start; if a migration fails the stack does not start and the old
containers keep running until you fix it (`docker compose logs migrate`). Downtime is a few seconds. A run that was in
progress when the worker restarted is resumed by the new worker (see "After a crash").

## Backups and restore
`backup` writes `/backups/tailormail-<UTC timestamp>.dump` (PostgreSQL custom format) every day at `BACKUP_HOUR` (UTC, default 3)
and deletes files older than `BACKUP_RETENTION_DAYS` (default 14). The volume is `backups` on the same VPS, so copy the dumps
off the machine as well (for example `rsync` or your provider's snapshots).

- List: `docker compose run --rm --no-deps --entrypoint ls backup /backups`
- Take one now: `docker compose exec -e BACKUP_ONCE=1 backup sh /backup.sh`
- Copy one out: `docker compose cp backup:/backups/<file> ./`

Restore into the running database (this replaces its contents):
```
docker compose stop api worker caddy
docker compose cp ./<file>.dump db:/tmp/restore.dump
docker compose exec db pg_restore --clean --if-exists --no-owner -U tailormail -d tailormail /tmp/restore.dump
docker compose up -d
```
Restore into a fresh VPS: start only the database (`docker compose up -d db`), run the `pg_restore` command above, then
`docker compose up -d`. Test the restore procedure once on a spare machine before you need it.

## After a crash or reboot
All services restart on their own (`restart: unless-stopped`). The worker picks up unfinished runs:
- messages that were being generated are generated again;
- messages that were being sent when the worker died are marked **failed** with "Delivery state unknown after a worker crash".
  They are not re-sent automatically because the email may already have gone out. Check the recipient's mailbox or your SMTP
  provider's log, then use **Retry failed** on the run if it did not go out;
- a campaign time missed while the system was down runs on restart if it is less than 24 hours late, otherwise it is shown
  as **missed** and the team is notified.

## Monitoring
- `docker compose ps` shows health. `api` is checked on `/healthz`; `worker` is healthy while it refreshes `/tmp/worker-health`.
- Logs are JSON on standard output: `docker compose logs -f worker`. They never contain passwords, tokens or email bodies.
  Docker keeps 5 files of 10 MB per service.
- The web app notifies on failed runs, runs skipped for missing content, drafts waiting and completed runs (and sends push
  notifications to the mobile app).

## Known limits
- **Free Gemini keys are for tests with made-up data only.** On the free tier Google may use prompts to improve its
  products and human reviewers may read them. Prompts contain recipient names and business details, so production must
  use a key from a Google Cloud project with billing enabled.
- **A personal Gmail account is for tests only** (about 500 emails per day, `@gmail.com` sender, risk of the account being
  restricted). Use an app password: host `smtp.gmail.com`, port 587, STARTTLS.
- **Asynchronous bounces are not processed.** Only a refusal that the SMTP server gives immediately (a 5xx reply to the
  recipient or to the message) marks an address as bounced. "Undeliverable" messages that arrive later in a mailbox are not read.
- One run per campaign and ISO week; a campaign cannot send twice in the same week.
- The agent cost cap counts calls (retries included), not money.
- The login limiter and the preview rate limiter are in memory, per API process.
- Single server: no high availability and no autoscaling.

## Smoke test result
Record here the result of the first deployment test on a real VPS (domain, date, who ran it): HTTPS login, a test send through a
real SMTP account and a campaign run with a real agent token.

| Check | Result |
|---|---|
| VPS with a public domain | Not yet run |

Local Docker run on a Mac, `DOMAIN=localhost` with Caddy's local certificate, 2026-12-04:

| Check | Result |
|---|---|
| `docker-compose up -d --build`: db, migrate, api, worker, caddy, backup | All up; `migrate` exited 0, `db` and `worker` healthy |
| `GET https://localhost/healthz` | `{"status":"ok"}` (after pinning dependencies, see `backend/requirements.lock`) |
| Web app over HTTPS | 200 |
| `http://localhost/` | 308 redirect to HTTPS |
| Security headers | HSTS, `nosniff`, `no-referrer` present; `Server` header removed |
| API without sign-in | 401 |
| Unsubscribe with an invalid link | 404 |
| Ports 5432 and 8000 from the host | Closed |
| Sign-in as the bootstrap admin | 200, `must_change_password` true, other endpoints 403 until changed |
| Wrong password | 401 |
| Test send through a real SMTP account | Not run (needs real SMTP credentials) |
| Campaign run with a real agent token | Not run (needs a real Anthropic or Gemini API key) |
| Backup service writes a dump | Not checked in Docker (`docker compose exec -e BACKUP_ONCE=1 backup sh /backup.sh`); the script itself is tested in `backend/tests/test_backup.py` |

A local run of the API and worker without Docker (embedded PostgreSQL, fake agent, local SMTP) is part of the automated tests
(`backend/tests/test_worker.py`).
