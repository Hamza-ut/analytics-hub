import logging

from django.db.models import Count, ProtectedError, Sum
from django.http import FileResponse

from rest_framework.exceptions import ValidationError
from rest_framework.generics import (
    CreateAPIView,
    ListAPIView,
    RetrieveAPIView,
    RetrieveDestroyAPIView,
)
from rest_framework.response import Response
from rest_framework.views import APIView

from uploads.models import File
from uploads.tasks import celery_upload_file_md5

from .serializers import FileSerializer

logger = logging.getLogger(__name__)


class Upload(CreateAPIView):
    serializer_class = FileSerializer

    def perform_create(self, serializer):
        file_instance = serializer.save()
        try:
            celery_upload_file_md5.delay(file_instance.id)
        except Exception as task_err:
            # file is saved; only the MD5 job failed to queue → it stays UPLOADING
            logger.warning(
                f"Could not queue MD5 task for file {file_instance.upload_id}: {task_err}"
            )


class FilesList(ListAPIView):
    serializer_class = FileSerializer

    def get_queryset(self):
        return File.objects.visible_to(self.request.user).order_by("-uploaded_at")


class FileDetail(RetrieveDestroyAPIView):
    serializer_class = FileSerializer

    lookup_field = "upload_id"

    def get_queryset(self):
        return File.objects.visible_to(self.request.user)

    def perform_destroy(self, instance):
        try:
            instance.delete()
        except ProtectedError:
            raise ValidationError(
                {"detail": "Cannot delete file: it is used by one or more projects."}
            )


class FileDownload(RetrieveAPIView):
    lookup_field = "upload_id"

    def get_queryset(self):
        return File.objects.visible_to(self.request.user)

    # default retrieve sends json at the end that's why custom retrieve is written
    def retrieve(self, request, *args, **kwargs):
        # get the file row from db
        file_obj = self.get_object()
        # file response downloads the file (bigger file in chunks)
        return FileResponse(
            file_obj.file.open("rb"),
            as_attachment=True,
            filename=file_obj.original_filename,
        )


class FileStats(APIView):
    def get(self, request):
        files = File.objects.visible_to(request.user)  # only what you may see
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
