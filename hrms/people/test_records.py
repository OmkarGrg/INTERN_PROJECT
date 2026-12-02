from uuid import uuid4

from django.conf import settings
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from common.crypto import decrypt_value, encrypt_value
from employment.models import Employment
from people.models import (
    Address,
    BankAccount,
    Dependant,
    EmergencyContact,
    IdentityDocument,
    Person,
)


@override_settings(ALLOWED_HOSTS=["testserver"])
class RecordAPITestCase(TestCase):
    """Shared setup: one employee in tenant A, one in tenant B."""

    def setUp(self):
        self.client = APIClient()
        self.tenant_id = uuid4()
        self.other_tenant_id = uuid4()

        self.employee = self.make_employee(self.tenant_id, "Ram", "00001")
        self.other_employee = self.make_employee(
            self.other_tenant_id, "Hari", "00001"
        )
        self.base = f"/v1/employees/{self.employee.id}"

    def make_employee(self, tenant_id, name, number):
        person = Person.objects.create(
            tenant_id=tenant_id,
            given_name=name,
            date_of_birth_enc=encrypt_value(
                "1995-05-10", settings.HRMS_ENCRYPTION_KEY
            )
        )

        return Employment.objects.create(
            tenant_id=tenant_id,
            person=person,
            employee_number=f"NP-2026-{number}",
            worker_type="INTERN",
            hire_date="2026-01-10"
        )

    def call(self, method, url, data=None, tenant_id=None):
        return getattr(self.client, method)(
            url,
            data,
            format="json",
            HTTP_X_TENANT_ID=str(tenant_id or self.tenant_id)
        )

    @property
    def person(self):
        return self.employee.person


class PersonalAPITests(RecordAPITestCase):

    def setUp(self):
        super().setUp()
        self.url = f"{self.base}/personal/"

    def test_get_shows_decrypted_birth_date_only(self):
        response = self.call("get", self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["given_name"], "Ram")
        self.assertEqual(response.data["date_of_birth"], "1995-05-10")
        self.assertNotIn("date_of_birth_enc", response.data)
        self.assertNotIn("tenant_id", response.data)

    def test_patch_updates_fields_and_version(self):
        response = self.call("patch", self.url, {
            "given_name": "Ramesh",
            "preferred_name": "Ram",
            "marital_status": "MARRIED",
            "personal_phone": "+9779800000000",
            "custom": {"shirt": "M"},
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["version"], 2)

        self.person.refresh_from_db()
        self.assertEqual(self.person.given_name, "Ramesh")
        self.assertEqual(self.person.custom, {"shirt": "M"})

    def test_birth_date_is_stored_encrypted(self):
        self.call("patch", self.url, {"date_of_birth": "1990-02-03"})
        self.person.refresh_from_db()

        self.assertNotIn("1990", self.person.date_of_birth_enc)
        self.assertEqual(
            decrypt_value(
                self.person.date_of_birth_enc, settings.HRMS_ENCRYPTION_KEY
            ),
            "1990-02-03"
        )

    def test_empty_patch_does_not_change_version(self):
        response = self.call("patch", self.url, {})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["version"], 1)

    def test_matching_version_is_accepted(self):
        response = self.call("patch", self.url, {
            "given_name": "Sam", "version": 1
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["version"], 2)

    def test_old_version_is_a_conflict(self):
        self.call("patch", self.url, {"given_name": "Sam"})

        response = self.call("patch", self.url, {
            "given_name": "Late", "version": 1
        })

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["error"], "people.version_conflict")

        self.person.refresh_from_db()
        self.assertEqual(self.person.given_name, "Sam")

    def test_bad_values_are_rejected(self):
        for payload in (
            {"given_name": "Ram123"},
            {"given_name": "  "},
            {"personal_phone": "9800000000"},
            {"gender": "WRONG"},
            {"personal_email": "not-an-email"},
            {"date_of_birth": "2015-01-01"},
            {"date_of_birth": "1900-01-01"},
            {"version": 0},
        ):
            with self.subTest(payload=payload):
                response = self.call("patch", self.url, payload)
                self.assertEqual(response.status_code, 400)

        self.person.refresh_from_db()
        self.assertEqual(self.person.version, 1)

    def test_protected_fields_cannot_be_changed(self):
        other_tenant = uuid4()

        self.call("patch", self.url, {
            "tenant_id": str(other_tenant),
            "id": 999,
            "photo_document_id": str(uuid4()),
        })
        self.person.refresh_from_db()

        self.assertEqual(self.person.tenant_id, self.tenant_id)
        self.assertNotEqual(self.person.id, 999)
        self.assertIsNone(self.person.photo_document_id)

    def test_put_is_not_allowed(self):
        self.assertEqual(self.call("put", self.url, {}).status_code, 405)


class IsolationAPITests(RecordAPITestCase):
    """Every URL must respect the tenant."""

    LISTS = [
        "personal", "addresses", "emergency-contacts",
        "dependants", "identity-documents", "bank-accounts",
    ]

    def test_other_tenant_employee_is_404(self):
        for name in self.LISTS:
            with self.subTest(name=name):
                url = f"/v1/employees/{self.other_employee.id}/{name}/"
                response = self.call("get", url)
                self.assertEqual(response.status_code, 404)
                self.assertEqual(
                    response.data["error"], "people.employee_not_found"
                )

    def test_missing_employee_is_404(self):
        for name in self.LISTS:
            with self.subTest(name=name):
                response = self.call("get", f"/v1/employees/999999/{name}/")
                self.assertEqual(response.status_code, 404)

    def test_tenant_header_is_required(self):
        for name in self.LISTS:
            for headers in ({}, {"HTTP_X_TENANT_ID": "bad"}):
                with self.subTest(name=name, headers=headers):
                    response = self.client.get(
                        f"{self.base}/{name}/", **headers
                    )
                    self.assertEqual(response.status_code, 400)
                    self.assertEqual(
                        response.data["error"], "common.tenant_required"
                    )

    def test_record_of_another_person_is_404(self):
        # A record of a person in the same tenant but another employee.
        colleague = self.make_employee(self.tenant_id, "Sita", "00002")
        address = Address.objects.create(
            tenant_id=self.tenant_id, person=colleague.person,
            address_type="PERMANENT", valid_from="2026-01-01",
            country="Nepal", line1="Somewhere"
        )

        for method in ("get", "patch", "delete"):
            with self.subTest(method=method):
                response = self.call(
                    method, f"{self.base}/addresses/{address.id}/", {}
                )
                self.assertEqual(response.status_code, 404)
                self.assertEqual(
                    response.data["error"], "people.record_not_found"
                )

        self.assertTrue(Address.objects.filter(pk=address.pk).exists())

    def test_browser_view_works(self):
        for name in self.LISTS:
            response = self.client.get(
                f"{self.base}/{name}/",
                HTTP_ACCEPT="text/html",
                HTTP_X_TENANT_ID=str(self.tenant_id)
            )
            self.assertEqual(response.status_code, 200)

            response = self.client.get(
                f"{self.base}/{name}/", HTTP_ACCEPT="text/html"
            )
            self.assertEqual(response.status_code, 400)


class AddressAPITests(RecordAPITestCase):

    def setUp(self):
        super().setUp()
        self.url = f"{self.base}/addresses/"
        self.payload = {
            "address_type": "PERMANENT",
            "valid_from": "2026-01-01",
            "country": "Nepal",
            "district": "Kathmandu",
            "line1": "Tole 5",
        }

    def test_create_list_update_delete(self):
        created = self.call("post", self.url, self.payload)

        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data["district"], "Kathmandu")
        self.assertNotIn("tenant_id", created.data)

        listed = self.call("get", self.url)
        self.assertEqual(len(listed.data["results"]), 1)

        detail = f"{self.url}{created.data['id']}/"

        updated = self.call("patch", detail, {"city": "Lalitpur"})
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.data["city"], "Lalitpur")
        self.assertEqual(updated.data["line1"], "Tole 5")

        self.assertEqual(self.call("delete", detail).status_code, 204)
        self.assertEqual(self.call("get", detail).status_code, 404)

    def test_saved_for_right_tenant_and_person(self):
        self.call("post", self.url, {
            **self.payload,
            "tenant_id": str(self.other_tenant_id),
            "person": self.other_employee.person_id,
        })
        address = Address.objects.get()

        self.assertEqual(address.tenant_id, self.tenant_id)
        self.assertEqual(address.person_id, self.person.id)

    def test_end_before_start_is_rejected(self):
        response = self.call("post", self.url, {
            **self.payload, "valid_to": "2025-12-31"
        })

        self.assertEqual(response.status_code, 400)
        self.assertIn("valid_to", response.data)

    def test_missing_required_fields_are_rejected(self):
        response = self.call("post", self.url, {"country": "Nepal"})

        self.assertEqual(response.status_code, 400)
        self.assertIn("line1", response.data)

    def test_overlap_is_a_conflict_and_other_type_is_fine(self):
        self.call("post", self.url, {**self.payload, "valid_to": "2026-06-30"})

        overlap = self.call("post", self.url, {
            **self.payload, "valid_from": "2026-06-01"
        })
        self.assertEqual(overlap.status_code, 409)
        self.assertEqual(overlap.data["error"], "people.address_overlap")

        other_type = self.call("post", self.url, {
            **self.payload, "address_type": "MAILING"
        })
        self.assertEqual(other_type.status_code, 201)

        # The failed request must not leave a half-saved record.
        self.assertEqual(Address.objects.count(), 2)

    def test_patch_into_overlap_is_a_conflict(self):
        self.call("post", self.url, {**self.payload, "valid_to": "2026-06-30"})
        second = self.call("post", self.url, {
            **self.payload, "valid_from": "2026-07-01"
        })

        response = self.call(
            "patch", f"{self.url}{second.data['id']}/",
            {"valid_from": "2026-05-01"}
        )

        self.assertEqual(response.status_code, 409)


class EmergencyContactAPITests(RecordAPITestCase):

    def setUp(self):
        super().setUp()
        self.url = f"{self.base}/emergency-contacts/"
        self.payload = {
            "name": "Gita",
            "relationship": "Mother",
            "phone": "+9779811111111",
            "priority": 1,
        }

    def test_create_update_delete(self):
        created = self.call("post", self.url, self.payload)
        self.assertEqual(created.status_code, 201)

        detail = f"{self.url}{created.data['id']}/"
        updated = self.call("patch", detail, {"alt_phone": "+9779822222222"})
        self.assertEqual(updated.data["alt_phone"], "+9779822222222")

        self.assertEqual(self.call("delete", detail).status_code, 204)
        self.assertEqual(EmergencyContact.objects.count(), 0)

    def test_priority_defaults_to_one(self):
        payload = {k: v for k, v in self.payload.items() if k != "priority"}

        response = self.call("post", self.url, payload)

        self.assertEqual(response.data["priority"], 1)

    def test_same_priority_is_a_conflict_per_person(self):
        self.call("post", self.url, self.payload)

        again = self.call("post", self.url, self.payload)
        self.assertEqual(again.status_code, 409)
        self.assertEqual(
            again.data["error"], "people.emergency_priority_taken"
        )

        # Another person may use priority 1.
        colleague = self.make_employee(self.tenant_id, "Sita", "00002")
        other = self.call(
            "post",
            f"/v1/employees/{colleague.id}/emergency-contacts/",
            self.payload
        )
        self.assertEqual(other.status_code, 201)

    def test_bad_values_are_rejected(self):
        for change in (
            {"phone": "98111"},
            {"alt_phone": "abc"},
            {"priority": 0},
            {"name": ""},
        ):
            with self.subTest(change=change):
                response = self.call("post", self.url, {
                    **self.payload, **change
                })
                self.assertEqual(response.status_code, 400)


class DependantAPITests(RecordAPITestCase):

    def setUp(self):
        super().setUp()
        self.url = f"{self.base}/dependants/"

    def add(self, **fields):
        return self.call("post", self.url, {
            "name": "Child One",
            "relationship": "CHILD",
            **fields
        })

    def test_birth_date_is_encrypted_and_shown_back(self):
        response = self.add(date_of_birth="2020-03-04")

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["date_of_birth"], "2020-03-04")
        self.assertNotIn("date_of_birth_enc", response.data)

        stored = Dependant.objects.get().date_of_birth_enc
        self.assertNotIn("2020", stored)

    def test_update_and_delete(self):
        created = self.add(is_nominee=True, nominee_share_pct="40")
        detail = f"{self.url}{created.data['id']}/"

        updated = self.call("patch", detail, {"name": "New Name"})
        self.assertEqual(updated.data["name"], "New Name")
        self.assertEqual(updated.data["nominee_share_pct"], "40.00")

        self.assertEqual(self.call("delete", detail).status_code, 204)

    def test_nominee_shares_cannot_pass_100(self):
        self.assertEqual(
            self.add(is_nominee=True, nominee_share_pct="60").status_code, 201
        )

        too_much = self.add(is_nominee=True, nominee_share_pct="50")
        self.assertEqual(too_much.status_code, 400)
        self.assertIn("nominee_share_pct", too_much.data)

        exact = self.add(is_nominee=True, nominee_share_pct="40")
        self.assertEqual(exact.status_code, 201)

    def test_changing_own_share_is_checked_without_counting_itself(self):
        first = self.add(is_nominee=True, nominee_share_pct="60")
        self.add(name="Two", is_nominee=True, nominee_share_pct="40")
        detail = f"{self.url}{first.data['id']}/"

        self.assertEqual(
            self.call("patch", detail, {"nominee_share_pct": "60"}).status_code,
            200
        )
        self.assertEqual(
            self.call("patch", detail, {"nominee_share_pct": "70"}).status_code,
            400
        )

    def test_share_needs_nominee(self):
        response = self.add(is_nominee=False, nominee_share_pct="10")

        self.assertEqual(response.status_code, 400)

        created = self.add(is_nominee=True, nominee_share_pct="10")
        detail = f"{self.url}{created.data['id']}/"
        response = self.call("patch", detail, {"is_nominee": False})

        self.assertEqual(response.status_code, 400)

    def test_bad_values_are_rejected(self):
        for change in (
            {"relationship": "NEIGHBOUR"},
            {"date_of_birth": "2999-01-01"},
            {"is_nominee": True, "nominee_share_pct": "101"},
            {"is_nominee": True, "nominee_share_pct": "-1"},
        ):
            with self.subTest(change=change):
                self.assertEqual(self.add(**change).status_code, 400)


class IdentityDocumentAPITests(RecordAPITestCase):

    def setUp(self):
        super().setUp()
        self.url = f"{self.base}/identity-documents/"
        self.payload = {
            "doc_type": "PASSPORT",
            "number": "PA1234567",
            "issuing_country": "Nepal",
        }

    def test_number_is_never_returned_and_is_encrypted(self):
        response = self.call("post", self.url, self.payload)

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["number_last4"], "4567")
        self.assertEqual(response.data["verified_status"], "UNVERIFIED")
        self.assertNotIn("PA1234567", response.content.decode())

        listed = self.call("get", self.url)
        self.assertNotIn("PA1234567", listed.content.decode())

        document = IdentityDocument.objects.get()
        self.assertNotEqual(document.number_enc, "PA1234567")
        self.assertEqual(
            decrypt_value(document.number_enc, settings.HRMS_ENCRYPTION_KEY),
            "PA1234567"
        )

    def test_pan_formats_are_the_same_number(self):
        first = self.call("post", self.url, {
            "doc_type": "NP_PAN", "number": "123-456-789"
        })
        self.assertEqual(first.status_code, 201)
        self.assertEqual(first.data["number_last4"], "6789")

        colleague = self.make_employee(self.tenant_id, "Sita", "00002")
        duplicate = self.call(
            "post",
            f"/v1/employees/{colleague.id}/identity-documents/",
            {"doc_type": "NP_PAN", "number": "123456789"}
        )

        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(duplicate.data["error"], "people.duplicate_identity")

    def test_same_number_in_other_tenant_is_fine(self):
        self.call("post", self.url, self.payload)

        response = self.call(
            "post",
            f"/v1/employees/{self.other_employee.id}/identity-documents/",
            self.payload,
            tenant_id=self.other_tenant_id
        )

        self.assertEqual(response.status_code, 201)

    def test_invalid_pan_is_rejected(self):
        response = self.call("post", self.url, {
            "doc_type": "NP_PAN", "number": "12345"
        })

        self.assertEqual(response.status_code, 400)
        self.assertIn("number", response.data)

    def test_patch_number_changes_all_stored_values(self):
        created = self.call("post", self.url, self.payload)
        detail = f"{self.url}{created.data['id']}/"

        response = self.call("patch", detail, {"number": "ZZ9999999"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["number_last4"], "9999")

        document = IdentityDocument.objects.get()
        self.assertEqual(
            decrypt_value(document.number_enc, settings.HRMS_ENCRYPTION_KEY),
            "ZZ9999999"
        )

    def test_patch_into_existing_number_is_a_conflict(self):
        self.call("post", self.url, self.payload)
        second = self.call("post", self.url, {
            **self.payload, "number": "PB7654321"
        })

        response = self.call(
            "patch", f"{self.url}{second.data['id']}/",
            {"number": "PA1234567"}
        )

        self.assertEqual(response.status_code, 409)

    def test_patch_other_fields_keeps_the_number(self):
        created = self.call("post", self.url, self.payload)
        detail = f"{self.url}{created.data['id']}/"

        response = self.call("patch", detail, {"issuing_authority": "DoP"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["number_last4"], "4567")

    def test_type_cannot_change_and_status_cannot_be_set(self):
        created = self.call("post", self.url, self.payload)
        detail = f"{self.url}{created.data['id']}/"

        response = self.call("patch", detail, {"doc_type": "NP_PAN"})
        self.assertEqual(response.status_code, 400)

        response = self.call("patch", detail, {"verified_status": "VERIFIED"})
        self.assertEqual(response.data["verified_status"], "UNVERIFIED")

    def test_create_with_verified_status_is_ignored(self):
        response = self.call("post", self.url, {
            **self.payload, "verified_status": "VERIFIED"
        })

        self.assertEqual(response.data["verified_status"], "UNVERIFIED")

    def test_missing_number_and_bad_dates_are_rejected(self):
        for payload in (
            {"doc_type": "PASSPORT"},
            {**self.payload, "issued_on": "2026-05-01",
             "expires_on": "2026-01-01"},
            {**self.payload, "doc_type": "BAD"},
        ):
            with self.subTest(payload=payload):
                self.assertEqual(
                    self.call("post", self.url, payload).status_code, 400
                )

    def test_delete(self):
        created = self.call("post", self.url, self.payload)
        detail = f"{self.url}{created.data['id']}/"

        self.assertEqual(self.call("delete", detail).status_code, 204)
        self.assertEqual(IdentityDocument.objects.count(), 0)


class BankAccountAPITests(RecordAPITestCase):

    def setUp(self):
        super().setUp()
        self.url = f"{self.base}/bank-accounts/"
        self.payload = {
            "valid_from": "2026-01-01",
            "bank_code": "NABIL",
            "account_name": "Ram Sharma",
            "account_number": "0123 4567 8901",
        }

    def test_number_is_never_returned_and_is_encrypted(self):
        response = self.call("post", self.url, self.payload)

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["account_number_last4"], "8901")
        self.assertEqual(response.data["status"], "PENDING_VERIFICATION")

        body = self.call("get", self.url).content.decode()
        self.assertNotIn("012345678901", body)
        self.assertNotIn("0123 4567 8901", body)

        account = BankAccount.objects.get()
        self.assertEqual(
            decrypt_value(
                account.account_number_enc, settings.HRMS_ENCRYPTION_KEY
            ),
            "0123 4567 8901"
        )

    def test_same_account_written_differently_is_a_duplicate(self):
        self.call("post", self.url, self.payload)
        colleague = self.make_employee(self.tenant_id, "Sita", "00002")

        response = self.call(
            "post",
            f"/v1/employees/{colleague.id}/bank-accounts/",
            {**self.payload, "account_number": "012345678901"}
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["error"], "people.duplicate_bank_account")

    def test_overlapping_periods_are_a_conflict(self):
        self.call("post", self.url, self.payload)

        response = self.call("post", self.url, {
            **self.payload, "account_number": "999988887777"
        })

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["error"], "people.bank_account_overlap")

    def test_close_old_account_then_add_new(self):
        first = self.call("post", self.url, self.payload)
        self.call(
            "patch", f"{self.url}{first.data['id']}/",
            {"valid_to": "2026-06-30"}
        )

        response = self.call("post", self.url, {
            **self.payload,
            "account_number": "999988887777",
            "valid_from": "2026-07-01",
        })

        self.assertEqual(response.status_code, 201)

    def test_status_cannot_be_set(self):
        response = self.call("post", self.url, {
            **self.payload, "status": "VERIFIED"
        })

        self.assertEqual(response.data["status"], "PENDING_VERIFICATION")

        detail = f"{self.url}{response.data['id']}/"
        response = self.call("patch", detail, {"status": "VERIFIED"})

        self.assertEqual(response.data["status"], "PENDING_VERIFICATION")

    def test_patch_number_and_name(self):
        created = self.call("post", self.url, self.payload)
        detail = f"{self.url}{created.data['id']}/"

        response = self.call("patch", detail, {
            "account_number": "5555 6666 7777", "account_name": "R Sharma"
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["account_number_last4"], "7777")
        self.assertEqual(response.data["account_name"], "R Sharma")

    def test_bad_values_are_rejected(self):
        for change in (
            {"account_number": "12"},
            {"account_number": "12 34 !! 56 78"},
            {"valid_to": "2025-01-01"},
            {"bank_code": ""},
        ):
            with self.subTest(change=change):
                response = self.call("post", self.url, {
                    **self.payload, **change
                })
                self.assertEqual(response.status_code, 400)

    def test_delete(self):
        created = self.call("post", self.url, self.payload)

        response = self.call("delete", f"{self.url}{created.data['id']}/")

        self.assertEqual(response.status_code, 204)
        self.assertEqual(BankAccount.objects.count(), 0)
