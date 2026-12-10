from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler


def api_exception_handler(exc, context):
    """Standard error envelope: {success: false, error: {code, message, details}}."""
    response = exception_handler(exc, context)
    if response is None:
        return None
    detail = response.data
    code = getattr(exc, "default_code", "error")
    if isinstance(detail, dict) and "detail" in detail and len(detail) == 1:
        message, details = str(detail["detail"]), None
    else:
        message = "Request could not be processed." if response.status_code < 500 else "Server error."
        details = detail
    if hasattr(exc, "payload"):
        message, details = str(exc.detail[0]) if isinstance(exc.detail, list) else str(exc.detail), exc.payload
    if response.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
        code = "throttled"
    return Response(
        {"success": False, "error": {"code": code, "message": message, "details": details}},
        status=response.status_code,
        headers=dict(response.headers),
    )
