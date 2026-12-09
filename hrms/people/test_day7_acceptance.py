from datetime import date, timedelta
from uuid import uuid4

from cryptography.fernet import Fernet
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from employment.models import Employment
from people.models import IdentityDocument, Person


@override_settings(
    ALLOWED_HOSTS=["testserver", "localhost", "127.0.0.1"],
    HRMS_ENCRYPTION_KEY=Fernet.generate_key().decode(),
    HRMS_HMAC_KEY="day7-acceptance-test-hmac-key",
)
class Day7EmployeeHireAcceptanceTests(APITestCase):
    def setUp(self):
        self.tenant_id = str(uuid4())
        self.other_tenant_id = str(uuid4())
        self.headers = {
            "HTTP_X_TENANT_ID": self.tenant_id,
            "HTTP_IDEMPOTENCY_KEY": "day7-hire-001",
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
                "hire_date": date.today().isoformat(),
            },
            "job": {},
        }

    def post_hire(self, payload=None, headers=None):
        return self.client.post(
            "/v1/employees/",
            payload or self.payload,
            format="json",
            **(headers or self.headers),
        )

    def test_employee_creation_returns_201_and_complete_response(self):
        response = self.post_hire()

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["employee"]["status"], "ACTIVE")
        self.assertRegex(
            response.data["employee"]["employee_number"],
            r"^NP-\d{4}-\d{5}$",
        )

        employment = Employment.objects.get(
            tenant_id=self.tenant_id,
            employee_number=response.data["employee"]["employee_number"],
        )
        self.assertEqual(employment.person.given_name, "Ram")

    def test_required_person_and_employment_fields_are_validated(self):
        invalid_payloads = (
            {"employment": self.payload["employment"], "job": {}},
            {
                "person": self.payload["person"],
                "job": {},
            },
        )

        for payload in invalid_payloads:
            with self.subTest(payload=payload):
                response = self.post_hire(payload)
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_invalid_person_name_is_rejected(self):
        payload = {
            **self.payload,
            "person": {**self.payload["person"], "given_name": "Ram123"},
        }

        response = self.post_hire(payload)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("person", response.data)

    def test_employee_must_be_at_least_18_at_hire(self):
        hire_date = date.today()
        too_young_dob = hire_date.replace(year=hire_date.year - 17)
        payload = {
            **self.payload,
            "person": {**self.payload["person"], "date_of_birth": too_young_dob.isoformat()},
        }

        response = self.post_hire(payload)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("date_of_birth", response.data["person"])

    def test_hire_date_cannot_be_more_than_one_year_in_future(self):
        payload = {
            **self.payload,
            "employment": {
                **self.payload["employment"],
                "hire_date": (date.today() + timedelta(days=366)).isoformat(),
            },
        }

        response = self.post_hire(payload)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("hire_date", response.data["employment"])

    def test_future_hire_is_pre_hire_and_today_hire_is_active(self):
        future_payload = {
            **self.payload,
            "employment": {
                **self.payload["employment"],
                "hire_date": (date.today() + timedelta(days=30)).isoformat(),
            },
        }
        future_response = self.post_hire(future_payload)

        self.assertEqual(future_response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(future_response.data["employee"]["status"], "PRE_HIRE")

        active_payload = {
            **self.payload,
            "employment": {
                **self.payload["employment"],
                "hire_date": date.today().isoformat(),
            },
        }
        active_headers = {
            "HTTP_X_TENANT_ID": self.tenant_id,
            "HTTP_IDEMPOTENCY_KEY": "day7-hire-002",
        }
        active_response = self.post_hire(active_payload, active_headers)

        self.assertEqual(active_response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(active_response.data["employee"]["status"], "ACTIVE")

    def test_probation_end_date_must_be_after_hire_and_no_more_than_180_days(self):
        hire_date = date.today()
        invalid_dates = (
            hire_date - timedelta(days=1),
            hire_date + timedelta(days=181),
        )

        for index, probation_end_date in enumerate(invalid_dates, start=1):
            with self.subTest(probation_end_date=probation_end_date):
                payload = {
                    **self.payload,
                    "employment": {
                        **self.payload["employment"],
                        "probation_end_date": probation_end_date.isoformat(),
                    },
                }
                headers = {
                    "HTTP_X_TENANT_ID": self.tenant_id,
                    "HTTP_IDEMPOTENCY_KEY": f"day7-probation-{index}",
                }

                response = self.post_hire(payload, headers)

                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )
                self.assertIn("probation_end_date", response.data["employment"])

    def test_original_hire_date_cannot_be_after_hire_date(self):
        hire_date = date.today()
        payload = {
            **self.payload,
            "employment": {
                **self.payload["employment"],
                "hire_date": hire_date.isoformat(),
                "original_hire_date": (hire_date + timedelta(days=1)).isoformat(),
            },
        }

        response = self.post_hire(payload)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("original_hire_date", response.data["employment"])

    def test_fte_must_be_between_0_01_and_1(self):
        for index, fte in enumerate(("0.00", "1.01"), start=1):
            with self.subTest(fte=fte):
                payload = {
                    **self.payload,
                    "job": {"fte": fte},
                }
                headers = {
                    "HTTP_X_TENANT_ID": self.tenant_id,
                    "HTTP_IDEMPOTENCY_KEY": f"day7-fte-invalid-{index}",
                }
                response = self.post_hire(payload, headers)
                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )
                self.assertIn("fte", response.data["job"])

        for index, fte in enumerate(("0.01", "1.00"), start=1):
            with self.subTest(fte=fte):
                payload = {
                    **self.payload,
                    "job": {"fte": fte},
                }
                headers = {
                    "HTTP_X_TENANT_ID": self.tenant_id,
                    "HTTP_IDEMPOTENCY_KEY": f"day7-fte-valid-{index}",
                }
                response = self.post_hire(payload, headers)
                self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_missing_and_invalid_tenant_ids_return_400(self):
        for headers in (
            {},
            {"HTTP_X_TENANT_ID": "not-a-uuid"},
        ):
            with self.subTest(headers=headers):
                response = self.post_hire(headers={
                    **headers,
                    "HTTP_IDEMPOTENCY_KEY": "day7-tenant",
                })
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertEqual(response.data["error"], "common.tenant_required")

    def test_missing_and_overlong_idempotency_keys_return_400(self):
        missing = self.client.post(
            "/v1/employees/",
            self.payload,
            format="json",
            HTTP_X_TENANT_ID=self.tenant_id,
        )
        self.assertEqual(missing.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            missing.data["error"],
            "common.idempotency_key_required",
        )

        overlong = self.post_hire(headers={
            "HTTP_X_TENANT_ID": self.tenant_id,
            "HTTP_IDEMPOTENCY_KEY": "x" * 256,
        })
        self.assertEqual(overlong.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            overlong.data["error"],
            "common.invalid_idempotency_key",
        )

    def test_idempotency_replays_the_same_response_and_rejects_changed_payload(self):
        first = self.post_hire()
        replay = self.post_hire()

        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(replay.status_code, status.HTTP_201_CREATED)
        self.assertEqual(replay.data, first.data)
        self.assertEqual(
            Employment.objects.filter(tenant_id=self.tenant_id).count(),
            1,
        )

        changed = {
            **self.payload,
            "person": {**self.payload["person"], "given_name": "Sita"},
        }
        conflict = self.post_hire(changed)

        self.assertEqual(conflict.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(
            conflict.data["error"],
            "common.idempotency_conflict",
        )

    def test_duplicate_pan_in_normalized_format_returns_409(self):
        first_payload = {
            **self.payload,
            "person": {
                **self.payload["person"],
                "identity_documents": [
                    {"doc_type": "NP_PAN", "number": "123-456-789"}
                ],
            },
        }
        first = self.post_hire(first_payload)
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)

        second_payload = {
            **self.payload,
            "person": {
                **self.payload["person"],
                "given_name": "Sita",
                "identity_documents": [
                    {"doc_type": "NP_PAN", "number": "123456789"}
                ],
            },
        }
        second_headers = {
            "HTTP_X_TENANT_ID": self.tenant_id,
            "HTTP_IDEMPOTENCY_KEY": "day7-hire-duplicate-pan",
        }
        second = self.post_hire(second_payload, second_headers)

        self.assertEqual(second.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(second.data["error"], "people.duplicate_identity")
        self.assertEqual(
            IdentityDocument.objects.filter(
                tenant_id=self.tenant_id,
                doc_type="NP_PAN",
            ).count(),
            1,
        )


@override_settings(ALLOWED_HOSTS=["testserver", "localhost", "127.0.0.1"])
class Day7EmployeeReadAcceptanceTests(APITestCase):
    def setUp(self):
        self.tenant_id = uuid4()
        self.other_tenant_id = uuid4()
        self.ram = self.make_employee(
            self.tenant_id,
            "Ram",
            "NP-2026-00001",
            worker_type="PERMANENT",
            status="ACTIVE",
            hire_date=date(2026, 1, 10),
        )
        self.sita = self.make_employee(
            self.tenant_id,
            "Sita",
            "NP-2026-00002",
            worker_type="INTERN",
            status="PRE_HIRE",
            hire_date=date(2026, 12, 15),
        )
        self.other = self.make_employee(
            self.other_tenant_id,
            "Hari",
            "NP-2026-00001",
        )

    def make_employee(
        self,
        tenant_id,
        name,
        number,
        worker_type="INTERN",
        status="ACTIVE",
        hire_date=date(2026, 1, 10),
    ):
        person = Person.objects.create(
            tenant_id=tenant_id,
            given_name=name,
            date_of_birth_enc="not-returned",
        )
        return Employment.objects.create(
            tenant_id=tenant_id,
            person=person,
            employee_number=number,
            worker_type=worker_type,
            status=status,
            hire_date=hire_date,
        )

    def get(self, url, params=None):
        return self.client.get(
            url,
            params,
            HTTP_X_TENANT_ID=str(self.tenant_id),
        )

    def test_list_is_tenant_scoped_and_newest_first(self):
        response = self.get("/v1/employees/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data["results"]]
        self.assertEqual(ids, [self.sita.id, self.ram.id])
        self.assertNotIn("not-returned", response.content.decode())

    def test_employee_list_filters(self):
        cases = (
            ({"status": "ACTIVE"}, [self.ram.id]),
            ({"worker_type": "INTERN"}, [self.sita.id]),
            ({"employee_number": "NP-2026-00002"}, [self.sita.id]),
            ({"name": "ram"}, [self.ram.id]),
            ({"hire_date_from": "2026-12-01"}, [self.sita.id]),
            ({"hire_date_to": "2026-01-31"}, [self.ram.id]),
        )

        for params, expected in cases:
            with self.subTest(params=params):
                response = self.get("/v1/employees/", params)
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                ids = [item["id"] for item in response.data["results"]]
                self.assertEqual(ids, expected)

    def test_invalid_filter_values_return_400(self):
        for params in (
            {"status": "WRONG"},
            {"hire_date_from": "not-a-date"},
            {"position_id": "not-a-uuid"},
        ):
            with self.subTest(params=params):
                response = self.get("/v1/employees/", params)
                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )

    def test_cursor_pagination_moves_forward_and_back(self):
        first = self.get("/v1/employees/", {"page_size": 1})

        self.assertEqual(first.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [item["id"] for item in first.data["results"]],
            [self.sita.id],
        )
        self.assertIsNone(first.data["previous"])
        self.assertIn("cursor=", first.data["next"])

        second = self.get(first.data["next"])
        self.assertEqual(
            [item["id"] for item in second.data["results"]],
            [self.ram.id],
        )
        self.assertIsNone(second.data["next"])

        back = self.get(second.data["previous"])
        self.assertEqual(
            [item["id"] for item in back.data["results"]],
            [self.sita.id],
        )

    def test_cursor_pagination_has_equal_timestamp_stability_and_page_limit(self):
        Employment.objects.filter(
            tenant_id=self.tenant_id,
        ).update(created_at=self.ram.created_at)

        url = "/v1/employees/?page_size=1"
        ids = []
        while url:
            response = self.get(url)
            self.assertEqual(response.status_code, status.HTTP_200_OK)
            ids.extend(item["id"] for item in response.data["results"])
            url = response.data["next"]

        self.assertEqual(ids, [self.sita.id, self.ram.id])

        limited = self.get("/v1/employees/", {"page_size": 1000})
        self.assertLessEqual(len(limited.data["results"]), 100)

    def test_employee_detail_returns_safe_tenant_owned_data(self):
        response = self.get(f"/v1/employees/{self.ram.id}/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["employee_number"], "NP-2026-00001")
        self.assertEqual(response.data["person"]["given_name"], "Ram")
        self.assertNotIn("not-returned", response.content.decode())

    def test_other_tenant_and_missing_employee_return_404(self):
        for pk in (self.other.id, 999999):
            with self.subTest(pk=pk):
                response = self.get(f"/v1/employees/{pk}/")
                self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
                self.assertEqual(
                    response.data["error"],
                    "people.employee_not_found",
                )

    def test_list_and_detail_require_valid_tenant_header(self):
        for url in (
            "/v1/employees/",
            f"/v1/employees/{self.ram.id}/",
        ):
            for headers in ({}, {"HTTP_X_TENANT_ID": "bad"}):
                with self.subTest(url=url, headers=headers):
                    response = self.client.get(url, **headers)
                    self.assertEqual(
                        response.status_code,
                        status.HTTP_400_BAD_REQUEST,
                    )
                    self.assertEqual(
                        response.data["error"],
                        "common.tenant_required",
                    )
