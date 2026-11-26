import logging

from rest_framework.views import exception_handler

logger = logging.getLogger("core")


def api_exception_handler(exc, context):
    """Return a stable JSON error envelope: {"detail": ..., "fields": {...}}."""
    response = exception_handler(exc, context)
    if response is None:
        logger.exception("Unhandled API error: %s", exc)
        return response

    data = response.data
    if isinstance(data, dict) and "detail" not in data:
        detail = "Validation failed."
        fields = data
    elif isinstance(data, dict):
        detail = data.get("detail")
        fields = {key: value for key, value in data.items() if key != "detail"}
    else:
        detail = data
        fields = {}
    response.data = {"detail": detail, "fields": fields, "status": response.status_code}
    return response
