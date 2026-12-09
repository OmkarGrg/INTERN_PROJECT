from django.db import IntegrityError, transaction
from django.db.models import Min
from rest_framework import status
from rest_framework.generics import ListCreateAPIView, RetrieveUpdateDestroyAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from common.tenant import get_tenant_id
from employment.models import Employment
from people.models import (
    Address,
    BankAccount,
    Dependant,
    EmergencyContact,
    IdentityDocument,
    Person,
)

from .api_errors import ApiError, conflict_from_integrity_error
from .record_serializers import (
    AddressSerializer,
    BankAccountSerializer,
    DependantSerializer,
    EmergencyContactSerializer,
    IdentityDocumentSerializer,
    PersonalSerializer,
)


class EmployeeScopedMixin:
    """Resolve a tenant-scoped employee or person from the URL."""

    tenant_id = None
    employment = None
    person = None

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)

        self.tenant_id = get_tenant_id(request)

        if not self.tenant_id:
            raise ApiError(
                status.HTTP_400_BAD_REQUEST,
                "common.tenant_required",
                "A valid X-Tenant-Id header is required."
            )

        if "person_id" in kwargs:
            self.person = Person.objects.filter(
                pk=kwargs["person_id"],
                tenant_id=self.tenant_id,
            ).first()
            error_code = "common.not_found"
            message = "Person not found."
        else:
            self.employment = Employment.objects.filter(
                pk=kwargs["employee_id"],
                tenant_id=self.tenant_id,
                person__tenant_id=self.tenant_id
            ).select_related("person").first()
            self.person = (
                self.employment.person if self.employment else None
            )
            error_code = "people.employee_not_found"
            message = "Employee not found."

        if not self.person:
            raise ApiError(
                status.HTTP_404_NOT_FOUND,
                error_code,
                message,
            )

    def serializer_context(self):
        return {
            "request": self.request,
            "tenant_id": self.tenant_id,
            "person": self.person,
        }

    def get_serializer_context(self):
        return self.serializer_context()

    def save_serializer(self, serializer, **extra):
        """Save inside a savepoint and turn constraint errors into 409."""
        try:
            with transaction.atomic():
                return serializer.save(**extra)
        except IntegrityError as exc:
            raise conflict_from_integrity_error(exc)


class PersonalView(EmployeeScopedMixin, APIView):
    """GET and PATCH the personal details of an employee."""

    http_method_names = ["get", "patch", "head", "options"]

    def get(self, request, employee_id=None, person_id=None):
        serializer = PersonalSerializer(
            self.person, context=self.serializer_context()
        )

        return Response(serializer.data)

    def patch(self, request, employee_id=None, person_id=None):
        with transaction.atomic():
            # Lock the row so two edits cannot overwrite each other.
            person = Person.objects.select_for_update().get(
                pk=self.person.pk
            )

            first_hire = Employment.objects.filter(
                tenant_id=self.tenant_id, person=person
            ).aggregate(first=Min("hire_date"))["first"]

            serializer = PersonalSerializer(
                person,
                data=request.data,
                partial=True,
                context={**self.serializer_context(), "hire_date": first_hire}
            )
            serializer.is_valid(raise_exception=True)

            expected_version = serializer.validated_data.pop("version", None)

            if expected_version is not None and expected_version != person.version:
                raise ApiError(
                    status.HTTP_409_CONFLICT,
                    "people.version_conflict",
                    "This record was changed by someone else. "
                    "Get it again and retry."
                )

            serializer.save()

        return Response(serializer.data)


class RecordListCreateView(EmployeeScopedMixin, ListCreateAPIView):
    """List and create records that belong to one person."""

    model = None
    pagination_class = None

    def get_queryset(self):
        if not self.person:
            return self.model.objects.none()

        return self.model.objects.filter(
            tenant_id=self.tenant_id, person=self.person
        ).order_by("id")

    def list(self, request, *args, **kwargs):
        serializer = self.get_serializer(self.get_queryset(), many=True)

        return Response({"results": serializer.data})

    def perform_create(self, serializer):
        self.save_serializer(
            serializer, tenant_id=self.tenant_id, person=self.person
        )


class RecordDetailView(EmployeeScopedMixin, RetrieveUpdateDestroyAPIView):
    """Get, change (PATCH) or delete one record of one person."""

    model = None
    http_method_names = ["get", "patch", "delete", "head", "options"]

    def get_queryset(self):
        if not self.person:
            return self.model.objects.none()

        return self.model.objects.filter(
            tenant_id=self.tenant_id, person=self.person
        )

    def get_object(self):
        record = self.get_queryset().filter(pk=self.kwargs["pk"]).first()

        if not record:
            raise ApiError(
                status.HTTP_404_NOT_FOUND,
                "people.record_not_found",
                "Record not found."
            )

        return record

    def perform_update(self, serializer):
        self.save_serializer(serializer)


class AddressListView(RecordListCreateView):
    model = Address
    serializer_class = AddressSerializer


class AddressDetailView(RecordDetailView):
    model = Address
    serializer_class = AddressSerializer


class EmergencyContactListView(RecordListCreateView):
    model = EmergencyContact
    serializer_class = EmergencyContactSerializer


class EmergencyContactDetailView(RecordDetailView):
    model = EmergencyContact
    serializer_class = EmergencyContactSerializer


class DependantListView(RecordListCreateView):
    model = Dependant
    serializer_class = DependantSerializer


class DependantDetailView(RecordDetailView):
    model = Dependant
    serializer_class = DependantSerializer


class IdentityDocumentListView(RecordListCreateView):
    model = IdentityDocument
    serializer_class = IdentityDocumentSerializer


class IdentityDocumentDetailView(RecordDetailView):
    model = IdentityDocument
    serializer_class = IdentityDocumentSerializer


class BankAccountListView(RecordListCreateView):
    model = BankAccount
    serializer_class = BankAccountSerializer


class BankAccountDetailView(RecordDetailView):
    model = BankAccount
    serializer_class = BankAccountSerializer
