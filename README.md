# HRMS – Human Resource Management System

## Project Overview
This project is a Human Resource Management System (HRMS) developed using Django and Django REST Framework. It aims to manage employee information and support core HR operations.

## Technologies Used
- Python
- Django
- Django REST Framework
- SQLite
- Git and GitHub

## Project Structure
```text
hrms/
├── common/
├── people/
├── hrms/
├── manage.py
└── db.sqlite3
```

## Completed Tasks

### Day 1 – Project Setup
- Created the Django project.
- Created the `common` and `people` applications.
- Registered the applications in Django settings.
- Configured the `/v1/` API route.
- Created and tested a sample API endpoint.

### Day 2 – Tenant Handling
- Created an abstract `TenantModel` with `tenant_id`, `created_at`, and `updated_at` fields.
- Created a helper function to retrieve the tenant ID from the `X-Tenant-Id` request header.
- Added fallback logic to retrieve the tenant ID from an authenticated user when available.
- Added unit tests for tenant ID handling.

## Setup Instructions

1. Clone the repository:
```bash
git clone <your-repository-url>
```

2. Navigate to the project folder:
```bash
cd hrms
```

3. Create and activate a virtual environment:
```bash
python -m venv venv
```

On Windows PowerShell:
```powershell
.\venv\Scripts\Activate.ps1
```

4. Install dependencies:
```bash
pip install django djangorestframework
```

5. Apply migrations:
```bash
python manage.py migrate
```

6. Run the development server:
```bash
python manage.py runserver
```

## API Endpoint

| Method | Endpoint | Description |
|---|---|---|
| GET | `/v1/` | Checks whether the People API is working |

## Running Tests

```bash
python manage.py test common
```

## Project Status
The initial Django setup and basic tenant ID handling have been completed. Further employee models and REST API endpoints will be developed in upcoming tasks.
