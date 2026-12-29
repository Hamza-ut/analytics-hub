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
│   ├── urls.py        root URLs: /admin/, /health/, /api/v1/ → api_router.py
│   ├── api_router.py  connects every app's API under /api/v1/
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
└── external_tools/    the analysis code itself (e.g. drc_timepoint/)
```

Every Django app has the same shape — `projects/` is the reference:

```
<app>/
├── models.py          data and business logic
├── api/               HTTP layer
│   ├── serializers.py
│   ├── views.py
│   └── urls.py        app_name = "<app>"; included by config/api_router.py
└── tests/
    └── test_api.py    API tests
```

The API version lives only in the URL prefix (`/api/v1/`, set in `config/urls.py`), not in folder names.

URLs are found in three steps: `config/urls.py` (root: `admin/`, `health/`, `api/v1/`) →
`config/api_router.py` (one line per app) → `<app>/api/urls.py` (the app's endpoints). Each app's URL names live
in its own namespace (`app_name`), so code refers to them as `"<app>:<name>"`, e.g.
`reverse("uploads:file-detail", kwargs={"upload_id": "upl_abc123"})` → `/api/v1/uploads/files/upl_abc123/`.

Views:
- everything about one model → a `ModelViewSet` registered on a `SimpleRouter` (`uploads/api/` is the
  reference). Verbs the model must not support are blocked with `http_method_names`; extra endpoints are
  `@action`s. The router names URLs `<basename>-list`, `<basename>-detail`, `<basename>-<action>`.
- one URL with rows of a table → a DRF generic view (e.g. `WorkflowList` in `projects/api/`).
- anything not tied to a model (login, logout, SSO config) → a plain `APIView` with `path()`.

Authentication and `IsAuthenticated` are global defaults Authentication and `IsAuthenticated` are global defaults
(`REST_FRAMEWORK` in `config/settings.py`); public views opt out with `authentication_classes = []` and `permission_classes = []`. Users only
see their own rows (`<Model>.objects.visible_to(user)`, superusers see all); anything else is a 404.

---

## API

All endpoints are under `/api/v1/`. Protected ones need **DRF token auth**: `Authorization: Token <key>`.

### Accounts

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| POST | `accounts/signup/` | — | register a new user |
| POST | `accounts/login/` | — | password login → returns the token |
| POST | `accounts/logout/` | ✓ | delete the token |
| GET | `accounts/user/` | ✓ | the logged-in user |
| GET | `accounts/sso/config/` | — | `{"sso_enabled": true/false}` |
| GET | `accounts/sso/login/` · `sso/callback/` · `sso/logout/` | — | SSO browser redirects, only when SSO is on — see [SSO.md](SSO.md) |

### Uploads

| Method | Endpoint | Auth | Description |
|---|---|---|---|
All served by `FileViewSet` (`uploads/api/views.py`).

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| POST | `uploads/files/` | ✓ | upload a file (multipart, field `file`; CSV, FASTQ, FASTQ.GZ, …; max 10 GB) → 201 |
| GET | `uploads/files/` | ✓ | the user's files, newest first |
| GET | `uploads/files/<upload_id>/` | ✓ | file metadata |
| DELETE | `uploads/files/<upload_id>/` | ✓ | delete a file → 204; 400 if a project uses it |
| GET | `uploads/files/<upload_id>/download/` | ✓ | download the file (streamed, original filename); 404 if missing on disk |
| GET | `uploads/files/stats/` | ✓ | `total_files`, `storage_used_bytes` / `_mb` / `_gb` |

PUT / PATCH → 405: file records are not editable.

After upload, a Celery task verifies the MD5: status `UPLOADING → UPLOADED` (or `FAILED`). Only `UPLOADED`
files can be attached to a project. A rejected upload returns 400 with an error code on `file`
(`required`, `invalid_extension`, `file_too_large`).

A file used by a project can't be deleted: the workflow's model points at it with `on_delete=PROTECT` (e.g.
`timepoint.Run.file`), so Django refuses (`ProtectedError`). Delete the project first — that deletes its run —
and the file is free. The file on disk is removed by a `post_delete` signal (`uploads/signals.py`).

### Projects

Projects are served by `ProjectViewSet` (registered with an empty prefix), workflows by `WorkflowList`.

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| GET | `projects/workflows/` | ✓ | active workflows (the ones a project can be created with) |
| POST | `projects/` | ✓ | create a project, body `{"workflow": "drctimepoint"}` (or `"strainqc"`) → 201 |
| GET | `projects/` | ✓ | the user's projects, newest first |
| GET | `projects/<project_id>/` | ✓ | project details and status |
| DELETE | `projects/<project_id>/` | ✓ | delete a project (and its run and results) → 204 |

PUT / PATCH → 405: projects change only through workflow runs.

Project status: `CREATED → QUEUED → RUNNING → SUCCESS / FAILED`.

### Workflows

Each workflow has the same three endpoints, under `workflows/timepoint/` (DRC Optimal Timepoint) and
`workflows/strainqc/` (Strain QC):

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| POST / GET | `config/<project_id>/` | ✓ | attach / read the run configuration |
| POST | `execute/<project_id>/` | ✓ | queue the analysis |
| GET | `results/<project_id>/` | ✓ | the results |

Timepoint configuration body:

```json
{
  "file": "upl_abc123",
  "group_fields": ["Condition", "Ratio"],
  "dose_field": "XMIC",
  "od_field": "Raw_od",
  "time_field": "hour",
  "top_n": 2
}
```

### A typical run

1. upload a file — `POST uploads/files/`
2. wait for `UPLOADED` — `GET uploads/files/<upload_id>/`
3. create a project — `POST projects/`
4. attach the configuration — `POST workflows/timepoint/config/<project_id>/`
5. start it — `POST workflows/timepoint/execute/<project_id>/`
6. poll the status — `GET projects/<project_id>/`
7. fetch the results — `GET workflows/timepoint/results/<project_id>/`

---

## Authentication

Two independent ways to log in; both end with the same DRF token for the frontend:

| Login | How | Code |
|---|---|---|
| **Password** | `POST accounts/login/` with username + password | `accounts/api/views.py` |
| **SSO** | browser goes to `accounts/sso/login/` → Keycloak → back | `accounts/sso.py`, `accounts/api/sso_*.py` |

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
docker compose exec backend python manage.py test --noinput               # everything
docker compose exec backend python manage.py test projects --noinput      # one app
docker compose exec backend python manage.py test projects.tests.test_api.TestProjectDetail   # one class
```

Tests live in each app's `tests/` package. Django finds every `test*.py` file there and runs it against a
separate, temporary database (`test_<DB_NAME>`, created and dropped on every run — your real data is never
touched). `--noinput` skips the "delete the old test database?" question if a previous run was interrupted.

Coverage today: `projects` and `uploads` (full API), `accounts` (SSO config only); workflows not yet.

Test conventions (see `uploads/tests/test_api.py`):

- one class per endpoint / action, with a docstring `VERB url → method()`; URL built with
  `reverse("<app>:<name>")` in `setUp` (router names: `file-list`, `file-detail`, `file-download`, …)
- blocked verbs are tested too (PUT / PATCH → 405)
- plain status numbers (`404`), not `status.HTTP_404_NOT_FOUND`
- helpers without HTTP get their own file, e.g. `uploads/tests/test_utils.py` (`SimpleTestCase`, no database)
- names say who and what: `test_other_user_gets_404`
- uploads write to a throwaway folder: `@override_settings(MEDIA_ROOT=tempfile.mkdtemp())`
- Celery is never really called: `@patch("uploads.api.views.celery_upload_file_md5")`

## Code checks

```bash
docker compose exec backend python -m pyflakes projects uploads accounts workflows   # unused imports, undefined names
```

No output = clean. (`import uploads.tasks` in `uploads/apps.py` is reported but intentional.)
