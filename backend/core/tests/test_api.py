import tempfile
import uuid
from datetime import timedelta
from decimal import Decimal
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from cryptography.fernet import Fernet
from django.core.management import call_command
from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from core.models import (
    Category,
    DailyClosure,
    Ingredient,
    Order,
    Payment,
    Product,
    RecipeItem,
    Reservation,
    RestaurantTable,
    Role,
    Transaction,
    User,
)
from core.tenancy import clear_current_restaurant, get_default_restaurant, set_current_restaurant


class TenantAPIClient(APIClient):
    """APIClient that selects the fixture restaurant for every request.

    Middleware clears the thread-local tenant after each response, so the
    client re-selects it before the next request just like JWT auth does.
    """

    restaurant = None

    def request(self, *args, **kwargs):
        set_current_restaurant(self.restaurant)
        return super().request(*args, **kwargs)


class BaseAPITest(APITestCase):
    client_class = TenantAPIClient

    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username="admin_test", password="Admin12345!", role=Role.ADMIN, full_name="Admin Test", is_superuser=True
        )
        cls.manager = User.objects.create_user(
            username="manager_test", password="Admin12345!", role=Role.MANAGER, full_name="Manager Test"
        )
        cls.cashier = User.objects.create_user(
            username="cashier_test", password="Admin12345!", role=Role.CASHIER, full_name="Cashier Test"
        )
        cls.waiter = User.objects.create_user(
            username="waiter_test", password="Admin12345!", role=Role.WAITER, full_name="Waiter Test"
        )
        cls.kitchen = User.objects.create_user(
            username="kitchen_test", password="Admin12345!", role=Role.KITCHEN, full_name="Kitchen Test"
        )
        cls.category = Category.objects.create(name_uz="Taomlar", name_ru="Блюда", name_en="Dishes", slug="taomlar")
        cls.category2 = Category.objects.create(name_uz="Ichimliklar", name_ru="Напитки", name_en="Drinks", slug="drinks")
        cls.product = Product.objects.create(
            category=cls.category,
            name_uz="Osh",
            name_ru="Плов",
            name_en="Pilaf",
            description_uz="Palov",
            description_ru="Плов",
            description_en="Pilaf",
            price=Decimal("10000"),
        )
        cls.drink = Product.objects.create(
            category=cls.category2, name_uz="Choy", name_ru="Чай", name_en="Tea", price=Decimal("5000")
        )
        cls.ingredient = Ingredient.objects.create(
            name="Guruch", unit="g", stock=Decimal("100"), min_stock=Decimal("10"), cost_per_unit=Decimal("12")
        )
        RecipeItem.objects.create(product=cls.product, ingredient=cls.ingredient, quantity=Decimal("10"))
        cls.table = RestaurantTable.objects.create(number="1", seats=4)
        cls.table2 = RestaurantTable.objects.create(number="2", seats=4)

    def setUp(self):
        cache.clear()
        self.client = self.client_class()
        # A web request always runs inside one restaurant. Every fixture row is
        # stamped with the bootstrap restaurant, so tests select it explicitly
        # instead of relying on an unscoped queryset.
        self.restaurant = self.admin.restaurant or get_default_restaurant()
        self.client.restaurant = self.restaurant
        set_current_restaurant(self.restaurant)

    def tearDown(self):
        clear_current_restaurant()
        super().tearDown()

    def login(self, user):
        response = self.client.post(
            "/api/auth/login/", {"username": user.username, "password": "Admin12345!"}, format="json"
        )
        self.assertEqual(response.status_code, 200, response.data)
        token = response.data["tokens"]["access"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return response.data

    def as_user(self, user):
        self.client.force_authenticate(user=user)

    def create_order(self, user=None, quantity=2, client_uuid=None, table=None):
        self.as_user(user or self.waiter)
        payload = {
            "type": "dine_in",
            "table": (table or self.table).id,
            "items": [{"product": self.product.id, "quantity": quantity}],
            "client_uuid": str(client_uuid or uuid.uuid4()),
        }
        return self.client.post("/api/orders/", payload, format="json")


class AuthTests(BaseAPITest):
    def test_login_returns_tokens_and_modules(self):
        data = self.login(self.waiter)
        self.assertIn("access", data["tokens"])
        self.assertEqual(data["user"]["role"], "waiter")
        self.assertIn("pos", data["user"]["modules"])
        self.assertNotIn("staff", data["user"]["modules"])

    def test_login_rejects_wrong_password_and_disabled_account(self):
        response = self.client.post(
            "/api/auth/login/", {"username": "waiter_test", "password": "wrong"}, format="json"
        )
        self.assertEqual(response.status_code, 401)
        self.waiter.is_active = False
        self.waiter.save(update_fields=["is_active"])
        response = self.client.post(
            "/api/auth/login/", {"username": "waiter_test", "password": "Admin12345!"}, format="json"
        )
        self.assertIn(response.status_code, (401, 403))

    def test_me_and_refresh(self):
        data = self.login(self.manager)
        response = self.client.get("/api/auth/me/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("dashboard", response.data["modules"])
        refresh = data["tokens"]["refresh"]
        self.client.credentials()
        response = self.client.post("/api/auth/refresh/", {"refresh": refresh}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertIn("access", response.data)

    def test_anonymous_is_rejected(self):
        self.assertEqual(self.client.get("/api/orders/").status_code, 401)


class RolePermissionTests(BaseAPITest):
    def test_waiter_cannot_reach_admin_sections(self):
        self.as_user(self.waiter)
        self.assertEqual(self.client.get("/api/staff/").status_code, 403)
        self.assertEqual(self.client.get("/api/reports/dashboard/").status_code, 403)
        self.assertEqual(self.client.get("/api/reports/summary/").status_code, 403)
        self.assertEqual(self.client.get("/api/audit-logs/").status_code, 403)
        self.assertEqual(self.client.post("/api/products/", {}, format="json").status_code, 403)

    def test_kitchen_only_sees_kitchen(self):
        self.as_user(self.kitchen)
        self.assertEqual(self.client.get("/api/kitchen/queue/").status_code, 200)
        self.assertEqual(self.client.get("/api/products/").status_code, 403)
        self.assertEqual(self.client.get("/api/customers/").status_code, 403)
        self.assertEqual(self.create_order(self.kitchen).status_code, 403)

    def test_manager_dashboard_and_reports(self):
        self.as_user(self.manager)
        self.assertEqual(self.client.get("/api/reports/dashboard/").status_code, 200)
        self.assertEqual(self.client.get("/api/reports/summary/").status_code, 200)
        self.assertEqual(self.client.get("/api/staff/").status_code, 403)
        self.assertEqual(self.client.get("/api/system/backups/").status_code, 403)

    def test_cashier_can_pay_but_not_manage_staff(self):
        self.as_user(self.cashier)
        self.assertEqual(self.client.get("/api/staff/").status_code, 403)
        self.assertEqual(self.client.get("/api/reports/summary/").status_code, 403)
        self.assertEqual(self.client.get("/api/orders/").status_code, 200)

    def test_settings_only_admin_writes(self):
        self.as_user(self.manager)
        response = self.client.patch("/api/system/settings/", {"name": "Nope"}, format="json")
        self.assertEqual(response.status_code, 403)
        self.as_user(self.admin)
        response = self.client.patch("/api/system/settings/", {"name": "Restoran3D"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["name"], "Restoran3D")


class PosOrderTests(BaseAPITest):
    def test_create_order_computes_totals_and_reserves_table(self):
        response = self.create_order(self.waiter, quantity=2)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(Decimal(response.data["total"]), Decimal("20000"))
        self.assertEqual(len(response.data["items"]), 1)
        order = Order.objects.get(pk=response.data["id"])
        self.assertEqual(order.status, Order.Status.NEW)
        self.table.refresh_from_db()
        self.assertEqual(self.table.status, RestaurantTable.Status.OCCUPIED)
        self.ingredient.refresh_from_db()
        self.assertEqual(self.ingredient.stock, Decimal("80"))

    def test_client_uuid_prevents_duplicate_orders(self):
        client_uuid = uuid.uuid4()
        first = self.create_order(self.waiter, client_uuid=client_uuid)
        second = self.create_order(self.waiter, client_uuid=client_uuid)
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.data["id"], second.data["id"])
        self.assertEqual(Order.objects.count(), 1)

    def test_server_ignores_client_price(self):
        self.as_user(self.waiter)
        response = self.client.post(
            "/api/orders/",
            {
                "type": "takeaway",
                "items": [{"product": self.product.id, "quantity": 1, "price": 1}],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(Decimal(response.data["total"]), Decimal("10000"))

    def test_payment_flow_and_transaction(self):
        order = self.create_order(self.waiter, quantity=1).data
        self.as_user(self.waiter)
        response = self.client.post(f"/api/orders/{order['id']}/pay/", {"method": "cash"}, format="json")
        self.assertEqual(response.status_code, 403)  # waiters cannot take payments

        self.as_user(self.cashier)
        response = self.client.post(
            f"/api/orders/{order['id']}/pay/",
            {"method": "cash", "received": "15000", "complete": True},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["payment_status"], "paid")
        self.assertEqual(response.data["status"], "completed")
        self.assertEqual(Decimal(response.data["paid_amount"]), Decimal("10000"))
        self.assertEqual(response.data["last_payment"]["change"], "5000.00")
        self.assertEqual(Transaction.objects.filter(type=Transaction.Type.INCOME).count(), 1)
        self.table.refresh_from_db()
        self.assertEqual(self.table.status, RestaurantTable.Status.FREE)

    def test_cannot_complete_unpaid_order(self):
        order = self.create_order(self.waiter).data
        self.as_user(self.manager)
        response = self.client.post(f"/api/orders/{order['id']}/status/", {"status": "completed"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("paid", str(response.data).lower())

    def test_cancel_restores_table_and_stock(self):
        order = self.create_order(self.waiter, quantity=2).data
        self.as_user(self.waiter)
        response = self.client.post(
            f"/api/orders/{order['id']}/cancel/", {"reason": "Guest left"}, format="json"
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "cancelled")
        self.table.refresh_from_db()
        self.ingredient.refresh_from_db()
        self.assertEqual(self.table.status, RestaurantTable.Status.FREE)
        self.assertEqual(self.ingredient.stock, Decimal("100"))

    def test_kitchen_status_flow(self):
        order = self.create_order(self.waiter).data
        self.as_user(self.kitchen)
        queue = self.client.get("/api/kitchen/queue/")
        self.assertEqual(queue.status_code, 200)
        self.assertEqual(queue.data["count"], 1)
        for status_value in ("accepted", "preparing", "ready"):
            response = self.client.post(
                f"/api/orders/{order['id']}/status/", {"status": status_value}, format="json"
            )
            self.assertEqual(response.status_code, 200, response.data)
        # Kitchen cannot jump to completed
        response = self.client.post(f"/api/orders/{order['id']}/status/", {"status": "completed"}, format="json")
        self.assertEqual(response.status_code, 403)

    def test_invalid_transition_rejected(self):
        order = self.create_order(self.waiter).data
        self.as_user(self.manager)
        response = self.client.post(f"/api/orders/{order['id']}/status/", {"status": "ready"}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_receipt_html(self):
        order = self.create_order(self.waiter, quantity=1).data
        self.as_user(self.cashier)
        response = self.client.get(f"/api/orders/{order['id']}/receipt/?lang=ru")
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertIn("Чек", html)
        self.assertIn(order["number"], html)

    def test_orders_list_filters_and_search(self):
        self.create_order(self.waiter)
        self.as_user(self.manager)
        response = self.client.get("/api/orders/?status=new&today=1")
        self.assertEqual(response.status_code, 200)
        self.assertGreaterEqual(response.data["count"], 1)
        response = self.client.get(f"/api/orders/?search={Order.objects.first().number}")
        self.assertEqual(response.data["count"], 1)


class CatalogTests(BaseAPITest):
    def test_create_product_from_multipart_form_is_active(self):
        """Regression: the admin panel always posts FormData and never sends
        `is_active`. DRF reads an absent boolean in a multipart form as False,
        so new products were saved archived and disappeared from the list."""
        from django.core.files.uploadedfile import SimpleUploadedFile

        self.as_user(self.manager)
        png = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01"
            b"\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
        )
        response = self.client.post(
            "/api/products/",
            {
                "name_uz": "Manti",
                "name_ru": "Манты",
                "price": "28000",
                "category": self.category.id,
                "is_available": "true",
                "prep_minutes": "15",
                "recipe_json": "[]",
                "image": SimpleUploadedFile("manti.png", png, content_type="image/png"),
            },
            format="multipart",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertTrue(response.data["is_active"])
        product = Product.objects.get(pk=response.data["id"])
        self.assertTrue(product.is_active)
        listing = self.client.get("/api/products/")
        self.assertEqual(listing.status_code, 200)
        self.assertIn(product.id, [row["id"] for row in listing.data["results"]])

    def test_create_product_multipart_respects_explicit_inactive(self):
        self.as_user(self.manager)
        response = self.client.post(
            "/api/products/",
            {"name_uz": "Arxiv", "price": "1000", "category": self.category.id, "is_active": "false"},
            format="multipart",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertFalse(response.data["is_active"])

    def test_localized_product_name(self):
        self.as_user(self.waiter)
        response = self.client.get("/api/products/?lang=ru")
        self.assertEqual(response.status_code, 200)
        names = {row["name"] for row in response.data["results"]}
        self.assertIn("Плов", names)

    def test_manager_updates_product_and_recipe(self):
        self.as_user(self.manager)
        response = self.client.patch(
            f"/api/products/{self.product.id}/",
            {"price": "12000", "recipe": [{"ingredient": self.ingredient.id, "quantity": "25"}]},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.product.refresh_from_db()
        self.assertEqual(self.product.price, Decimal("12000"))
        self.assertEqual(self.product.recipe.count(), 1)
        self.assertEqual(self.product.recipe.first().quantity, Decimal("25"))

    def test_manager_uploads_and_removes_glb_model(self):
        import tempfile

        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings

        glb = b"glTF" + (2).to_bytes(4, "little") + (12).to_bytes(4, "little")
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            self.as_user(self.manager)
            url = f"/api/products/{self.product.id}/"
            ok = self.client.patch(url, {"model_3d": SimpleUploadedFile("plov.glb", glb)}, format="multipart")
            self.assertEqual(ok.status_code, 200, ok.data)
            self.assertTrue(ok.data["model_3d_url"].endswith(".glb"))

            public = self.client.get("/api/public/menu/")
            urls = [p["model_3d_url"] for c in public.data["categories"] for p in c["products"]]
            self.assertTrue(any(urls))

            removed = self.client.patch(url, {"remove_model_3d": "true"}, format="multipart")
            self.assertEqual(removed.status_code, 200, removed.data)
            self.assertIsNone(removed.data["model_3d_url"])

    def test_rejects_fake_glb_and_wrong_extension(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        self.as_user(self.manager)
        url = f"/api/products/{self.product.id}/"
        fake = self.client.patch(url, {"model_3d": SimpleUploadedFile("x.glb", b"not a model at all")}, format="multipart")
        self.assertEqual(fake.status_code, 400)
        wrong = self.client.patch(url, {"model_3d": SimpleUploadedFile("x.obj", b"glTF\x02\x00\x00\x00....")}, format="multipart")
        self.assertEqual(wrong.status_code, 400)

    def test_category_with_products_cannot_be_deleted(self):
        self.as_user(self.admin)
        response = self.client.delete(f"/api/categories/{self.category.id}/")
        self.assertEqual(response.status_code, 400)

    def test_table_qr_available(self):
        self.as_user(self.waiter)
        response = self.client.get("/api/tables/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data[0]["qr_url"].startswith("http"))


class InventoryFinanceTests(BaseAPITest):
    def test_stock_in_and_adjust(self):
        self.as_user(self.manager)
        response = self.client.post(
            "/api/stock-movements/",
            {"ingredient": self.ingredient.id, "type": "in", "quantity": "50"},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.ingredient.refresh_from_db()
        self.assertEqual(self.ingredient.stock, Decimal("150"))
        response = self.client.post(
            "/api/stock-movements/",
            {"ingredient": self.ingredient.id, "type": "out", "quantity": "500"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_transaction_create_and_summary(self):
        self.as_user(self.admin)
        response = self.client.post(
            "/api/transactions/",
            {"type": "expense", "amount": "25000", "category": "rent", "description": "Rent"},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        summary = self.client.get("/api/finance/summary/")
        self.assertEqual(summary.status_code, 200)
        self.assertEqual(Decimal(summary.data["expense"]), Decimal("25000"))


@override_settings(BACKUP_DIR=Path(tempfile.mkdtemp(prefix="restoran-backups-")))
class SystemTests(BaseAPITest):
    def test_only_the_platform_owner_can_create_and_list_backup(self):
        # A backup holds every restaurant's data, so a restaurant admin is not
        # allowed to see or download it any more.
        self.as_user(self.manager)
        self.assertEqual(self.client.post("/api/system/backups/").status_code, 403)
        self.assertEqual(self.client.get("/api/system/backups/").status_code, 403)
        self.as_user(self.admin)
        key = Fernet.generate_key().decode()
        with override_settings(BACKUP_ENCRYPTION_KEY=key):
            response = self.client.post("/api/system/backups/")
            self.assertEqual(response.status_code, 201, response.data)
            listing = self.client.get("/api/system/backups/")
            self.assertEqual(listing.status_code, 200)
            self.assertGreaterEqual(listing.data["count"], 1)
            name = listing.data["results"][0]["name"]
            self.assertTrue(name.endswith(".json.enc"), name)
            download = self.client.get(f"/api/system/backups/{name}/")
            self.assertEqual(download.status_code, 200)

    def test_backup_rejects_path_traversal(self):
        self.as_user(self.admin)
        response = self.client.get("/api/system/backups/..%2F..%2Fsecret.json/")
        self.assertIn(response.status_code, (400, 404))

    def test_audit_log_records_actions(self):
        self.as_user(self.admin)
        self.client.post(
            "/api/transactions/", {"type": "income", "amount": "1000", "description": "x"}, format="json"
        )
        response = self.client.get("/api/audit-logs/")
        self.assertEqual(response.status_code, 200)
        self.assertGreaterEqual(response.data["count"], 1)


class ReportTests(BaseAPITest):
    def test_summary_and_xlsx_export(self):
        order = self.create_order(self.waiter, quantity=2).data
        self.as_user(self.cashier)
        self.client.post(f"/api/orders/{order['id']}/pay/", {"method": "card", "complete": True}, format="json")
        self.as_user(self.manager)
        summary = self.client.get("/api/reports/summary/")
        self.assertEqual(summary.status_code, 200)
        self.assertEqual(Decimal(summary.data["totals"]["revenue"]), Decimal("20000"))
        self.assertEqual(summary.data["by_payment"][0]["method"], "card")
        export = self.client.get("/api/reports/export/")
        self.assertEqual(export.status_code, 200)
        self.assertIn("spreadsheetml", export["Content-Type"])
        self.assertGreater(len(export.content), 1000)

        pdf = self.client.get("/api/reports/export/?filetype=pdf&lang=ru")
        self.assertEqual(pdf.status_code, 200)
        self.assertEqual(pdf["Content-Type"], "application/pdf")
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        self.assertGreater(len(pdf.content), 1000)


class PublicMenuTests(BaseAPITest):
    def test_public_menu_and_guest_order(self):
        response = self.client.get("/api/public/menu/?lang=ru")
        self.assertEqual(response.status_code, 200)
        dishes = [c for c in response.data["categories"] if c["names"]["uz"] == "Taomlar"][0]
        self.assertEqual(dishes["products"][0]["name"], "Плов")

        table_response = self.client.get(f"/api/public/tables/{self.table.qr_token}/")
        self.assertEqual(table_response.status_code, 200)
        guest_uuid = str(uuid.uuid4())
        response = self.client.post(
            "/api/public/orders/",
            {
                "table_token": str(self.table.qr_token),
                "client_uuid": guest_uuid,
                "customer_name": "Guest",
                "items": [{"product": self.product.id, "quantity": 1}],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["order"]["source"], "qr")
        status_response = self.client.get(f"/api/public/orders/{guest_uuid}/")
        self.assertEqual(status_response.status_code, 200)
        self.assertEqual(status_response.data["status"], "new")

    def test_public_menu_hides_unavailable_products(self):
        self.drink.is_available = False
        self.drink.save(update_fields=["is_available"])
        response = self.client.get("/api/public/menu/")
        self.assertEqual(response.status_code, 200)
        # Unavailable products stay in the menu but are flagged for the UI.
        drinks = [c for c in response.data["categories"] if c["name"] == "Ichimliklar"][0]
        self.assertFalse(drinks["products"][0]["is_available"])

    def test_public_takeaway_order_without_table_and_history(self):
        client_uuid = str(uuid.uuid4())
        response = self.client.post(
            "/api/public/orders/",
            {
                "client_uuid": client_uuid,
                "type": "takeaway",
                "customer_name": "Aziz",
                "phone": "+998901234567",
                "items": [{"product": self.product.id, "quantity": 2}],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["order"]["type"], "takeaway")
        self.assertEqual(response.data["order"]["source"], "web")
        self.assertIsNone(response.data["order"]["table"])

        history = self.client.get(f"/api/public/orders/?uuids={client_uuid}")
        self.assertEqual(history.status_code, 200)
        self.assertEqual(len(history.data["results"]), 1)
        self.assertEqual(history.data["results"][0]["customer_name"], "Aziz")
        self.assertEqual(len(history.data["results"][0]["items"]), 1)

    def test_public_takeaway_requires_phone_and_delivery_requires_address(self):
        payload = {
            "type": "takeaway",
            "customer_name": "Aziz",
            "items": [{"product": self.product.id, "quantity": 1}],
        }
        response = self.client.post("/api/public/orders/", payload, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("phone", response.data)

        payload.update({"type": "delivery", "phone": "+998901234567"})
        response = self.client.post("/api/public/orders/", payload, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("address", response.data)

        payload["address"] = "Toshkent, Chilonzor 1"
        response = self.client.post("/api/public/orders/", payload, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["order"]["type"], "delivery")

    def test_public_reservation_and_admin_confirmation(self):
        date = (timezone.localdate() + timedelta(days=1)).isoformat()
        response = self.client.post(
            "/api/public/reservations/",
            {
                "slug": self.restaurant.slug,
                "name": "Malika",
                "phone": "+998901112233",
                "date": date,
                "time": "18:30",
                "guests": 2,
                "note": "Deraza yonida",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["status"], "pending")
        reservation = Reservation.objects.get(pk=response.data["id"])

        self.login(self.admin)
        listing = self.client.get("/api/reservations/?status=pending")
        self.assertEqual(listing.status_code, 200)
        results = listing.data.get("results", listing.data)
        self.assertEqual(len(results), 1)

        update = self.client.patch(
            f"/api/reservations/{reservation.id}/",
            {"status": "confirmed", "table": self.table.id},
            format="json",
        )
        self.assertEqual(update.status_code, 200, update.data)
        self.assertEqual(update.data["status"], "confirmed")
        self.assertEqual(update.data["table_number"], "1")

    def test_public_reservation_rejects_past_date(self):
        date = (timezone.localdate() - timedelta(days=1)).isoformat()
        response = self.client.post(
            "/api/public/reservations/",
            {
                "slug": self.restaurant.slug,
                "name": "Ali",
                "phone": "+998901112233",
                "date": date,
                "time": "12:00",
                "guests": 2,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("date", response.data["fields"])

    def test_public_order_can_be_cancelled_once(self):
        response = self.client.post(
            "/api/public/orders/",
            {
                "type": "takeaway",
                "customer_name": "Cancel Me",
                "phone": "+998901234567",
                "items": [{"product": self.product.id, "quantity": 1}],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        client_uuid = response.data["client_uuid"]

        cancel = self.client.post(
            f"/api/public/orders/{client_uuid}/cancel/", {"reason": "Changed my mind"}, format="json"
        )
        self.assertEqual(cancel.status_code, 200, cancel.data)
        self.assertEqual(cancel.data["status"], "cancelled")
        self.assertEqual(cancel.data["cancel_reason"], "Changed my mind")

        again = self.client.post(
            f"/api/public/orders/{client_uuid}/cancel/", {"reason": "Again"}, format="json"
        )
        self.assertEqual(again.status_code, 400)


class TranslationTests(BaseAPITest):
    def test_product_and_category_translate_action(self):
        product = Product.objects.create(
            category=self.category,
            name_uz="Lagmon",
            description_uz="Mazali lagmon",
            price=Decimal("32000"),
        )
        category = Category.objects.create(name_uz="Yangi", slug="yangi")
        self.login(self.admin)

        with patch("core.views.catalog.translate_text", side_effect=lambda text, lang: f"{lang}:{text}"):
            response = self.client.post(f"/api/products/{product.id}/translate/")
            self.assertEqual(response.status_code, 200, response.data)
            self.assertEqual(response.data["updated"], 4)
            category_response = self.client.post(f"/api/categories/{category.id}/translate/")
            self.assertEqual(category_response.status_code, 200, category_response.data)
            self.assertEqual(category_response.data["updated"], 2)

        product.refresh_from_db()
        category.refresh_from_db()
        self.assertEqual(product.name_ru, "ru:Lagmon")
        self.assertEqual(product.description_en, "en:Mazali lagmon")
        self.assertEqual(category.name_ru, "ru:Yangi")

    def test_translate_catalog_command_is_idempotent(self):
        product = Product.objects.create(
            category=self.category,
            name_uz="Somsa",
            description_uz="Issiq somsa",
            price=Decimal("15000"),
        )
        with patch("core.management.commands.translate_catalog.translate_text", side_effect=lambda text, lang: f"{lang}:{text}"):
            call_command("translate_catalog", stdout=StringIO())
            call_command("translate_catalog", stdout=StringIO())
        product.refresh_from_db()
        self.assertEqual(product.name_ru, "ru:Somsa")
        self.assertEqual(product.name_en, "en:Somsa")

    def test_translate_service_failure_returns_clear_503(self):
        product = Product.objects.create(
            category=self.category,
            name_uz="Manti",
            description_uz="Mazali manti",
            price=Decimal("28000"),
        )
        self.login(self.admin)
        with patch("core.views.catalog.translate_text", return_value=""):
            response = self.client.post(f"/api/products/{product.id}/translate/")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.data["code"], "translation_unavailable")
        product.refresh_from_db()
        self.assertEqual(product.name_ru, "")
        self.assertEqual(product.name_en, "")


class DailyCloseTests(BaseAPITest):
    def make_past_order(self, status=Order.Status.COMPLETED, total="50000"):
        order = Order.objects.create(
            type=Order.Type.TAKEAWAY,
            status=status,
            payment_status=Order.PaymentStatus.PAID,
            total=Decimal(total),
            customer_name="Daily Test",
        )
        Order.objects.filter(pk=order.pk).update(created_at=timezone.now() - timedelta(days=1))
        return order

    def test_daily_close_command_is_idempotent_and_skips_cancelled(self):
        self.make_past_order()
        self.make_past_order(status=Order.Status.CANCELLED, total="30000")

        call_command("daily_close", stdout=StringIO())
        call_command("daily_close", stdout=StringIO())

        self.assertEqual(DailyClosure.objects.count(), 1)
        closure = DailyClosure.objects.get()
        self.assertEqual(closure.amount, Decimal("50000"))
        self.assertEqual(closure.orders_count, 1)
        self.assertEqual(Transaction.objects.count(), 1)
        transaction = Transaction.objects.get()
        self.assertEqual(transaction.amount, Decimal("50000"))
        self.assertEqual(transaction.category, "daily_sales")

    def test_daily_close_does_not_double_book_paid_orders(self):
        order = self.make_past_order()
        Transaction.objects.create(
            type=Transaction.Type.INCOME,
            amount=order.total,
            category="order",
            description=f"Order #{order.number}",
            order=order,
        )
        call_command("daily_close", stdout=StringIO())
        self.assertEqual(DailyClosure.objects.count(), 1)
        self.assertEqual(Transaction.objects.count(), 1)

    def test_daily_close_api_closes_pending_days(self):
        self.make_past_order()
        self.login(self.admin)
        response = self.client.post("/api/finance/daily-close/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(Decimal(response.data["total"]), Decimal("50000"))
        self.assertEqual(DailyClosure.objects.count(), 1)


class LegacyImportHelperTests(BaseAPITest):
    def test_copy_legacy_file_finds_models_and_skips_wrong_types(self):
        import tempfile
        from pathlib import Path

        from core.management.commands.import_legacy import Command

        with tempfile.TemporaryDirectory() as base, tempfile.TemporaryDirectory() as out:
            (Path(base) / "models").mkdir()
            (Path(base) / "models" / "m_abc.glb").write_bytes(b"glTF")
            (Path(base) / "products").mkdir()
            (Path(base) / "products" / "p.jpg").write_bytes(b"jpg")

            model = Command.copy_legacy_file(base, "uploads/models/m_abc.glb", ("models", ""), out, 7, "models", suffix=".glb")
            self.assertEqual(model, "models/legacy-7-m_abc.glb")
            photo = Command.copy_legacy_file(base, "uploads/products/p.jpg", ("", "products"), out, 7, "products")
            self.assertEqual(photo, "products/legacy-7-p.jpg")
            self.assertEqual(Command.copy_legacy_file(base, "evil.exe", ("models",), out, 7, "models", suffix=".glb"), "")
            self.assertEqual(Command.copy_legacy_file(base, "", ("models",), out, 7, "models"), "")


class SalaryTests(BaseAPITest):
    def setUp(self):
        super().setUp()
        self.waiter.salary_type = "monthly"
        self.waiter.salary_amount = Decimal("3000000")
        self.waiter.save(update_fields=["salary_type", "salary_amount"])

    def pay(self, actor, **overrides):
        self.as_user(actor)
        payload = {
            "employee": self.waiter.id,
            "salary_kind": "monthly",
            "amount": "3000000",
            "occurred_on": timezone.localdate().isoformat(),
        }
        payload.update(overrides)
        return self.client.post("/api/reports/salaries/", payload, format="json")

    def test_manager_records_salary_payment_as_expense(self):
        response = self.pay(self.manager)
        self.assertEqual(response.status_code, 201, response.data)
        transaction = Transaction.objects.get(pk=response.data["id"])
        self.assertEqual(transaction.type, Transaction.Type.EXPENSE)
        self.assertEqual(transaction.category, "salary")
        self.assertEqual(transaction.employee_id, self.waiter.id)
        self.assertEqual(transaction.salary_kind, "monthly")
        self.assertEqual(transaction.amount, Decimal("3000000"))

    def test_salary_summary_lists_staff_and_totals(self):
        self.pay(self.admin, salary_kind="daily", amount="500000")
        self.as_user(self.admin)
        response = self.client.get("/api/reports/salaries/")
        self.assertEqual(response.status_code, 200)
        row = next(item for item in response.data["staff"] if item["id"] == self.waiter.id)
        self.assertEqual(Decimal(row["paid"]), Decimal("500000"))
        self.assertEqual(row["salary_type"], "monthly")
        self.assertEqual(Decimal(response.data["totals"]["by_kind"]["daily"]), Decimal("500000"))
        self.assertEqual(len(response.data["payments"]), 1)

    def test_salary_rejects_invalid_amount(self):
        response = self.pay(self.admin, amount="0")
        self.assertEqual(response.status_code, 400)

    def test_waiter_cannot_manage_salaries(self):
        self.as_user(self.waiter)
        self.assertEqual(self.client.get("/api/reports/salaries/").status_code, 403)
        self.assertEqual(self.pay(self.waiter).status_code, 403)

    def test_admin_deletes_salary_payment(self):
        payment_id = self.pay(self.admin).data["id"]
        self.as_user(self.admin)
        response = self.client.delete(f"/api/reports/salaries/{payment_id}/")
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Transaction.objects.filter(pk=payment_id).exists())

    def test_staff_update_stores_salary_rate(self):
        self.as_user(self.admin)
        response = self.client.patch(
            f"/api/staff/{self.cashier.id}/",
            {"salary_type": "weekly", "salary_amount": "1200000"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.cashier.refresh_from_db()
        self.assertEqual(self.cashier.salary_type, "weekly")
        self.assertEqual(self.cashier.salary_amount, Decimal("1200000"))
