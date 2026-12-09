from django.urls import path
from . import record_views, views

# Each record type has a list URL and a detail URL under an employee.
RECORD_URLS = [
    ('addresses', 'address',
     record_views.AddressListView, record_views.AddressDetailView),
    ('emergency-contacts', 'emergency-contact',
     record_views.EmergencyContactListView,
     record_views.EmergencyContactDetailView),
    ('dependants', 'dependant',
     record_views.DependantListView, record_views.DependantDetailView),
    ('identity-documents', 'identity-document',
     record_views.IdentityDocumentListView,
     record_views.IdentityDocumentDetailView),
    ('bank-accounts', 'bank-account',
     record_views.BankAccountListView, record_views.BankAccountDetailView),
]

urlpatterns = [
    path('', views.api_home, name='people-home'),
    path(
        'employees/',
        views.EmployeeHireView.as_view(),
        name='employee-hire'
    ),
    path(
        'employees/<int:pk>/',
        views.EmployeeDetailView.as_view(),
        name='employee-detail'
    ),
    path(
        'employees/<int:employee_id>/personal/',
        record_views.PersonalView.as_view(),
        name='employee-personal'
    ),
    path(
        'persons/<int:person_id>/personal/',
        record_views.PersonalView.as_view(),
        name='person-personal'
    ),
]

for slug, name, list_view, detail_view in RECORD_URLS:
    urlpatterns += [
        path(
            f'employees/<int:employee_id>/{slug}/',
            list_view.as_view(),
            name=f'{name}-list'
        ),
        path(
            f'employees/<int:employee_id>/{slug}/<int:pk>/',
            detail_view.as_view(),
            name=f'{name}-detail'
        ),
    ]

    urlpatterns += [
        path(
            f'persons/<int:person_id>/{slug}/',
            list_view.as_view(),
            name=f'person-{name}-list'
        ),
        path(
            f'persons/<int:person_id>/{slug}/<int:pk>/',
            detail_view.as_view(),
            name=f'person-{name}-detail'
        ),
    ]
