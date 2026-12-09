
from django.db import models


class TenantModel(models.Model):
    tenant_id = models.UUIDField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.UUIDField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.UUIDField(null=True, blank=True)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        abstract = True


class IdempotencyRecord(TenantModel):
    key = models.CharField(max_length=255)
    request_hash = models.CharField(max_length=64)
    response_data = models.JSONField(null=True, blank=True)
    response_status = models.PositiveSmallIntegerField(default=201)
    is_complete = models.BooleanField(default=False)

    class Meta:
        db_table = 'common_idempotency_record'
        constraints = [
            models.UniqueConstraint(
                fields=['tenant_id', 'key'],
                name='unique_idempotency_key_per_tenant'
            ),
        ]

    def __str__(self):
        return self.key
