from uuid import uuid4

from django.http import Http404
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from rest_framework import exceptions
from rest_framework.test import APIClient

from common.exceptions import api_exception_handler, json_server_error
from employment.models import Employment
from people.models import Person


class ErrorHandlerUnitTests(SimpleTestCase):

    def handle(self, exc):
        return api_exception_handler(exc, {})

    def test_known_errors_get_a_code_and_message(self):
        cases = [
            (exceptions.NotFound(), 404, "common.not_found"),
            (Http404(), 404, "common.not_found"),
            (exceptions.ParseError(), 400, "common.malformed_request"),
            (exceptions.MethodNotAllowed("PUT"), 405,
             "common.method_not_allowed"),
            (exceptions.UnsupportedMediaType("text/plain"), 415,
             "common.unsupported_media_type"),
            (exceptions.NotAcceptable(), 406, "common.not_acceptable"),
            (exceptions.PermissionDenied(), 403, "common.forbidden"),
            (exceptions.NotAuthenticated(), 401,
             "common.not_authenticated"),
            (exceptions.Throttled(wait=5), 429, "common.rate_limited"),
        ]

        for exc, status_code, code in cases:
            with self.subTest(code=code, status=status_code):
                response = self.handle(exc)
                self.assertEqual(response.status_code, status_code)
                self.assertEqual(response.data["error"], code)
                self.assertTrue(response.data["message"])
                self.assertEqual(set(response.data), {"error", "message"})

    def test_throttled_keeps_retry_after_header(self):
        response = self.handle(exceptions.Throttled(wait=5))

        self.assertEqual(response["Retry-After"], "5")

    def test_validation_errors_are_not_changed(self):
        response = self.handle(
            exceptions.ValidationError({"name": ["This field is required."]})
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(list(response.data), ["name"])

    def test_errors_with_own_code_are_not_changed(self):
        exc = exceptions.APIException({"error": "x.own", "message": "m"})
        response = self.handle(exc)

        self.assertEqual(response.data, {"error": "x.own", "message": "m"})

    def test_unknown_errors_return_none(self):
        self.assertIsNone(self.handle(ValueError("boom")))

    def test_server_error_page_is_json_under_v1(self):
        factory = RequestFactory()

        api = json_server_error(factory.get("/v1/employees/"))
        other = json_server_error(factory.get("/admin/"))

        self.assertEqual(api.status_code, 500)
        self.assertIn(b"common.server_error", api.content)
        self.assertEqual(other.status_code, 500)


@override_settings(ALLOWED_HOSTS=["testserver"])
class ErrorResponseTests(TestCase):

    def setUp(self):
        self.client = APIClient()
        self.tenant_id = uuid4()
        person = Person.objects.create(
            tenant_id=self.tenant_id, given_name="Ram"
        )
        self.employee = Employment.objects.create(
            tenant_id=self.tenant_id, person=person,
            employee_number="NP-2026-00001", worker_type="INTERN",
            hire_date="2026-01-10"
        )

    def request(self, method, url, data=None, **extra):
        return getattr(self.client, method)(
            url, data, HTTP_X_TENANT_ID=str(self.tenant_id), **extra
        )

    def test_wrong_method_is_405_with_code(self):
        for url in (
            "/v1/employees/",
            f"/v1/employees/{self.employee.id}/",
            f"/v1/employees/{self.employee.id}/personal/",
            f"/v1/employees/{self.employee.id}/addresses/",
        ):
            with self.subTest(url=url):
                response = self.request("put", url, {}, format="json")
                self.assertEqual(response.status_code, 405)
                self.assertEqual(
                    response.data["error"], "common.method_not_allowed"
                )

    def test_broken_json_is_400_with_code(self):
        response = self.request(
            "patch",
            f"/v1/employees/{self.employee.id}/personal/",
            "{not json",
            content_type="application/json"
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["error"], "common.malformed_request")

    def test_wrong_content_type_is_415_with_code(self):
        response = self.request(
            "patch",
            f"/v1/employees/{self.employee.id}/personal/",
            "given_name=Sam",
            content_type="text/plain"
        )

        self.assertEqual(response.status_code, 415)
        self.assertEqual(
            response.data["error"], "common.unsupported_media_type"
        )

    def test_unknown_url_under_v1_is_json_404(self):
        response = self.client.get("/v1/nothing-here/")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error"], "common.not_found")

    def test_unknown_url_elsewhere_is_not_json(self):
        response = self.client.get("/nothing-here/")

        self.assertEqual(response.status_code, 404)
        self.assertNotIn("application/json", response["Content-Type"])

    def test_existing_error_codes_still_work(self):
        missing_tenant = self.client.get("/v1/employees/")
        not_found = self.request("get", "/v1/employees/999999/")
        bad_field = self.request(
            "patch",
            f"/v1/employees/{self.employee.id}/personal/",
            {"given_name": "Ram123"},
            format="json"
        )

        self.assertEqual(
            missing_tenant.data["error"], "common.tenant_required"
        )
        self.assertEqual(
            not_found.data["error"], "people.employee_not_found"
        )
        self.assertEqual(bad_field.status_code, 400)
        self.assertIn("given_name", bad_field.data)
