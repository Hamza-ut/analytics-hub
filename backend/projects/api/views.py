from rest_framework.generics import ListAPIView
from rest_framework.viewsets import ModelViewSet

from projects.models import Project, Workflow

from .serializers import ProjectSerializer, WorkflowSerializer


class WorkflowList(ListAPIView):
    """GET workflows/ → active workflows only (one URL, so a generic view, not a ViewSet)"""

    serializer_class = WorkflowSerializer

    def get_queryset(self):
        return Workflow.objects.filter(is_active=True)


class ProjectViewSet(ModelViewSet):
    """
    Projects of the current user (superuser: all projects).

    POST   /               → create()   body {"workflow": "<name>"}, 400 if missing or inactive
    GET    /               → list()     newest first
    GET    <project_id>/   → retrieve()
    DELETE <project_id>/   → destroy()  also deletes its run and results (CASCADE)
    PUT/PATCH              → 405 (blocked by http_method_names)

    Before 2026-12-29 these were 3 separate generic views; see git commit 05de30c.
    """

    # no PUT/PATCH: projects change only via workflow runs
    http_method_names = ["get", "post", "delete"]
    serializer_class = ProjectSerializer
    lookup_field = "project_id"

    def get_queryset(self):
        # select_related = SQL JOIN on auth_user + projects_workflow, so the serializer's
        # user.username / workflow.display_name come in the same query.
        # Without it: 1 query for the projects + 2 per project (N+1 problem).
        return (
            Project.objects.visible_to(self.request.user)
            .select_related("user", "workflow")
            .order_by("-created_at")
        )
