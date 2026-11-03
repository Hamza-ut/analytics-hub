from django.urls import path, include

urlpatterns = [
    path("accounts/", include("api.v1.accounts.urls")),
    path("uploads/", include("api.v1.uploads.urls")),
    path("projects/", include("api.v1.projects.urls")),
    path("workflows/timepoint/", include("api.v1.workflows.timepoint.urls")),
    path("workflows/strainqc/", include("api.v1.workflows.strainqc.urls")),
    # hand-built SSO (learning reference) lives in backend/learning/sso_handbuilt/, not plugged in
]
