
from django.db import models
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateRangeField
from django.contrib.postgres.fields.ranges import RangeOperators
from common.models import TenantModel


class Person(TenantModel):

    GENDER_CHOICES = [
        ('FEMALE', 'Female'),
        ('MALE', 'Male'),
        ('OTHER', 'Other'),
        ('UNDISCLOSED', 'Undisclosed'),
    ]

    MARITAL_STATUS_CHOICES = [
        ('SINGLE', 'Single'),
        ('MARRIED', 'Married'),
        ('WIDOWED', 'Widowed'),
        ('DIVORCED', 'Divorced'),
        ('SEPARATED', 'Separated'),
        ('UNDISCLOSED', 'Undisclosed'),
    ]

    given_name = models.CharField(max_length=100)
    middle_name = models.CharField(max_length=100, blank=True)
    family_name = models.CharField(max_length=100, blank=True)
    preferred_name = models.CharField(max_length=100, blank=True)
    name_local = models.CharField(max_length=255, blank=True)

    gender = models.CharField(
        max_length=20,
        choices=GENDER_CHOICES,
        default='UNDISCLOSED'
    )

    date_of_birth_enc = models.TextField(blank=True)
    nationality = models.CharField(max_length=100, blank=True)

    marital_status = models.CharField(
        max_length=20,
        choices=MARITAL_STATUS_CHOICES,
        default='UNDISCLOSED'
    )

    personal_email = models.EmailField(blank=True)
    personal_phone = models.CharField(max_length=20, blank=True)
    photo_document_id = models.UUIDField(null=True, blank=True)

    custom = models.JSONField(default=dict, blank=True)
    version = models.PositiveIntegerField(default=1)

    def __str__(self):
        return self.given_name

    class Meta:
        db_table = 'people_person'


class IdentityDocument(TenantModel):

    DOC_TYPE_CHOICES = [
        ('NP_CITIZENSHIP', 'Nepal Citizenship'),
        ('NP_NID', 'Nepal National ID'),
        ('NP_PAN', 'Nepal PAN'),
        ('PASSPORT', 'Passport'),
        ('IN_AADHAAR', 'India Aadhaar'),
        ('IN_PAN', 'India PAN'),
        ('DRIVING_LICENCE', 'Driving Licence'),
        ('SSF_ID', 'SSF ID'),
        ('OTHER', 'Other'),
    ]

    VERIFIED_STATUS_CHOICES = [
        ('UNVERIFIED', 'Unverified'),
        ('VERIFIED', 'Verified'),
        ('REJECTED', 'Rejected'),
    ]

    person = models.ForeignKey(
        Person,
        on_delete=models.CASCADE,
        related_name='identity_documents'
    )

    doc_type = models.CharField(
        max_length=30,
        choices=DOC_TYPE_CHOICES
    )

    number_enc = models.TextField()
    number_blind_idx = models.CharField(max_length=255)
    number_last4 = models.CharField(max_length=4, blank=True)

    issuing_country = models.CharField(max_length=100, blank=True)
    issuing_authority = models.CharField(max_length=150, blank=True)

    issued_on = models.DateField(null=True, blank=True)
    expires_on = models.DateField(null=True, blank=True)

    verified_status = models.CharField(
        max_length=20,
        choices=VERIFIED_STATUS_CHOICES,
        default='UNVERIFIED'
    )

    class Meta:
        db_table = 'people_identity_document'
        constraints = [
            models.UniqueConstraint(
                fields=['tenant_id', 'doc_type', 'number_blind_idx'],
                name='unique_identity_document_per_tenant'
            ),
        ]

    def __str__(self):
        return f"{self.doc_type} - {self.person.given_name}"



class Address(TenantModel):

    ADDRESS_TYPE_CHOICES = [
        ('PERMANENT', 'Permanent'),
        ('TEMPORARY', 'Temporary'),
        ('MAILING', 'Mailing'),
    ]

    person = models.ForeignKey(
        Person,
        on_delete=models.CASCADE,
        related_name='addresses'
    )

    address_type = models.CharField(
        max_length=20,
        choices=ADDRESS_TYPE_CHOICES
    )

    valid_from = models.DateField()
    valid_to = models.DateField(null=True, blank=True)

    country = models.CharField(max_length=100)
    province = models.CharField(max_length=100, blank=True)
    district = models.CharField(max_length=100, blank=True)
    municipality = models.CharField(max_length=100, blank=True)
    ward = models.CharField(max_length=20, blank=True)
    tole = models.CharField(max_length=150, blank=True)
    line1 = models.CharField(max_length=255)
    line2 = models.CharField(max_length=255, blank=True)
    city = models.CharField(max_length=100, blank=True)
    postal_code = models.CharField(max_length=20, blank=True)

    class Meta:
        db_table = 'people_address'
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(valid_to__isnull=True) |
                    models.Q(valid_to__gte=models.F('valid_from'))
                ),
                name='address_valid_date_check'
            ),
            ExclusionConstraint(
                name='exclude_overlapping_addresses',
                expressions=[
                    ('person', RangeOperators.EQUAL),
                    ('address_type', RangeOperators.EQUAL),
                    (
                        models.Func(
                            models.F('valid_from'),
                            models.F('valid_to'),
                            function='DATERANGE',
                            output_field=DateRangeField(),
                        ),
                        RangeOperators.OVERLAPS,
                    ),
                ],
            ),
        ]

    def __str__(self):
        return f"{self.address_type} - {self.person.given_name}"


class EmergencyContact(TenantModel):

    person = models.ForeignKey(
        Person,
        on_delete=models.CASCADE,
        related_name='emergency_contacts'
    )

    name = models.CharField(max_length=150)
    relationship = models.CharField(max_length=100)
    phone = models.CharField(max_length=20)
    alt_phone = models.CharField(max_length=20, blank=True)
    priority = models.PositiveIntegerField(default=1)

    class Meta:
        db_table = 'people_emergency_contact'
        constraints = [
            models.CheckConstraint(
                condition=models.Q(priority__gte=1),
                name='emergency_contact_priority_check'
            ),
            models.UniqueConstraint(
                fields=['tenant_id', 'person', 'priority'],
                name='unique_emergency_contact_priority_per_person'
            ),
        ]
    
class Dependant(TenantModel):

    RELATIONSHIP_CHOICES = [
        ('SPOUSE', 'Spouse'),
        ('CHILD', 'Child'),
        ('FATHER', 'Father'),
        ('MOTHER', 'Mother'),
        ('FATHER_IN_LAW', 'Father-in-law'),
        ('MOTHER_IN_LAW', 'Mother-in-law'),
        ('SIBLING', 'Sibling'),
        ('OTHER', 'Other'),
    ]

    person = models.ForeignKey(
        Person,
        on_delete=models.CASCADE,
        related_name='dependants'
    )

    name = models.CharField(max_length=150)

    relationship = models.CharField(
        max_length=20,
        choices=RELATIONSHIP_CHOICES
    )

    date_of_birth_enc = models.TextField(blank=True)

    gender = models.CharField(
        max_length=20,
        choices=Person.GENDER_CHOICES,
        default='UNDISCLOSED'
    )

    is_nominee = models.BooleanField(default=False)

    nominee_share_pct = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=0
    )

    class Meta:
        db_table = 'people_dependant'
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(nominee_share_pct__gte=0) &
                    models.Q(nominee_share_pct__lte=100)
                ),
                name='dependant_nominee_share_check'
            ),
        ]
    
    def __str__(self):
        return f"{self.name} - {self.person.given_name}"

    
class BankAccount(TenantModel):

    STATUS_CHOICES = [
        ('PENDING_VERIFICATION', 'Pending Verification'),
        ('VERIFIED', 'Verified'),
        ('REJECTED', 'Rejected'),
    ]

    person = models.ForeignKey(
        Person,
        on_delete=models.CASCADE,
        related_name='bank_accounts'
    )

    valid_from = models.DateField()
    valid_to = models.DateField(null=True, blank=True)

    bank_code = models.CharField(max_length=50)
    branch_code = models.CharField(max_length=50, blank=True)
    account_name = models.CharField(max_length=150)

    account_number_enc = models.TextField()
    account_number_last4 = models.CharField(max_length=4, blank=True)
    account_number_blind_idx = models.CharField(max_length=255)

    status = models.CharField(
        max_length=30,
        choices=STATUS_CHOICES,
        default='PENDING_VERIFICATION'
    )

    created_by = models.UUIDField(null=True, blank=True)
    verified_by = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = 'people_bank_account'
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(valid_to__isnull=True) |
                    models.Q(valid_to__gte=models.F('valid_from'))
                ),
                name='bank_account_valid_date_check'
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(verified_by__isnull=True) |
                    ~models.Q(verified_by=models.F('created_by'))
                ),
                name='bank_account_verifier_check'
            ),
            models.UniqueConstraint(
                fields=[
                    'tenant_id',
                    'bank_code',
                    'account_number_blind_idx'
                ],
                name='unique_bank_account_per_tenant'
            ),
            ExclusionConstraint(
                name='exclude_overlapping_bank_accounts',
                expressions=[
                    ('person', RangeOperators.EQUAL),
                    (
                        models.Func(
                            models.F('valid_from'),
                            models.F('valid_to'),
                            function='DATERANGE',
                            output_field=DateRangeField(),
                        ),
                        RangeOperators.OVERLAPS,
                    ),
                ],
                condition=~models.Q(status='REJECTED'),
            ),
        ]

    def __str__(self):
        return f"{self.account_name} - {self.bank_code}"

