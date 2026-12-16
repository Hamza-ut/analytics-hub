import secrets
from django.db import models
from django.conf import settings


def generate_upload_id():
    return f"upl_{secrets.token_hex(3).lower()}"


def upload_file_path(instance, filename):
    return f"input/{instance.upload_id}/{filename}"


class FileQuerySet(models.QuerySet):
    def visible_to(self, user):
        if user.is_superuser:
            return self
        else:
            return self.filter(user=user)


class File(models.Model):
    objects = FileQuerySet.as_manager()

    class Status(models.TextChoices):
        UPLOADING = "UPLOADING", "Uploading/Processing"
        UPLOADED = "UPLOADED", "Uploaded & Verified"
        FAILED = "FAILED", "Failed"

    upload_id = models.CharField(
        max_length=20,
        unique=True,
        default=generate_upload_id,
        editable=False,
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="files"
    )
    file = models.FileField(upload_to=upload_file_path)
    original_filename = models.TextField()
    file_size = models.BigIntegerField(null=True, blank=True)
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.UPLOADING
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)
    md5 = models.CharField(max_length=64, null=True, blank=True)

    def __str__(self):
        return self.upload_id
