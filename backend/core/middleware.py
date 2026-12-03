"""Lightweight request timing log for API calls.

Only the method, path, status and duration are written: no bodies, query
strings, headers or user data, so the log is safe to ship to a log collector.
"""
import logging
import time

from django.conf import settings

logger = logging.getLogger("core.performance")


class RequestTimingMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.threshold_ms = int(getattr(settings, "SLOW_REQUEST_MS", 800))

    def __call__(self, request):
        started = time.monotonic()
        response = self.get_response(request)
        duration_ms = int((time.monotonic() - started) * 1000)
        if duration_ms >= self.threshold_ms and request.path.startswith("/api/"):
            logger.warning(
                "slow request %s %s -> %s in %d ms",
                request.method,
                request.path,
                response.status_code,
                duration_ms,
            )
        return response
