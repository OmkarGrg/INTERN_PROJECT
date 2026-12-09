from datetime import date
from uuid import uuid4

from rest_framework.test import APITestCase


class DevanagariNameSearchTests(APITestCase):
    """EC-11: a Devanagari name is accepted and found by search."""

    def setUp(self):
        self.tenant_id = str(uuid4())
        self.count = 0

    def hire(self, **person):
        self.count += 1

        return self.client.post(
            "/v1/employees/",
            {
                "person": {
                    "date_of_birth": "1995-05-10",
                    "nationality": "Nepali",
                    **person,
                },
                "employment": {
                    "worker_type": "INTERN",
                    "hire_date": date.today().isoformat(),
                },
                "job": {},
            },
            format="json",
            HTTP_X_TENANT_ID=self.tenant_id,
            HTTP_IDEMPOTENCY_KEY=f"name-search-{self.count}",
        )

    def found(self, **params):
        response = self.client.get(
            "/v1/employees/", params, HTTP_X_TENANT_ID=self.tenant_id
        )

        self.assertEqual(response.status_code, 200)

        return [item["person"]["given_name"] for item in response.json()["results"]]

    def test_name_only_in_devanagari_is_accepted(self):
        response = self.hire(given_name="राम", family_name="शर्मा")

        self.assertEqual(response.status_code, 201)

    def test_search_finds_both_scripts(self):
        self.hire(
            given_name="Hari",
            family_name="Thapa",
            name_local="हरि थापा",
        )
        self.hire(given_name="सीता", family_name="")

        for params, expected in (
            ({"q": "Thapa"}, ["Hari"]),
            ({"q": "थापा"}, ["Hari"]),
            ({"q": "हरि"}, ["Hari"]),
            ({"q": "सीता"}, ["सीता"]),
            ({"name": "थापा"}, ["Hari"]),
            ({"name": "Hari"}, ["Hari"]),
            ({"q": "कोही"}, []),
        ):
            with self.subTest(params=params):
                self.assertEqual(self.found(**params), expected)

    def test_search_does_not_cross_tenants(self):
        self.hire(given_name="Hari", name_local="हरि थापा")
        other_tenant = str(uuid4())

        response = self.client.get(
            "/v1/employees/", {"q": "थापा"}, HTTP_X_TENANT_ID=other_tenant
        )

        self.assertEqual(response.json()["results"], [])
