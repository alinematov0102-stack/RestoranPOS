import logging

from channels.generic.websocket import AsyncJsonWebsocketConsumer
from channels.db import database_sync_to_async

from .permissions import has_module, user_modules
from .realtime import restaurant_groups

logger = logging.getLogger("core")


@database_sync_to_async
def restaurant_of(user):
    """Tenant of the authenticated staff account (never taken from the client)."""
    return getattr(user, "restaurant", None)


class OrderConsumer(AsyncJsonWebsocketConsumer):
    """Staff-only feed, isolated per restaurant.

    The client never sends a restaurant id: the tenant comes from the user that
    the JWT middleware resolved. Kitchen staff additionally join the kitchen
    group of the same restaurant only.
    """

    async def connect(self):
        user = self.scope.get("user")
        if user is None or not user.is_authenticated:
            await self.close(code=4401)
            return
        restaurant = await restaurant_of(user)
        if restaurant is None or not restaurant.is_active:
            # Platform accounts have no tenant feed; suspended tenants keep none.
            await self.close(code=4403)
            return

        # Permissions touch the database, so they must run in a worker thread.
        is_kitchen = await database_sync_to_async(has_module)(user, "kitchen")
        modules = await database_sync_to_async(user_modules)(user)
        self.groups_joined = restaurant_groups(restaurant.pk, kitchen=is_kitchen)
        for group in self.groups_joined:
            await self.channel_layer.group_add(group, self.channel_name)
        await self.accept()
        await self.send_json(
            {
                "type": "connected",
                "restaurant": restaurant.pk,
                "user": {"id": user.id, "name": user.display_name, "role": user.role},
                "modules": modules,
            }
        )

    async def disconnect(self, code):
        for group in getattr(self, "groups_joined", []):
            await self.channel_layer.group_discard(group, self.channel_name)

    async def receive_json(self, content, **kwargs):
        if content.get("type") == "ping":
            await self.send_json({"type": "pong"})

    async def order_event(self, message):
        await self.send_json(
            {"type": "order", "event": message.get("event"), "payload": message.get("payload")}
        )

    async def notification_event(self, message):
        await self.send_json({"type": "notification", "payload": message.get("payload")})
