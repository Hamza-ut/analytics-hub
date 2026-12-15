from rest_framework.authentication import TokenAuthentication, SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.generics import ListAPIView, CreateAPIView, RetrieveDestroyAPIView

from .serializers import WorkflowSerializer, ProjectSerializer
from projects.models import Workflow, Project


class WorkflowList(ListAPIView):
    authentication_classes = [TokenAuthentication, SessionAuthentication]
    permission_classes = [IsAuthenticated]
    serializer_class = WorkflowSerializer

    def get_queryset(self):
        return Workflow.objects.all()


class CreateProject(CreateAPIView):
    authentication_classes = [TokenAuthentication, SessionAuthentication]
    permission_classes = [IsAuthenticated]
    serializer_class = ProjectSerializer


class ProjectsList(ListAPIView):
    authentication_classes = [TokenAuthentication, SessionAuthentication]
    permission_classes = [IsAuthenticated]
    serializer_class = ProjectSerializer

    def get_queryset(self):
        return Project.objects.visible_to(self.request.user).order_by("-created_at")


class ProjectDetail(RetrieveDestroyAPIView):
    authentication_classes = [TokenAuthentication, SessionAuthentication]
    permission_classes = [IsAuthenticated]
    serializer_class = ProjectSerializer
    lookup_field = "project_id"

    def get_queryset(self):
        return Project.objects.visible_to(self.request.user)
