"""Security regression tests for realtime isolation, QR access and theming."""
from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APITestCase

from core.models import (
    Category,
    Order,
    Product,
    Restaurant,
    RestaurantTable,
    Role,
    Subscription,
    SubscriptionPlan,
    User,
)
from core.realtime import group_name
from core.services import broadcast
from core.tests.test_tenancy_security import TenantAPIClient
from core.tenancy import clear_current_restaurant, set_current_restaurant, unscoped_access


class ThemeSecurityTests(APITestCase):
    """A tenant may read and change only its own palette."""

    @classmethod
    def setUpTestData(cls):
        cls.alpha = Restaurant.objects.create(name="Alpha Theme")
        cls.beta = Restaurant.objects.create(name="Beta Theme")
        plan = SubscriptionPlan.objects.filter(code="premium").first()
        for restaurant in (cls.alpha, cls.beta):
            Subscription.objects.update_or_create(
                restaurant=restaurant,
                defaults={
                    "plan": plan,
                    "status": Subscription.Status.ACTIVE,
                    "license_key": f"R3D-QR-{restaurant.pk}",
                },
            )
        cls.alpha_admin = User.objects.create_user(
            username="theme_alpha_admin", password="Admin12345!", role=Role.ADMIN, restaurant=cls.alpha
        )
        cls.beta_admin = User.objects.create_user(
            username="theme_beta_admin", password="Admin12345!", role=Role.ADMIN, restaurant=cls.beta
        )
        cls.alpha_waiter = User.objects.create_user(
            username="theme_alpha_waiter", password="Admin12345!", role=Role.WAITER, restaurant=cls.alpha
        )

    def setUp(self):
        self.client = TenantAPIClient()
        self.client.restaurant = self.alpha
        set_current_restaurant(self.alpha)

    def tearDown(self):
        clear_current_restaurant()

    def call(self, user, restaurant, method, path, data=None):
        self.client.force_authenticate(user=user)
        self.client.restaurant = restaurant
        set_current_restaurant(restaurant)
        if method == "get":
            return self.client.get(path)
        return getattr(self.client, method)(path, data or {}, format="json")

    def test_palette_is_stored_per_restaurant(self):
        response = self.call(
            self.alpha_admin,
            self.alpha,
            "patch",
            "/api/system/theme/",
            {"template": "ocean-blue", "mode": "dark", "light": {"primary": "#123456"}},
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["light"]["primary"], "#123456")

        alpha = self.call(self.alpha_admin, self.alpha, "get", "/api/system/theme/")
        beta = self.call(self.beta_admin, self.beta, "get", "/api/system/theme/")
        self.assertEqual(alpha.data["template"], "ocean-blue")
        self.assertEqual(alpha.data["light"]["primary"], "#123456")
        # The other restaurant keeps its own untouched defaults.
        self.assertEqual(beta.data["template"], "classic-green")
        self.assertEqual(beta.data["light"]["primary"], "#0F604A")

    def test_waiter_cannot_change_theme(self):
        response = self.call(
            self.alpha_waiter,
            self.alpha,
            "patch",
            "/api/system/theme/",
            {"light": {"primary": "#111111"}},
        )
        self.assertEqual(response.status_code, 403, response.data)
        current = self.call(self.alpha_admin, self.alpha, "get", "/api/system/theme/")
        self.assertEqual(current.data["light"]["primary"], "#0F604A")

    def test_invalid_colour_and_template_are_rejected(self):
        bad_colour = self.call(
            self.alpha_admin, self.alpha, "patch", "/api/system/theme/", {"light": {"primary": "red"}}
        )
        self.assertEqual(bad_colour.status_code, 400, bad_colour.data)
        bad_key = self.call(
            self.alpha_admin, self.alpha, "patch", "/api/system/theme/", {"dark": {"unknown": "#FFFFFF"}}
        )
        self.assertEqual(bad_key.status_code, 400, bad_key.data)
        bad_template = self.call(
            self.alpha_admin, self.alpha, "patch", "/api/system/theme/", {"template": "not-a-theme"}
        )
        self.assertEqual(bad_template.status_code, 400, bad_template.data)

    def test_choosing_template_fills_both_palettes(self):
        response = self.call(
            self.alpha_admin, self.alpha, "patch", "/api/system/theme/", {"template": "black-gold"}
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["light"]["secondary"], "#D4AF37")
        self.assertEqual(response.data["dark"]["button_bg"], "#D4AF37")

    def test_public_menu_carries_own_theme(self):
        self.call(self.alpha_admin, self.alpha, "patch", "/api/system/theme/", {"template": "royal-purple"})
        self.client.force_authenticate(user=None)

        alpha_menu = self.client.get(f"/api/public/menu/?slug={self.alpha.slug}")
        beta_menu = self.client.get(f"/api/public/menu/?slug={self.beta.slug}")
        self.assertEqual(alpha_menu.status_code, 200, alpha_menu.data)
        self.assertEqual(alpha_menu.data["theme"]["template"], "royal-purple")
        self.assertEqual(beta_menu.data["theme"]["template"], "classic-green")


class RealtimeIsolationTests(TestCase):
    """Broadcasts are addressed per restaurant, never to a shared group."""

    def test_group_names_include_the_restaurant(self):
        self.assertEqual(group_name(1, "orders"), "restoran_1_orders")
        self.assertNotEqual(group_name(1, "orders"), group_name(2, "orders"))

    def test_broadcast_targets_only_the_owning_restaurant(self):
        class FakeLayer:
            def __init__(self):
                self.sent = []

            async def group_send(self, group, message):
                self.sent.append((group, message))

        layer = FakeLayer()
        with patch("channels.layers.get_channel_layer", return_value=layer):
            broadcast("order.created", {"id": 1, "restaurant_id": 7, "number": "A-1"})

        groups = {group for group, _ in layer.sent}
        # One send only: a socket that joined both groups would otherwise receive
        # every event twice.
        self.assertEqual(groups, {"restoran_7_orders"})
        self.assertEqual(len(layer.sent), 1)
        self.assertTrue(all(message["payload"]["restaurant_id"] == 7 for _, message in layer.sent))

    def test_broadcast_without_restaurant_is_dropped(self):
        class FakeLayer:
            def __init__(self):
                self.sent = []

            async def group_send(self, group, message):
                self.sent.append((group, message))

        layer = FakeLayer()
        with patch("channels.layers.get_channel_layer", return_value=layer):
            broadcast("order.created", {"id": 1})
        self.assertEqual(layer.sent, [])


class PublicQrSecurityTests(APITestCase):
    """A QR token or table id can never cross the restaurant boundary."""

    @classmethod
    def setUpTestData(cls):
        cls.alpha = Restaurant.objects.create(name="Alpha QR")
        cls.beta = Restaurant.objects.create(name="Beta QR")
        plan = SubscriptionPlan.objects.filter(code="premium").first()
        for restaurant in (cls.alpha, cls.beta):
            Subscription.objects.update_or_create(
                restaurant=restaurant,
                defaults={
                    "plan": plan,
                    "status": Subscription.Status.ACTIVE,
                    "license_key": f"R3D-QR-{restaurant.pk}",
                },
            )

        set_current_restaurant(cls.alpha)
        cls.alpha_category = Category.objects.create(
            name_uz="Alpha taomlar", name_ru="Alpha", name_en="Alpha", slug="alpha-dishes", restaurant=cls.alpha
        )
        cls.alpha_table = RestaurantTable.objects.create(number="A1", restaurant=cls.alpha)
        cls.alpha_product = Product.objects.create(
            category=cls.alpha_category,
            name_uz="Alpha osh",
            name_ru="Плов",
            name_en="Pilaf",
            price=Decimal("25000"),
            restaurant=cls.alpha,
        )
        set_current_restaurant(cls.beta)
        cls.beta_category = Category.objects.create(
            name_uz="Beta ichimliklar", name_ru="Beta", name_en="Beta", slug="beta-drinks", restaurant=cls.beta
        )
        cls.beta_table = RestaurantTable.objects.create(number="B1", restaurant=cls.beta)
        cls.beta_product = Product.objects.create(
            category=cls.beta_category,
            name_uz="Beta choy",
            name_ru="Чай",
            name_en="Tea",
            price=Decimal("5000"),
            restaurant=cls.beta,
        )
        clear_current_restaurant()

    def setUp(self):
        clear_current_restaurant()

    def tearDown(self):
        clear_current_restaurant()

    def test_table_token_resolves_its_restaurant(self):
        response = self.client.get(f"/api/public/tables/{self.beta_table.qr_token}/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["table"]["number"], "B1")

    def test_unknown_qr_token_returns_404(self):
        response = self.client.get("/api/public/tables/00000000-0000-0000-0000-000000000000/")
        self.assertEqual(response.status_code, 404)

    def test_order_from_qr_token_lands_on_the_right_restaurant(self):
        response = self.client.post(
            "/api/public/orders/",
            {
                "table_token": str(self.beta_table.qr_token),
                "items": [{"product": self.beta_product.id, "quantity": 2}],
                "customer_name": "Guest",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        order = Order._base_manager.get(client_uuid=response.data["client_uuid"])
        self.assertEqual(order.restaurant_id, self.beta.id)
        self.assertEqual(order.table_id, self.beta_table.id)

    def test_slug_cannot_order_another_restaurants_table(self):
        response = self.client.post(
            "/api/public/orders/",
            {
                "slug": self.alpha.slug,
                "table_id": self.beta_table.id,
                "items": [{"product": self.alpha_product.id, "quantity": 1}],
                "customer_name": "Guest",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(Order._base_manager.count(), 0)

    def test_public_order_status_reads_items_for_its_tenant(self):
        set_current_restaurant(self.beta)
        with unscoped_access():
            create = self.client.post(
                "/api/public/orders/",
                {
                    "table_token": str(self.beta_table.qr_token),
                    "items": [{"product": self.beta_product.id, "quantity": 1}],
                },
                format="json",
            )
        clear_current_restaurant()
        self.assertEqual(create.status_code, 201, create.data)
        status = self.client.get(f"/api/public/orders/{create.data['client_uuid']}/")
        self.assertEqual(status.status_code, 200, status.data)
        self.assertEqual(len(status.data["items"]), 1)
        self.assertEqual(status.data["items"][0]["name"], "Beta choy")
