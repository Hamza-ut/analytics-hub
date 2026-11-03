# Single Sign-On (SSO)

Users can log in through an external identity provider — **Keycloak** — using **OpenID Connect (OIDC)**.
The backend uses the library **mozilla-django-oidc** (the same one labid-server uses) and ends every SSO
login by handing a normal **DRF token** to the React frontend. From then on the app behaves exactly as
after a password login.

- **Local development:** Keycloak in Docker at `http://localhost:8180`, realm **`utfake`** — see [Local Keycloak](#local-keycloak).
- **Production:** any Keycloak (or other OIDC provider) — only the `.env` values change — see [Production](#production).
- **Password login** (`/api/v1/accounts/login/`) keeps working next to SSO.

**Versions:** `mozilla-django-oidc==5.0.2`, `PyJWT==2.15.1`, `Django==5.2.17` (pinned in `requirements.txt`).

---

## On/off switch

SSO is **off unless** `.env` contains `SSO_ENABLED=True` (restart the backend after changing it).

| | `SSO_ENABLED=True` | off (default) |
|---|---|---|
| `mozilla_django_oidc` in `INSTALLED_APPS` | added | not loaded |
| `accounts.sso.SSOOIDCBackend` in `AUTHENTICATION_BACKENDS` | added | password backend only |
| `sso/login/`, `sso/callback/`, `sso/logout/` | exist | 404 |
| `GET /api/v1/accounts/sso/config/` | `{"sso_enabled": true}` | `{"sso_enabled": false}` |
| React login page | shows **Sign in with SSO** | no SSO button |
| React logout | also ends the Keycloak session | normal logout only |

If SSO is on but Keycloak is down, only the SSO login fails; password login and the rest of the app are
unaffected.

---

## How an SSO login works

```
React /login ── "Sign in with SSO"  (window.location: a real page navigation, NOT axios)
   │
   ▼  GET /api/v1/accounts/sso/login/           mozilla's OIDCAuthenticationRequestView
   │     makes state + nonce + PKCE secret, stores them in the Django session (oidc_states),
   │     redirects the browser to Keycloak's login page
   ▼
Keycloak login page — the user types their password HERE, never in our app
   │
   ▼  GET /api/v1/accounts/sso/callback/?state=…&code=…    our SSOCallbackView (mozilla's callback)
   │     mozilla: checks state → exchanges code (+ client secret + PKCE secret) for tokens
   │              → verifies the id_token (signature, exp) → checks nonce → calls userinfo
   │              → asks accounts.sso.SSOOIDCBackend "which Django user is this?"
   │              → user found and active?
   │     ours:    yes → login_success: DRF token → redirect to React /sso-landing?token=…
   │              no  → login_failure: redirect to React /login?sso_error=true
   ▼
React /sso-landing   login(token) → localStorage → /dashboard
```

The redirects to Keycloak and back must be **page navigations**: Keycloak recognises its users by its own
cookie, which the browser only sends when it actually goes there.

## How SSO logout works

```
React "Log out"  (AuthContext.logout)
   1. POST /api/v1/accounts/logout/     deletes the DRF token          (normal Logout view)
   2. clears localStorage
   3. GET  /api/v1/accounts/sso/config/ — is SSO on?
        on  → window.location → GET /api/v1/accounts/sso/logout/       (our SSOLogout)
                reads id_token from the session → clears the session
                → redirects to Keycloak's logout with id_token_hint
                → Keycloak ends ITS session → redirects to React /login
        off → done (the Navbar goes to /login)
```

Step 3 matters: without it Keycloak still remembers the user, and the next SSO click logs them back in
without a password. (labid has no such step.)

---

## What is stored where

| Where | What | Lifetime |
|---|---|---|
| **Django session** (cookie `digibio_sid`, table `django_session`) | during login: `oidc_states` (state, nonce, PKCE secret), `oidc_login_next`; after login: `oidc_id_token` (for logout) | until logout / session expiry |
| **DRF token** (table `authtoken_token`, browser `localStorage` key `userToken`) | proves who the user is on every API call (`Authorization: Token …`) | **never expires** (until logout deletes it) |
| **Keycloak session** (Keycloak's own cookie on its host) | "this browser is logged in at Keycloak" — single sign-on | Keycloak's realm settings (SSO Session Idle / Max) |

SSO does **not** log the user into a Django session (`login_success` is overridden); the session only
carries the OIDC values. Keycloak's access and refresh tokens are not stored or used after login.

---

## Which file does what

| Layer | File | What it does | labid equivalent |
|---|---|---|---|
| Values | `backend/.env` | SSO values: switch, client ID/secret, Keycloak addresses (not in git; template in `.env.example`) | `deploy/deployment.yaml` env |
| Settings | `config/auth.py` | `SSO_ENABLED` + turns `.env` values into Django settings + mozilla's behaviour settings | `labid/settings/auth.py` |
| Settings | `config/settings.py` | imports `config/auth.py` at the end; **if `SSO_ENABLED`** adds `mozilla_django_oidc` and the SSO backend | `labid/settings/base.py` |
| Logic | `accounts/sso.py` | `SSOOIDCBackend`: matches the Keycloak user to a Django user by **username** | `core/auth/sso.py` |
| Logic | `accounts/oidc.py` | hand-written OIDC helpers. Live use: `build_logout_url`; the rest is the learning reference | — |
| HTTP | `api/v1/accounts/sso_views.py` | `SSOCallbackView` (how a login ends) and `SSOLogout` | `core/api/sso.py` |
| HTTP | `api/v1/accounts/sso_urls.py` | `login/`, `callback/`, `logout/` (namespace `sso`) | `core/urls_sso.py` |
| HTTP | `api/v1/accounts/urls.py` | always `sso/config/`; **if `SSO_ENABLED`** `path("sso/", include(...sso_urls))` | `labid/urls.py` |
| HTTP | `api/v1/accounts/views.py` → `SSOConfig` | `{"sso_enabled": …}`; lives here so it works with SSO off | `core/api/sso.py` `SSOConfigView` |
| Frontend | `frontend/src/pages/Login.jsx` | asks `sso/config/`; shows **Sign in with SSO** only when enabled | labid-ui |
| Frontend | `frontend/src/sso_experiment/SsoLanding.jsx` | `/sso-landing`: takes `?token=`, calls `login(token)`, removes the URL from history | labid-ui `/sso-landing` |
| Frontend | `frontend/src/contexts/AuthContext.jsx` | `logout()`: token + localStorage, then Keycloak logout if SSO is on | — |
| Reference | `learning/sso_handbuilt/` | the whole flow written by hand, not plugged in — see [Learning reference](#learning-reference) | — |

### URLs

| URL | View | Called by | Exists |
|---|---|---|---|
| `/api/v1/accounts/sso/config/` | `SSOConfig` | React (`axios`) | always |
| `/api/v1/accounts/sso/login/` | mozilla `OIDCAuthenticationRequestView` | browser navigation (React button) | SSO on |
| `/api/v1/accounts/sso/callback/` | `SSOCallbackView` | browser navigation (sent by Keycloak) | SSO on |
| `/api/v1/accounts/sso/logout/` | `SSOLogout` | browser navigation (React logout) | SSO on |

---

## Settings

### `.env` — values

| Variable | Meaning | Who uses the address |
|---|---|---|
| `SSO_ENABLED` | `True` = SSO on; anything else / missing = off | — |
| `FRONTEND_URL` | React's base URL (`http://localhost:5173`) | our redirects to React |
| `OIDC_RP_CLIENT_ID` | our client's name in Keycloak | — |
| `OIDC_RP_CLIENT_SECRET` | our client's password (Keycloak → client → Credentials) | — |
| `OIDC_OP_AUTHORIZATION_ENDPOINT` | Keycloak login page | **browser** → `localhost` |
| `OIDC_OP_TOKEN_ENDPOINT` | code → tokens | **our server** → `host.docker.internal` |
| `OIDC_OP_JWKS_ENDPOINT` | Keycloak's public keys (token signatures) | **our server** → `host.docker.internal` |
| `OIDC_OP_USER_ENDPOINT` | userinfo (mozilla calls it with the access token) | **our server** → `host.docker.internal` |
| `OIDC_OP_ISSUER` | the realm's name, compared with each token's `iss` | nobody — copy **exactly** |
| `OIDC_OP_LOGOUT_ENDPOINT` | Keycloak logout page | **browser** → `localhost` |
| `OIDC_POST_LOGOUT_REDIRECT_URI` | where Keycloak sends the user after logout (`http://localhost:5173/login`) | **browser** |
| `OIDC_REDIRECT_URI` | callback address of the **hand-built reference code only**; mozilla builds its own from `OIDC_AUTHENTICATION_CALLBACK_URL` | — |

All Keycloak addresses come from the realm's **discovery page**,
`http://localhost:8180/realms/utfake/.well-known/openid-configuration`
(Keycloak admin → Realm settings → General → Endpoints → *OpenID Endpoint Configuration*).

### `config/auth.py` — decisions (same on every machine)

| Setting | Value | Why |
|---|---|---|
| `SSO_ENABLED` | from `.env`, default off | the switch above |
| `OIDC_RP_SIGN_ALGO` | `"RS256"` | library default is HS256, which would reject every Keycloak token |
| `OIDC_CREATE_USER` | `False` | only users that already exist in Django may log in (library default would create them) |
| `OIDC_USE_PKCE` | `True` | the Keycloak client requires PKCE S256 (library default is off) |
| `OIDC_STORE_ID_TOKEN` | `True` | keeps the id_token in `session["oidc_id_token"]` for `SSOLogout` |
| `OIDC_AUTHENTICATION_CALLBACK_URL` | `"sso:callback"` | URL **name** of the callback (`app_name` in `sso_urls.py` + path name); mozilla turns it into the `redirect_uri` |

Not set, so library defaults apply: `OIDC_RP_SCOPES = "openid email"` (Keycloak adds `profile` by default,
which provides `preferred_username`), `OIDC_USE_NONCE = True`.

### `config/settings.py`

```python
AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",  # password login (admin, Login API)
]
...
from config.auth import *            # at the end of the file
if SSO_ENABLED:
    INSTALLED_APPS += ["mozilla_django_oidc"]
    AUTHENTICATION_BACKENDS += ["accounts.sso.SSOOIDCBackend"]
```

---

## Who can log in

Two checks, both must pass:

1. **Keycloak** checks the password.
2. **Our app** checks the account: `SSOOIDCBackend` lowercases the Keycloak `preferred_username` and looks
   for a Django user with **exactly** that username; mozilla then only accepts **active** users.

Because `OIDC_CREATE_USER = False`, an admin creates the Django user first:

- **Same username as in Keycloak, in lowercase.** A Django user named `Hamza` would never match.
- For SSO-only users, **no usable password**, so nobody (not even the admin) can log in as them with a password:
  - Django admin → Users → Add user → *Password-based authentication: **Disabled***, or
  - `python manage.py shell -c "from django.contrib.auth.models import User; User.objects.create_user(username='name', email='name@example.com')"`
- To block someone: untick *Active* in the Django admin.

---

## Local Keycloak

Keycloak runs from its own folder, `~/keycloak-dev/` (own `docker-compose.yml` + `.env`), separate from
this project:

```bash
cd ~/keycloak-dev && docker compose up -d     # admin console: http://localhost:8180/admin
```

Client `analytics-hub` in realm `utfake`:

| Setting | Value |
|---|---|
| Client authentication | **On** (confidential: Django keeps the secret) |
| Authentication flow | **Standard flow** only |
| PKCE Method | **S256** |
| Valid redirect URIs | `http://localhost:8000/api/v1/accounts/sso/callback/` |
| Valid post logout redirect URIs | `http://localhost:5173/login` |

Every test user needs a password in Keycloak (*Users → user → Credentials*, Temporary **off**) **and** a
Django user with the same (lowercase) username.

### `localhost` vs `host.docker.internal`

The Django code runs **inside a container**, where `localhost` means the container itself:

- addresses the **browser** visits (login page, logout page, redirect URIs) → `localhost`
- addresses **our server** calls with `requests` (token, JWKS, userinfo) → `host.docker.internal`
- the **issuer** is only compared → copied exactly from the discovery page

In production all of these become one real hostname (e.g. `https://keycloak.example.org/...`).

### After changing `.env`

Django reads `.env` only at startup: `docker compose restart backend`.

---

## Production

1. Ask the Keycloak administrator for a **confidential client** in your realm with:
   redirect URI `https://<our-domain>/api/v1/accounts/sso/callback/`,
   post-logout URI `https://<our-frontend>/login`, PKCE S256, standard flow only.
2. Copy the endpoints from `https://<keycloak-host>/realms/<realm>/.well-known/openid-configuration`, plus
   the client secret, into the production environment under the same variable names; set `SSO_ENABLED=True`.
3. No code changes are needed.

---

## Known limitations

| Limitation | Effect | Possible improvement |
|---|---|---|
| DRF tokens never expire | a stolen token works until logout | SimpleJWT with short lifetimes + refresh (as labid) |
| Token travels in the `/sso-landing?token=…` URL | can end up in browser history/logs (`SsoLanding` removes it from history with `replace: true`) | one-time handoff code exchanged by an API call |
| `?sso_error=true` is not shown | a failed SSO login lands on the login page **without a message** | read the parameter in `Login.jsx` and show an error |
| `SsoLanding` sometimes ends on the home page instead of the dashboard | the token state updates a moment after `navigate()`; harmless | navigate once the token is set |

---

## Troubleshooting

| Symptom | Usual cause |
|---|---|
| No SSO button | `SSO_ENABLED` not `True`, or backend not restarted after changing `.env` |
| 404 on `sso/login/` | SSO is switched off |
| Keycloak: *Invalid parameter: redirect_uri* | callback address not in the client's *Valid redirect URIs* (exact match, trailing `/` included) |
| Keycloak: *Invalid redirect uri* on logout | post-logout address not in *Valid post logout redirect URIs* |
| Back on `/login` after Keycloak, nothing happens | `login_failure`: no Django user with that (lowercase) username, user inactive, or a token check failed — see `docker compose logs backend` |
| `NoReverseMatch` / 500 on `sso/login/` | `OIDC_AUTHENTICATION_CALLBACK_URL` doesn't match `app_name` + URL name in `sso_urls.py` |
| *Connection refused* during login | token/JWKS/userinfo address uses `localhost` instead of `host.docker.internal` |
| Every login rejected with an issuer error | `OIDC_OP_ISSUER` not exactly the discovery page's `issuer` |
| Logged in again without a password after logout | Keycloak's session is still alive: logout didn't reach `sso/logout/` |
| A `.env` change has no effect | backend not restarted |

---

## Learning reference

`backend/learning/sso_handbuilt/` holds the same flow **written by hand, without mozilla** (`SSOLogin`,
`SSOCallback`, `SSOLogout`, using the functions in `accounts/oidc.py`). It is **not plugged in**; it shows
what the library does internally. To run it again, add to `api/v1/api_router.py`:

```python
path("sso_experiment/", include("learning.sso_handbuilt.urls")),
```

Its callback is then `/api/v1/sso_experiment/sso-callback/` — the value of `OIDC_REDIRECT_URI` — which must
also be registered in Keycloak's *Valid redirect URIs*.

| Hand-built (`accounts/oidc.py`, `learning/sso_handbuilt/`) | mozilla-django-oidc |
|---|---|
| `SSOLogin` + `build_authorize_url` + `make_code_challenge` | `OIDCAuthenticationRequestView` |
| state check in `SSOCallback` | callback view (`oidc_states` in the session) |
| `exchange_code_for_tokens` | backend `get_token` |
| `verify_id_token` + nonce check | backend `verify_token` |
| `User.objects.get(username=…)` | `SSOOIDCBackend.filter_users_by_claims` |
| end of `SSOCallback` (DRF token → React) | `SSOCallbackView.login_success` |
| `build_logout_url` | — (not in the library; still used by `SSOLogout`) |
