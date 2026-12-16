from rest_framework.test import APITestCase
from django.contrib.auth import get_user_model
from rest_framework.authtoken.models import Token
from unittest.mock import patch
from uploads.models import File
import tempfile
from django.test import override_settings
from django.core.files.uploadedfile import SimpleUploadedFile
from projects.models import Workflow, Project
from workflows.timepoint.models import Run

User = get_user_model()


class BaseAPITest(APITestCase):
    def setUp(self):
        super().setUp()
        # one super user and three regular users
        self.admin = User.objects.create_superuser(username="admin", password="pass")
        self.admin_token = Token.objects.create(user=self.admin)

        self.carol = User.objects.create_user(username="carol", password="pass")
        self.carol_token = Token.objects.create(user=self.carol)

        self.alice = User.objects.create_user(username="alice", password="pass")
        self.alice_token = Token.objects.create(user=self.alice)

        self.bob = User.objects.create_user(username="bob", password="pass")
        self.bob_token = Token.objects.create(user=self.bob)


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class TestUpload(BaseAPITest):
    def setUp(self):
        super().setUp()
        self.url = "/api/v1/uploads/file/"

    def test_requires_login(self):
        fake = SimpleUploadedFile("data.csv", b"a,b\n1,2\n")  # name + content (bytes)
        response = self.client.post(self.url, {"file": fake})
        self.assertEqual(response.status_code, 401)

    def test_missing_file_returns_400(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.carol_token.key}")
        response = self.client.post(self.url, {})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["file"][0].code, "required")

    def test_bad_file_extension_return_400(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.carol_token.key}")
        fake = SimpleUploadedFile("data.xlsx", b"a,b\n1,2\n")  # name + content (bytes)
        response = self.client.post(self.url, {"file": fake})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["file"][0].code, "invalid_extension")

    # patch is to make sure not real celery/redis job runs
    @patch("uploads.api.views.celery_upload_file_md5")
    def test_user_uploads_valid_file(self, mock_task):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.carol_token.key}")
        fake = SimpleUploadedFile("data.csv", b"a,b\n1,2\n")
        response = self.client.post(self.url, {"file": fake})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["status"], "UPLOADING")

        file_obj = File.objects.get(upload_id=response.data["upload_id"])
        self.assertEqual(file_obj.user, self.carol)
        mock_task.delay.assert_called_once_with(file_obj.id)

    @patch("uploads.api.views.celery_upload_file_md5")
    def test_compressed_fastq_is_accepted(self, mock_task):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.carol_token.key}")
        fake = SimpleUploadedFile("reads.fastq.gz", b"@read1\nACGT\n+\nIIII\n")

        response = self.client.post(self.url, {"file": fake})

        self.assertEqual(response.status_code, 201)


class TestFilesList(BaseAPITest):
    def setUp(self):
        super().setUp()
        self.url = "/api/v1/uploads/all/"
        self.carol_file = File.objects.create(
            user=self.carol, file="input/test/a.csv", original_filename="a.csv"
        )
        self.alice_file = File.objects.create(
            user=self.alice, file="input/test/c.csv", original_filename="c.csv"
        )

    def test_requires_login(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 401)

    def test_user_sees_only_own_files(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.carol_token.key}")
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        ids = [f["upload_id"] for f in response.data]
        self.assertEqual(ids, [self.carol_file.upload_id])

    def test_superuser_can_view_all_files(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.admin_token.key}")
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 2)

        ids = [f["upload_id"] for f in response.data]
        self.assertIn(self.carol_file.upload_id, ids)
        self.assertIn(self.alice_file.upload_id, ids)

    def test_user_without_files_gets_empty_list(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.bob_token.key}")
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [])

    def test_superuser_sees_all_files_newest_first(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.admin_token.key}")
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        dates = [f["uploaded_at"] for f in response.data]
        self.assertEqual(dates, sorted(dates, reverse=True))


class TestFileDetail(BaseAPITest):
    def setUp(self):
        super().setUp()
        self.carol_file = File.objects.create(
            user=self.carol, file="input/test/a.csv", original_filename="a.csv"
        )
        self.url = f"/api/v1/uploads/file/{self.carol_file.upload_id}/"

    def test_requires_login(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 401)

    def test_owner_can_view_own_file(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.carol_token.key}")
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["upload_id"], self.carol_file.upload_id)

    def test_other_user_gets_404(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.alice_token.key}")
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 404)

    def test_superuser_can_view_any_file(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.admin_token.key}")
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)

    def test_unknown_file_returns_404(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.admin_token.key}")
        response = self.client.get("/api/v1/uploads/file/unknown-id/")
        self.assertEqual(response.status_code, 404)

    def test_owner_can_delete_own_file_if_not_used_in_project(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.carol_token.key}")
        response = self.client.delete(self.url)
        self.assertEqual(response.status_code, 204)
        self.assertFalse(
            File.objects.filter(upload_id=self.carol_file.upload_id).exists()
        )

    def test_other_user_cannot_delete_file(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.alice_token.key}")
        response = self.client.delete(self.url)
        self.assertEqual(response.status_code, 404)
        self.assertTrue(
            File.objects.filter(upload_id=self.carol_file.upload_id).exists()
        )

    def test_file_used_by_project_cannot_be_deleted(self):
        # 1. set up: make carol's file "in use" → workflow → project → run that uses the file
        workflow = Workflow.objects.create(name="timepoint", display_name="Timepoint")
        project = Project.objects.create(user=self.carol, workflow=workflow)
        Run.objects.create(
            project=project,
            file=self.carol_file,
            group_fields=["Condition"],
            dose_field="XMIC",
            od_field="Raw_od",
            time_field="hour",
        )

        # 2. act: carol tries to delete her own file
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.carol_token.key}")
        response = self.client.delete(self.url)

        # 3. check: refused, and the file is still there
        self.assertEqual(response.status_code, 400)
        self.assertTrue(
            File.objects.filter(upload_id=self.carol_file.upload_id).exists()
        )
