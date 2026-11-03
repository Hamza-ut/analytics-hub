# analytics-hub

Internal analysis platform for the Bioengineering Department at the University of Tartu (EU-funded
biofoundry project, [digibio.ut.ee](https://digibio.ut.ee)).

Researchers upload data files, create projects and run analysis workflows on them. The first workflow is
**DRC Optimal Timepoint**, which finds the best measurement window in dose-response growth experiments;
**Strain QC** is the second. Analyses run locally through Celery; running them on the university HPC cluster
(Rocket, SLURM) is the next milestone.

---

## How it fits together

```
 Browser
   │
   ├── React app (frontend/, Vite dev server :5173)
   │        │  REST calls with a DRF token
   │        ▼
   └──▶ Django REST API (backend/, :8000) ──▶ PostgreSQL
            │                             ──▶ Redis ──▶ Celery worker (runs the analyses)
            │
            └── optional SSO login via Keycloak (:8180, separate project in ~/keycloak-dev)
```

| Part | Where | Docs |
|---|---|---|
| Backend — Django + DRF API, Celery, workflows | `backend/` | [backend/README.md](backend/README.md) |
| Single sign-on (Keycloak / OIDC) | `backend/` | [backend/SSO.md](backend/SSO.md) |
| Frontend — React + Vite single-page app | `frontend/` | [frontend/README.md](frontend/README.md) |

---

## Current state

| Area | Status |
|---|---|
| Backend API | working: accounts, uploads, projects, two workflows |
| Login | password login + optional SSO (switch `SSO_ENABLED`) |
| Frontend | working SPA, in active development; runs outside Docker |
| Execution | local (Celery). HPC executor is scaffolded but not wired in yet |
| Notifications | Slack and Microsoft Teams messages on workflow start / success / failure |

---

## Getting started

You need Docker (with Compose) and Node.js.

**1. Backend** (Django, Celery, PostgreSQL, Redis) — from the repository root:

```bash
cp backend/.env.example backend/.env      # then fill in SECRET_KEY, DB credentials, …
docker compose up -d
```

API on `http://localhost:8000/api/v1/`, admin on `http://localhost:8000/admin/`. On every start the backend
applies migrations, creates the superuser from `.env` and seeds the workflows.

**2. Frontend** — in a second terminal:

```bash
cd frontend
npm install
npm run dev                                # http://localhost:5173
```

**3. SSO (optional)** — start Keycloak from `~/keycloak-dev` and set `SSO_ENABLED=True` in `backend/.env`;
see [backend/SSO.md](backend/SSO.md).

Details — restarts, everyday commands, configuration: [backend/README.md](backend/README.md) and
[frontend/README.md](frontend/README.md).

---

## Repository layout

```
analytics-hub/
├── docker-compose.yml   backend, celery, db (PostgreSQL, host port 5434), inmemorydb (Redis)
├── backend/             Django + DRF API — see backend/README.md
├── frontend/            React + Vite app — see frontend/README.md
└── CLAUDE.md            context for the Claude Code assistant
```

---

## Tech stack

| Layer | Technology |
|---|---|
| Backend | Python 3.11, Django 5.2, Django REST Framework 3.17 |
| Database / queue | PostgreSQL, Redis, Celery 5.6 |
| Analysis | pandas, numpy, scipy, scikit-learn |
| SSO | Keycloak, OpenID Connect, mozilla-django-oidc |
| HPC (next milestone) | Paramiko (SSH) → Rocket cluster (SLURM) |
| Frontend | React 19, Vite, React Router, Axios, react-hook-form |
| Containers | Docker, Docker Compose |

---

## Roadmap

1. **HPC integration** — wire in the executor switch (`EXECUTOR_BACKEND`), submit jobs to Rocket via SLURM,
   poll for completion
2. **Frontend** — finish the SPA, then run it in Docker (Vite in dev, an nginx build in production)
3. **Production SSO** — register the client in the production Keycloak
4. **Token expiry** — short-lived tokens with refresh instead of non-expiring DRF tokens
5. **More workflows** from the biofoundry team
