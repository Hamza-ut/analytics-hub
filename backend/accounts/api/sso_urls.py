from django.urls import path
from mozilla_django_oidc.views import OIDCAuthenticationRequestView

from . import sso_views

# Like labid's core/urls_sso.py.
# Namespace "sso" → the callback's URL name is "sso:callback"
# (config/auth.py: OIDC_AUTHENTICATION_CALLBACK_URL = "sso:callback").
app_name = "sso"

urlpatterns = [
    # mozilla's login view, used as-is: makes state + nonce + PKCE, saves them, redirects to Keycloak
    # (= our hand-built SSOLogin + build_authorize_url + make_code_challenge)
    path("login/", OIDCAuthenticationRequestView.as_view(), name="login"),
    # mozilla's callback with our own ending: DRF token → React
    path("callback/", sso_views.SSOCallbackView.as_view(), name="callback"),
    path("logout/", sso_views.SSOLogout.as_view(), name="logout"),
]
