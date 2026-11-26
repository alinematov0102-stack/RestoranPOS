import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

from channels.routing import ProtocolTypeRouter, URLRouter  # noqa: E402
from channels.security.websocket import OriginValidator  # noqa: E402
from django.conf import settings  # noqa: E402
from django.core.asgi import get_asgi_application  # noqa: E402
from urllib.parse import urlparse  # noqa: E402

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


application = ProtocolTypeRouter(
    {
        "http": django_asgi_app,
        "websocket": OriginValidator(
            JWTAuthMiddleware(URLRouter(websocket_urlpatterns)),
            ws_allowed_origins(),
        ),
    }
)
