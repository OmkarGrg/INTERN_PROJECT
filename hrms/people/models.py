
from django.db import models


class Person(models.Model):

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

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    version = models.PositiveIntegerField(default=1)

    def __str__(self):
        return self.given_name

    class Meta:
        db_table = 'people_person'
