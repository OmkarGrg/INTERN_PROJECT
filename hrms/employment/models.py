
from django.db import models
from common.models import TenantModel
from people.models import Person


class Employment(TenantModel):

    EMPLOYMENT_TYPE_CHOICES = [
        ('FULL_TIME', 'Full Time'),
        ('PART_TIME', 'Part Time'),
        ('CONTRACT', 'Contract'),
        ('INTERN', 'Intern'),
        ('TEMPORARY', 'Temporary'),
    ]

    EMPLOYMENT_STATUS_CHOICES = [
        ('ACTIVE', 'Active'),
        ('INACTIVE', 'Inactive'),
        ('ON_LEAVE', 'On Leave'),
        ('TERMINATED', 'Terminated'),
    ]

    person = models.ForeignKey(
        Person,
        on_delete=models.CASCADE,
        related_name='employments'
    )

    employee_number = models.CharField(max_length=50)

    employment_type = models.CharField(
        max_length=20,
        choices=EMPLOYMENT_TYPE_CHOICES
    )

    employment_status = models.CharField(
        max_length=20,
        choices=EMPLOYMENT_STATUS_CHOICES,
        default='ACTIVE'
    )

    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)

    legal_entity_id = models.UUIDField(null=True, blank=True)
    department_id = models.UUIDField(null=True, blank=True)
    business_unit_id = models.UUIDField(null=True, blank=True)
    location_id = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = 'employment_employment'
        constraints = [
            models.UniqueConstraint(
                fields=['tenant_id', 'employee_number'],
                name='unique_employee_number_per_tenant'
            ),
        ]

    def __str__(self):
        return self.employee_number


class NumberSequence(TenantModel):

    name = models.CharField(max_length=100)
    prefix = models.CharField(max_length=20, default='EMP')
    current_number = models.PositiveIntegerField(default=0)
    padding = models.PositiveIntegerField(default=4)

    class Meta:
        db_table = 'employment_number_sequence'
        constraints = [
            models.UniqueConstraint(
                fields=['tenant_id', 'name'],
                name='unique_number_sequence_per_tenant'
            ),
        ]

    def __str__(self):
        return self.name

    def generate_next_number(self):
        from django.db import transaction

        with transaction.atomic():
            sequence = NumberSequence.objects.select_for_update().get(
                pk=self.pk,
                tenant_id=self.tenant_id
            )

            sequence.current_number += 1
            sequence.save(update_fields=['current_number'])

            return f"{sequence.prefix}{sequence.current_number:0{sequence.padding}d}"