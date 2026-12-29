from django.contrib.auth import get_user_model
from django.urls import reverse

from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from projects.models import Project, Workflow

User = get_user_model()


class BaseAPITest(APITestCase):
    def setUp(self):
        super().setUp()
        # two workflows
        self.wf1 = Workflow.objects.create(name="timepoint", display_name="Timepoint")
        self.wf2 = Workflow.objects.create(name="strainqc", display_name="StrainQC")

        # one super user and three regular users
        self.admin = User.objects.create_superuser(username="admin", password="pass")
        self.admin_token = Token.objects.create(user=self.admin)

        self.carol = User.objects.create_user(username="carol", password="pass")
        self.carol_token = Token.objects.create(user=self.carol)

        self.alice = User.objects.create_user(username="alice", password="pass")
        self.alice_token = Token.objects.create(user=self.alice)

        self.bob = User.objects.create_user(username="bob", password="pass")
        self.bob_token = Token.objects.create(user=self.bob)


class TestWorkflowList(BaseAPITest):
    """GET workflows/ → WorkflowList (generic ListAPIView)"""

    def setUp(self):
        super().setUp()
        self.url = reverse("projects:workflow-list")

    def test_requires_login(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 401)

    def test_user_sees_all_active_workflows(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.carol_token.key}")
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 2)

    def test_inactive_workflow_is_hidden(self):
        # same rule as project create: an inactive workflow can't be picked, so don't offer it
        self.wf2.is_active = False
        self.wf2.save()

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.carol_token.key}")
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        names = [w["name"] for w in response.data]
        self.assertEqual(names, [self.wf1.name])


class TestProjectCreate(BaseAPITest):
    """POST / → ProjectViewSet.create()"""

    def setUp(self):
        super().setUp()
        # create uses the list URL with POST → create()
        self.url = reverse("projects:project-list")

    def test_requires_login(self):
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, 401)

    def test_missing_workflow_returns_400(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.carol_token.key}")
        response = self.client.post(self.url, {})
        self.assertEqual(response.status_code, 400)

    def test_user_creates_project_with_valid_workflow(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.carol_token.key}")
        response = self.client.post(
            self.url,
            {"workflow": self.wf1.name},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        new_id = response.data["project_id"]
        project = Project.objects.get(project_id=new_id)
        self.assertEqual(project.user, self.carol)  # it belongs to carol
        self.assertEqual(project.workflow, self.wf1)  # with the workflow she asked for

    def test_inactive_workflow_returns_400(self):
        # switch the strainqc workflow off (only in the test database)
        self.wf2.is_active = False
        self.wf2.save()

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.carol_token.key}")
        response = self.client.post(
            self.url,
            {"workflow": self.wf2.name},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("workflow", response.data)  # the error is about the workflow
        self.assertFalse(
            Project.objects.filter(user=self.carol).exists()
        )  # nothing was saved


class TestProjectDetail(BaseAPITest):
    """GET <project_id>/ → retrieve(), DELETE <project_id>/ → destroy(), PUT/PATCH → 405"""

    def setUp(self):
        super().setUp()
        self.alice_project = Project.objects.create(user=self.alice, workflow=self.wf1)
        self.url = reverse(
            "projects:project-detail",
            kwargs={"project_id": self.alice_project.project_id},
        )

    def test_requires_login(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 401)

    def test_owner_can_view_own_project(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.alice_token.key}")
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["project_id"], self.alice_project.project_id)

    def test_other_user_gets_404(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.bob_token.key}")
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 404)

    def test_superuser_can_view_any_project(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.admin_token.key}")
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["project_id"], self.alice_project.project_id)

    def test_unknown_project_id_returns_404(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.admin_token.key}")
        response = self.client.get(
            reverse("projects:project-detail", kwargs={"project_id": "prj_abc"})
        )
        self.assertEqual(response.status_code, 404)

    def test_owner_can_delete_own_project(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.alice_token.key}")
        response = self.client.delete(self.url)
        self.assertEqual(response.status_code, 204)
        self.assertFalse(
            Project.objects.filter(project_id=self.alice_project.project_id).exists()
        )

    def test_other_user_cannot_delete_project(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.bob_token.key}")
        response = self.client.delete(self.url)
        self.assertEqual(response.status_code, 404)
        self.assertTrue(
            Project.objects.filter(project_id=self.alice_project.project_id).exists()
        )

    # ModelViewSet has update(), but http_method_names blocks PUT → 405
    def test_update_not_allowed(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.alice_token.key}")
        response = self.client.put(self.url, {})
        self.assertEqual(response.status_code, 405)

    # ModelViewSet has partial_update(), but http_method_names blocks PATCH → 405
    def test_partial_update_not_allowed(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.alice_token.key}")
        response = self.client.patch(self.url, {})
        self.assertEqual(response.status_code, 405)


class TestProjectList(BaseAPITest):
    """GET / → ProjectViewSet.list()"""

    def setUp(self):
        super().setUp()
        self.url = reverse("projects:project-list")
        # two timepoint projects created by regular users(admin count both and normal users see only their own)
        self.alice_project = Project.objects.create(user=self.alice, workflow=self.wf1)
        self.bob_project = Project.objects.create(user=self.bob, workflow=self.wf1)

    def test_requires_login(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 401)

    def test_normal_user_without_projects_gets_empty_list(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.carol_token.key}")
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [])

    def test_normal_user_sees_only_own_projects(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.alice_token.key}")
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["project_id"], self.alice_project.project_id)

    def test_superuser_sees_all_projects_newest_first(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.admin_token.key}")
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        # admin does not have any project, but he can see alice and bob projects
        self.assertEqual(len(response.data), 2)
        returned_ids = [p["project_id"] for p in response.data]
        self.assertIn(self.alice_project.project_id, returned_ids)
        self.assertIn(self.bob_project.project_id, returned_ids)

        # return decending projects
        dates = [p["created_at"] for p in response.data]
        self.assertEqual(dates, sorted(dates, reverse=True))
