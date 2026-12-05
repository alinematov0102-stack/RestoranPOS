"""Regression tests for full backups, public tenancy and subscription writes."""
import tempfile
from datetime import timedelta
from pathlib import Path

from cryptography.fernet import Fernet
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from core.models import (
    Category,
    Product,
    Reservation,
    Restaurant,
    Role,
    Subscription,
    SubscriptionPlan,
    User,
)
from core.tenancy import clear_current_restaurant, set_current_restaurant, unscoped_access
from core.tests.test_tenancy_security import TenantAPIClient

from decimal import Decimal


def make_subscription(restaurant, status=Subscription.Status.ACTIVE, days=30, suffix="1"):
    plan = SubscriptionPlan.objects.filter(code="standard").first()
    return Subscription.objects.update_or_create(
        restaurant=restaurant,
        defaults={
            "plan": plan,
            "status": status,
            "license_key": f"R3D-HARD-{restaurant.pk}-{suffix}",
            "period_start": timezone.localdate(),
            "current_period_end": timezone.localdate() + timedelta(days=days),
        },
    )[0]


class PlatformBackupTests(APITestCase):
    """A database-wide backup is a platform-owner operation only."""

    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="restoran-platform-backup-"))
        self.restaurant = Restaurant.objects.create(name="Backup Tenant")
        make_subscription(self.restaurant)
        self.admin = User.objects.create_user(
            username="backup_tenant_admin", password="Admin12345!", role=Role.ADMIN,
            restaurant=self.restaurant,
        )
        self.owner = User.objects.create_user(
            username="backup_platform_owner", password="Admin12345!", role=Role.ADMIN,
            is_superuser=True,
        )
        self.client = TenantAPIClient()

    def tearDown(self):
        clear_current_restaurant()
        for path in self.directory.iterdir():
            path.unlink()
        self.directory.rmdir()

    def test_restaurant_admin_cannot_reach_the_full_backup(self):
        self.client.force_authenticate(user=self.admin)
        self.client.restaurant = self.restaurant
        set_current_restaurant(self.restaurant)
        self.assertEqual(self.client.get("/api/system/backups/").status_code, 403)
        created = self.client.post("/api/system/backups/", {}, format="json")
        self.assertEqual(created.status_code, 403)

    def test_platform_owner_can_create_and_download(self):
        key = Fernet.generate_key().decode()
        with override_settings(BACKUP_DIR=self.directory, BACKUP_ENCRYPTION_KEY=key):
            self.client.force_authenticate(user=self.owner)
            created = self.client.post("/api/system/backups/", {}, format="json")
            self.assertEqual(created.status_code, 201, created.data)
            name = created.data["name"]
            self.assertTrue(name.endswith(".json.enc"), name)
            download = self.client.get(f"/api/system/backups/{name}/")
            self.assertEqual(download.status_code, 200)
            self.assertTrue(b"".join(download.streaming_content).startswith(b"R3DENC1"))

    def test_backup_without_a_key_is_refused(self):
        with override_settings(BACKUP_DIR=self.directory, BACKUP_ENCRYPTION_KEY=""):
            self.client.force_authenticate(user=self.owner)
            response = self.client.post("/api/system/backups/", {}, format="json")
        self.assertEqual(response.status_code, 500)
        self.assertEqual(list(self.directory.iterdir()), [])


class PublicReservationTenantTests(APITestCase):
    """A public booking must name the restaurant it belongs to."""

    def setUp(self):
        self.alpha = Restaurant.objects.create(name="Booking Alpha")
        self.beta = Restaurant.objects.create(name="Booking Beta")
        make_subscription(self.alpha, suffix="alpha")
        make_subscription(self.beta, suffix="beta")
        self.client = TenantAPIClient()

    def payload(self, **extra):
        data = {
            "name": "Malika",
            "phone": "+998901112233",
            "date": (timezone.localdate() + timedelta(days=1)).isoformat(),
            "time": "18:30",
            "guests": 2,
        }
        data.update(extra)
        return data

    def test_slug_attaches_the_booking_to_the_right_restaurant(self):
        response = self.client.post(
            "/api/public/reservations/", self.payload(slug=self.beta.slug), format="json"
        )
        self.assertEqual(response.status_code, 201, response.data)
        with unscoped_access():
            reservation = Reservation.objects.get(pk=response.data["id"])
        self.assertEqual(reservation.restaurant_id, self.beta.pk)

    def test_slug_is_required_when_several_restaurants_exist(self):
        response = self.client.post("/api/public/reservations/", self.payload(), format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("slug", response.data)

    def test_unknown_slug_is_rejected(self):
        response = self.client.post(
            "/api/public/reservations/", self.payload(slug="missing-restaurant"), format="json"
        )
        self.assertEqual(response.status_code, 404)


class SubscriptionWriteTests(APITestCase):
    """A lapsed subscription stops writes but keeps reads available."""

    def setUp(self):
        self.restaurant = Restaurant.objects.create(name="Lapse Tenant")
        self.admin = User.objects.create_user(
            username="lapse_admin", password="Admin12345!", role=Role.ADMIN,
            restaurant=self.restaurant,
        )
        set_current_restaurant(self.restaurant)
        self.category = Category.objects.create(
            name_uz="Lapse taomlar", slug="lapse-dishes", restaurant=self.restaurant
        )
        self.product = Product.objects.create(
            category=self.category, name_uz="Lapse osh", price=Decimal("42000"),
            restaurant=self.restaurant,
        )
        self.client = TenantAPIClient()
        self.client.restaurant = self.restaurant
        self.client.force_authenticate(user=self.admin)

    def tearDown(self):
        clear_current_restaurant()

    def update_product(self):
        return self.client.patch(
            f"/api/products/{self.product.id}/", {"price": "43000"}, format="json"
        )

    def test_past_due_blocks_writes_but_keeps_reads(self):
        make_subscription(self.restaurant, status=Subscription.Status.PAST_DUE, days=5)
        self.assertEqual(self.update_product().status_code, 403)
        self.assertEqual(self.client.get("/api/orders/").status_code, 200)

    def test_ended_period_blocks_writes(self):
        make_subscription(self.restaurant, status=Subscription.Status.ACTIVE, days=-1, suffix="old")
        self.assertEqual(self.update_product().status_code, 403)

    def test_active_subscription_allows_writes(self):
        make_subscription(self.restaurant, status=Subscription.Status.ACTIVE, days=10, suffix="ok")
        self.assertEqual(self.update_product().status_code, 200)
