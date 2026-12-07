from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404, JsonResponse
from django.views.defaults import page_not_found
from rest_framework import exceptions
from rest_framework.views import exception_handler

# Error type -> error code. The first match wins.
ERROR_CODES = [
    (exceptions.ParseError, "common.malformed_request"),
    (exceptions.NotAuthenticated, "common.not_authenticated"),
    (exceptions.AuthenticationFailed, "common.authentication_failed"),
    (exceptions.PermissionDenied, "common.forbidden"),
    (DjangoPermissionDenied, "common.forbidden"),
    (exceptions.NotFound, "common.not_found"),
    (Http404, "common.not_found"),
    (exceptions.MethodNotAllowed, "common.method_not_allowed"),
    (exceptions.NotAcceptable, "common.not_acceptable"),
    (exceptions.UnsupportedMediaType, "common.unsupported_media_type"),
    (exceptions.Throttled, "common.rate_limited"),
]


def api_exception_handler(exc, context):
    """Return every API error as {"error": code, "message": text}.

    Field validation errors (400) keep the normal Django REST Framework
    shape, and errors that already have an "error" code are not changed.
    """
    response = exception_handler(exc, context)

    if response is None or isinstance(exc, exceptions.ValidationError):
        return response

    data = response.data

    if not isinstance(data, dict) or "detail" not in data:
        return response

    for error_type, code in ERROR_CODES:
        if isinstance(exc, error_type):
            response.data = {"error": code, "message": str(data["detail"])}
            break

    return response


def json_not_found(request, exception=None):
    """404 page: JSON under /v1/, the normal Django page elsewhere."""
    if request.path.startswith("/v1/"):
        return JsonResponse(
            {
                "error": "common.not_found",
                "message": "This URL does not exist."
            },
            status=404
        )

    return page_not_found(request, exception)


def json_server_error(request):
    """500 page: JSON under /v1/, a plain message elsewhere."""
    if request.path.startswith("/v1/"):
        return JsonResponse(
            {
                "error": "common.server_error",
                "message": "Something went wrong on the server."
            },
            status=500
        )

    return JsonResponse({"error": "common.server_error"}, status=500)
