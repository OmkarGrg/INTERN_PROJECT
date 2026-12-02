
from uuid import uuid4

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from employment.models import Employment
from people.models import IdentityDocument, Person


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


@override_settings(ALLOWED_HOSTS=["testserver"])
class EmployeeReadAPITests(TestCase):

    def setUp(self):
        self.client = APIClient()
        self.tenant_id = uuid4()
        self.other_tenant_id = uuid4()

        self.ram = self.make_employee(
            self.tenant_id, "Ram", "NP-2026-00001",
            worker_type="INTERN", status="ACTIVE", hire_date="2026-01-10"
        )
        self.sita = self.make_employee(
            self.tenant_id, "Sita", "NP-2026-00002",
            worker_type="PERMANENT", status="PRE_HIRE",
            hire_date="2026-12-15"
        )
        self.other = self.make_employee(
            self.other_tenant_id, "Hari", "NP-2026-00001"
        )

    def make_employee(self, tenant_id, name, number, worker_type="INTERN",
                      status="ACTIVE", hire_date="2026-01-10"):
        person = Person.objects.create(
            tenant_id=tenant_id,
            given_name=name,
            date_of_birth_enc="secret-value"
        )

        return Employment.objects.create(
            tenant_id=tenant_id,
            person=person,
            employee_number=number,
            worker_type=worker_type,
            status=status,
            hire_date=hire_date
        )

    def get(self, url, params=None):
        return self.client.get(
            url,
            params,
            HTTP_X_TENANT_ID=str(self.tenant_id)
        )

    def ids(self, response):
        self.assertEqual(response.status_code, 200)
        return [item["id"] for item in response.data["results"]]

    def test_list_shows_only_own_tenant_newest_first(self):
        response = self.get("/v1/employees/")

        self.assertEqual(self.ids(response), [self.sita.id, self.ram.id])
        self.assertNotIn("secret-value", response.content.decode())

    def test_filters(self):
        cases = [
            ({"status": "ACTIVE"}, [self.ram.id]),
            ({"worker_type": "PERMANENT"}, [self.sita.id]),
            ({"employee_number": "NP-2026-00001"}, [self.ram.id]),
            ({"name": "sit"}, [self.sita.id]),
            ({"name": "Hari"}, []),
            ({"hire_date_from": "2026-12-01"}, [self.sita.id]),
            ({"hire_date_to": "2026-01-31"}, [self.ram.id]),
        ]

        for params, expected in cases:
            with self.subTest(params=params):
                response = self.get("/v1/employees/", params)
                self.assertEqual(self.ids(response), expected)

    def test_invalid_filter_value_is_rejected(self):
        for params in (
            {"status": "WRONG"},
            {"hire_date_from": "abc"},
            {"position_id": "abc"},
        ):
            with self.subTest(params=params):
                response = self.get("/v1/employees/", params)
                self.assertEqual(response.status_code, 400)

    def test_cursor_pagination(self):
        first = self.get("/v1/employees/", {"page_size": 1})

        self.assertEqual(self.ids(first), [self.sita.id])
        self.assertIsNone(first.data["previous"])
        self.assertIn("cursor=", first.data["next"])

        second = self.get(first.data["next"])

        self.assertEqual(self.ids(second), [self.ram.id])
        self.assertIsNone(second.data["next"])

        back = self.get(second.data["previous"])

        self.assertEqual(self.ids(back), [self.sita.id])

    def test_cursor_pagination_with_equal_created_times(self):
        Employment.objects.update(created_at=self.ram.created_at)
        url = "/v1/employees/?page_size=1"
        seen = []

        while url:
            response = self.get(url)
            seen += self.ids(response)
            url = response.data["next"]

        self.assertEqual(seen, [self.sita.id, self.ram.id])

    def test_page_size_has_a_limit(self):
        for number in range(3, 104):
            self.make_employee(
                self.tenant_id, "Test", f"NP-2026-{number:05d}"
            )

        response = self.get("/v1/employees/", {"page_size": 1000})

        self.assertEqual(len(self.ids(response)), 100)

    def test_list_does_not_query_once_per_employee(self):
        with self.assertNumQueries(1):
            self.get("/v1/employees/")

    def test_detail(self):
        response = self.get(f"/v1/employees/{self.ram.id}/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["employee_number"], "NP-2026-00001")
        self.assertEqual(response.data["person"]["given_name"], "Ram")
        self.assertNotIn("secret-value", response.content.decode())

    def test_detail_hides_other_tenant_and_missing_employee(self):
        for pk in (self.other.id, 999999):
            with self.subTest(pk=pk):
                response = self.get(f"/v1/employees/{pk}/")
                self.assertEqual(response.status_code, 404)
                self.assertEqual(
                    response.data["error"],
                    "people.employee_not_found"
                )

    def test_tenant_header_is_required(self):
        for url in ("/v1/employees/", f"/v1/employees/{self.ram.id}/"):
            for headers in ({}, {"HTTP_X_TENANT_ID": "bad"}):
                with self.subTest(url=url, headers=headers):
                    response = self.client.get(url, **headers)
                    self.assertEqual(response.status_code, 400)
                    self.assertEqual(
                        response.data["error"],
                        "common.tenant_required"
                    )

    def test_browser_view_works(self):
        for url in ("/v1/employees/", f"/v1/employees/{self.ram.id}/"):
            for headers, code in (
                ({}, 400),
                ({"HTTP_X_TENANT_ID": str(self.tenant_id)}, 200),
            ):
                with self.subTest(url=url, code=code):
                    response = self.client.get(
                        url, HTTP_ACCEPT="text/html", **headers
                    )
                    self.assertEqual(response.status_code, code)
