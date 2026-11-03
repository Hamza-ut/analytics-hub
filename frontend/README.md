# Frontend

React single-page app for analytics-hub. It talks to the Django REST API in `../backend` and keeps the
logged-in user's DRF token in the browser.

**Stack:** React 19 · Vite · React Router 7 · Axios · react-hook-form · igv (genome viewer)

---

## Running it

The backend must be running (`docker compose up -d` in the repository root). Then:

```bash
npm install        # first time, and after package.json changes
npm run dev        # http://localhost:5173 — reloads on every save
```

| Script | What it does |
|---|---|
| `npm run dev` | development server with hot reload |
| `npm run build` | production build into `dist/` (static files) |
| `npm run preview` | serve the production build locally |
| `npm run lint` | ESLint |

The frontend runs outside Docker for now.

### Backend address

Set in `frontend/.env` (read by Vite at startup; restart `npm run dev` after changing it):

```
VITE_BACKEND_URL=http://localhost:8000
VITE_API_URL=http://localhost:8000/api/v1
```

`src/api/config.js` exports them as `BACKEND_URL` and `API_BASE_URL`, with these values as defaults.
There is no Vite proxy: the browser calls the backend directly, which the backend allows via CORS.

---

## Layout

```
src/
├── main.jsx              entry point: wraps the app in BackendStatusProvider and AuthProvider
├── App.jsx               all routes (public and protected)
├── api/                  one module per backend area (files, projects, workflows, results) + config.js
├── contexts/
│   ├── AuthContext.jsx       token + user, login(), logout()
│   └── BackendStatusContext.jsx  is the backend reachable? (banner when it isn't)
├── pages/                one component per route (Login, Signup, Dashboard, Upload, Project, …)
├── components/           shared pieces (Navbar, Sidebar, Footer) and workflow / upload / result components
├── sso_experiment/       SsoLanding.jsx — receives the token after an SSO login
├── learning/             practice sandbox (/practice), not part of the app
└── utils/                formatting helpers
```

---

## Routes

| Path | Page | Access |
|---|---|---|
| `/` | Home | public |
| `/login`, `/signup` | Login, Signup | only when logged out (`PublicOnlyRoute`) |
| `/sso-landing` | SsoLanding | public — the backend sends the browser here after SSO |
| `/dashboard` | → redirects to `/projects` | logged in |
| `/projects`, `/projects/new`, `/projects/timepoint` | Dashboard, Project, Timepoint | logged in |
| `/projects/:projectId`, `/projects/:projectId/results` | ProjectDetail, TimepointResults | logged in |
| `/uploads`, `/workflows` | Upload, Workflows | logged in |
| `/igv` | IgvViewer | public |
| `/practice` | learning sandbox | public |

Protected routes sit inside `AppLayout` in `App.jsx`, which sends you to `/login` when there is no token.

---

## Authentication

- **Password login** (`pages/Login.jsx`): `axios` POST to `accounts/login/` → `login(token)`.
- **SSO login** (only shown when the backend reports SSO on, via `accounts/sso/config/`): the button
  navigates the whole browser to the backend, which goes through Keycloak and comes back to `/sso-landing?token=…`;
  `SsoLanding` calls the same `login(token)`.
- **`login(token)`** (`AuthContext`) stores the token in `localStorage` (`userToken`) and loads the user from
  `accounts/user/`. API calls send it as `Authorization: Token <token>`.
- **`logout()`** deletes the token on the server, clears `localStorage`, and — when SSO is on — also sends the
  browser through the backend to end the Keycloak session.

SSO in detail: [../backend/SSO.md](../backend/SSO.md).
