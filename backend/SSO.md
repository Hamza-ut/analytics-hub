# Single Sign-On (SSO)

Users can log in through an external identity provider — **Keycloak** — using **OpenID Connect (OIDC)**.
The backend uses the library **mozilla-django-oidc** (the same one labid-server uses) and ends every
SSO login by handing a normal **DRF token** to the React frontend, so after login the app behaves
exactly as after a password login.

- **Local development:** a Keycloak in Docker at `http://localhost:8180`, realm **`utfake`** (see [Local Keycloak](#local-keycloak)).
- **Production:** any Keycloak (or other OIDC provider) — only the `.env` values change, see [Production](#production).

Password login (`/api/v1/accounts/login/`) keeps working next to SSO.

**On/off switch:** `SSO_ENABLED=True` in `.env` (off when missing). When off, the app has **no SSO at all**:
mozilla isn't loaded, there's no SSO backend, no `sso/login|callback|logout` URLs, and React hides the SSO
button. `GET /api/v1/accounts/sso/config/` always answers `{"sso_enabled": true|false}` for the frontend.

---

## How an SSO login works

```
React /login ── "Sign in with SSO"  (window.location, a real page navigation, NOT axios)
   │
   ▼  GET /api/v1/accounts/sso/login/           mozilla's OIDCAuthenticationRequestView
   │     makes state + nonce + PKCE secret, stores them in the Django session,
   │     redirects the browser to Keycloak's login page
   ▼
Keycloak login page (the user types their password HERE, never in our app)
   │
   ▼  GET /api/v1/accounts/sso/callback/?state=…&code=…    our SSOCallbackView (mozilla's callback)
   │     mozilla: checks state → exchanges code (+ client secret + PKCE secret) for tokens
   │              → verifies the id_token signature → checks nonce → calls userinfo
   │              → asks accounts.sso.SSOOIDCBackend "which Django user is this?"
   │     ours:    login_success → DRF token → redirect to React /sso-landing?token=…
   │              login_failure → redirect to React /login?sso_error=true
   ▼
React /sso-landing    stores the token with login(token) (localStorage) → app
```

## How SSO logout works

```
React "Log out"  (AuthContext.logout)
   1. POST /api/v1/accounts/logout/     deletes the DRF token          (normal Logout view)
   2. clears localStorage
   3. window.location → GET /api/v1/accounts/sso/logout/               (our SSOLogout)
        reads id_token from the session → clears the session
        → redirects to Keycloak's logout with id_token_hint
   ▼
Keycloak ends ITS session → redirects to React /login
```

Step 3 matters: without it Keycloak still remembers the user, and the next SSO click logs them back in
without a password. (labid has no such step.)

---

## Which file does what

| Layer | File | What it does | labid equivalent |
|---|---|---|---|
| Values | `backend/.env` | SSO values: client ID/secret, Keycloak addresses (not in git) | `deploy/deployment.yaml` env |
| Settings | `config/auth.py` | turns `.env` values into Django settings + mozilla's behaviour settings | `labid/settings/auth.py` |
| Settings | `config/settings.py` | imports `config/auth.py` at the end; **if `SSO_ENABLED`** adds `mozilla_django_oidc` to `INSTALLED_APPS` and the SSO backend to `AUTHENTICATION_BACKENDS` | `labid/settings/base.py` |
| Logic | `accounts/sso.py` | `SSOOIDCBackend`: matches the Keycloak user to a Django user by **username** | `core/auth/sso.py` |
| Logic | `accounts/oidc.py` | hand-written OIDC helpers. Live use: `build_logout_url` (logout). The rest is the learning reference | — |
| HTTP | `api/v1/accounts/sso_views.py` | `SSOCallbackView` (how a login ends) and `SSOLogout` | `core/api/sso.py` |
| HTTP | `api/v1/accounts/sso_urls.py` | `sso/login/`, `sso/callback/`, `sso/logout/` (namespace `sso`) | `core/urls_sso.py` |
| HTTP | `api/v1/accounts/urls.py` | always: `sso/config/`; **if `SSO_ENABLED`**: `path("sso/", include(...sso_urls))` | `labid/urls.py` |
| HTTP | `api/v1/accounts/views.py` → `SSOConfig` | `{"sso_enabled": …}` for the frontend (works with SSO off) | `core/api/sso.py` `SSOConfigView` |
| Frontend | `frontend/src/pages/Login.jsx` | the "Sign in with SSO" button, shown only if `sso/config/` says enabled | labid-ui |
| Frontend | `frontend/src/sso_experiment/SsoLanding.jsx` | `/sso-landing`: takes `?token=` and calls `login(token)` | labid-ui `/sso-landing` |
| Frontend | `frontend/src/contexts/AuthContext.jsx` | `logout()` ends with the redirect to `sso/logout/` (only if SSO is enabled) | — |
| Reference | `learning/sso_handbuilt/` | the whole flow written by hand (not plugged in), see [below](#learning-reference) | — |

### URLs

| URL | View | Called by |
|---|---|---|
| `/api/v1/accounts/sso/config/` | `SSOConfig` (always present) | React (`axios`), to show/hide the button |
| `/api/v1/accounts/sso/login/` | mozilla `OIDCAuthenticationRequestView` | the browser (React button) |
| `/api/v1/accounts/sso/callback/` | `SSOCallbackView` | the browser, sent by Keycloak |
| `/api/v1/accounts/sso/logout/` | `SSOLogout` | the browser (React logout) |

All three are **page navigations**, not `axios` calls: the browser has to travel to Keycloak and back.

---

## Settings

### `.env` (values)

| Variable | Meaning | Who uses the address |
|---|---|---|
| `SSO_ENABLED` | `True` switches SSO on; anything else / missing = off | — |
| `FRONTEND_URL` | React's base URL (`http://localhost:5173`) | our redirects to React |
| `OIDC_RP_CLIENT_ID` | our client's name in Keycloak | — |
| `OIDC_RP_CLIENT_SECRET` | our client's password (Keycloak → client → Credentials) | — |
| `OIDC_OP_AUTHORIZATION_ENDPOINT` | Keycloak login page | **browser** → `localhost` |
| `OIDC_OP_TOKEN_ENDPOINT` | code → tokens | **our server** → `host.docker.internal` |
| `OIDC_OP_JWKS_ENDPOINT` | Keycloak's public keys (token signatures) | **our server** → `host.docker.internal` |
| `OIDC_OP_USER_ENDPOINT` | userinfo (mozilla calls it with the access token) | **our server** → `host.docker.internal` |
| `OIDC_OP_ISSUER` | the realm's name, compared with each token's `iss` | nobody; copy **exactly** |
| `OIDC_OP_LOGOUT_ENDPOINT` | Keycloak logout page | **browser** → `localhost` |
| `OIDC_POST_LOGOUT_REDIRECT_URI` | where Keycloak sends the user after logout (`http://localhost:5173/login`) | **browser** |
| `OIDC_REDIRECT_URI` | callback address — **only used by the hand-built reference code**; mozilla builds its own from `OIDC_AUTHENTICATION_CALLBACK_URL` | — |

All Keycloak addresses come from the realm's **discovery page**:
`http://localhost:8180/realms/utfake/.well-known/openid-configuration`
(Keycloak admin → Realm settings → General → Endpoints → *OpenID Endpoint Configuration*).

### `config/auth.py` (decisions, not per machine)

| Setting | Value | Why |
|---|---|---|
| `OIDC_RP_SIGN_ALGO` | `"RS256"` | library default is HS256, which would reject every Keycloak token |
| `OIDC_CREATE_USER` | `False` | only users that already exist in Django may log in (library default would create them) |
| `OIDC_USE_PKCE` | `True` | the Keycloak client requires PKCE S256 (library default is off) |
| `OIDC_STORE_ID_TOKEN` | `True` | keeps the id_token in `session["oidc_id_token"]` for `SSOLogout` |
| `OIDC_AUTHENTICATION_CALLBACK_URL` | `"sso:callback"` | URL **name** of the callback; mozilla turns it into the `redirect_uri` |

`config/settings.py` keeps both backends:

```python
AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",  # password login (admin, Login API)
    "accounts.sso.SSOOIDCBackend",                # SSO
]
```

---

## Who can log in

Two checks, both must pass:

1. **Keycloak** checks the password.
2. **Our app** checks the account: `SSOOIDCBackend` looks for a Django user whose `username` equals the
   Keycloak `preferred_username` (lowercased), and mozilla only accepts it if it is **active**.

Because `OIDC_CREATE_USER = False`, an admin must create the Django user first, with the same username as
in Keycloak. For SSO-only users, create them **without a usable password**, so nobody (not even the admin)
can log in as them with a password:

- Django admin → Users → Add user → *Password-based authentication: **Disabled*** (Django ≥ 5.1), or
- `python manage.py shell -c "from django.contrib.auth.models import User; User.objects.create_user(username='name', email='name@example.com')"`

To block someone: untick *Active* in the Django admin.

---

## Local Keycloak

Keycloak runs from its own folder, `~/keycloak-dev/` (its own `docker-compose.yml` + `.env`), separate
from this project:

```bash
cd ~/keycloak-dev && docker compose up -d     # http://localhost:8180/admin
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
Django user with the same username.

### `localhost` vs `host.docker.internal`

The Django code runs **inside a container**, where `localhost` means the container itself. So:

- addresses the **browser** visits (login page, logout page, redirect URIs) → `localhost`
- addresses **our server** calls with `requests` (token, JWKS, userinfo) → `host.docker.internal`
- the **issuer** is only compared → copied exactly from the discovery page

In production all of these become one real hostname (e.g. `https://keycloak.example.org/...`).

### After changing `.env`

Django reads `.env` only when it starts, so: `docker compose restart backend`.

---

## Production

1. Ask the Keycloak administrator for a **confidential client** in your realm with:
   redirect URI `https://<our-domain>/api/v1/accounts/sso/callback/`,
   post-logout URI `https://<our-frontend>/login`, PKCE S256, standard flow only.
2. Put the values from `https://<keycloak-host>/realms/<realm>/.well-known/openid-configuration` and the
   client secret into the production environment, with the same variable names as above.
3. No code changes are needed.

---

## Troubleshooting

| Symptom | Usual cause |
|---|---|
| Keycloak: *Invalid parameter: redirect_uri* | callback address not in the client's *Valid redirect URIs* (must match exactly, trailing `/` included) |
| Keycloak: *Invalid redirect uri* on logout | post-logout address not in *Valid post logout redirect URIs* |
| Lands on `/login?sso_error=true` | no Django user with that username, user inactive, or a token check failed; see `docker compose logs backend` |
| `NoReverseMatch` / 500 on `sso/login/` | `OIDC_AUTHENTICATION_CALLBACK_URL` doesn't match `app_name` + URL name in `sso_urls.py` |
| *Connection refused* during login | token/JWKS/userinfo address uses `localhost` instead of `host.docker.internal` |
| Every login rejected with an issuer error | `OIDC_OP_ISSUER` not exactly the discovery page's `issuer` |
| Logs in again without asking for a password | Keycloak's session is still alive: logout didn't reach `sso/logout/` |
| A `.env` change has no effect | backend not restarted |

---

## Learning reference

`backend/learning/sso_handbuilt/` holds the same flow **written by hand, without mozilla**
(`SSOLogin`, `SSOCallback`, `SSOLogout`, using the functions in `accounts/oidc.py`). It is **not plugged
in** to the URLs; it is kept to show what the library does internally. To run it again, add to
`api/v1/api_router.py`:

```python
path("sso_experiment/", include("learning.sso_handbuilt.urls")),
```

and register its callback (`OIDC_REDIRECT_URI`) in Keycloak.

| Hand-built (`accounts/oidc.py`, `learning/sso_handbuilt/`) | mozilla-django-oidc |
|---|---|
| `SSOLogin` + `build_authorize_url` + `make_code_challenge` | `OIDCAuthenticationRequestView` |
| state check in `SSOCallback` | callback view (`oidc_states` in the session) |
| `exchange_code_for_tokens` | backend `get_token` |
| `verify_id_token` + nonce check | backend `verify_token` |
| `User.objects.get(username=…)` | `SSOOIDCBackend.filter_users_by_claims` |
| end of `SSOCallback` (DRF token → React) | `SSOCallbackView.login_success` |
| `build_logout_url` | — (not in the library; still used by `SSOLogout`) |
