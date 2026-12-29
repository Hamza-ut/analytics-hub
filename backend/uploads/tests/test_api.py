import tempfile
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse

from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from projects.models import Project, Workflow
from uploads.models import File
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
    """POST files/ → FileViewSet.create()"""

    def setUp(self):
        super().setUp()
        # upload uses the list URL (files/) with POST → create()
        self.url = reverse("uploads:file-list")

    def test_requires_login(self):
        fake = SimpleUploadedFile("data.csv", b"a,b\n1,2\n")  # name + content (bytes)
        response = self.client.post(self.url, {"file": fake})
        self.assertEqual(response.status_code, 401)

    def test_missing_file_returns_400(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.carol_token.key}")
        response = self.client.post(self.url, {})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["file"][0].code, "required")

    def test_bad_file_extension_returns_400(self):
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

        self.assertNotIn(
            "file", response.data
        )  # write_only: storage path is never shown

        file_obj = File.objects.get(upload_id=response.data["upload_id"])
        self.assertEqual(file_obj.user, self.carol)
        mock_task.delay.assert_called_once_with(file_obj.id)

    @patch("uploads.api.views.celery_upload_file_md5")
    def test_compressed_fastq_is_accepted(self, mock_task):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.carol_token.key}")
        fake = SimpleUploadedFile("reads.fastq.gz", b"@read1\nACGT\n+\nIIII\n")

        response = self.client.post(self.url, {"file": fake})

        self.assertEqual(response.status_code, 201)


class TestFileList(BaseAPITest):
    """GET files/ → FileViewSet.list()"""

    def setUp(self):
        super().setUp()
        self.url = reverse("uploads:file-list")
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
    """GET files/<id>/ → retrieve(), DELETE files/<id>/ → destroy(), PUT/PATCH → 405"""

    def setUp(self):
        super().setUp()
        self.carol_file = File.objects.create(
            user=self.carol, file="input/test/a.csv", original_filename="a.csv"
        )
        self.url = reverse(
            "uploads:file-detail", kwargs={"upload_id": self.carol_file.upload_id}
        )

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
        response = self.client.get(
            reverse("uploads:file-detail", kwargs={"upload_id": "unknown-id"})
        )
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

    # ModelViewSet has update(), but http_method_names blocks PUT → 405
    def test_update_not_allowed(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.carol_token.key}")
        response = self.client.put(self.url, {})
        self.assertEqual(response.status_code, 405)

    # ModelViewSet has partial_update(), but http_method_names blocks PATCH → 405
    def test_partial_update_not_allowed(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.carol_token.key}")
        response = self.client.patch(self.url, {})
        self.assertEqual(response.status_code, 405)


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class TestFileDownload(BaseAPITest):
    """GET files/<id>/download/ → FileViewSet.download()  (@action, detail=True)"""

    def setUp(self):
        super().setUp()
        self.content = b"a,b\n1,2\n"
        self.carol_file = File.objects.create(
            user=self.carol,
            file=SimpleUploadedFile("a.csv", self.content),
            original_filename="a.csv",
        )
        self.url = reverse(
            "uploads:file-download", kwargs={"upload_id": self.carol_file.upload_id}
        )

    def test_requires_login(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 401)

    def test_owner_can_download(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.carol_token.key}")
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        # the bytes: a FileResponse sends the file in chunks → join them back together
        self.assertEqual(b"".join(response.streaming_content), self.content)
        # the filename the browser will save it as
        self.assertIn('filename="a.csv"', response["Content-Disposition"])

    def test_other_user_gets_404(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.alice_token.key}")
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 404)

    def test_superuser_can_download(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.admin_token.key}")
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        # the bytes: a FileResponse sends the file in chunks → join them back together
        self.assertEqual(b"".join(response.streaming_content), self.content)
        # the filename the browser will save it as
        self.assertIn('filename="a.csv"', response["Content-Disposition"])

    def test_unknown_file_returns_404(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.admin_token.key}")
        response = self.client.get(
            reverse("uploads:file-download", kwargs={"upload_id": "upl_nope00"})
        )
        self.assertEqual(response.status_code, 404)

    def test_missing_file_on_disk_returns_404(self):
        # row in the database, but a plain string path writes nothing to disk
        ghost = File.objects.create(
            user=self.carol,
            file="nonexisting_path/nonexistent.file",
            original_filename="nonexistent.file",
        )
        url = reverse("uploads:file-download", kwargs={"upload_id": ghost.upload_id})

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.carol_token.key}")
        response = self.client.get(url)

        self.assertEqual(response.status_code, 404)


class TestFileStats(BaseAPITest):
    """GET files/stats/ → FileViewSet.stats()  (@action, detail=False)"""

    def setUp(self):
        super().setUp()
        # stats only reads the database → no real files needed, just rows with a known size
        File.objects.create(
            user=self.carol,
            file="input/test/a.csv",
            original_filename="a.csv",
            file_size=100,
        )
        File.objects.create(
            user=self.carol,
            file="input/test/b.csv",
            original_filename="b.csv",
            file_size=200,
        )
        File.objects.create(
            user=self.alice,
            file="input/test/c.csv",
            original_filename="c.csv",
            file_size=1000,
        )
        self.url = reverse("uploads:file-stats")

    def test_requires_login(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 401)

    def test_user_counts_only_own_files(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.carol_token.key}")
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["total_files"], 2)
        self.assertEqual(response.data["storage_used_bytes"], 300)

    def test_superuser_counts_all_files(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.admin_token.key}")
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["total_files"], 3)
        self.assertEqual(response.data["storage_used_bytes"], 1300)

    def test_user_without_files_gets_zeros(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.bob_token.key}")
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["total_files"], 0)
        self.assertEqual(response.data["storage_used_bytes"], 0)
