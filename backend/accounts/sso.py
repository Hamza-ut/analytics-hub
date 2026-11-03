from mozilla_django_oidc.auth import OIDCAuthenticationBackend


# Like labid's SSOOIDCBackend (core/auth/sso.py).
# Mozilla does the OIDC work; we only decide which Django user the Keycloak person is.
class SSOOIDCBackend(OIDCAuthenticationBackend):

    def filter_users_by_claims(self, claims):
        username = claims.get("preferred_username", "").lower()

        if not username:
            return self.UserModel.objects.none()

        return self.UserModel.objects.filter(username=username)
