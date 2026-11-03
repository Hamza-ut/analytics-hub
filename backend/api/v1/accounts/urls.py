from django.conf import settings
from django.urls import include, path
from . import views

urlpatterns = [
    path("signup/", views.Signup.as_view(), name="signup"),
    path("login/", views.Login.as_view(), name="login"),
    path("logout/", views.Logout.as_view(), name="logout"),
    path("user/", views.UserDetail.as_view(), name="userdetail"),
    # always there: tells the frontend whether SSO is on (to show/hide the SSO button)
    path("sso/config/", views.SSOConfig.as_view(), name="sso_config"),
]

# SSO login/callback/logout exist only when SSO is switched on (SSO_ENABLED in .env)
if settings.SSO_ENABLED:
    urlpatterns += [
        path("sso/", include("api.v1.accounts.sso_urls")),  # /api/v1/accounts/sso/...
    ]
