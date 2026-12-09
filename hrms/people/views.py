
import hashlib
import json
import re
from datetime import date

from django.conf import settings
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django_filters.rest_framework import DjangoFilterBackend

from rest_framework.generics import ListAPIView, RetrieveAPIView
from rest_framework.response import Response
from rest_framework import status

from common.models import IdempotencyRecord
from common.tenant import get_tenant_id
from common.crypto import generate_blind_index
from employment.models import Employment

from .filters import EmployeeFilter
from .models import IdentityDocument
from .pagination import EmployeeCursorPagination
from .serializers import (
    EmployeeDetailSerializer,
    EmployeeHireSerializer,
    EmployeeListSerializer,
)


class DuplicateIdentityError(Exception):
    pass


def api_home(request):
    return JsonResponse({
        "message": "HRMS People API is working!",
        "status": "success"
    })


def tenant_required_response():
    return Response(
        {
            "error": "common.tenant_required",
            "message": "A valid X-Tenant-Id header is required."
        },
        status=status.HTTP_400_BAD_REQUEST
    )


def is_nepali_mobile_warning(phone):
    return bool(re.fullmatch(r"\+9779\d{9}", phone or ""))


class TenantEmployeeMixin:
    """Limit employee queries to the tenant of the request."""

    def get_queryset(self):
        tenant_id = get_tenant_id(self.request)

        if not tenant_id:
            return Employment.objects.none()

        return Employment.objects.filter(
            tenant_id=tenant_id,
            person__tenant_id=tenant_id
        ).select_related("person")


class EmployeeHireView(TenantEmployeeMixin, ListAPIView):
    """GET lists employees. POST hires a new employee."""

    serializer_class = EmployeeListSerializer
    pagination_class = EmployeeCursorPagination
    filter_backends = [DjangoFilterBackend]
    filterset_class = EmployeeFilter

    def list(self, request, *args, **kwargs):
        if not get_tenant_id(request):
            return tenant_required_response()

        return super().list(request, *args, **kwargs)

    def post(self, request):
        # Get tenant ID from the request.
        tenant_id = get_tenant_id(request)

        if not tenant_id:
            return tenant_required_response()

        # Require the Idempotency-Key header.
        idempotency_key = request.headers.get("Idempotency-Key")

        if not idempotency_key:
            return Response(
                {
                    "error": "common.idempotency_key_required",
                    "message": "Idempotency-Key header is required."
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        if len(idempotency_key) > 255:
            return Response(
                {
                    "error": "common.invalid_idempotency_key",
                    "message": "Idempotency-Key cannot exceed 255 characters."
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        # Validate the hire payload.
        serializer = EmployeeHireSerializer(
            data=request.data,
            context={
                "request": request,
                "tenant_id": tenant_id
            }
        )

        if not serializer.is_valid():
            return Response(
                serializer.errors,
                status=status.HTTP_400_BAD_REQUEST
            )

        # Generate a hash of the request body.
        request_body = json.dumps(
            request.data,
            sort_keys=True,
            separators=(",", ":"),
            default=str
        )

        request_hash = hashlib.sha256(
            request_body.encode("utf-8")
        ).hexdigest()

        hmac_key = getattr(settings, "HRMS_HMAC_KEY", None)

        if not hmac_key:
            return Response(
                {"error": "HRMS_HMAC_KEY is not configured."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

        try:
            with transaction.atomic():

                # Create or retrieve the idempotency record.
                record, created = IdempotencyRecord.objects.get_or_create(
                    tenant_id=tenant_id,
                    key=idempotency_key,
                    defaults={
                        "request_hash": request_hash,
                        "is_complete": False
                    }
                )

                # Handle a repeated request.
                if not created:

                    if record.request_hash != request_hash:
                        return Response(
                            {
                                "error": "common.idempotency_conflict",
                                "message": (
                                    "This key was already used with "
                                    "a different request."
                                )
                            },
                            status=status.HTTP_409_CONFLICT
                        )

                    if record.is_complete:
                        return Response(
                            record.response_data,
                            status=record.response_status
                        )

                    return Response(
                        {
                            "error": "common.request_in_progress",
                            "message": "This request is still being processed."
                        },
                        status=status.HTTP_409_CONFLICT
                    )

                # Check for duplicate identity documents.
                seen_documents = set()

                for document in serializer.validated_data["person"].get(
                    "identity_documents", []
                ):
                    number = document.get(
                        "normalized_number", document["number"]
                    )

                    blind_index = generate_blind_index(
                        number, hmac_key
                    )

                    document_key = (
                        document["doc_type"],
                        blind_index
                    )

                    if document_key in seen_documents:
                        raise DuplicateIdentityError

                    seen_documents.add(document_key)

                    duplicate = IdentityDocument.objects.filter(
                        tenant_id=tenant_id,
                        doc_type=document["doc_type"],
                        number_blind_idx=blind_index
                    ).exists()

                    if duplicate:
                        raise DuplicateIdentityError

                # Create person and employment.
                employment = serializer.save()

                response_data = {
                    "message": "Employee hired successfully.",
                    "employee": {
                        "id": str(employment.id),
                        "person_id": str(employment.person_id),
                        "employee_number": employment.employee_number,
                        "worker_type": employment.worker_type,
                        "status": employment.status,
                        "hire_date": employment.hire_date.isoformat()
                    }
                }
                warnings = []
                if (
                    is_nepali_mobile_warning(
                        serializer.validated_data["person"].get(
                            "personal_phone", ""
                        )
                    )
                    or is_nepali_mobile_warning(
                        serializer.validated_data["employment"].get(
                            "work_phone", ""
                        )
                    )
                ):
                    warnings.append({
                        "code": "people.nepali_mobile_format",
                        "message": (
                            "Nepali mobile numbers should be reviewed "
                            "against the tenant phone-format policy."
                        ),
                    })
                if warnings:
                    response_data["warnings"] = warnings

                # Store the response for future retries.
                record.response_data = response_data
                record.response_status = status.HTTP_201_CREATED
                record.is_complete = True

                record.save(
                    update_fields=[
                        "response_data",
                        "response_status",
                        "is_complete",
                        "updated_at"
                    ]
                )

            return Response(
                response_data,
                status=status.HTTP_201_CREATED
            )

        except DuplicateIdentityError:
            return Response(
                {
                    "error": "people.duplicate_identity",
                    "message": "This identity document already exists."
                },
                status=status.HTTP_409_CONFLICT
            )

        except IntegrityError as exc:
            constraint_name = getattr(
                getattr(exc.__cause__, "diag", None),
                "constraint_name",
                "",
            )
            if constraint_name == "unique_identity_document_per_tenant":
                return Response(
                    {
                        "error": "people.duplicate_identity",
                        "message": "This identity document already exists.",
                    },
                    status=status.HTTP_409_CONFLICT,
                )
            return Response(
                {
                    "error": "common.database_conflict",
                    "message": (
                        "The request conflicts with an existing database record."
                    )
                },
                status=status.HTTP_409_CONFLICT
            )


class EmployeeDetailView(TenantEmployeeMixin, RetrieveAPIView):
    """GET one employee of the current tenant."""

    serializer_class = EmployeeDetailSerializer

    def retrieve(self, request, *args, **kwargs):
        if not get_tenant_id(request):
            return tenant_required_response()

        employee_id = kwargs["pk"]
        queryset = self.get_queryset()
        employee = queryset.filter(pk=employee_id).first()
        if not employee:
            return Response(
                {
                    "error": "common.not_found",
                    "message": "Employee not found."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        effective_date = request.query_params.get("effective_date")
        if effective_date:
            try:
                as_of = date.fromisoformat(effective_date)
            except ValueError:
                return Response(
                    {"effective_date": ["Enter a valid date."]},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if (
                employee.hire_date > as_of
                or (
                    employee.termination_date
                    and employee.termination_date < as_of
                )
                or employee.status == "CANCELLED"
            ):
                return Response(
                    {
                        "error": "common.not_found",
                        "message": "Employee not found."
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )

        data = self.get_serializer(employee).data
        requested_fields = request.query_params.get("fields")
        if requested_fields:
            selected = {
                name.strip()
                for name in requested_fields.split(",")
                if name.strip()
            }
            unknown = selected.difference(data)
            if unknown:
                return Response(
                    {"fields": [f"Unknown fields: {', '.join(sorted(unknown))}."]},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            data = {key: value for key, value in data.items() if key in selected}

        expand = {
            value.strip()
            for value in request.query_params.get("expand", "").split(",")
            if value.strip()
        }
        unsupported = expand.difference(
            {"manager", "position", "org_unit", "location"}
        )
        if unsupported:
            return Response(
                {"expand": [f"Unsupported expansions: {', '.join(sorted(unsupported))}."]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if "manager" in expand:
            data["manager"] = (
                {"id": str(employee.manager_employment_id)}
                if employee.manager_employment_id
                else None
            )
        for field, reference in (
            ("position", employee.position_id),
            ("org_unit", employee.org_unit_id),
            ("location", employee.location_id),
        ):
            if field in expand:
                data[field] = (
                    {"id": str(reference)} if reference else None
                )

        return Response(data)
