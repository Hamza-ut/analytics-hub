import logging

from django.db.models import Count, ProtectedError, Sum
from django.http import FileResponse

from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response
from rest_framework.viewsets import ModelViewSet

from uploads.models import File
from uploads.tasks import celery_upload_file_md5

from .serializers import FileSerializer

logger = logging.getLogger(__name__)


class FileViewSet(ModelViewSet):
    """
    Files of the current user (superuser: all files).

    POST   files/                      → create()   upload, queues MD5 task
    GET    files/                      → list()     newest first
    GET    files/<upload_id>/          → retrieve()
    DELETE files/<upload_id>/          → destroy()  400 if a project uses the file
    GET    files/<upload_id>/download/ → download()
    GET    files/stats/                → stats()    count + total size
    PUT/PATCH                          → 405 (blocked by http_method_names)

    Before 2026-12-29 these were 5 separate generic views; see git commit 05de30c.
    """

    # no PUT/PATCH: file records are not editable
    http_method_names = ["get", "post", "delete"]
    serializer_class = FileSerializer
    lookup_field = "upload_id"

    def get_queryset(self):
        # lazy: describes the SQL, runs later when the serializer reads it.
        # select_related("user") = JOIN auth_user, so the serializer's user.username comes in
        # the same query (without it: 1 query + 1 per file, the N+1 problem).
        return (
            File.objects.visible_to(self.request.user)
            .select_related("user")
            .order_by("-uploaded_at")
        )

    def perform_create(self, serializer):
        file_instance = serializer.save()
        try:
            celery_upload_file_md5.delay(file_instance.id)
        except Exception as task_err:
            # file is saved; only the MD5 job failed to queue → it stays UPLOADING
            logger.warning(
                f"Could not queue MD5 task for file {file_instance.upload_id}: {task_err}"
            )

    def perform_destroy(self, instance):
        # Run.file is on_delete=PROTECT → ProtectedError → 400 instead of 500
        try:
            instance.delete()
        except ProtectedError:
            raise ValidationError(
                {"detail": "Cannot delete file: it is used by one or more projects."}
            )

    # detail=True: one file, <upload_id> in the URL
    @action(detail=True, methods=["get"])
    def download(self, request, *args, **kwargs):
        file_obj = self.get_object()
        try:
            opened = file_obj.file.open("rb")
        except FileNotFoundError:
            raise NotFound("File content is missing on the server.")
        return FileResponse(
            opened,
            as_attachment=True,
            filename=file_obj.original_filename,
        )

    # detail=False: about all files, no <id> in the URL
    @action(detail=False, methods=["get"])
    def stats(self, request, *args, **kwargs):
        files = self.get_queryset()
        stats = files.aggregate(total_files=Count("id"), total_size=Sum("file_size"))
        total_bytes = stats["total_size"] or 0  # no files → None → 0

        return Response(
            {
                "total_files": stats["total_files"],
                "storage_used_bytes": total_bytes,
                "storage_used_mb": round(total_bytes / (1024**2), 2),
                "storage_used_gb": round(total_bytes / (1024**3), 2),
            }
        )
