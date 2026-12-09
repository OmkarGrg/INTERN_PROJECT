
import re
import unicodedata

from datetime import date, timedelta
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from rest_framework import serializers

from common.crypto import encrypt_value, generate_blind_index
from employment.models import Employment, NumberSequence
from people.models import IdentityDocument, PeopleTenantSettings, Person


def valid_given_name(value):
    value = value.strip()
    return bool(value) and all(
        unicodedata.category(char)[0] in {"L", "M"}
        or char.isspace()
        or char in ".'-’"
        for char in value
    )


def get_people_tenant_settings(tenant_id):
    return PeopleTenantSettings.objects.filter(tenant_id=tenant_id).first()


def normalize_nepal_pan(value):
    normalized = unicodedata.normalize("NFKC", value)
    normalized = normalized.translate(str.maketrans("०१२३४५६७८९", "0123456789"))
    normalized = re.sub(r"[\s-]", "", normalized)
    if not re.fullmatch(r"\d{9}", normalized):
        raise serializers.ValidationError(
            "Nepal PAN must contain exactly 9 digits."
        )
    return normalized


class IdentityDocumentSerializer(serializers.Serializer):
    doc_type = serializers.ChoiceField(
        choices=IdentityDocument.DOC_TYPE_CHOICES
    )
    number = serializers.CharField(max_length=100)

    issuing_country = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True
    )
    issuing_authority = serializers.CharField(
        max_length=150,
        required=False,
        allow_blank=True
    )
    issued_on = serializers.DateField(
        required=False,
        allow_null=True
    )
    expires_on = serializers.DateField(
        required=False,
        allow_null=True
    )


class PersonHireSerializer(serializers.Serializer):
    given_name = serializers.CharField(max_length=100)

    middle_name = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True
    )
    family_name = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True
    )
    preferred_name = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True
    )
    name_local = serializers.CharField(
        max_length=255,
        required=False,
        allow_blank=True
    )

    gender = serializers.ChoiceField(
        choices=Person.GENDER_CHOICES,
        required=False
    )

    date_of_birth = serializers.DateField()

    nationality = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True
    )

    marital_status = serializers.ChoiceField(
        choices=Person.MARITAL_STATUS_CHOICES,
        required=False
    )

    personal_email = serializers.EmailField(
        required=False,
        allow_blank=True
    )
    personal_phone = serializers.CharField(
        max_length=20,
        required=False,
        allow_blank=True
    )

    identity_documents = IdentityDocumentSerializer(
        many=True,
        required=False
    )

    custom = serializers.JSONField(
        required=False,
        default=dict
    )

    def validate_given_name(self, value):
        value = value.strip()

        if not valid_given_name(value):
            raise serializers.ValidationError(
                "Given name must contain Unicode letters, spaces, "
                "periods, apostrophes or hyphens only."
            )

        return value

    def validate_personal_phone(self, value):
        if value and not re.fullmatch(r"\+[1-9]\d{1,14}", value):
            raise serializers.ValidationError(
                "Phone number must use E.164 format."
            )

        return value

    def validate(self, attrs):
        identity_documents = attrs.get("identity_documents", [])

        for document in identity_documents:
            if document["doc_type"] == "NP_PAN":
                try:
                    document["normalized_number"] = normalize_nepal_pan(
                        document["number"]
                    )
                except serializers.ValidationError as exc:
                    raise serializers.ValidationError({
                        "identity_documents": exc.detail
                    })

        return attrs


class EmploymentHireSerializer(serializers.Serializer):
    worker_type = serializers.ChoiceField(
        choices=Employment.WORKER_TYPE_CHOICES
    )

    hire_date = serializers.DateField()

    original_hire_date = serializers.DateField(
        required=False,
        allow_null=True
    )

    probation_end_date = serializers.DateField(
        required=False,
        allow_null=True
    )

    confirmation_date = serializers.DateField(
        required=False,
        allow_null=True
    )

    contract_end_date = serializers.DateField(
        required=False,
        allow_null=True
    )

    notice_period_days = serializers.IntegerField(
        required=False,
        min_value=0,
        default=0
    )

    work_email = serializers.EmailField(
        required=False,
        allow_blank=True
    )

    work_phone = serializers.CharField(
        max_length=20,
        required=False,
        allow_blank=True
    )

    user_id = serializers.UUIDField(
        required=False,
        allow_null=True
    )

    legal_entity_id = serializers.UUIDField(
        required=False,
        allow_null=True
    )

    external_id = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True
    )

    is_primary = serializers.BooleanField(default=True)

    custom = serializers.JSONField(
        required=False,
        default=dict
    )

    def validate_work_phone(self, value):
        if value and not re.fullmatch(r"\+[1-9]\d{1,14}", value):
            raise serializers.ValidationError(
                "Work phone must use E.164 format."
            )

        return value

    def validate_work_email(self, value):
        policy = get_people_tenant_settings(self.context["tenant_id"])
        domains = (
            policy.allowed_work_email_domains
            if policy
            else getattr(settings, "PEOPLE_ALLOWED_WORK_EMAIL_DOMAINS", [])
        )
        if value and domains:
            domain = value.rsplit("@", 1)[-1].lower()
            if domain not in {item.lower() for item in domains}:
                raise serializers.ValidationError(
                    "Work email domain is not allowed for this tenant."
                )
        return value


class JobHireSerializer(serializers.Serializer):
    org_unit_id = serializers.UUIDField(
        required=False,
        allow_null=True,
    )

    position_id = serializers.UUIDField(
        required=False,
        allow_null=True
    )

    location_id = serializers.UUIDField(
        required=False,
        allow_null=True
    )

    manager_employment_id = serializers.UUIDField(
        required=False,
        allow_null=True
    )

    grade_id = serializers.UUIDField(
        required=False,
        allow_null=True
    )

    fte = serializers.DecimalField(
        max_digits=4,
        decimal_places=2,
        required=False,
        default=Decimal("1.00")
    )

    cost_allocation = serializers.JSONField(
        required=False,
        default=dict
    )

    def validate_fte(self, value):
        if value < Decimal("0.01") or value > Decimal("1.00"):
            raise serializers.ValidationError(
                "FTE must be between 0.01 and 1.00."
            )

        return value


class EmployeeHireSerializer(serializers.Serializer):
    person = PersonHireSerializer()
    identity_documents = IdentityDocumentSerializer(
        many=True,
        required=False,
    )
    employment = EmploymentHireSerializer()

    job = JobHireSerializer(
        required=False,
        default=dict
    )

    reason_code = serializers.CharField(
        max_length=50,
        required=False,
        allow_blank=True
    )

    custom = serializers.JSONField(
        required=False,
        default=dict
    )

    compensation = serializers.JSONField(
        required=False,
        allow_null=True
    )

    def validate(self, attrs):
        person_data = attrs["person"]
        employment_data = attrs["employment"]
        tenant_settings = get_people_tenant_settings(
            self.context["tenant_id"]
        )

        root_documents = attrs.get("identity_documents", [])
        nested_documents = person_data.get("identity_documents", [])
        if root_documents and nested_documents:
            raise serializers.ValidationError({
                "identity_documents": (
                    "Provide identity documents either at the root or "
                    "inside person, not both."
                )
            })
        if root_documents:
            for document in root_documents:
                if document["doc_type"] == "NP_PAN":
                    try:
                        document["normalized_number"] = normalize_nepal_pan(
                            document["number"]
                        )
                    except serializers.ValidationError as exc:
                        raise serializers.ValidationError({
                            "identity_documents": exc.detail
                        })
            person_data["identity_documents"] = root_documents

        if attrs.get("compensation"):
            raise serializers.ValidationError({
                "compensation": (
                    "Compensation fields are pending the confirmed schema."
                )
            })

        dob = person_data["date_of_birth"]
        hire_date = employment_data["hire_date"]

        age = hire_date.year - dob.year - (
            (hire_date.month, hire_date.day) < (dob.month, dob.day)
        )

        minimum_working_age = (
            tenant_settings.min_working_age
            if tenant_settings
            else getattr(settings, "PEOPLE_MIN_WORKING_AGE", 18)
        )
        if age < minimum_working_age or age > 80:
            raise serializers.ValidationError({
                "person": {
                    "date_of_birth": (
                        "Employee age at hire must be between "
                        f"{minimum_working_age} and 80."
                    )
                }
            })

        today = date.today()

        if hire_date > today + timedelta(days=365):
            raise serializers.ValidationError({
                "employment": {
                    "hire_date": (
                        "Hire date cannot be more than one year "
                        "in the future."
                    )
                }
            })

        max_retro_days = (
            tenant_settings.max_retro_days
            if tenant_settings and tenant_settings.max_retro_days is not None
            else getattr(settings, "PEOPLE_MAX_RETRO_DAYS", None)
        )

        if max_retro_days is not None:
            if (today - hire_date).days > max_retro_days:
                raise serializers.ValidationError({
                    "employment": {
                        "hire_date": (
                            "Hire date exceeds the allowed "
                            "retroactive period."
                        )
                    }
                })

        legal_entity_id = employment_data.get("legal_entity_id")
        entity_start_dates = (
            tenant_settings.legal_entity_start_dates
            if tenant_settings
            else getattr(settings, "PEOPLE_LEGAL_ENTITY_START_DATES", {})
        )
        if legal_entity_id:
            entity_start = entity_start_dates.get(str(legal_entity_id))
            if entity_start and hire_date < date.fromisoformat(entity_start):
                raise serializers.ValidationError({
                    "employment": {
                        "hire_date": (
                            "Hire date cannot be earlier than the legal "
                            "entity start date."
                        )
                    }
                })

        probation_end_date = employment_data.get(
            "probation_end_date"
        )

        if probation_end_date:
            if probation_end_date < hire_date:
                raise serializers.ValidationError({
                    "employment": {
                        "probation_end_date": (
                            "Probation end date cannot be before "
                            "hire date."
                        )
                    }
                })

            max_probation_days = (
                tenant_settings.max_probation_days
                if tenant_settings
                else getattr(settings, "PEOPLE_MAX_PROBATION_DAYS", 180)
            )
            if (probation_end_date - hire_date).days > max_probation_days:
                raise serializers.ValidationError({
                    "employment": {
                        "probation_end_date": (
                            "Probation period cannot exceed "
                            f"{max_probation_days} days."
                        )
                    }
                })

        original_hire_date = employment_data.get(
            "original_hire_date"
        )

        if original_hire_date and original_hire_date > hire_date:
            raise serializers.ValidationError({
                "employment": {
                    "original_hire_date": (
                        "Original hire date cannot be after hire date."
                    )
                }
            })

        return attrs

    @transaction.atomic
    def create(self, validated_data):
        person_data = validated_data["person"]
        employment_data = validated_data["employment"]
        job_data = validated_data.get("job", {})

        identity_documents = person_data.pop(
            "identity_documents",
            []
        )

        tenant_id = self.context["tenant_id"]

        dob = person_data.pop("date_of_birth")

        person_data["date_of_birth_enc"] = encrypt_value(
            dob.isoformat(),
            settings.HRMS_ENCRYPTION_KEY
        )

        person = Person.objects.create(
            tenant_id=tenant_id,
            **person_data
        )

        for document in identity_documents:
            document_number = document.pop("number")

            normalized_number = document.pop(
                "normalized_number",
                document_number
            )

            blind_index = generate_blind_index(
                normalized_number,
                settings.HRMS_HMAC_KEY
            )

            IdentityDocument.objects.create(
                tenant_id=tenant_id,
                person=person,
                number_enc=encrypt_value(
                    document_number,
                    settings.HRMS_ENCRYPTION_KEY
                ),
                number_blind_idx=blind_index,
                number_last4=normalized_number[-4:],
                **document
            )

        root_custom = validated_data.get("custom", {})
        employment_custom = employment_data.pop("custom", {})

        employment_custom = {
            **root_custom,
            **employment_custom
        }

        reason_code = validated_data.get("reason_code", "")
        hire_date = employment_data["hire_date"]

        # Get or create the employee-number sequence for this tenant.
        sequence, created = NumberSequence.objects.get_or_create(
            tenant_id=tenant_id,
            name="EMPLOYEE",
            defaults={
                "prefix": "NP",
                "padding": 5
            }
        )

        # Generate the next employee number.
        employee_number = sequence.generate_next_number(
            hire_date.year
        )

        status = (
            "PRE_HIRE"
            if hire_date > date.today()
            else "ACTIVE"
        )

        employment = Employment.objects.create(
            tenant_id=tenant_id,
            person=person,
            employee_number=employee_number,
            status=status,
            reason_code=reason_code,
            custom=employment_custom,
            position_id=job_data.get("position_id"),
            location_id=job_data.get("location_id"),
            org_unit_id=job_data.get("org_unit_id"),
            manager_employment_id=job_data.get(
                "manager_employment_id"
            ),
            grade_id=job_data.get("grade_id"),
            fte=job_data.get(
                "fte",
                Decimal("1.00")
            ),
            cost_allocation=job_data.get(
                "cost_allocation",
                {}
            ),
            **employment_data
        )

        return employment


class PersonSummarySerializer(serializers.ModelSerializer):
    # Only safe fields. Never add encrypted or blind-index fields here.
    class Meta:
        model = Person
        fields = [
            "id",
            "given_name",
            "middle_name",
            "family_name",
            "preferred_name",
        ]


class EmployeeListSerializer(serializers.ModelSerializer):
    person = PersonSummarySerializer(read_only=True)

    class Meta:
        model = Employment
        fields = [
            "id",
            "employee_number",
            "person",
            "worker_type",
            "status",
            "hire_date",
        ]


class EmployeeDetailSerializer(EmployeeListSerializer):

    class Meta(EmployeeListSerializer.Meta):
        fields = EmployeeListSerializer.Meta.fields + [
            "original_hire_date",
            "probation_end_date",
            "confirmation_date",
            "contract_end_date",
            "notice_period_days",
            "work_email",
            "work_phone",
            "user_id",
            "legal_entity_id",
            "position_id",
            "location_id",
            "manager_employment_id",
            "grade_id",
            "org_unit_id",
            "fte",
            "cost_allocation",
            "custom",
            "external_id",
            "reason_code",
            "is_primary",
            "termination_date",
            "termination_reason",
            "created_at",
            "updated_at",
        ]
