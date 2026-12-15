from django.urls import path, include

urlpatterns = [
    path("accounts/", include("accounts.api.urls")),
    path("uploads/", include("uploads.api.urls")),
    path("projects/", include("projects.api.urls")),
    path("workflows/timepoint/", include("workflows.timepoint.api.urls")),
    path("workflows/strainqc/", include("workflows.strainqc.api.urls")),
    # hand-built SSO (learning reference) lives in backend/learning/sso_handbuilt/, not plugged in
]
