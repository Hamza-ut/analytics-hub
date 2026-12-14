from rest_framework.test import APITestCase


class SSOConfigTests(APITestCase):
    def test_sso_config_is_public(self):
        response = self.client.get("/api/v1/accounts/sso/config/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("sso_enabled", response.data)
