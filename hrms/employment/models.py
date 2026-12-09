
from django.db import models
from django.db.models.functions import Lower
from common.models import TenantModel
from people.models import Person


class Employment(TenantModel):

    WORKER_TYPE_CHOICES = [
        ('PERMANENT', 'Permanent'),
        ('PROBATION', 'Probation'),
        ('CONTRACT', 'Contract'),
        ('TIME_BOUND', 'Time Bound'),
        ('CASUAL', 'Casual'),
        ('PART_TIME', 'Part Time'),
        ('INTERN', 'Intern'),
        ('CONSULTANT', 'Consultant'),
    ]

    STATUS_CHOICES = [
        ('PENDING_APPROVAL', 'Pending Approval'),
        ('PRE_HIRE', 'Pre Hire'),
        ('ACTIVE', 'Active'),
        ('SUSPENDED', 'Suspended'),
        ('NOTICE', 'Notice'),
        ('TERMINATED', 'Terminated'),
        ('CANCELLED', 'Cancelled'),
    ]

    person = models.ForeignKey(
        Person,
        on_delete=models.CASCADE,
        related_name='employments'
    )

    employee_number = models.CharField(max_length=50)

    worker_type = models.CharField(
        max_length=20,
        choices=WORKER_TYPE_CHOICES
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='ACTIVE'
    )

    hire_date = models.DateField()
    original_hire_date = models.DateField(null=True, blank=True)
    probation_end_date = models.DateField(null=True, blank=True)
    confirmation_date = models.DateField(null=True, blank=True)
    contract_end_date = models.DateField(null=True, blank=True)

    notice_period_days = models.PositiveIntegerField(default=0)

    work_email = models.EmailField(blank=True)
    work_phone = models.CharField(max_length=20, blank=True)

    user_id = models.UUIDField(null=True, blank=True)

    legal_entity_id = models.UUIDField(null=True, blank=True)
    position_id = models.UUIDField(null=True, blank=True)
    location_id = models.UUIDField(null=True, blank=True)
    manager_employment_id = models.UUIDField(null=True, blank=True)
    grade_id = models.UUIDField(null=True, blank=True)

    fte = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=1.00
    )

    cost_allocation = models.JSONField(default=dict, blank=True)
    custom = models.JSONField(default=dict, blank=True)

    external_id = models.CharField(max_length=100, blank=True)

    reason_code = models.CharField(
        max_length=50,
        blank=True
    )

    is_primary = models.BooleanField(default=True)
    org_unit_id = models.UUIDField(null=True, blank=True, db_index=True)
    termination_date = models.DateField(null=True, blank=True)
    termination_reason = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = 'employment_employment'
        constraints = [
            models.UniqueConstraint(
                fields=['tenant_id', 'employee_number'],
                name='unique_employee_number_per_tenant'
            ),
            models.UniqueConstraint(
                fields=['tenant_id', 'person'],
                condition=(
                    models.Q(is_primary=True) &
                    ~models.Q(status__in=['TERMINATED', 'CANCELLED'])
                ),
                name='unique_primary_employment_per_person'
            ),
            models.UniqueConstraint(
                models.F('tenant_id'),
                Lower('work_email'),
                condition=(
                    models.Q(status__in=['ACTIVE', 'PRE_HIRE']) &
                    ~models.Q(work_email='')
                ),
                name='unique_active_work_email_per_tenant',
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(original_hire_date__isnull=True) |
                    models.Q(original_hire_date__lte=models.F('hire_date'))
                ),
                name='employment_original_hire_date_check'
            ),
            models.CheckConstraint(
                condition=models.Q(fte__gt=0) & models.Q(fte__lte=1),
                name='employment_fte_check'
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(probation_end_date__isnull=True) |
                    models.Q(probation_end_date__gte=models.F('hire_date'))
                ),
                name='employment_probation_date_check',
            ),
            models.CheckConstraint(
                condition=(
                    ~models.Q(status='TERMINATED') |
                    (
                        models.Q(termination_date__isnull=False) &
                        ~models.Q(termination_reason='')
                    )
                ),
                name='employment_termination_details_check',
            ),
        ]

    def __str__(self):
        return self.employee_number


class NumberSequence(TenantModel):

    name = models.CharField(max_length=100)
    prefix = models.CharField(max_length=20, default='NP')
    current_number = models.PositiveIntegerField(default=0)
    padding = models.PositiveIntegerField(default=5)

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

    def generate_next_number(self, year):
        from django.db import transaction

        with transaction.atomic():
            sequence = NumberSequence.objects.select_for_update().get(
                pk=self.pk,
                tenant_id=self.tenant_id
            )

            sequence.current_number += 1
            sequence.save(update_fields=['current_number'])

            return (
                f"{sequence.prefix}-{year}-"
                f"{sequence.current_number:0{sequence.padding}d}"
            )
