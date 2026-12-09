import re
import unicodedata
from datetime import date
from decimal import Decimal

from django.conf import settings
from django.db.models import Sum
from rest_framework import serializers

from common.crypto import decrypt_value, encrypt_value, generate_blind_index
from people.models import (
    Address,
    BankAccount,
    Dependant,
    EmergencyContact,
    IdentityDocument,
    PeopleTenantSettings,
    Person,
)

E164 = re.compile(r"\+[1-9]\d{1,14}")
DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


# ---------- helpers ----------

def age_on(birth_date, on_date):
    return on_date.year - birth_date.year - (
        (on_date.month, on_date.day) < (birth_date.month, birth_date.day)
    )


def check_e164(value, label):
    if value and not E164.fullmatch(value):
        raise serializers.ValidationError(
            f"{label} must use E.164 format."
        )

    return value


def check_date_order(attrs, instance, start, end, message):
    """Make sure the end date is not before the start date."""
    first = attrs.get(start, getattr(instance, start, None))
    last = attrs.get(end, getattr(instance, end, None))

    if first and last and last < first:
        raise serializers.ValidationError({end: message})


def normalize_identity_number(doc_type, number):
    if doc_type != "NP_PAN":
        return number.strip()

    value = unicodedata.normalize("NFKC", number)
    value = value.translate(DEVANAGARI_DIGITS)
    value = re.sub(r"[\s-]", "", value)

    if not re.fullmatch(r"\d{9}", value):
        raise ValueError("Nepal PAN must contain exactly 9 digits.")

    return value


def normalize_account_number(number):
    value = re.sub(r"[\s-]", "", number).upper()

    if not re.fullmatch(r"[A-Z0-9]{6,34}", value):
        raise ValueError(
            "Account number must have 6 to 34 letters or digits."
        )

    return value


def encrypt(value):
    return encrypt_value(value, settings.HRMS_ENCRYPTION_KEY)


def decrypt_date(value):
    """Return an encrypted date as YYYY-MM-DD text, or None."""
    if not value:
        return None

    return decrypt_value(value, settings.HRMS_ENCRYPTION_KEY)


# ---------- personal details ----------

class PersonalSerializer(serializers.ModelSerializer):
    date_of_birth = serializers.DateField(required=False, write_only=True)
    version = serializers.IntegerField(required=False, min_value=1)

    class Meta:
        model = Person
        fields = [
            "id",
            "given_name",
            "middle_name",
            "family_name",
            "preferred_name",
            "name_local",
            "gender",
            "date_of_birth",
            "nationality",
            "marital_status",
            "personal_email",
            "personal_phone",
            "photo_document_id",
            "custom",
            "version",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "photo_document_id",
            "created_at",
            "updated_at",
        ]

    def validate_given_name(self, value):
        value = value.strip()

        if not value or not all(
            unicodedata.category(char)[0] in {"L", "M"}
            or char.isspace()
            or char in ".'-’"
            for char in value
        ):
            raise serializers.ValidationError(
                "Given name must contain Unicode letters, spaces, "
                "periods, apostrophes or hyphens only."
            )

        return value

    def validate_personal_phone(self, value):
        return check_e164(value, "Phone number")

    def validate_date_of_birth(self, value):
        # Age is checked on the first hire date, or today if none.
        reference = self.context.get("hire_date") or date.today()
        policy = PeopleTenantSettings.objects.filter(
            tenant_id=self.context["tenant_id"]
        ).first()
        minimum_working_age = (
            policy.min_working_age
            if policy
            else getattr(settings, "PEOPLE_MIN_WORKING_AGE", 18)
        )

        if not minimum_working_age <= age_on(value, reference) <= 80:
            raise serializers.ValidationError(
                "Employee age at hire must be between "
                f"{minimum_working_age} and 80."
            )

        return value

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["date_of_birth"] = decrypt_date(instance.date_of_birth_enc)

        return data

    def update(self, instance, validated_data):
        birth_date = validated_data.pop("date_of_birth", None)

        if not validated_data and birth_date is None:
            return instance

        if birth_date is not None:
            instance.date_of_birth_enc = encrypt(birth_date.isoformat())

        for field, value in validated_data.items():
            setattr(instance, field, value)

        instance.version += 1
        instance.save()

        return instance


# ---------- address ----------

class AddressSerializer(serializers.ModelSerializer):

    class Meta:
        model = Address
        fields = [
            "id",
            "address_type",
            "valid_from",
            "valid_to",
            "country",
            "province",
            "district",
            "municipality",
            "ward",
            "tole",
            "line1",
            "line2",
            "city",
            "postal_code",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate(self, attrs):
        check_date_order(
            attrs, self.instance, "valid_from", "valid_to",
            "valid_to cannot be before valid_from."
        )

        return attrs


# ---------- emergency contact ----------

class EmergencyContactSerializer(serializers.ModelSerializer):
    priority = serializers.IntegerField(min_value=1, required=False)

    class Meta:
        model = EmergencyContact
        fields = [
            "id",
            "name",
            "relationship",
            "phone",
            "alt_phone",
            "priority",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_phone(self, value):
        return check_e164(value, "Phone number")

    def validate_alt_phone(self, value):
        return check_e164(value, "Alternate phone number")


# ---------- dependant ----------

class DependantSerializer(serializers.ModelSerializer):
    date_of_birth = serializers.DateField(required=False, write_only=True)
    nominee_share_pct = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        min_value=Decimal("0"),
        max_value=Decimal("100"),
        required=False
    )

    class Meta:
        model = Dependant
        fields = [
            "id",
            "name",
            "relationship",
            "date_of_birth",
            "gender",
            "is_nominee",
            "nominee_share_pct",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_date_of_birth(self, value):
        if value > date.today():
            raise serializers.ValidationError(
                "Date of birth cannot be in the future."
            )

        return value

    def validate(self, attrs):
        instance = self.instance

        is_nominee = attrs.get(
            "is_nominee", instance.is_nominee if instance else False
        )
        share = attrs.get(
            "nominee_share_pct",
            instance.nominee_share_pct if instance else Decimal("0")
        )

        if not is_nominee:
            if share != 0:
                raise serializers.ValidationError({
                    "nominee_share_pct": (
                        "Must be 0 when the dependant is not a nominee."
                    )
                })

            return attrs

        others = Dependant.objects.filter(
            tenant_id=self.context["tenant_id"],
            person=self.context["person"],
            is_nominee=True
        )

        if instance:
            others = others.exclude(pk=instance.pk)

        total = (
            others.aggregate(total=Sum("nominee_share_pct"))["total"]
            or Decimal("0")
        ) + share

        if total > 100:
            raise serializers.ValidationError({
                "nominee_share_pct": (
                    "Nominee shares of this person cannot add up "
                    f"to more than 100 (would be {total})."
                )
            })

        return attrs

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["date_of_birth"] = decrypt_date(instance.date_of_birth_enc)

        return data

    def create(self, validated_data):
        birth_date = validated_data.pop("date_of_birth", None)

        if birth_date:
            validated_data["date_of_birth_enc"] = encrypt(
                birth_date.isoformat()
            )

        return Dependant.objects.create(**validated_data)

    def update(self, instance, validated_data):
        birth_date = validated_data.pop("date_of_birth", None)

        if birth_date:
            instance.date_of_birth_enc = encrypt(birth_date.isoformat())

        for field, value in validated_data.items():
            setattr(instance, field, value)

        instance.save()

        return instance


# ---------- identity document ----------

class IdentityDocumentSerializer(serializers.ModelSerializer):
    number = serializers.CharField(max_length=100, write_only=True)

    class Meta:
        model = IdentityDocument
        fields = [
            "id",
            "doc_type",
            "number",
            "number_last4",
            "issuing_country",
            "issuing_authority",
            "issued_on",
            "expires_on",
            "verified_status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "number_last4",
            "verified_status",
            "created_at",
            "updated_at",
        ]

    def validate(self, attrs):
        instance = self.instance

        if (
            instance
            and "doc_type" in attrs
            and attrs["doc_type"] != instance.doc_type
        ):
            raise serializers.ValidationError({
                "doc_type": (
                    "Document type cannot be changed. "
                    "Delete it and add a new document."
                )
            })

        if "number" in attrs:
            doc_type = attrs.get("doc_type") or instance.doc_type

            try:
                attrs["normalized_number"] = normalize_identity_number(
                    doc_type, attrs["number"]
                )
            except ValueError as exc:
                raise serializers.ValidationError({"number": str(exc)})

        check_date_order(
            attrs, instance, "issued_on", "expires_on",
            "expires_on cannot be before issued_on."
        )

        return attrs

    @staticmethod
    def protect_number(data, number, normalized):
        data["number_enc"] = encrypt(number)
        data["number_blind_idx"] = generate_blind_index(
            normalized, settings.HRMS_HMAC_KEY
        )
        data["number_last4"] = normalized[-4:]

    def create(self, validated_data):
        number = validated_data.pop("number")
        normalized = validated_data.pop("normalized_number")
        self.protect_number(validated_data, number, normalized)

        return IdentityDocument.objects.create(**validated_data)

    def update(self, instance, validated_data):
        number = validated_data.pop("number", None)
        normalized = validated_data.pop("normalized_number", None)

        if number is not None:
            changes = {}
            self.protect_number(changes, number, normalized)
            validated_data.update(changes)

        for field, value in validated_data.items():
            setattr(instance, field, value)

        instance.save()

        return instance


# ---------- bank account ----------

class BankAccountSerializer(serializers.ModelSerializer):
    account_number = serializers.CharField(max_length=60, write_only=True)

    class Meta:
        model = BankAccount
        fields = [
            "id",
            "valid_from",
            "valid_to",
            "bank_code",
            "branch_code",
            "account_name",
            "account_number",
            "account_number_last4",
            "status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "account_number_last4",
            "status",
            "created_at",
            "updated_at",
        ]

    def validate(self, attrs):
        if "account_number" in attrs:
            try:
                attrs["normalized_number"] = normalize_account_number(
                    attrs["account_number"]
                )
            except ValueError as exc:
                raise serializers.ValidationError(
                    {"account_number": str(exc)}
                )

        check_date_order(
            attrs, self.instance, "valid_from", "valid_to",
            "valid_to cannot be before valid_from."
        )

        return attrs

    @staticmethod
    def protect_number(data, number, normalized):
        data["account_number_enc"] = encrypt(number)
        data["account_number_blind_idx"] = generate_blind_index(
            normalized, settings.HRMS_HMAC_KEY
        )
        data["account_number_last4"] = normalized[-4:]

    def create(self, validated_data):
        number = validated_data.pop("account_number")
        normalized = validated_data.pop("normalized_number")
        self.protect_number(validated_data, number, normalized)

        return BankAccount.objects.create(**validated_data)

    def update(self, instance, validated_data):
        number = validated_data.pop("account_number", None)
        normalized = validated_data.pop("normalized_number", None)

        if number is not None:
            changes = {}
            self.protect_number(changes, number, normalized)
            validated_data.update(changes)

        for field, value in validated_data.items():
            setattr(instance, field, value)

        instance.save()

        return instance
