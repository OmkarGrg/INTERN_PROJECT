
from django.test import TestCase, RequestFactory
from uuid import uuid4
from unittest.mock import Mock
from common.tenant import get_tenant_id


class TenantTest(TestCase):

    def setUp(self):
        self.factory = RequestFactory()
        self.tenant_id = uuid4()

    def test_get_tenant_id_from_header(self):
        request = self.factory.get(
            "/",
            HTTP_X_TENANT_ID=str(self.tenant_id)
        )
        request.user = None

        result = get_tenant_id(request)

        self.assertEqual(result, self.tenant_id)

    def test_invalid_tenant_id(self):
        request = self.factory.get(
            "/",
            HTTP_X_TENANT_ID="invalid-id"
        )
        request.user = None

        result = get_tenant_id(request)

        self.assertIsNone(result)

    def test_missing_tenant_id(self):
        request = self.factory.get("/")
        request.user = None

        result = get_tenant_id(request)

        self.assertIsNone(result)

    def test_get_tenant_id_from_authenticated_user(self):
        request = self.factory.get("/")

        user = Mock()
        user.is_authenticated = True
        user.tenant_id = self.tenant_id

        request.user = user

        result = get_tenant_id(request)

        self.assertEqual(result, self.tenant_id)
