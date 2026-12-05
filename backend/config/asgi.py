import os
from urllib.parse import urlparse

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

from channels.routing import ProtocolTypeRouter, URLRouter  # noqa: E402
from django.conf import settings  # noqa: E402
from django.core.asgi import get_asgi_application  # noqa: E402

django_asgi_app = get_asgi_application()

from core.middleware_ws import JWTAuthMiddleware  # noqa: E402
from core.routing import websocket_urlpatterns  # noqa: E402


def ws_allowed_origins():
    """Backend hosts + every frontend origin from CORS_ALLOWED_ORIGINS.

    The stock AllowedHostsOriginValidator only trusts ALLOWED_HOSTS, which rejects the
    browser when the SPA lives on another domain (e.g. Vercel) than the API.
    """
    origins = {host for host in settings.ALLOWED_HOSTS if host}
    origins.update(urlparse(origin).netloc for origin in settings.CORS_ALLOWED_ORIGINS if origin)
    if settings.DEBUG:
        origins.update({"localhost", "127.0.0.1"})
    return sorted(origins)


class OriginOrNativeValidator:
    """Validate the Origin header when there is one.

    Browsers always send Origin on a WebSocket handshake, so a foreign one is
    rejected. Native clients (the Flutter app) send no Origin header at all, and
    channels' stock OriginValidator treats that as a denial; here an absent
    Origin is allowed and the single-use ticket remains the authentication.
    """

    def __init__(self, app, allowed_origins):
        self.app = app
        self.allowed = {origin.lower() for origin in allowed_origins if origin}

    async def __call__(self, scope, receive, send):
        origin = dict(scope.get("headers") or []).get(b"origin")
        if origin is None:
            return await self.app(scope, receive, send)
        parsed = urlparse(origin.decode("latin-1"))
        if parsed.scheme in {"http", "https", "ws", "wss"} and parsed.netloc.lower() in self.allowed:
            return await self.app(scope, receive, send)
        await send({"type": "websocket.close", "code": 1008})


application = ProtocolTypeRouter(
    {
        "http": django_asgi_app,
        "websocket": OriginOrNativeValidator(
            JWTAuthMiddleware(URLRouter(websocket_urlpatterns)),
            ws_allowed_origins(),
        ),
    }
)
