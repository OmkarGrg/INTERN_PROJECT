
from uuid import UUID
from unittest.mock import Mock

def get_tenant_id(request):
    # Get tenant ID from request header
    tenant_id = request.headers.get("X-Tenant-Id")

    # If header is missing, check the logged-in user
    if not tenant_id:
        user = getattr(request, "user", None)

        if user and user.is_authenticated:
            tenant_id = getattr(user, "tenant_id", None)

    # Convert tenant ID into UUID
    if tenant_id:
        try:
            return UUID(str(tenant_id))
        except (ValueError, TypeError):
            return None

    return None
