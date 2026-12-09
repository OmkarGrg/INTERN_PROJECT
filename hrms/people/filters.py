from django.db.models import Q
from django_filters import rest_framework as filters
from rest_framework.exceptions import ValidationError

from employment.models import Employment


class EmployeeFilter(filters.FilterSet):
    status = filters.ChoiceFilter(choices=Employment.STATUS_CHOICES)
    worker_type = filters.ChoiceFilter(
        choices=Employment.WORKER_TYPE_CHOICES
    )
    hire_date_from = filters.DateFilter(
        field_name="hire_date",
        lookup_expr="gte"
    )
    hire_date_to = filters.DateFilter(
        field_name="hire_date",
        lookup_expr="lte"
    )
    updated_since = filters.IsoDateTimeFilter(
        field_name="updated_at",
        lookup_expr="gte",
    )
    effective_date = filters.DateFilter(method="filter_effective_date")
    manager_id = filters.UUIDFilter(field_name="manager_employment_id")
    include_descendants = filters.BooleanFilter(
        method="filter_include_descendants",
    )
    name = filters.CharFilter(method="filter_name")
    q = filters.CharFilter(method="filter_query")

    class Meta:
        model = Employment
        fields = [
            "employee_number",
            "legal_entity_id",
            "org_unit_id",
            "position_id",
            "location_id",
            "manager_employment_id",
            "grade_id",
        ]

    def filter_name(self, queryset, name, value):
        # Match any one part of the person's name.
        return queryset.filter(
            Q(person__given_name__icontains=value)
            | Q(person__middle_name__icontains=value)
            | Q(person__family_name__icontains=value)
            | Q(person__preferred_name__icontains=value)
            | Q(person__name_local__icontains=value)
        )

    def filter_query(self, queryset, name, value):
        return queryset.filter(
            Q(employee_number__icontains=value)
            | Q(person__given_name__icontains=value)
            | Q(person__middle_name__icontains=value)
            | Q(person__family_name__icontains=value)
            | Q(person__preferred_name__icontains=value)
            | Q(person__name_local__icontains=value)
            | Q(work_email__icontains=value)
        )

    def filter_effective_date(self, queryset, name, value):
        return queryset.filter(
            hire_date__lte=value
        ).filter(
            Q(termination_date__isnull=True)
            | Q(termination_date__gte=value)
        ).exclude(status="CANCELLED")

    def filter_include_descendants(self, queryset, name, value):
        if value:
            raise ValidationError({
                "include_descendants": (
                    "Organization descendant filtering is unavailable "
                    "until the organization API is integrated."
                )
            })
        return queryset
