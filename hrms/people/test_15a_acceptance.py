from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

from cryptography.fernet import Fernet
from django.db import IntegrityError, transaction
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from employment.models import Employment, NumberSequence
from people.models import (
    Address,
    BankAccount,
    Dependant,
    EmergencyContact,
    IdentityDocument,
    PeopleTenantSettings,
    Person,
)


@override_settings(
    ALLOWED_HOSTS=["testserver", "localhost", "127.0.0.1"],
    HRMS_ENCRYPTION_KEY=Fernet.generate_key().decode(),
    HRMS_HMAC_KEY="15a-acceptance-test-hmac-key",
)
class PeopleHireAcceptanceTests(APITestCase):
    def setUp(self):
        self.tenant_id = uuid4()
        self.headers = {
            "HTTP_X_TENANT_ID": str(self.tenant_id),
            "HTTP_IDEMPOTENCY_KEY": "15a-hire-001",
        }
        self.payload = {
            "person": {
                "given_name": "Ram",
                "family_name": "Sharma",
                "date_of_birth": "1995-05-10",
            },
            "employment": {
                "worker_type": "INTERN",
                "hire_date": date.today().isoformat(),
            },
        }

    def post_hire(self, payload=None, key="15a-hire-001"):
        return self.client.post(
            "/v1/employees/",
            payload or self.payload,
            format="json",
            HTTP_X_TENANT_ID=str(self.tenant_id),
            HTTP_IDEMPOTENCY_KEY=key,
        )

    def test_create_hire_generates_employee_number_and_tenant_audit_fields(self):
        response = self.post_hire()

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        employee = Employment.objects.get(pk=response.data["employee"]["id"])
        self.assertEqual(employee.employee_number, "NP-2026-00001")
        self.assertEqual(employee.tenant_id, self.tenant_id)
        self.assertEqual(employee.person.tenant_id, self.tenant_id)
        self.assertTrue(hasattr(employee, "created_by"))
        self.assertTrue(hasattr(employee, "updated_by"))
        self.assertEqual(employee.version, 1)
        self.assertEqual(
            NumberSequence.objects.get(tenant_id=self.tenant_id).current_number,
            1,
        )

    def test_idempotency_key_is_required_and_retry_replays_response(self):
        missing_key = self.client.post(
            "/v1/employees/",
            self.payload,
            format="json",
            HTTP_X_TENANT_ID=str(self.tenant_id),
        )
        self.assertEqual(
            missing_key.data["error"],
            "common.idempotency_key_required",
        )

        first = self.post_hire()
        retry = self.post_hire()
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(retry.status_code, status.HTTP_201_CREATED)
        self.assertEqual(retry.data, first.data)
        self.assertEqual(Employment.objects.filter(tenant_id=self.tenant_id).count(), 1)

    def test_future_hire_is_pre_hire(self):
        payload = {
            **self.payload,
            "employment": {
                **self.payload["employment"],
                "hire_date": (date.today() + timedelta(days=1)).isoformat(),
            },
        }

        response = self.post_hire(payload)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["employee"]["status"], "PRE_HIRE")

    def test_given_name_accepts_devanagari_and_rejects_symbols(self):
        devanagari = {
            **self.payload,
            "person": {**self.payload["person"], "given_name": "राम"},
        }
        accepted = self.post_hire(devanagari)
        self.assertEqual(accepted.status_code, status.HTTP_201_CREATED)

        invalid = {
            **self.payload,
            "person": {**self.payload["person"], "given_name": "राम123"},
        }
        rejected = self.post_hire(invalid, key="15a-hire-invalid-name")
        self.assertEqual(rejected.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("given_name", rejected.data["person"])

    def test_minimum_and_maximum_working_age_boundaries(self):
        hire_date = date.today()

        def date_years_before(years):
            try:
                return hire_date.replace(year=hire_date.year - years)
            except ValueError:
                return hire_date.replace(
                    year=hire_date.year - years,
                    day=28,
                )

        for age, expected in ((18, 201), (80, 201), (17, 400), (81, 400)):
            with self.subTest(age=age):
                payload = {
                    **self.payload,
                    "person": {
                        **self.payload["person"],
                        "date_of_birth": date_years_before(age).isoformat(),
                    },
                }
                response = self.post_hire(
                    payload,
                    key=f"15a-age-{age}",
                )
                self.assertEqual(response.status_code, expected)

    def test_tenant_minimum_age_override_is_used(self):
        PeopleTenantSettings.objects.create(
            tenant_id=self.tenant_id,
            min_working_age=20,
        )
        hire_date = date.today()
        dob = hire_date.replace(year=hire_date.year - 19)
        payload = {
            **self.payload,
            "person": {
                **self.payload["person"],
                "date_of_birth": dob.isoformat(),
            },
        }

        response = self.post_hire(payload)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_pan_normalizes_devanagari_and_duplicate_returns_409(self):
        first_payload = {
            **self.payload,
            "person": {
                **self.payload["person"],
                "identity_documents": [
                    {"doc_type": "NP_PAN", "number": "१२३-४५६-७८९"}
                ],
            },
        }
        first = self.post_hire(first_payload)

        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        document = IdentityDocument.objects.get(tenant_id=self.tenant_id)
        self.assertEqual(document.number_last4, "6789")
        self.assertNotIn("१२३-४५६-७८९", document.number_enc)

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
        second = self.post_hire(second_payload, key="15a-pan-duplicate")
        self.assertEqual(second.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(second.data["error"], "people.duplicate_identity")

    def test_invalid_pan_and_e164_phone_are_rejected(self):
        bad_pan = {
            **self.payload,
            "identity_documents": [
                {"doc_type": "NP_PAN", "number": "123"}
            ],
        }
        response = self.post_hire(bad_pan)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        bad_phone = {
            **self.payload,
            "person": {
                **self.payload["person"],
                "personal_phone": "977-123",
            },
        }
        response = self.post_hire(bad_phone, key="15a-phone-invalid")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_nepali_mobile_phone_returns_warning_not_error(self):
        payload = {
            **self.payload,
            "employment": {
                **self.payload["employment"],
                "work_phone": "+9779123456789",
            },
        }

        response = self.post_hire(payload)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(
            response.data["warnings"][0]["code"],
            "people.nepali_mobile_format",
        )

    def test_hire_date_future_boundary_and_legal_entity_start_date(self):
        hire_date = date.today() + timedelta(days=365)
        accepted = self.post_hire({
            **self.payload,
            "employment": {
                **self.payload["employment"],
                "hire_date": hire_date.isoformat(),
            },
        })
        self.assertEqual(accepted.status_code, status.HTTP_201_CREATED)

        too_far = self.post_hire({
            **self.payload,
            "employment": {
                **self.payload["employment"],
                "hire_date": (date.today() + timedelta(days=366)).isoformat(),
            },
        }, key="15a-hire-too-far")
        self.assertEqual(too_far.status_code, status.HTTP_400_BAD_REQUEST)

        legal_entity_id = uuid4()
        start = date.today() + timedelta(days=10)
        PeopleTenantSettings.objects.create(
            tenant_id=self.tenant_id,
            legal_entity_start_dates={
                str(legal_entity_id): start.isoformat(),
            },
        )
        before_start = self.post_hire({
            **self.payload,
            "employment": {
                **self.payload["employment"],
                "hire_date": (start - timedelta(days=1)).isoformat(),
                "legal_entity_id": str(legal_entity_id),
            },
        }, key="15a-hire-before-entity")
        self.assertEqual(before_start.status_code, status.HTTP_400_BAD_REQUEST)

    def test_retroactive_hire_limit_uses_tenant_setting(self):
        PeopleTenantSettings.objects.create(
            tenant_id=self.tenant_id,
            max_retro_days=30,
        )
        hire_date = date.today() - timedelta(days=31)
        payload = {
            **self.payload,
            "employment": {
                **self.payload["employment"],
                "hire_date": hire_date.isoformat(),
            },
        }

        response = self.post_hire(payload)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_probation_limit_uses_tenant_setting(self):
        PeopleTenantSettings.objects.create(
            tenant_id=self.tenant_id,
            max_probation_days=30,
        )
        hire_date = date.today()
        payload = {
            **self.payload,
            "employment": {
                **self.payload["employment"],
                "probation_end_date": (
                    hire_date + timedelta(days=31)
                ).isoformat(),
            },
        }

        response = self.post_hire(payload)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_allowed_work_email_domain_policy(self):
        PeopleTenantSettings.objects.create(
            tenant_id=self.tenant_id,
            allowed_work_email_domains=["example.org"],
        )
        accepted = self.post_hire({
            **self.payload,
            "employment": {
                **self.payload["employment"],
                "work_email": "ram@example.org",
            },
        })
        self.assertEqual(accepted.status_code, status.HTTP_201_CREATED)

        rejected = self.post_hire({
            **self.payload,
            "employment": {
                **self.payload["employment"],
                "work_email": "sita@other.org",
            },
        }, key="15a-email-domain")
        self.assertEqual(rejected.status_code, status.HTTP_400_BAD_REQUEST)

    def test_identity_documents_can_be_submitted_at_payload_root(self):
        response = self.post_hire({
            **self.payload,
            "identity_documents": [
                {"doc_type": "PASSPORT", "number": "P-000001"}
            ],
        })

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(
            IdentityDocument.objects.filter(tenant_id=self.tenant_id).count(),
            1,
        )


@override_settings(ALLOWED_HOSTS=["testserver", "localhost", "127.0.0.1"])
class PeopleSchemaAndReadAcceptanceTests(APITestCase):
    def setUp(self):
        self.tenant_id = uuid4()
        self.other_tenant_id = uuid4()
        self.ram = self.make_employee(self.tenant_id, "Ram", "NP-2026-00001")
        self.sita = self.make_employee(
            self.tenant_id,
            "Sita",
            "NP-2026-00002",
            hire_date=date.today() + timedelta(days=30),
            status="PRE_HIRE",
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
        hire_date=None,
        status="ACTIVE",
        **employment_fields,
    ):
        person = Person.objects.create(
            tenant_id=tenant_id,
            given_name=name,
            date_of_birth_enc="",
        )
        return Employment.objects.create(
            tenant_id=tenant_id,
            person=person,
            employee_number=number,
            worker_type="INTERN",
            status=status,
            hire_date=hire_date or date.today(),
            **employment_fields,
        )

    def get(self, url, params=None):
        return self.client.get(
            url,
            params,
            HTTP_X_TENANT_ID=str(self.tenant_id),
        )

    def test_employee_list_filters_and_cursor_pagination(self):
        org_unit = uuid4()
        Employment.objects.filter(pk=self.ram.pk).update(org_unit_id=org_unit)
        additional = self.make_employee(
            self.tenant_id,
            "Ram Two",
            "NP-2026-00003",
        )
        Employment.objects.filter(pk=additional.pk).update(org_unit_id=org_unit)

        response = self.get("/v1/employees/", {
            "org_unit_id": str(org_unit),
            "q": "ram",
            "effective_date": date.today().isoformat(),
            "page_size": "1",
        })
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)
        self.assertIn("cursor=", response.data["next"])

        unsupported = self.get("/v1/employees/", {
            "org_unit_id": str(org_unit),
            "include_descendants": "true",
        })
        self.assertEqual(unsupported.status_code, status.HTTP_400_BAD_REQUEST)

    def test_updated_since_and_manager_filter(self):
        manager_id = uuid4()
        Employment.objects.filter(pk=self.ram.pk).update(
            manager_employment_id=manager_id,
            updated_at=datetime.now(timezone.utc),
        )
        response = self.get("/v1/employees/", {
            "manager_id": str(manager_id),
            "updated_since": (
                datetime.now(timezone.utc) - timedelta(minutes=1)
            ).isoformat(),
        })
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [row["id"] for row in response.data["results"]],
            [self.ram.id],
        )

    def test_detail_fields_expand_effective_date_and_tenant_404(self):
        position_id = uuid4()
        location_id = uuid4()
        org_unit_id = uuid4()
        manager_id = uuid4()
        Employment.objects.filter(pk=self.ram.pk).update(
            position_id=position_id,
            location_id=location_id,
            org_unit_id=org_unit_id,
            manager_employment_id=manager_id,
        )
        detail = self.get(
            f"/v1/employees/{self.ram.id}/",
            {
                "fields": "employee_number,person",
                "expand": "manager,position,org_unit,location",
                "effective_date": date.today().isoformat(),
            },
        )

        self.assertEqual(detail.status_code, status.HTTP_200_OK)
        self.assertEqual(detail.data["employee_number"], "NP-2026-00001")
        self.assertEqual(detail.data["position"], {"id": str(position_id)})
        self.assertEqual(detail.data["org_unit"], {"id": str(org_unit_id)})
        self.assertEqual(detail.data["location"], {"id": str(location_id)})
        self.assertEqual(detail.data["manager"], {"id": str(manager_id)})

        hidden = self.get(f"/v1/employees/{self.other.id}/")
        self.assertEqual(hidden.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(hidden.data["error"], "common.not_found")

    def test_people_personal_and_record_crud_routes_are_tenant_scoped(self):
        person_id = self.ram.person_id
        prefix = f"/v1/persons/{person_id}"
        client = self.client
        headers = {"HTTP_X_TENANT_ID": str(self.tenant_id)}

        personal = client.get(f"{prefix}/personal/", **headers)
        self.assertEqual(personal.status_code, status.HTTP_200_OK)
        patched = client.patch(
            f"{prefix}/personal/",
            {"given_name": "Rām", "version": 1},
            format="json",
            **headers,
        )
        self.assertEqual(patched.status_code, status.HTTP_200_OK)

        cases = [
            (
                "addresses",
                Address,
                {
                    "address_type": "PERMANENT",
                    "valid_from": date.today().isoformat(),
                    "country": "Nepal",
                    "line1": "Main Street",
                },
                {"city": "Kathmandu"},
            ),
            (
                "emergency-contacts",
                EmergencyContact,
                {
                    "name": "Contact",
                    "relationship": "Sibling",
                    "phone": "+9779812345678",
                },
                {"name": "Updated Contact"},
            ),
            (
                "dependants",
                Dependant,
                {"name": "Child", "relationship": "CHILD"},
                {"name": "Updated Child"},
            ),
            (
                "identity-documents",
                IdentityDocument,
                {"doc_type": "PASSPORT", "number": "P-000001"},
                {"issuing_country": "NP"},
            ),
            (
                "bank-accounts",
                BankAccount,
                {
                    "valid_from": date.today().isoformat(),
                    "bank_code": "BANK",
                    "account_name": "Ram",
                    "account_number": "12345678",
                },
                {"account_name": "Updated Ram"},
            ),
        ]

        for slug, model, payload, changes in cases:
            with self.subTest(slug=slug):
                collection = f"{prefix}/{slug}/"
                created = client.post(
                    collection,
                    payload,
                    format="json",
                    **headers,
                )
                self.assertEqual(created.status_code, status.HTTP_201_CREATED)
                record_id = created.data["id"]
                record = model.objects.get(pk=record_id)
                self.assertEqual(record.tenant_id, self.tenant_id)
                self.assertEqual(record.version, 1)
                listed = client.get(collection, **headers)
                self.assertEqual(listed.status_code, status.HTTP_200_OK)
                patched_record = client.patch(
                    f"{collection}{record_id}/",
                    changes,
                    format="json",
                    **headers,
                )
                self.assertEqual(
                    patched_record.status_code,
                    status.HTTP_200_OK,
                )
                deleted = client.delete(
                    f"{collection}{record_id}/",
                    **headers,
                )
                self.assertEqual(deleted.status_code, status.HTTP_204_NO_CONTENT)

        other_tenant_response = client.get(
            f"/v1/persons/{self.other.person_id}/addresses/",
            **headers,
        )
        self.assertEqual(
            other_tenant_response.status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            other_tenant_response.data["error"],
            "common.not_found",
        )


class PeopleDatabaseConstraintAcceptanceTests(APITestCase):
    def setUp(self):
        self.tenant_id = uuid4()
        self.person = Person.objects.create(
            tenant_id=self.tenant_id,
            given_name="Ram",
        )

    def make_employment(self, **overrides):
        defaults = {
            "tenant_id": self.tenant_id,
            "person": self.person,
            "employee_number": f"NP-2026-{uuid4().hex[:5]}",
            "worker_type": "PERMANENT",
            "status": "ACTIVE",
            "hire_date": date.today(),
        }
        defaults.update(overrides)
        return Employment.objects.create(**defaults)

    def test_original_hire_date_and_termination_details_constraints(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.make_employment(
                    original_hire_date=date.today() + timedelta(days=1),
                )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.make_employment(
                    status="TERMINATED",
                )

    def test_primary_employment_unique_and_work_email_unique(self):
        first = self.make_employment(work_email="same@example.org")

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.make_employment(
                    employee_number=first.employee_number,
                    is_primary=False,
                )

        other_person = Person.objects.create(
            tenant_id=self.tenant_id,
            given_name="Sita",
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.make_employment(
                    person=other_person,
                    work_email="SAME@example.org",
                    is_primary=False,
                )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.make_employment()

    def test_bank_verifier_must_differ_from_creator(self):
        actor_id = uuid4()
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                BankAccount.objects.create(
                    tenant_id=self.tenant_id,
                    person=self.person,
                    valid_from=date.today(),
                    bank_code="BANK",
                    account_name="Ram",
                    account_number_enc="ciphertext",
                    account_number_last4="1234",
                    account_number_blind_idx="blind-index",
                    created_by=actor_id,
                    verified_by=actor_id,
                )

    def test_address_and_bank_ranges_are_half_open_and_exclude_overlaps(self):
        address = Address.objects.create(
            tenant_id=self.tenant_id,
            person=self.person,
            address_type="PERMANENT",
            valid_from=date(2026, 1, 1),
            valid_to=date(2026, 7, 1),
            country="Nepal",
            line1="Street",
        )
        self.assertEqual(address.valid_period.bounds, "[)")
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Address.objects.create(
                    tenant_id=self.tenant_id,
                    person=self.person,
                    address_type="PERMANENT",
                    valid_from=date(2026, 6, 30),
                    country="Nepal",
                    line1="Another Street",
                )
        Address.objects.create(
            tenant_id=self.tenant_id,
            person=self.person,
            address_type="PERMANENT",
            valid_from=date(2026, 7, 1),
            country="Nepal",
            line1="Adjacent Street",
        )

        BankAccount.objects.create(
            tenant_id=self.tenant_id,
            person=self.person,
            valid_from=date(2026, 1, 1),
            valid_to=date(2026, 7, 1),
            bank_code="BANK",
            account_name="Ram",
            account_number_enc="one",
            account_number_last4="1111",
            account_number_blind_idx="one",
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                BankAccount.objects.create(
                    tenant_id=self.tenant_id,
                    person=self.person,
                    valid_from=date(2026, 6, 30),
                    bank_code="BANK2",
                    account_name="Ram",
                    account_number_enc="two",
                    account_number_last4="2222",
                    account_number_blind_idx="two",
                )
        BankAccount.objects.create(
            tenant_id=self.tenant_id,
            person=self.person,
            valid_from=date(2026, 6, 30),
            bank_code="BANK3",
            account_name="Ram",
            account_number_enc="rejected",
            account_number_last4="3333",
            account_number_blind_idx="rejected",
            status="REJECTED",
        )
