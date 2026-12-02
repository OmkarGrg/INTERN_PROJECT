from rest_framework import status
from rest_framework.exceptions import APIException


class ApiError(APIException):
    """An error that is returned as {"error": ..., "message": ...}."""

    def __init__(self, status_code, error, message):
        self.status_code = status_code
        self.detail = {"error": error, "message": message}


# Database constraint name -> (error code, message).
CONSTRAINT_ERRORS = {
    "exclude_overlapping_addresses": (
        "people.address_overlap",
        "This address period overlaps another address of the same type."
    ),
    "exclude_overlapping_bank_accounts": (
        "people.bank_account_overlap",
        "This bank account period overlaps another active bank account."
    ),
    "unique_emergency_contact_priority_per_person": (
        "people.emergency_priority_taken",
        "This person already has an emergency contact with that priority."
    ),
    "unique_identity_document_per_tenant": (
        "people.duplicate_identity",
        "This identity document already exists."
    ),
    "unique_bank_account_per_tenant": (
        "people.duplicate_bank_account",
        "This bank account already exists."
    ),
}


def conflict_from_integrity_error(exc):
    """Turn a database IntegrityError into a 409 ApiError."""
    cause = exc.__cause__ or exc
    diag = getattr(cause, "diag", None)
    name = getattr(diag, "constraint_name", None) or ""

    if name not in CONSTRAINT_ERRORS:
        text = str(cause)
        name = next((key for key in CONSTRAINT_ERRORS if key in text), "")

    error, message = CONSTRAINT_ERRORS.get(
        name,
        (
            "common.database_conflict",
            "The request conflicts with an existing database record."
        )
    )

    return ApiError(status.HTTP_409_CONFLICT, error, message)
