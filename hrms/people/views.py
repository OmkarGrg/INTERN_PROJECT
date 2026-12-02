
import hashlib
import json

from django.conf import settings
from django.db import IntegrityError, transaction
from django.http import JsonResponse

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status

from common.models import IdempotencyRecord
from common.tenant import get_tenant_id
from common.crypto import generate_blind_index

from .models import IdentityDocument
from .serializers import EmployeeHireSerializer


class DuplicateIdentityError(Exception):
    pass


def api_home(request):
    return JsonResponse({
        "message": "HRMS People API is working!",
        "status": "success"
    })


class EmployeeHireView(APIView):

    def post(self, request):
        # Get tenant ID from the request.
        tenant_id = get_tenant_id(request)

        if not tenant_id:
            return Response(
                {
                    "error": "common.tenant_required",
                    "message": "A valid X-Tenant-Id header is required."
                },
                status=status.HTTP_400_BAD_REQUEST
            )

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

        except IntegrityError:
            return Response(
                {
                    "error": "common.database_conflict",
                    "message": (
                        "The request conflicts with an existing database record."
                    )
                },
                status=status.HTTP_409_CONFLICT
            )
