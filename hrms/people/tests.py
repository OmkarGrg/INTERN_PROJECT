
from uuid import uuid4

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from employment.models import Employment
from people.models import IdentityDocument


@override_settings(
    ALLOWED_HOSTS=["testserver", "localhost", "127.0.0.1"]
)
class EmployeeHireAPITests(TestCase):

    def setUp(self):
        self.client = APIClient()
        self.tenant_id = str(uuid4())

        self.headers = {
            "HTTP_X_TENANT_ID": self.tenant_id,
            "HTTP_IDEMPOTENCY_KEY": "test-hire-001",
        }

        self.payload = {
            "person": {
                "given_name": "Ram",
                "family_name": "Sharma",
                "date_of_birth": "1995-05-10",
                "nationality": "Nepali",
            },
            "employment": {
                "worker_type": "INTERN",
                "hire_date": "2026-12-15",
            },
            "job": {},
        }

    def post_employee(self, payload=None, headers=None):
        return self.client.post(
            "/v1/employees/",
            payload or self.payload,
            format="json",
            **(headers or self.headers)
        )

    def test_employee_hire_success(self):
        response = self.post_employee()

        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            response.data["employee"]["status"],
            "PRE_HIRE"
        )
        self.assertEqual(
            response.data["employee"]["employee_number"],
            "NP-2026-00001"
        )

        self.assertEqual(
            Employment.objects.filter(
                tenant_id=self.tenant_id
            ).count(),
            1
        )

    def test_same_request_returns_original_response(self):
        first_response = self.post_employee()
        second_response = self.post_employee()

        self.assertEqual(first_response.status_code, 201)
        self.assertEqual(second_response.status_code, 201)
        self.assertEqual(first_response.data, second_response.data)

        self.assertEqual(
            Employment.objects.filter(
                tenant_id=self.tenant_id
            ).count(),
            1
        )

    def test_same_key_with_different_payload_returns_conflict(self):
        self.post_employee()

        changed_payload = {
            "person": {
                "given_name": "Sita",
                "family_name": "Sharma",
                "date_of_birth": "1998-04-12",
                "nationality": "Nepali",
            },
            "employment": {
                "worker_type": "INTERN",
                "hire_date": "2026-12-20",
            },
            "job": {},
        }

        response = self.post_employee(changed_payload)

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            response.data["error"],
            "common.idempotency_conflict"
        )

        self.assertEqual(
            Employment.objects.filter(
                tenant_id=self.tenant_id
            ).count(),
            1
        )

    def test_missing_idempotency_key_returns_error(self):
        response = self.client.post(
            "/v1/employees/",
            self.payload,
            format="json",
            HTTP_X_TENANT_ID=self.tenant_id
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.data["error"],
            "common.idempotency_key_required"
        )

    def test_missing_tenant_id_returns_error(self):
        response = self.client.post(
            "/v1/employees/",
            self.payload,
            format="json",
            HTTP_IDEMPOTENCY_KEY="test-hire-002"
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.data["error"],
            "common.tenant_required"
        )

    def test_reason_code_and_custom_are_saved(self):
        payload = {
            **self.payload,
            "reason_code": "NEW_HIRE",
            "custom": {
                "source": "internship_test",
                "department_note": "Engineering"
            }
        }

        response = self.post_employee(payload)

        self.assertEqual(response.status_code, 201)

        employment = Employment.objects.get(
            tenant_id=self.tenant_id
        )

        self.assertEqual(employment.reason_code, "NEW_HIRE")
        self.assertEqual(
            employment.custom["source"],
            "internship_test"
        )
        self.assertEqual(
            employment.custom["department_note"],
            "Engineering"
        )

    def test_invalid_name_is_rejected(self):
        payload = {
            **self.payload,
            "person": {
                **self.payload["person"],
                "given_name": "Ram123"
            }
        }

        response = self.post_employee(payload)

        self.assertEqual(response.status_code, 400)
        self.assertIn("person", response.data)

    def test_underage_employee_is_rejected(self):
        payload = {
            **self.payload,
            "person": {
                **self.payload["person"],
                "date_of_birth": "2010-01-01"
            }
        }

        response = self.post_employee(payload)

        self.assertEqual(response.status_code, 400)
        self.assertIn("person", response.data)

    def test_invalid_nepal_pan_is_rejected(self):
        payload = {
            **self.payload,
            "person": {
                **self.payload["person"],
                "identity_documents": [
                    {
                        "doc_type": "NP_PAN",
                        "number": "12345"
                    }
                ]
            }
        }

        response = self.post_employee(payload)

        self.assertEqual(response.status_code, 400)
        self.assertIn(
            "identity_documents",
            response.data["person"]
        )

    def test_long_probation_period_is_rejected(self):
        payload = {
            **self.payload,
            "employment": {
                **self.payload["employment"],
                "probation_end_date": "2027-07-01"
            }
        }

        response = self.post_employee(payload)

        self.assertEqual(response.status_code, 400)
        self.assertIn("employment", response.data)

    def test_duplicate_pan_with_different_format_returns_conflict(self):
        first_payload = {
            **self.payload,
            "person": {
                **self.payload["person"],
                "identity_documents": [
                    {
                        "doc_type": "NP_PAN",
                        "number": "123-456-789"
                    }
                ]
            }
        }

        first_response = self.post_employee(first_payload)

        self.assertEqual(first_response.status_code, 201)

        second_payload = {
            **self.payload,
            "person": {
                **self.payload["person"],
                "given_name": "Sita",
                "identity_documents": [
                    {
                        "doc_type": "NP_PAN",
                        "number": "123456789"
                    }
                ]
            }
        }

        second_headers = {
            "HTTP_X_TENANT_ID": self.tenant_id,
            "HTTP_IDEMPOTENCY_KEY": "test-hire-002",
        }

        second_response = self.post_employee(
            second_payload,
            second_headers
        )

        self.assertEqual(second_response.status_code, 409)
        self.assertEqual(
            second_response.data["error"],
            "people.duplicate_identity"
        )

        self.assertEqual(
            IdentityDocument.objects.filter(
                tenant_id=self.tenant_id,
                doc_type="NP_PAN"
            ).count(),
            1
        )
