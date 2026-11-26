import logging

from channels.generic.websocket import AsyncJsonWebsocketConsumer

from .permissions import has_module, user_modules

logger = logging.getLogger("core")


class OrderConsumer(AsyncJsonWebsocketConsumer):
    """Staff-only feed. Kitchen staff receive the kitchen group as well."""

    async def connect(self):
        user = self.scope.get("user")
        if user is None or not user.is_authenticated:
            await self.close(code=4401)
            return
        self.groups_joined = ["restoran_orders"]
        if has_module(user, "kitchen"):
            self.groups_joined.append("restoran_kitchen")
        for group in self.groups_joined:
            await self.channel_layer.group_add(group, self.channel_name)
        await self.accept()
        await self.send_json(
            {
                "type": "connected",
                "user": {"id": user.id, "name": user.display_name, "role": user.role},
                "modules": user_modules(user),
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
