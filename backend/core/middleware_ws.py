"""WebSocket authentication.

Clients exchange their JWT for a single-use ticket over HTTPS
(``POST /api/auth/ws-ticket/``) and connect with ``?ticket=<value>``. A JWT is
never accepted in the WebSocket URL: query strings leak into proxy, browser and
server logs, and a ticket dies after 30 seconds or one use.
"""
from urllib.parse import parse_qs

from channels.db import database_sync_to_async
from channels.middleware import BaseMiddleware
from django.contrib.auth.models import AnonymousUser

from .ws_tickets import consume_ticket


@database_sync_to_async
def ticket_user(ticket):
    return consume_ticket(ticket) or AnonymousUser()


class JWTAuthMiddleware(BaseMiddleware):
    async def __call__(self, scope, receive, send):
        query = parse_qs(scope.get("query_string", b"").decode())
        ticket = (query.get("ticket") or [None])[0]
        if ticket:
            scope["user"] = await ticket_user(ticket)
            scope["ws_auth"] = "ticket"
        else:
            # Anything else (including a legacy ?token= JWT) stays anonymous.
            scope["user"] = AnonymousUser()
            scope["ws_auth"] = "none"
        return await super().__call__(scope, receive, send)
