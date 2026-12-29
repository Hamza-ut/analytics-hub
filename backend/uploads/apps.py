from django.apps import AppConfig


class UploadsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "uploads"

    def ready(self):
        # connect the post_delete signal (removes the file from disk)
        import uploads.signals  # noqa

        # load tasks so Celery registers them on startup
        import uploads.tasks  # noqa
