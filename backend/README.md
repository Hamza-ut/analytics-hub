# Backend

Django REST API for analytics-hub: user accounts, file uploads, projects, and analysis workflows that run
locally (Celery) or on an HPC cluster (SLURM).

**Stack:** Python 3.11 · Django 5.2 · Django REST Framework 3.17 · PostgreSQL · Celery + Redis ·
mozilla-django-oidc (SSO)

---

## Quick start (Docker)

From the repository root:

```bash
docker compose up -d          # backend :8000, celery, postgres, redis
docker compose logs -f backend
```

On every start, `entrypoint.sh` applies migrations, creates the superuser from `.env` (if missing) and seeds
the workflows (`manage.py ensure_workflows`). Code changes reload automatically (`./backend` is mounted).

| URL | What |
|---|---|
| `http://localhost:8000/api/v1/` | REST API |
| `http://localhost:8000/admin/` | Django admin |
| `http://localhost:8000/health/` | health check |

Database from the host (e.g. DBeaver): `localhost:5434`.

### When to restart what

| You changed… | Run |
|---|---|
| a `.py` file | nothing — reloads by itself |
| `backend/.env` | `docker compose restart backend` (`.env` is only read at startup) |
| `requirements.txt` | `docker compose up -d --build` |
| a crash at startup (import error, bad setting) that you fixed | `docker compose restart backend` |

### Everyday commands

```bash
docker compose exec backend python manage.py shell         # Django shell
docker compose exec backend python manage.py makemigrations
docker compose exec backend python manage.py migrate
docker compose exec backend python manage.py test
```

---

## Layout

```
backend/
├── config/            project settings, root URLs, Celery app, WSGI
│   ├── settings.py
│   ├── auth.py        SSO settings (imported at the end of settings.py)
│   └── hpc.py         EXECUTOR_BACKEND + HPC_* settings (imported at the end of settings.py)
├── accounts/          users & auth: SSO backend (sso.py), OIDC helpers (oidc.py)
├── uploads/           File model — uploaded data files
├── projects/          Workflow + Project models, workflow seeding command
├── workflows/
│   ├── timepoint/     DRC optimal-timepoint workflow (Run, Result)
│   └── strainqc/      Strain QC workflow (StrainQCConfig, StrainQCResult)
├── executors/         where jobs run: local/ (Celery) or hpc/ (SSH + SLURM), via factory.py + EXECUTOR_BACKEND
│                      (note: not wired in yet — the timepoint view calls Celery directly)
├── external_tools/    the analysis code itself (e.g. drc_timepoint/)
├── api/v1/            HTTP layer: views, serializers and URLs per area
└── learning/          reference code kept for learning — not plugged into the app
```

Each Django app keeps its **models and logic**; the matching **views/serializers/URLs** live under
`api/v1/<area>/`.

---

## API

All endpoints are under `/api/v1/` and use **DRF token auth** (`Authorization: Token <key>`), except login,
signup and the SSO redirects.

| Prefix | Endpoints |
|---|---|
| `accounts/` | `signup/`, `login/`, `logout/`, `user/`, `sso/config/` · when SSO is on: `sso/login/`, `sso/callback/`, `sso/logout/` |
| `uploads/` | `file/`, `file/<upload_id>/`, `file/<upload_id>/download/`, `all/`, `stats/` |
| `projects/` | `workflows/`, `create/`, `all/` |
| `workflows/timepoint/` | `config/<project_id>/`, `execute/<project_id>/`, `results/<project_id>/` |
| `workflows/strainqc/` | `config/<project_id>/`, `execute/<project_id>/`, `results/<project_id>/` |

---

## Authentication

Two independent ways to log in; both end with the same DRF token for the frontend:

| Login | How | Code |
|---|---|---|
| **Password** | `POST accounts/login/` with username + password | `api/v1/accounts/views.py` |
| **SSO** | browser goes to `accounts/sso/login/` → Keycloak → back | `accounts/sso.py`, `api/v1/accounts/sso_*.py` |

SSO is modular and switchable: `SSO_ENABLED=True` in `.env` turns it on; when off (the default) there is no
SSO button, URL or backend at all. If Keycloak is down while SSO is on, only the SSO login fails — password
login, logout and the rest of the app are unaffected.

**→ SSO in detail (flow, files, settings, Keycloak setup, troubleshooting): [SSO.md](SSO.md)**

---

## Configuration

All configuration comes from `backend/.env` (not in git; start from `.env.example`).

| Area | Variables |
|---|---|
| Django | `ENV` (`dev` / `prod` / `ci`), `DEBUG`, `SECRET_KEY`, `ALLOWED_HOSTS` |
| Database | `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` · Postgres container: `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` |
| Admin user | `DJANGO_SUPERUSER_USERNAME`, `DJANGO_SUPERUSER_EMAIL`, `DJANGO_SUPERUSER_PASSWORD` (created on startup) |
| Celery | `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND` |
| Execution | `EXECUTOR_BACKEND` (`localserver` or `hpc`) · HPC: `HPC_HOST`, `HPC_USERNAME`, `HPC_PRIVATE_KEY_PATH`, `HPC_*` paths — read in `config/hpc.py` |
| Notifications | `SLACK_WEBHOOK_URL`, `TEAMS_WEBHOOK_URL` |
| SSO | `SSO_ENABLED` (on/off), `FRONTEND_URL`, `OIDC_*` — see [SSO.md](SSO.md#settings) |

---

## Data model

| Model | App | Purpose |
|---|---|---|
| `User` | Django built-in | account; SSO users are matched to it by username |
| `File` | `uploads` | an uploaded data file |
| `Workflow` | `projects` | a registered analysis workflow (seeded on startup) |
| `Project` | `projects` | one analysis run of a workflow on the user's files |
| `Run`, `Result` | `workflows.timepoint` | timepoint workflow configuration and results |
| `StrainQCConfig`, `StrainQCResult` | `workflows.strainqc` | Strain QC configuration and results |

---

## Running without Docker

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # then point DB_HOST etc. at your local services
python manage.py migrate
python manage.py runserver
```

Celery (separate terminal): `celery -A config worker -l info`

Inside Docker the app is reached via service names (`db`, `inmemorydb`); outside Docker use `localhost`.

The local `.venv` is also what VS Code uses for autocompletion — after changing `requirements.txt`, run
`pip install -r requirements.txt` there too.

---

## Tests

```bash
docker compose exec backend python manage.py test
```

Note: the two tests in `accounts/tests.py` predate the move to a DRF-only API (they look for a `home`
page that no longer exists) and currently fail.
