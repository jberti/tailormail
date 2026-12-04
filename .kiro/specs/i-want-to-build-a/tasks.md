# Tasks: TailorMail

Ordered implementation plan for `design.md`. Each task is small enough to finish and test on its own. `_Req_` lists the requirements it satisfies. Tests are written with the code they cover, not at the end. Section numbers (for example "design 4.6") point to `design.md`.

## 1. Project foundation

- [x] 1.1 Create the monorepo layout from design section 2 (`backend/`, `web/`, `mobile/`, `packages/api-client/`, `deploy/k8s/`, `docs/`), a root `README.md` with setup steps, and `.gitignore` (Python, Node, Expo, `.env`). _Req: R11_
- [x] 1.2 Backend scaffold: `pyproject.toml` (FastAPI, SQLAlchemy 2, Alembic, asyncpg or psycopg, pydantic-settings, argon2-cffi, python-liquid, nh3, html2text, aiosmtplib, anthropic, itsdangerous, cryptography, structlog, email-validator, httpx; dev: pytest, pytest-asyncio, aiosmtpd, ruff, mypy), app factory in `app/main.py`, `GET /healthz`. _Req: R11.4_
- [x] 1.3 `app/config.py` with pydantic-settings for all variables in design section 7, including the `<NAME>_FILE` convention for Docker secrets; fail at start-up when a required secret is missing. Write `.env.example` with no real values. _Req: R7.6, R11.6_
- [x] 1.4 Database layer (`app/db.py`), Alembic setup, and a local `docker-compose.dev.yml` with Postgres for development and tests. Pytest fixtures that create a clean database per test session and roll back per test. _Req: R11_
- [x] 1.5 Structured JSON logging with `structlog` and a redaction processor for `authorization`, `x-api-key`, `password`, `token` and email body fields. Unit test the redaction. _Req: R11.8, R9.3_
- [x] 1.6 CI workflow (GitHub Actions or GitLab CI, matching where the repo is hosted): `ruff`, `mypy`, backend tests against a Postgres service, web and mobile lint and type-check, check that the generated API client is up to date. _Req: design 10_

## 2. Data model and migrations

- [x] 2.1 SQLAlchemy models and the first Alembic migration for `users` and `sessions`. _Req: R8_
- [x] 2.2 Models and migration for `recipients` (JSONB `fields`, status enum, GIN index) and `segments`. _Req: R1, R2, R5_
- [x] 2.3 Models and migration for `templates`, `campaigns` (including agent settings, `services_profile`, `cta_text`, `cta_url`, approval mode), and `weekly_contents` with its unique key. _Req: R3, R4, R6, R9_
- [x] 2.4 Models and migration for `runs` (snapshots, lock columns, unique key on campaign, ISO year, ISO week) and `messages` (unique key on campaign, recipient, ISO year, ISO week; `recipient_email` copy; nullable `recipient_id`). _Req: R6.4, R7.4_
- [x] 2.5 Models and migration for `agent_credentials`, `settings`, `device_tokens`, `notifications`, `audit_log`. _Req: R7.7, R8.4, R9.3, R10.4_
- [x] 2.6 Test that every migration applies on an empty database and that `alembic downgrade base` works. _Req: R11.3_

## 3. Authentication, roles and users

- [x] 3.1 Password hashing (Argon2id), access JWT (15 minutes) and refresh token with hashed storage and rotation (`services/auth.py`). Unit tests for expiry, rotation and reuse of a rotated token. _Req: R8.2, R8.10_
- [x] 3.2 Auth endpoints: login, refresh, logout, change-password; login rate limit (5 failures in 15 minutes per IP and per email). _Req: R8.2_
- [x] 3.3 `require_user` and `require_admin` dependencies that re-read the user on each request (so deactivation applies at once), and the single permission matrix in `services/permissions.py`. _Req: R8.1, R8.4, R8.5, R8.6, R8.7_
- [x] 3.4 First-admin bootstrap from environment variables with `must_change_password`, and the guard that blocks every other endpoint until the password is changed. _Req: R8.9_
- [x] 3.5 Admin user management endpoints (create, change role, deactivate, reset password). Deactivation revokes sessions and deletes device tokens. Last-admin protection with row locks. Tests including a concurrent attempt to demote the last two admins. _Req: R8.3, R8.8, R10.5_
- [x] 3.6 Audit helper called in the same transaction as each change, and the admin-only paginated `GET /audit`. Test that details never contain secrets. _Req: R8.10_
- [x] 3.7 Parametrised permission test: for every route and both roles, assert the allowed or 403 result against the matrix in design 4.1, and that a 403 changes no data. _Req: R8.7_

## 4. Recipients, segments and unsubscribe

- [x] 4.1 Recipient CRUD with email validation and lowercase storage; `status` not writable through the API. _Req: R1.1, R1.2, R1.5, R2.3_
- [x] 4.2 CSV import: parse, upsert by email, extra columns become custom fields, per-row rejection (invalid email, bad type, in-file duplicate), result report; limits of 10,000 rows and 5 MB. Never changes `status`. Tests with a mixed valid and invalid file. _Req: R1.3, R1.4, R2.3_
- [x] 4.3 Segments: filter model (type and equality on custom fields), evaluation query that excludes unsubscribed and bounced recipients, `GET /segments/{id}/count`, CRUD with admin-only delete. _Req: R5_
- [x] 4.4 Unsubscribe token (signed with `UNSUBSCRIBE_SECRET`), public `GET /u/{token}` confirmation page and `POST /u/{token}` that sets the status and turns pending messages to `skipped`. Invalid tokens return 404. _Req: R2.1, R2.2_
- [x] 4.5 Tests: unsubscribed recipient is excluded from segments and survives import and edit; a GET alone never unsubscribes. _Req: R2.2, R2.3_

## 5. Templates and rendering

- [x] 5.1 Liquid environment with strict undefined variables, the variable namespaces from design 4.4, and a function to list the variables a template references. _Req: R3.2_
- [x] 5.2 Template CRUD; saving fails with 422 when the `{{ agent.body }}` slot or `{{ unsubscribe_url }}` is missing. Admin-only delete. _Req: R2.1, R3.1_
- [x] 5.3 `POST /templates/validate` and the pre-run validation: check `recipient.*` variables against the segment's recipients and `content.*` variables against the week's content, ignoring variables with a `default` filter; the error names the variable and where it is missing. _Req: R3.3_
- [x] 5.4 HTML sanitiser with `nh3` allowlist (`p`, `br`, `ul`, `ol`, `li`, `strong`, `em`, `h3`, `a` with `https` and `mailto`) and plain-text generation with `html2text`. Tests with script tags, event attributes and `javascript:` links. _Req: R3.1, R9.6_
- [x] 5.5 Full email builder: frame plus sanitised agent body, `List-Unsubscribe` and `List-Unsubscribe-Post` headers, multipart message. _Req: R2.1, R7.1_

## 6. Weekly content and campaigns

- [x] 6.1 Weekly content endpoints (`GET` list and `PUT` by ISO year and week). Reject edits to past weeks or weeks whose run has started (409). _Req: R4.1, R4.4_
- [x] 6.2 Campaign CRUD with schedule validation (weekday, time, IANA timezone), agent settings, services profile and call to action. Operators may not set `approval_mode` or delete (403). Pause and resume endpoints. _Req: R6.1, R6.3, R8.4, R9.1, R9.7, R9.10_
- [x] 6.3 Content resolution function: use the week's content, or the latest earlier week when `reuse_last_content` is on, otherwise report "no content". Unit tests for each case. _Req: R4.2, R4.3_
- [x] 6.4 Scheduling service: latest occurrence at or before now in the campaign timezone, ISO week derivation, DST gap handling. Unit tests for DST changes and the ISO year boundary (for example 2026-12-28 to 2027-01-03). _Req: R6.1, R6.6_

## 7. AI agent

- [x] 7.1 `LLMProvider` protocol, `GeneratedEmail` model and a provider registry. Fake provider for tests. _Req: R9.2_
- [x] 7.2 `AnthropicProvider` using the `anthropic` SDK with a forced `write_email` tool, Pydantic validation of the result, user-readable `ProviderError`, and `verify()`. Contract tests with recorded responses (no network). _Req: R9.2, R9.4_
- [x] 7.3 Prompt builder: default logistics-sales role text for container import and export, `COMPANY OFFERING` section, fixed sales rules, fixed safety rules, and recipient plus weekly content as a JSON data block in the user message only. Tests that recipient fields never appear in the system prompt, and that an injection string in a recipient field stays inside the data block. _Req: R9.1, R9.6, R9.10, R9.11, R9.12, R9.13_
- [x] 7.4 Credentials storage: Fernet encryption, `PUT` that verifies before saving, `GET` returning only provider and the masked last four characters. Test that the token never appears in responses or logs. _Req: R9.3, R9.4_
- [x] 7.5 Generator: concurrency limit, token-bucket rate limit, 3 attempts with backoff, validation of empty, malformed or over-length output, per-run call cap that fails the remaining messages with a reason, and storing subject, HTML and text on the message. Tests with the fake provider for success, retry then success, 3 failures, and cap reached. _Req: R9.2, R9.9, R9.10, R9.14_
- [x] 7.6 Preview and send-test endpoints (`/campaigns/{id}/preview`, `/send-test`): generate for one recipient, no `messages` row, test send only to the given address with a `[TEST]` subject prefix. _Req: R3.4, R6.5, R9.8_

## 8. Sending

- [x] 8.1 SMTP sender with `aiosmtplib`, STARTTLS or TLS per settings, password from `SMTP_PASSWORD` only, connection reuse and reconnect. _Req: R7.6_
- [x] 8.2 Token-bucket rate limiter for sends (`send_rate_per_minute`). _Req: R7.7_
- [x] 8.3 Error mapping: temporary errors retried 3 times (1, 5 and 15 minutes) then `failed`; permanent recipient rejection sets message `bounced` and recipient `bounced`; authentication or other 5xx failure fails the run and leaves unsent messages `approved`. Tests with an `aiosmtpd` server configured to return each error. _Req: R2.4, R7.3_
- [x] 8.4 Admin settings endpoints for SMTP host, port, username, sender, rates and the agent call cap. _Req: R8.4, R7.6, R7.7_

## 9. Worker: scheduler and run execution

- [x] 9.1 Worker entry point with a 30-second tick. Scheduler inserts runs with `ON CONFLICT DO NOTHING`, status `scheduled` within 24 hours of the occurrence and `missed` after. Tests: repeated ticks create one run; paused campaigns create none; restart after 2 hours creates the run; restart after 30 hours marks it missed. _Req: R6.2, R6.3, R6.4, R6.6_
- [x] 9.2 Run claim with `FOR UPDATE SKIP LOCKED`, heartbeat lock and reclaim after 5 minutes. _Req: R6.4_
- [x] 9.3 Prepare step: resolve content (skip the run and notify when missing), validate the template, verify agent credentials (fail the run and notify when invalid), snapshot content, agent settings and template, evaluate the segment and insert `pending` messages idempotently. _Req: R4.3, R4.4, R5.2, R9.5_
- [x] 9.4 Generate step using the generator from 7.5, moving messages to `draft`. _Req: R9.2, R9.9_
- [x] 9.5 Approval flow: `review_first` sets the run to `awaiting_approval` and notifies; `auto_send` approves drafts automatically. Message endpoints to edit a draft (re-sanitised), approve, reject, and `approve-all`. _Req: R9.7, R10.3_
- [x] 9.6 Send step: re-check that each recipient is still active before sending (otherwise `skipped`), send with the rate limit, record status, timestamp and error, then compute totals and mark the run `completed`. _Req: R2.2, R7.2, R7.4, R7.5_
- [x] 9.7 `POST /runs/{id}/retry-failed` and run and message listing endpoints with totals and failure reasons. _Req: R7.5_
- [x] 9.8 End-to-end integration tests with the fake provider and the `aiosmtpd` server: review-first flow, auto-send flow, one recipient unsubscribing between generation and sending, one rendering failure that does not stop the others, retry-failed sending no duplicates, and a worker killed mid-run that resumes without double sends. _Req: R6.4, R7.2, R9.9_

## 10. Notifications and devices

- [x] 10.1 Notifications service: DB rows plus Expo push for `drafts_ready`, `run_failed`, `run_skipped_no_content`, `run_completed`; delete tokens reported as `DeviceNotRegistered`. Test with a mocked Expo endpoint. _Req: R10.4_
- [x] 10.2 Device endpoints `POST /devices` and `DELETE /devices/{token}`, and the notification list and mark-read endpoints. _Req: R10.4_

## 11. API client

- [x] 11.1 Export the OpenAPI schema and generate `packages/api-client` with `openapi-typescript` plus a small fetch wrapper with automatic token refresh. Add the "client is up to date" CI check. _Req: R10.2_

## 12. Web interface

- [x] 12.1 Vite, React and TypeScript scaffold with routing, TanStack Query, the API client, the sign-in page, forced password change, and role-aware navigation that hides admin-only pages. _Req: R8.1, R8.2, R8.9_
- [x] 12.2 Recipients page: table with filters, create and edit form, CSV import dialog that shows the created, updated and rejected report. _Req: R1_
- [x] 12.3 Segments and templates pages, including the template editor with live preview and validation errors. _Req: R3, R5_
- [x] 12.4 Campaigns page: schedule, agent settings, services profile and call to action, pause and resume; approval mode and delete shown to admins only. Preview and send-test actions. _Req: R6, R9_
- [x] 12.5 Weekly content page: list of weeks per campaign with edit for future weeks and the "reuse last content" indicator. _Req: R4_
- [x] 12.6 Runs pages: run list, run detail with totals and failed messages, draft review with edit, approve, reject and approve-all, retry failed. _Req: R7.5, R9.7_
- [x] 12.7 Admin pages: SMTP and limits settings, agent credentials form (masked display, verify on save), users, audit log. _Req: R8.3, R8.4, R9.3_
- [x] 12.8 Vitest and React Testing Library tests: operators do not see admin pages, the review screen approves and rejects, the import report renders. _Req: R8_

## 13. Mobile app

- [x] 13.1 Expo (managed) scaffold with `expo-router`, shared API client, `expo-secure-store` for the refresh token, sign-in and sign-out that clears local state, and automatic refresh on 401. _Req: R10.1, R10.2, R10.5_
- [x] 13.2 Campaigns screen with pause and resume, runs list and run detail with totals and failures. Screens show only what the role allows. _Req: R10.3, R10.2_
- [x] 13.3 Draft review screen: read, edit subject and body, approve, reject, approve all. _Req: R10.3_
- [x] 13.4 Preview and send-test screen, weekly content editor, and recipients search with view and edit of one recipient. _Req: R10.3_
- [x] 13.5 Push notifications: request permission, register the Expo token with the API, open the related run when a notification is tapped, unregister on sign-out. _Req: R10.4_
- [x] 13.6 Offline handling with NetInfo: disable state-changing actions, show stale markers on cached lists, refresh when the connection returns. Confirm no screen calls the import, users, settings, credentials or audit endpoints. _Req: R10.6, R10.7, R10.8_
- [x] 13.7 Jest and React Native Testing Library tests for sign-in, token refresh, offline state and draft approval. Manual device checklist for push on iOS and Android in `docs/mobile-checklist.md`. _Req: R10_
- [x] 13.8 EAS Build configuration with `development` and `internal` profiles, `API_BASE_URL` per profile in `app.config.ts`, and documentation for TestFlight and the Android internal track or APK. _Req: R10.9, R11.9_

## 14. Deployment

- [x] 14.1 `backend/Dockerfile` (multi-stage, non-root, one image for API and worker) and `web/Dockerfile` (build stage plus static files). _Req: R11.1_ **Note:** files written, but not built here because Docker is not installed on this machine.
- [x] 14.2 `docker-compose.yml` with `db`, `migrate`, `api`, `worker`, `caddy`, `backup`; internal network, only `caddy` publishes ports 80 and 443, health checks, `restart: unless-stopped`, log rotation options, Docker secrets via `*_FILE`. `Caddyfile` for the domain with automatic HTTPS, static web files and proxying `/api` and `/u`. _Req: R11.1, R11.2, R11.3, R11.4, R11.6_ **Note:** YAML parsed and ports checked by script; not started with Docker here.
- [x] 14.3 Backup service: daily `pg_dump -Fc` into a volume, deletion after `BACKUP_RETENTION_DAYS`. Test the script against a local database and perform a real restore. _Req: R11.5_
- [x] 14.4 `docs/operations.md`: VPS prerequisites (firewall 22, 80, 443), first deployment, first admin login, entering the agent token and SMTP settings, update procedure, backup and restore, known limit that asynchronous bounces are not processed. _Req: R11.5_
- [x] 14.5 Example Kubernetes manifests in `deploy/k8s/` (api and worker Deployments, migration Job, Service, Ingress with cert-manager annotation, ConfigMap, Secret template, single-node Postgres StatefulSet) validated in CI with `kubectl apply --dry-run=client`. _Req: R11.7_ **Note:** manifests parsed and checked for kind and name; `kubectl --dry-run` runs in CI only.
- [ ] 14.6 Smoke test on a clean VPS or local VM: `docker compose up -d`, sign in over HTTPS, a test send through a real SMTP account, and a campaign run with a real agent token. Record the result in `docs/operations.md`. _Req: R11.1, R11.2, R9.2, R7.1_ **Not done:** needs a real VPS, a domain, a real SMTP account and a real agent token. The same flow ran locally without Docker with `backend/scripts/smoke_local.py` (passes).

## 15. Final verification

- [x] 15.1 Walk every acceptance criterion in `requirements.md` and confirm a passing automated test or a documented manual check for each; list any gap in the README. _Req: R1 to R11_
- [x] 15.2 Security pass: no secrets in the repository or images (`git grep` and image scan), no secret in logs from a full end-to-end run, Postgres not reachable from outside the host, admin-only endpoints return 403 for operators. _Req: R8.7, R9.3, R11.2, R11.6, R11.8_ **Note:** the image scan and the outside check of port 5432 need Docker and the VPS and are not done (see `docs/acceptance-matrix.md`).

## 16. Interface language

- [x] 16.1 Typed dictionaries for English and Brazilian Portuguese (`web/src/i18n.tsx`; a missing Portuguese key fails `tsc`), language detection from the saved choice or the browser, selector on the sign-in page, menu and account page, translated statuses and dates, translated sign-in errors. Tests in `web/src/i18n.test.tsx` and `web/src/app.test.tsx`. _Req: R12_
