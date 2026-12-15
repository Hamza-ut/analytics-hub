from django.conf import settings
from django.shortcuts import redirect
from mozilla_django_oidc.views import OIDCAuthenticationCallbackView
from rest_framework.authtoken.models import Token
from rest_framework.views import APIView
from accounts.oidc import build_logout_url


# Like labid's SSOOIDCCallbackView (core/api/sso.py).
# Mozilla checks state, exchanges the code, verifies the token, checks the nonce,
# and asks our SSOOIDCBackend for the user. We only decide how it ENDS.
class SSOCallbackView(OIDCAuthenticationCallbackView):

    def login_success(self):
        token, _ = Token.objects.get_or_create(user=self.user)
        return redirect(f"{settings.FRONTEND_URL}/sso-landing?token={token.key}")

    def login_failure(self):
        return redirect(f"{settings.FRONTEND_URL}/login?sso_error=true")


class SSOLogout(APIView):
    authentication_classes = (
        []
    )  # a page navigation: no token header, no logged-in session
    permission_classes = []

    def get(self, request):  # GET: the browser is SENT here (window.location)
        id_token = request.session.pop("oidc_id_token", None)  # 1. read it FIRST
        request.session.flush()  # 2. then clear the session

        if not id_token:  # no SSO login in this browser (e.g. password login)
            return redirect(f"{settings.FRONTEND_URL}/login")

        return redirect(build_logout_url(id_token))  # 3. on to Keycloak's logout
