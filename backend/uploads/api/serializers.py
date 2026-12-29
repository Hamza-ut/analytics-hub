from rest_framework import serializers

from uploads.models import File
from uploads.utils import allowed_extension_and_size_check


class FileSerializer(serializers.ModelSerializer):
    # show the username instead of the user id
    user = serializers.ReadOnlyField(source="user.username")

    class Meta:
        model = File
        fields = [
            "upload_id",
            "file",
            "original_filename",
            "file_size",
            "status",
            "md5",
            "uploaded_at",
            "user",
        ]
        read_only_fields = [
            "upload_id",
            "file_size",
            "status",
            "md5",
            "original_filename",
            "uploaded_at",
            "user",
        ]
        # file: needed as upload input, but not shown in responses (the /media/ path isn't served
        # and would only reveal the folder layout; downloads go through files/<id>/download/)
        extra_kwargs = {"file": {"write_only": True}}

    def validate_file(self, value):
        is_valid, error_code, error_msg = allowed_extension_and_size_check(value)
        if not is_valid:
            raise serializers.ValidationError(error_msg, code=error_code)
        return value

    def create(self, validated_data):
        uploaded_file = validated_data["file"]
        user = self.context["request"].user

        # save now; the MD5 is calculated later by the Celery task (see perform_create)
        return File.objects.create(
            user=user,
            file=uploaded_file,
            original_filename=uploaded_file.name,
            file_size=uploaded_file.size,
            status=File.Status.UPLOADING,
        )
