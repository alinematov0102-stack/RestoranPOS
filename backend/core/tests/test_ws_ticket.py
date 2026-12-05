"""One-time WebSocket tickets and per-restaurant WebSocket isolation."""
import asyncio
from datetime import timedelta

from asgiref.sync import async_to_sync
from channels.db import database_sync_to_async
from channels.testing import WebsocketCommunicator
from django.core.cache import cache
from django.test import TransactionTestCase
from django.utils import timezone
from rest_framework.test import APITestCase

from config.asgi import application
from core.middleware_ws import JWTAuthMiddleware
from core.models import Restaurant, Role, Subscription, SubscriptionPlan, User, WebSocketTicket
from core.tenancy import clear_current_restaurant
from core.tests.test_tenancy_security import TenantAPIClient
from core.ws_tickets import TICKET_TTL_SECONDS, consume_ticket, issue_ticket


def make_staff(username, restaurant, role=Role.ADMIN):
    return User.objects.create_user(
        username=username,
        password="Admin12345!",
        role=role,
        full_name=username.title(),
        restaurant=restaurant,
    )


def make_restaurant(name):
    from core.subscriptions import seed_plans

    seed_plans()
    restaurant = Restaurant.objects.create(name=name)
    plan = SubscriptionPlan.objects.filter(code="premium").first()
    Subscription.objects.update_or_create(
        restaurant=restaurant,
        defaults={
            "plan": plan,
            "status": Subscription.Status.ACTIVE,
            "current_period_end": timezone.localdate() + timedelta(days=365),
            "license_key": f"R3D-WS-{restaurant.slug.upper()}",
        },
    )
    return restaurant


class WebSocketTicketAPITests(APITestCase):
    def setUp(self):
        cache.clear()
        self.restaurant = make_restaurant("Ticket Restoran")
        self.admin = make_staff("ticket_admin", self.restaurant)
        self.client = TenantAPIClient()
        self.client.restaurant = self.restaurant

    def tearDown(self):
        clear_current_restaurant()

    def test_requires_authentication(self):
        response = self.client.post("/api/auth/ws-ticket/")
        self.assertEqual(response.status_code, 401)

    def test_ticket_is_single_use_and_resolves_the_user(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post("/api/auth/ws-ticket/")
        self.assertEqual(response.status_code, 200, response.data)
        ticket = response.data["ticket"]
        self.assertTrue(ticket)
        self.assertEqual(response.data["expires_in"], TICKET_TTL_SECONDS)

        # Only a digest is stored, never the value a client could reuse.
        stored = WebSocketTicket.objects.get()
        self.assertNotEqual(stored.digest, ticket)

        self.assertEqual(consume_ticket(ticket).pk, self.admin.pk)
        self.assertIsNone(consume_ticket(ticket))
        stored.refresh_from_db()
        self.assertIsNotNone(stored.used_at)

    def test_expired_ticket_is_rejected(self):
        ticket = issue_ticket(self.admin)
        WebSocketTicket.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertIsNone(consume_ticket(ticket))

    def test_unknown_ticket_is_rejected(self):
        self.assertIsNone(consume_ticket("not-a-real-ticket"))
        self.assertIsNone(consume_ticket(""))


class WebSocketMiddlewareTests(TransactionTestCase):
    def setUp(self):
        cache.clear()
        self.restaurant = make_restaurant("Middleware Restoran")
        self.admin = make_staff("middleware_admin", self.restaurant)

    def run_scope(self, query):
        async def inner():
            seen = {}

            async def app(scope, receive, send):
                seen["user"] = scope["user"]
                seen["auth"] = scope["ws_auth"]

            middleware = JWTAuthMiddleware(app)
            scope = {
                "type": "websocket",
                "path": "/ws/orders/",
                "query_string": query.encode(),
                "headers": [],
            }
            await middleware(scope, None, None)
            return seen

        return async_to_sync(inner)()

    def test_ticket_authorises_the_scope(self):
        ticket = issue_ticket(self.admin)
        seen = self.run_scope(f"ticket={ticket}")
        self.assertEqual(seen["auth"], "ticket")
        self.assertTrue(seen["user"].is_authenticated)
        self.assertEqual(seen["user"].pk, self.admin.pk)

    def test_a_used_ticket_is_anonymous(self):
        ticket = issue_ticket(self.admin)
        self.run_scope(f"ticket={ticket}")
        seen = self.run_scope(f"ticket={ticket}")
        self.assertFalse(seen["user"].is_authenticated)

    def test_no_credentials_are_anonymous(self):
        seen = self.run_scope("")
        self.assertEqual(seen["auth"], "none")
        self.assertFalse(seen["user"].is_authenticated)

    def test_a_jwt_in_the_query_string_is_rejected(self):
        """Access tokens must go through the ticket endpoint, never the URL."""
        from rest_framework_simplejwt.tokens import AccessToken

        token = str(AccessToken.for_user(self.admin))
        seen = self.run_scope(f"token={token}")
        self.assertEqual(seen["auth"], "none")
        self.assertFalse(seen["user"].is_authenticated)

    def test_a_ticket_wins_over_a_jwt_in_the_query_string(self):
        from rest_framework_simplejwt.tokens import AccessToken

        ticket = issue_ticket(self.admin)
        token = str(AccessToken.for_user(self.admin))
        seen = self.run_scope(f"ticket={ticket}&token={token}")
        self.assertEqual(seen["auth"], "ticket")
        self.assertTrue(seen["user"].is_authenticated)


class WebSocketTenantIsolationTests(TransactionTestCase):
    """A connected client only receives its own restaurant's events."""

    def setUp(self):
        cache.clear()
        self.alpha = make_restaurant("WS Alpha")
        self.beta = make_restaurant("WS Beta")
        self.alpha_admin = make_staff("ws_alpha", self.alpha)
        self.beta_admin = make_staff("ws_beta", self.beta)

    async def _open(self, user):
        ticket = await database_sync_to_async(issue_ticket)(user)
        communicator = WebsocketCommunicator(
            application,
            f"/ws/orders/?ticket={ticket}",
            headers=[(b"origin", b"http://localhost")],
        )
        connected, detail = await communicator.connect()
        self.assertTrue(connected, f"the WebSocket handshake was refused: {detail}")
        return communicator

    def test_native_client_without_origin_can_connect(self):
        """The Flutter app sends no Origin header; the ticket is the auth."""

        async def inner():
            ticket = await database_sync_to_async(issue_ticket)(self.alpha_admin)
            communicator = WebsocketCommunicator(application, f"/ws/orders/?ticket={ticket}")
            connected, detail = await communicator.connect()
            try:
                self.assertTrue(connected, f"a native client was refused: {detail}")
                hello = await communicator.receive_json_from(timeout=5)
                self.assertEqual(hello["restaurant"], self.alpha.pk)
            finally:
                await communicator.disconnect()

        async_to_sync(inner)()

    def test_foreign_origin_is_rejected(self):
        async def inner():
            ticket = await database_sync_to_async(issue_ticket)(self.alpha_admin)
            communicator = WebsocketCommunicator(
                application,
                f"/ws/orders/?ticket={ticket}",
                headers=[(b"origin", b"http://evil.example")],
            )
            connected, _ = await communicator.connect()
            self.assertFalse(connected)

        async_to_sync(inner)()

    def test_connection_is_scoped_to_the_users_restaurant(self):
        async def inner():
            alpha = await self._open(self.alpha_admin)
            beta = await self._open(self.beta_admin)
            try:
                hello_alpha = await alpha.receive_json_from(timeout=5)
                hello_beta = await beta.receive_json_from(timeout=5)
                self.assertEqual(hello_alpha["restaurant"], self.alpha.pk)
                self.assertEqual(hello_beta["restaurant"], self.beta.pk)

                # An event for Alpha must never reach Beta's socket.
                from channels.layers import get_channel_layer

                from core.realtime import group_name

                await get_channel_layer().group_send(
                    group_name(self.alpha.pk, "orders"),
                    {"type": "order.event", "event": "order.created", "payload": {"id": 1}},
                )
                message = await alpha.receive_json_from(timeout=5)
                self.assertEqual(message["type"], "order")
                self.assertEqual(message["event"], "order.created")
                # receive_nothing cancels cleanly; a timed-out receive_json_from
                # would cancel the communicator's receive task and break disconnect.
                self.assertTrue(await beta.receive_nothing(timeout=0.5))
            finally:
                await alpha.disconnect()
                await beta.disconnect()

        async_to_sync(inner)()
