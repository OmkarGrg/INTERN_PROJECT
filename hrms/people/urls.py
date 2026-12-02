
from django.urls import path
from . import views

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
]
