# HRMS – Human Resource Management System

## Project Overview

The Human Resource Management System (HRMS) is a web-based application developed using Django and PostgreSQL. The project aims to manage employee information and support different HR-related activities.

This project is being developed as part of an internship by a team of three.

### Team and Progress

| Who | Work | Pull request |
|---|---|---|
| Omkar | Days 1-3: project setup, tenant model, PostgreSQL, people models, employment and number sequence, encryption helpers | - |
| Omkar | Hire API (`POST /v1/employees/`) | #1 |
| Rijan | Day 4-5: employee list and detail API | #2 |
| Rijan | Day 5: personal details and nested records API | #3 |
| Rijan | Day 6: standard API error format | #4 |
| Romiya | Day 7: acceptance tests | #5 |
| Romiya | 15a People schema and APIs | #6 |
| Rijan | Devanagari name search fix and this README update | - |

## Technologies Used

- **Backend:** Python, Django
- **API Framework:** Django REST Framework, django-filter
- **Database:** PostgreSQL 18.7
- **Database Driver:** Psycopg 3
- **Encryption Library:** Cryptography (Fernet)
- **Hashing:** Python HMAC and SHA-256
- **Testing:** Django test runner and pytest (pytest-django)
- **Version Control:** Git and GitHub
- **IDE:** Visual Studio Code

## Project Structure

```text
INTERN_PROJECT/
│
├── hrms/
│   ├── common/
│   │   ├── migrations/
│   │   ├── crypto.py
│   │   ├── exceptions.py
│   │   ├── models.py
│   │   ├── tenant.py
│   │   ├── tests.py
│   │   └── test_exceptions.py
│   │
│   ├── people/
│   │   ├── migrations/
│   │   ├── api_errors.py
│   │   ├── filters.py
│   │   ├── pagination.py
│   │   ├── models.py
│   │   ├── serializers.py
│   │   ├── record_serializers.py
│   │   ├── record_views.py
│   │   ├── views.py
│   │   ├── urls.py
│   │   ├── tests.py
│   │   ├── test_records.py
│   │   ├── test_name_search.py
│   │   ├── test_day7_acceptance.py
│   │   └── test_15a_acceptance.py
│   │
│   ├── employment/
│   │   ├── migrations/
│   │   ├── models.py
│   │   └── admin.py
│   │
│   ├── hrms/
│   │   ├── settings.py
│   │   └── urls.py
│   │
│   ├── pytest.ini
│   └── manage.py
│
├── .gitignore
└── README.md
```

## Completed Tasks

### 1. Django Project Setup

- Created the `common` and `people` Django applications.
- Configured the project folder structure.
- Registered the applications in Django settings.
- Configured API routes under `/v1/`.
- Created and tested an initial People API endpoint.

### 2. Tenant Model and Tenant ID Handling

- Created a reusable abstract `TenantModel`.
- Added `tenant_id`, `created_at`, and `updated_at` fields.
- Implemented a `get_tenant_id()` helper function.
- Added tenant identification through the `X-Tenant-Id` request header.
- Implemented an authenticated-user fallback.
- Created and tested tenant handling functionality.

### 3. PostgreSQL Database Setup

- Installed PostgreSQL 18.7.
- Created the `hrms_db` database.
- Configured Django to use PostgreSQL.
- Installed the Psycopg 3 database driver.
- Created a Django `RunSQL` migration to enable the `btree_gist` extension.
- Successfully applied and verified the migration.

### 4. Employee Personal Information Models

Created six tenant-aware database models in the `people` application:

| Model | Description |
|---|---|
| Person | Stores employee personal information. |
| IdentityDocument | Stores identity document details such as citizenship and passport information. |
| Address | Stores permanent, temporary, and mailing addresses. |
| EmergencyContact | Stores emergency contact information. |
| Dependant | Stores employee dependant and nominee information. |
| BankAccount | Stores employee bank account details. |

### 5. Database Constraints

Implemented database-level constraints to maintain data accuracy and consistency.

- **Check Constraints:** Validate values such as date ranges and nominee share percentages.
- **Unique Constraints:** Prevent duplicate identity documents and bank account identifiers within a tenant, and duplicate emergency contact priorities for a person.
- **Exclusion Constraints:** Prevent overlapping address periods and overlapping non-rejected bank account periods for the same person.

### 6. Database Migrations and Verification

- Created Django migration files for the six People models and their related changes.
- Successfully applied migrations to PostgreSQL.
- Verified People migrations using `showmigrations`.
- Ran Django's system check successfully with no issues.

### 7. Employment Model

Created and updated the `Employment` model in the `employment` application.

The model includes:

- Employee number.
- Worker type (Permanent, Probation, Contract, Time Bound, Casual, Part Time, Intern, Consultant).
- Employment status (Pending Approval, Pre Hire, Active, Suspended, Notice, Terminated, Cancelled).
- Hire date and original hire date.
- Probation end date.
- Confirmation date.
- Contract end date.
- Notice period.
- Work email and phone.
- Relationship with the `Person` model.
- Organization-related UUID references.
- FTE and cost allocation.
- Custom JSON data.
- External ID and reason code.
- Primary employment indicator.

### 8. Organization UUID References

Added UUID fields for organization-related references:

- `legal_entity_id`
- `position_id`
- `location_id`
- `manager_employment_id`
- `grade_id`
- `user_id`

These fields use UUID references without creating hard foreign-key relationships.

### 9. Number Sequence Model

Created the `NumberSequence` model to manage employee number sequences.

The model includes:

- `name` – identifies the sequence.
- `prefix` – defines the employee number prefix.
- `current_number` – stores the current sequence value.
- `padding` – defines the number of digits.

Implemented a `generate_next_number(year)` method using database transactions and row locking to safely increment the sequence.

Employee numbers follow this format:

```text
NP-2026-00001
NP-2026-00002
NP-2026-00003
```

The sequence is maintained separately for each tenant.

### 10. Employment Migrations and Verification

- Created and applied Employment migrations.
- Added the `PRE_HIRE` employment status.
- Added employment date and job-related fields.
- Added database constraints for primary employment and FTE.
- Added the employee `reason_code` field.
- Registered Employment and NumberSequence in Django Admin.
- Verified the Employment migrations successfully.
- Confirmed that Django reported no missing migrations.

### 11. Encryption and HMAC Blind Index Helpers

Created `common/crypto.py` to provide helper functions for handling sensitive employee information.

Implemented three helper functions:

**Encryption – `encrypt_value()`**

- Uses the Fernet encryption library.
- Converts readable text into encrypted text.
- Requires an encryption key.

**Decryption – `decrypt_value()`**

- Uses Fernet to decrypt encrypted values.
- Restores the original readable text.
- Requires the same encryption key used during encryption.

**HMAC Blind Index – `generate_blind_index()`**

- Uses HMAC with SHA-256.
- Generates a deterministic blind index from a value.
- Uses a separate HMAC key.
- Produces the same index for the same input and key.

Tested the helpers successfully:

- Verified encryption produces encrypted text.
- Verified decryption restores the original value.
- Verified blind-index generation.
- Confirmed that repeated generation with the same input and key produces the same result.

**Note:** These are initial helper implementations. Real Key Management Service (KMS) integration is part of the backlog and has not been implemented yet. Test keys are not intended for production use.

### 12. Employee Hire Serializers and API (Day 3–4)

Implemented employee hire serializers using Django REST Framework.

**Serializers created:**

- `IdentityDocumentSerializer`
- `PersonHireSerializer`
- `EmploymentHireSerializer`
- `JobHireSerializer`
- `EmployeeHireSerializer`

These serializers handle nested employee information and validate the submitted hire payload.

**Employee Hire API**

Implemented the endpoint:

```text
POST /v1/employees/
```

The endpoint accepts a nested employee hire payload containing:

- Personal information.
- Identity documents.
- Employment details.
- Job information.
- Reason code.
- Custom JSON data.

**Idempotency-Key Handling**

Implemented request idempotency to prevent duplicate employee creation when a request is submitted more than once.

- Requires an `Idempotency-Key` request header.
- Stores request information for each tenant.
- Returns the original response when the same key and payload are submitted again.
- Returns HTTP 409 when the same key is reused with a different payload.
- Stores the original response and HTTP status for repeated requests.

**Employee Number Generation**

- Generates employee numbers automatically.
- Uses the format `NP-YYYY-00001`.
- Maintains a separate number sequence for each tenant.
- Uses database transactions and row locking.

**Employment Status Handling**

- Automatically assigns `PRE_HIRE` when the hire date is in the future.
- Assigns `ACTIVE` when the hire date is today or earlier.

**Validation and Duplicate Checks**

- Added employee name validation.
- Added age validation.
- Added hire date validation.
- Added probation period validation.
- Added phone number format validation.
- Added Nepal PAN number validation and normalization.
- Added duplicate identity document checks using HMAC blind indexes.

**Testing Results**

The following checks completed successfully:

| Test | Result |
|---|---|
| Django system check | Passed |
| Migration check | No changes detected |
| Full project test suite | 15 tests passed |

**Pending Work:**

- Compensation schema implementation.
- Additional tenant-specific validation rules.
- Further organization reference validation.

### 15. Standard API Errors (Day 6)

Added one standard error format for the API.

```json
{"error": "common.not_found", "message": "Employee not found."}
```

- Every error from `/v1/` has an `error` code and a `message`.
- A custom exception handler (`common/exceptions.py`) adds codes to the standard Django REST Framework errors.
- Unknown URLs under `/v1/` return a JSON 404.
- Field validation errors (HTTP 400) keep the normal format: `{"field_name": ["message"]}`.

**Error Codes**

| Status | Code | When |
|---|---|---|
| 400 | `common.tenant_required` | `X-Tenant-Id` header is missing or not a UUID |
| 400 | `common.idempotency_key_required` | `Idempotency-Key` header is missing on hire |
| 400 | `common.invalid_idempotency_key` | `Idempotency-Key` header is not valid |
| 400 | `common.malformed_request` | Request body is not valid JSON |
| 401 | `common.not_authenticated` | Login required (login is not added yet) |
| 403 | `common.forbidden` | No permission (permissions are not added yet) |
| 404 | `common.not_found` | Employee detail (`/employees/<id>/`) or person (`/persons/<id>/...`) not found, or in another tenant. Also unknown URLs |
| 404 | `people.employee_not_found` | Employee not found on `/employees/<id>/personal/` and nested record routes |
| 404 | `people.record_not_found` | Address, contact, dependant, document or bank account not found |
| 405 | `common.method_not_allowed` | Request method is not allowed for this URL |
| 406 | `common.not_acceptable` | Response format cannot be provided |
| 409 | `common.idempotency_conflict` | Same `Idempotency-Key` used with a different payload |
| 409 | `common.request_in_progress` | Same `Idempotency-Key` is still being processed |
| 409 | `common.database_conflict` | Database conflict with no more specific code |
| 200 | `people.nepali_mobile_format` | Warning only (not an error): mobile number does not look like a Nepali number, hire still works |
| 409 | `people.duplicate_identity` | Identity document already exists |
| 409 | `people.duplicate_bank_account` | Bank account already exists |
| 409 | `people.address_overlap` | Address dates overlap another address of the same type |
| 409 | `people.bank_account_overlap` | Bank account dates overlap another active account |
| 409 | `people.emergency_priority_taken` | Emergency contact priority already used |
| 409 | `people.version_conflict` | Personal details changed by someone else |
| 415 | `common.unsupported_media_type` | Request is not JSON |
| 429 | `common.rate_limited` | Too many requests |
| 500 | `common.server_error` | Server error |

**Pending Work:**

- V-CHR-04, 13 and 16: the rule text is not confirmed yet. V-CHR-01, 02, 03, 05 and 09 (given_name, age, PAN, hire_date, probation) are covered by the hire serializer and the Day 7 acceptance tests.

## Database Configuration

The project uses PostgreSQL as its database.

- **Database Name:** `hrms_db`
- **Database Server:** PostgreSQL 18.7
- **Database Driver:** Psycopg 3

The database connection is configured in `hrms/settings.py` using environment variables for sensitive credentials.

## Installation and Setup

### 1. Clone the Repository

```bash
git clone https://github.com/OmkarGrg/INTERN_PROJECT.git
cd INTERN_PROJECT
```

### 2. Create a Virtual Environment

```powershell
python -m venv venv
```

### 3. Activate the Virtual Environment

For Windows PowerShell:

```powershell
.\venv\Scripts\Activate.ps1
```

### 4. Install Dependencies

```powershell
python -m pip install django djangorestframework django-filter "psycopg[binary]" cryptography pytest pytest-django
```

### 5. Configure Environment Variables

Configure the required environment variables in PowerShell:

```powershell
$env:DB_PASSWORD = "your_postgres_password"
$env:DJANGO_SECRET_KEY = "your_django_secret_key"
$env:HRMS_ENCRYPTION_KEY = "your_fernet_encryption_key"
$env:HRMS_HMAC_KEY = "your_hmac_key"
```

Use your own generated keys. Do not commit passwords or secret keys to GitHub.

### 6. Navigate to the Django Project

```powershell
cd hrms
```

### 7. Apply Database Migrations

Make sure the PostgreSQL database `hrms_db` exists, then run:

```powershell
python manage.py migrate
```

### 8. Run the Development Server

```powershell
python manage.py runserver
```

Open the following URL in your browser:

```text
http://127.0.0.1:8000/v1/
```

### 13. Employee List and Detail API (Day 4-5)

Both requests need the `X-Tenant-Id` header.

| Request | Result |
|---|---|
| `GET /v1/employees/` | Employee list, newest first |
| `GET /v1/employees/<id>/` | One employee |

**Filters:** `status`, `worker_type`, `employee_number`, `name`, `hire_date_from`, `hire_date_to`, `legal_entity_id`, `position_id`, `location_id`, `manager_employment_id`, `grade_id`

**Search:** `q` searches the English name, preferred name, Devanagari name (`name_local`) and work email. `name` searches the name fields, including `name_local`. A person with only a Devanagari name can be hired, and can be found by typing in either script (EC-11).

**Cursor pagination:** 20 records per page. Use `page_size` to change it (maximum 100). Open the `next` or `previous` URL to move between pages.

### 14. Personal Details and Records API (Day 5)

All requests need the `X-Tenant-Id` header. `<id>` is the employee id.

| Request | Result |
|---|---|
| `GET /v1/employees/<id>/personal/` | Personal details |
| `PATCH /v1/employees/<id>/personal/` | Change personal details |

Five record types belong to the employee. Each has the same requests:

| Record | URL |
|---|---|
| Address | `/v1/employees/<id>/addresses/` |
| Emergency contact | `/v1/employees/<id>/emergency-contacts/` |
| Dependant | `/v1/employees/<id>/dependants/` |
| Identity document | `/v1/employees/<id>/identity-documents/` |
| Bank account | `/v1/employees/<id>/bank-accounts/` |

| Request | Result |
|---|---|
| `GET <url>` | List (`{"results": [...]}`) |
| `POST <url>` | Create |
| `GET <url><record_id>/` | One record |
| `PATCH <url><record_id>/` | Change some fields |
| `DELETE <url><record_id>/` | Delete (204) |

**Rules**

- `PUT` is not allowed. Use `PATCH`.
- Personal details have a `version`. Send `version` with a PATCH to stop two people overwriting each other. An old version gives `409 people.version_conflict`.
- Date of birth (person and dependant) is stored encrypted. It is returned as `date_of_birth`.
- Identity numbers and bank account numbers are stored encrypted and are never returned. Only the last 4 characters (`number_last4`, `account_number_last4`) are shown.
- Nepal PAN numbers are cleaned before the duplicate check, so `123-456-789` and `123456789` are the same number.
- `verified_status` and bank account `status` cannot be set through this API.
- Nominee shares of one person cannot add up to more than 100.
- Errors: `400` bad data or missing tenant, `404` employee or record not found (code depends on the route, see the error table), `409` conflict (overlapping dates, duplicate number, repeated emergency priority).

## Running Tests

To run the common application tests:

```powershell
python manage.py test common
```

To run the People application tests:

```powershell
python manage.py test people
```

To run all project tests:

```powershell
python manage.py test
```

To run the tests with pytest (from the `hrms` folder):

```powershell
python -m pytest
```

| Test file | Tests | Covers |
|---|---|---|
| `common/tests.py` | 4 | Tenant and encryption helpers |
| `common/test_exceptions.py` | 12 | Standard error format (Day 6) |
| `people/tests.py` | 22 | Hire API, list and detail |
| `people/test_records.py` | 49 | Personal details and nested records |
| `people/test_day7_acceptance.py` | 21 | Day 7 acceptance tests |
| `people/test_15a_acceptance.py` | 22 | 15a People API |
| `people/test_name_search.py` | 3 | Devanagari name and search |
| **Total** | **133** | |

## Django System Check

To check the project configuration:

```powershell
python manage.py check
```

To check whether any model migrations are missing:

```powershell
python manage.py makemigrations --check --dry-run
```

The latest full project test run completed successfully with 133 tests passing.

## Acceptance Criteria Status

| # | Criterion | Status |
|---|---|---|
| 1 | Create person and employment with `POST /employees`, read on list and detail | Done |
| 2 | Future hire with no workflow gives `PRE_HIRE` and an employee number (TC-CHR-001) | Done |
| 3 | Name only in Devanagari accepted, search covers both scripts (EC-11) | Done |
| 4 | Duplicate PAN with different spacing gives `409 people.duplicate_identity` (TC-CHR-009) | Done |
| 5 | given_name, age, PAN, hire_date and probation rules (V-CHR-01, 02, 03, 05, 09) | Done |
| 6 | Address, emergency contact and dependant CRUD | Done |
| 7 | Every row has `tenant_id` | Done |

## Known Issues and Open Items

- No login or permission checks yet (`401` and `403` are reserved).
- `404` error codes differ between `/employees/<id>/` (`common.not_found`) and the personal and nested routes (`people.employee_not_found`).
- The hire response returns the employee `id` as a string. List and detail return an integer.
- `hrms/db.sqlite3` and some `.pyc` files are tracked in Git and should be removed and added to `.gitignore`.
- V-CHR-04, 13 and 16 rule text is not confirmed.
- No audit trail for data changes yet.

## GitHub Repository

[HRMS Internship Project – GitHub](https://github.com/OmkarGrg/INTERN_PROJECT)

## 15a Core HR – People API

This implementation extends the existing People models and hire/read APIs for
the 15a Core HR slice. It includes tenant-scoped employee hire, employee reads,
personal details, and person-owned records. The API uses the existing common
error format and requires an `X-Tenant-Id` header on People endpoints.

### A. PostgreSQL setup and migrations

Use PostgreSQL and Psycopg 3. Create the `hrms_db` database before applying
migrations. PostgreSQL must allow the application user to create the test
database used by Django's test runner.

Configure these environment variables in the local environment; do not put
their values in source control:

- `DB_PASSWORD`
- `DJANGO_SECRET_KEY`
- `HRMS_ENCRYPTION_KEY`
- `HRMS_HMAC_KEY`

In PowerShell, create the database if needed and apply the schema:

```powershell
createdb -U postgres hrms_db
python manage.py makemigrations
python manage.py migrate
```

The common migration enables PostgreSQL's `btree_gist` extension used by the
date-range exclusion constraints. Existing address and bank dates are migrated
into half-open PostgreSQL `DateRangeField` values (`[from, to)`).

Tenant validation policy can be configured in Django Admin using
`PeopleTenantSettings` for `min_working_age`, `max_probation_days`,
`max_retro_days`, `allowed_work_email_domains`, and
`legal_entity_start_dates`.

### B. Tenant header

Send a tenant UUID with each API request:

```http
X-Tenant-Id: <tenant-uuid>
```

Example:

```powershell
curl.exe -H "X-Tenant-Id: <tenant-uuid>" `
  "http://127.0.0.1:8000/v1/employees/?status=ACTIVE"
```

Missing or invalid tenant IDs return `400 common.tenant_required`. A person
or employee that is not visible to the current tenant returns a `404`
(`common.not_found` on employee detail and person routes,
`people.employee_not_found` on employee nested routes).

### C. Running tests

Run the complete pytest suite and Django suite from `hrms/`:

```powershell
python -m pytest -v
python manage.py test
```

Both runners use the configured PostgreSQL backend. The PostgreSQL user needs
permission to create and drop Django's test database. Set the required
environment variables before running tests; never use production secrets as
test values.

### D. API endpoints

All endpoints are under `/v1/` and tenant-scoped.

| Method and path | Purpose |
|---|---|
| `POST /employees/` | Create an employee hire. Requires `Idempotency-Key`; accepts `person`, `identity_documents` (also supported under `person` for older clients), `employment`, `job`, `reason_code`, and `custom`. Unsupported non-empty compensation data is rejected rather than discarded. |
| `GET /employees/` | Cursor-paginated employee list. Filters include `status`, `worker_type`, `legal_entity_id`, `org_unit_id`, `location_id`, `manager_id`, `q`, `updated_since`, and `effective_date`, along with the earlier employee filters. |
| `GET /employees/{employment_id}/` | Tenant-scoped employee detail. Supports `effective_date`, comma-separated `fields`, and `expand=manager,position,org_unit,location`. |
| `GET /employees/{employment_id}/personal/` | Read personal details. |
| `PATCH /employees/{employment_id}/personal/` | Update personal details with optimistic `version` checking. |
| `GET /persons/{person_id}/personal/` | Read personal details by person ID. |
| `PATCH /persons/{person_id}/personal/` | Update personal details by person ID. |
| `GET/POST /persons/{person_id}/{record}/` | List or create addresses, emergency contacts, dependants, identity documents, and bank accounts. |
| `GET/PATCH/DELETE /persons/{person_id}/{record}/{record_id}/` | Read, update, or delete an owned record. |

The existing employee-nested record routes remain available for compatibility.
Cursor pages default to 20 results and allow up to 100. `include_descendants`
is not implemented; requesting descendant expansion returns a validation error
until Group 2 organization APIs are integrated.

### E. Group 2 integration and backlog

No Group 2 Organization or LegalEntity API is present in this repository yet.
The current `legal_entity_id`, `org_unit_id`, `position_id`, `location_id`,
`manager_employment_id`, and `grade_id` values are UUID references, not hard
foreign keys. Tenant policy can temporarily provide legal-entity start dates
for hire-date validation. Replace these stubs with Group 2 relations and
descendant/start-date lookups when those APIs become available.

This slice does not implement approval workflows, headcount or manager
validation, effective-dating history/ripple, job changes, terminations APIs,
ESS, documents, imports, or KMS integration. Compensation remains unsupported
until its schema is confirmed.
