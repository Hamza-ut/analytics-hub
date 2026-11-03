import os

# SSO on/off switch (like labid's SSO_ENABLED). Off unless .env says SSO_ENABLED=True.
# When off: no mozilla app, no SSO backend, no SSO URLs, no SSO button (see settings.py, accounts/urls.py).
SSO_ENABLED = os.getenv("SSO_ENABLED", "False") == "True"

# SSO / OIDC, realm utfake (values come from backend/.env)
# These names are the ones mozilla-django-oidc reads;
FRONTEND_URL = os.getenv("FRONTEND_URL")

# who our app is
OIDC_RP_CLIENT_ID = os.getenv("OIDC_RP_CLIENT_ID")
OIDC_RP_CLIENT_SECRET = os.getenv("OIDC_RP_CLIENT_SECRET")
OIDC_REDIRECT_URI = os.getenv("OIDC_REDIRECT_URI")
OIDC_POST_LOGOUT_REDIRECT_URI = os.getenv("OIDC_POST_LOGOUT_REDIRECT_URI")

# Keycloak's addresses
OIDC_OP_AUTHORIZATION_ENDPOINT = os.getenv("OIDC_OP_AUTHORIZATION_ENDPOINT")
OIDC_OP_TOKEN_ENDPOINT = os.getenv("OIDC_OP_TOKEN_ENDPOINT")
OIDC_OP_JWKS_ENDPOINT = os.getenv("OIDC_OP_JWKS_ENDPOINT")
OIDC_OP_USER_ENDPOINT = os.getenv("OIDC_OP_USER_ENDPOINT")  # used by mozilla only
OIDC_OP_ISSUER = os.getenv("OIDC_OP_ISSUER")
OIDC_OP_LOGOUT_ENDPOINT = os.getenv("OIDC_OP_LOGOUT_ENDPOINT")

# mozilla-django-oidc behaviour (decisions, same on every machine)
OIDC_RP_SIGN_ALGO = "RS256"  # library default is HS256 → would reject Keycloak's tokens
OIDC_CREATE_USER = False  # only existing Django users may log in (like labid)
OIDC_USE_PKCE = True  # utfake requires PKCE (S256)
OIDC_STORE_ID_TOKEN = True  # keep id_token in session["oidc_id_token"] → our SSOLogout uses it as id_token_hint
OIDC_AUTHENTICATION_CALLBACK_URL = "sso:callback"
