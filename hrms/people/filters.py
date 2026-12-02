from django.db.models import Q
from django_filters import rest_framework as filters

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
    name = filters.CharFilter(method="filter_name")

    class Meta:
        model = Employment
        fields = [
            "employee_number",
            "legal_entity_id",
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
        )
