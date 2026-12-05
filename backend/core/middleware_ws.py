"""WebSocket authentication.

Preferred: ``?ticket=<single-use ticket from POST /api/auth/ws-ticket/>``.
Legacy: ``?token=<access token>`` is still accepted so already-installed mobile
builds keep working, but new clients never put a JWT in a WebSocket URL.
"""
from urllib.parse import parse_qs

from channels.db import database_sync_to_async
from channels.middleware import BaseMiddleware
from django.contrib.auth.models import AnonymousUser

from .ws_tickets import consume_ticket


@database_sync_to_async
def get_user(token):
    from rest_framework_simplejwt.exceptions import TokenError
    from rest_framework_simplejwt.tokens import AccessToken

    from core.models import User

    try:
        payload = AccessToken(token)
        return User.objects.get(pk=payload["user_id"], is_active=True)
    except (TokenError, KeyError, User.DoesNotExist):
        return AnonymousUser()


@database_sync_to_async
def ticket_user(ticket):
    return consume_ticket(ticket) or AnonymousUser()


class JWTAuthMiddleware(BaseMiddleware):
    async def __call__(self, scope, receive, send):
        query = parse_qs(scope.get("query_string", b"").decode())
        ticket = (query.get("ticket") or [None])[0]
        token = (query.get("token") or [None])[0]
        if ticket:
            scope["user"] = await ticket_user(ticket)
            scope["ws_auth"] = "ticket"
        elif token:
            scope["user"] = await get_user(token)
            scope["ws_auth"] = "token"
        else:
            scope["user"] = AnonymousUser()
            scope["ws_auth"] = "none"
        return await super().__call__(scope, receive, send)
