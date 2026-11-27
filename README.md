# HRMS – Human Resource Management System

## Project Overview

The Human Resource Management System (HRMS) is a web-based application developed using Django and PostgreSQL. The project aims to manage employee information and support different HR-related activities.

## Technologies Used

- **Backend:** Python, Django
- **Database:** PostgreSQL 18.7
- **Database Driver:** Psycopg 3
- **Encryption Library:** Cryptography (Fernet)
- **Hashing:** Python HMAC and SHA-256
- **Version Control:** Git and GitHub
- **IDE:** Visual Studio Code

## Project Structure

```text
INTERN_PROJECT/
│
├── venv/
│
├── hrms/
│   ├── common/
│   │   ├── migrations/
│   │   ├── crypto.py
│   │   ├── models.py
│   │   ├── tenant.py
│   │   └── tests.py
│   │
│   ├── people/
│   │   ├── migrations/
│   │   ├── models.py
│   │   ├── views.py
│   │   └── urls.py
│   │
│   ├── employment/
│   │   ├── migrations/
│   │   ├── models.py
│   │   ├── admin.py
│   │   ├── views.py
│   │   └── tests.py
│   │
│   ├── hrms/
│   │   ├── settings.py
│   │   └── urls.py
│   │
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
- Created four unit tests, all of which passed.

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
- Verified all People migrations using `showmigrations`.
- Ran Django's system check successfully with no issues.

### 7. Employment Model

Created the `Employment` model in the new `employment` application.

The model includes:

- Employee number.
- Employee type (Full Time, Part Time, Contract, Intern, Temporary).
- Employment status (Active, Inactive, On Leave, Terminated).
- Employment start and end dates.
- Relationship with the `Person` model.
- Tenant-specific unique employee numbers.

### 8. Organization UUID References

Added UUID fields to represent organization-related references:

- `legal_entity_id`
- `department_id`
- `business_unit_id`
- `location_id`

These fields use UUID references without creating hard foreign-key relationships.

### 9. Number Sequence Model

Created the `NumberSequence` model to manage employee number sequences.

The model includes:

- `name` – identifies the sequence.
- `prefix` – defines the employee number prefix.
- `current_number` – stores the current sequence value.
- `padding` – defines the number of digits.

Implemented a `generate_next_number()` method using database transactions and row locking to safely increment the sequence.

Example generated employee numbers:

```text
EMP0001
EMP0002
EMP0003
```

### 10. Employment Migrations and Verification

- Created and applied the initial Employment migration.
- Created the `employment_employment` and `employment_number_sequence` database tables.
- Registered Employment and NumberSequence in Django Admin.
- Verified the Employment migrations successfully.
- Tested employee number generation.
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

```bash
python -m venv venv
```

### 3. Activate the Virtual Environment

For Windows PowerShell:

```powershell
.\venv\Scripts\Activate.ps1
```

### 4. Install Dependencies

```powershell
python -m pip install django "psycopg[binary]" cryptography
```

### 5. Configure Environment Variables

For Windows PowerShell, set your PostgreSQL password and Django secret key:

```powershell
$env:DB_PASSWORD = "your_postgres_password"
$env:DJANGO_SECRET_KEY = "your_django_secret_key"
```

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

http://127.0.0.1:8000/v1/

## Running Tests

To run the common application tests:

```powershell
python manage.py test common
```

The tenant handling tests currently cover:

- Tenant ID from request header.
- Invalid tenant ID.
- Missing tenant ID.
- Tenant ID from an authenticated user.

## Django System Check

To check the project configuration:

```powershell
python manage.py check
```

The system check completed successfully with no issues.

## GitHub Repository

[HRMS Internship Project – GitHub](https://github.com/OmkarGrg/INTERN_PROJECT)
