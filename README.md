# tailormail

TailorMail sends recurring, personalized emails to clients and prospects of a logistics company
(mainly container import and export). An AI agent with a logistics-sales role writes each email from
the week's shared content and the recipient's own data.

Specification: `.kiro/specs/i-want-to-build-a/` (`requirements.md`, `design.md`, `tasks.md`).

## Layout

| Path | Content |
|---|---|
| `backend/` | FastAPI API and worker (Python 3.12, Postgres) |
| `web/` | Operator and admin web interface (React, Vite) |
| `mobile/` | Android and iOS app (Expo) |
| `packages/api-client/` | TypeScript client generated from the OpenAPI schema |
| `deploy/k8s/` | Example Kubernetes manifests |
| `docs/` | Operations guide and checklists |

## Backend development

```
cd backend
uv venv --python 3.12 && uv pip install -c requirements.lock -e ".[dev]"
cp ../.env.example ../.env   # fill in the values
.venv/bin/pytest             # uses DATABASE_URL, or an embedded Postgres (pgserver) when unset
.venv/bin/uvicorn app.main:app --reload
.venv/bin/python -m app.worker.main
```

## Documentation

| File | Content |
|---|---|
| `docs/operations.md` | Install on a VPS with Docker Compose, update, backup and restore, known limits |
| `docs/acceptance-matrix.md` | Every acceptance criterion with the test or manual check that covers it, and the open gaps |
| `docs/mobile-distribution.md` | Building the mobile app with EAS and handing it to testers |
| `docs/mobile-checklist.md` | Manual checks on real devices |
| `backend/scripts/smoke_local.py` | End-to-end check of the real API and worker without Docker |

## Tests

```
cd backend && .venv/bin/pytest                      # 221 tests
cd packages/api-client && npm test                  # shared client
cd web && npm test && npm run build
cd mobile && npm test
```

## Dependency versions

`backend/requirements.lock` pins every runtime package. The Docker image installs exactly these versions, and CI uses
them as constraints, so production runs what the tests ran. After changing dependencies in `pyproject.toml`:

```
cd backend && uv pip compile pyproject.toml --python-version 3.12 -o requirements.lock
```

## Known limits

See `docs/operations.md`. Asynchronous bounce emails (DSN) are not processed.
