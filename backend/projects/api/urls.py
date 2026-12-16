from django.urls import path
from . import views

app_name = "projects"

urlpatterns = [
    path("workflows/", views.WorkflowList.as_view(), name="workflow-list"),
    path("create/", views.CreateProject.as_view(), name="project-create"),
    path(
        "project/<str:project_id>/",
        views.ProjectDetail.as_view(),
        name="project-detail",
    ),
    path("all/", views.ProjectsList.as_view(), name="project-list"),
]
