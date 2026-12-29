from django.urls import path

from rest_framework.routers import SimpleRouter

from . import views

app_name = "projects"

router = SimpleRouter()
router.register("", views.ProjectViewSet, basename="project")

urlpatterns = [path("workflows/", views.WorkflowList.as_view(), name="workflow-list")]

# router after path(): with prefix "", "workflows/" would otherwise match <project_id>/
urlpatterns += router.urls
