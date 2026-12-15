import secrets
from django.db import models
from django.conf import settings


def generate_project_id():
    return f"prj_{secrets.token_hex(3).lower()}"


class Timestamped(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True  # ← "I am NOT a table"


class Workflow(Timestamped):
    workflow_id = models.CharField(
        max_length=20, unique=True, blank=True, editable=False
    )
    name = models.CharField(max_length=50, unique=True)
    display_name = models.CharField(max_length=100)
    description = models.TextField(blank=True)

    is_active = models.BooleanField(default=True)

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if not self.workflow_id:
            self.workflow_id = f"w{self.pk}"
            Workflow.objects.filter(pk=self.pk).update(workflow_id=self.workflow_id)

    def __repr__(self):
        return f"Workflow(workflow_id='{self.workflow_id}', name='{self.name}', display_name='{self.display_name}')"

    def __str__(self):
        return self.display_name


class ProjectQuerySet(models.QuerySet):
    def visible_to(self, user):
        if user.is_superuser:
            return self
        else:
            return self.filter(user=user)


class Project(Timestamped):
    objects = ProjectQuerySet.as_manager()

    class Status(models.TextChoices):
        CREATED = "CREATED", "Created"
        QUEUED = "QUEUED", "Queued"
        RUNNING = "RUNNING", "Running"
        FAILED = "FAILED", "Failed"
        SUCCESS = "SUCCESS", "Success"

    project_id = models.CharField(
        max_length=20, unique=True, default=generate_project_id, editable=False
    )
    workflow = models.ForeignKey(
        Workflow,
        on_delete=models.PROTECT,
        related_name="projects",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="projects",
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.CREATED
    )
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    duration = models.DurationField(null=True, blank=True)
    error_message = models.TextField(null=True, blank=True)
    executor_job_id = models.CharField(max_length=255, blank=True, null=True)

    def __repr__(self):
        return f"Project(id={self.id}, project_id='{self.project_id}', status='{self.status}')"

    def __str__(self):
        return self.project_id
