"""Tests for production hardening: health, encrypted backup/restore, webhook."""
import hashlib
import hmac
import json
import tempfile
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from cryptography.fernet import Fernet
from django.core.cache import cache
from django.core.management import call_command
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from core.backup import MAGIC, read_backup
from core.models import (
    Category,
    PaymentEvent,
    PlanInvoice,
    Restaurant,
    Role,
    Subscription,
    SubscriptionPlan,
    User,
)
from core.tests.test_tenancy_security import TenantAPIClient


class HealthTests(APITestCase):
    def setUp(self):
        cache.clear()

    def test_health_reports_database_and_cache(self):
        response = self.client.get("/api/health/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "ok")
        self.assertEqual(response.data["database"], "ok")
        self.assertEqual(response.data["cache"], "ok")


class EncryptedBackupTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.directory = Path(tempfile.mkdtemp(prefix="restoran-backup-"))
        self.key = Fernet.generate_key().decode()
        self.admin = User.objects.create_user(
            username="backup_admin", password="Admin12345!", role=Role.ADMIN, is_superuser=True
        )
        self.client = TenantAPIClient()
        self.client.force_authenticate(self.admin)

    def test_backup_is_encrypted_and_readable_with_the_key(self):
        with override_settings(BACKUP_DIR=self.directory, BACKUP_ENCRYPTION_KEY=self.key):
            created = self.client.post("/api/system/backups/")
            self.assertEqual(created.status_code, 201, created.data)
            name = created.data["name"]
            self.assertTrue(name.endswith(".json.enc"), name)

            raw = (self.directory / name).read_bytes()
            self.assertTrue(raw.startswith(MAGIC))
            self.assertNotIn(b"username", raw)

            listing = self.client.get("/api/system/backups/")
            self.assertEqual(listing.status_code, 200, listing.data)
            self.assertEqual(listing.data["count"], 1)

            decoded = json.loads(read_backup(self.directory / name))
            self.assertTrue(any(item["model"] == "core.user" for item in decoded))

    def test_encrypted_backup_needs_the_key_to_be_read(self):
        with override_settings(BACKUP_DIR=self.directory, BACKUP_ENCRYPTION_KEY=self.key):
            created = self.client.post("/api/system/backups/")
            self.assertEqual(created.status_code, 201, created.data)
            path = self.directory / created.data["name"]
        with override_settings(BACKUP_ENCRYPTION_KEY=""):
            with self.assertRaises(ValueError):
                read_backup(path)


class BackupRestoreTests(TransactionTestCase):
    def test_encrypted_backup_round_trips_into_the_database(self):
        directory = Path(tempfile.mkdtemp(prefix="restoran-restore-"))
        key = Fernet.generate_key().decode()
        with override_settings(BACKUP_DIR=directory, BACKUP_ENCRYPTION_KEY=key):
            Category.objects.create(name_uz="Tiklanadigan", slug="restore-me")
            call_command("auto_backup")
            files = list(directory.glob("backup-*.json.enc"))
            self.assertEqual(len(files), 1)

            Category.objects.all().delete()
            call_command("restore_backup", files[0].name, "--confirm")
            self.assertTrue(Category.objects.filter(slug="restore-me").exists())


class PaymentWebhookTests(APITestCase):
    secret = "test-webhook-secret"

    def setUp(self):
        cache.clear()
        self.plan = SubscriptionPlan.objects.filter(code="premium").first()
        self.assertIsNotNone(self.plan)
        self.restaurant = Restaurant.objects.create(name="Webhook Restoran")
        today = timezone.localdate()
        self.subscription = Subscription.objects.create(
            restaurant=self.restaurant,
            plan=self.plan,
            status=Subscription.Status.TRIAL,
            license_key="R3D-WEBHOOK-1",
            period_start=today,
            current_period_end=today + timedelta(days=5),
        )
        self.invoice = PlanInvoice.objects.create(
            subscription=self.subscription,
            plan=self.plan,
            amount=Decimal("99000"),
            months=1,
            period_start=today,
            period_end=today + timedelta(days=30),
        )

    def signed(self, payload):
        body = json.dumps(payload)
        signature = hmac.new(self.secret.encode(), body.encode(), hashlib.sha256).hexdigest()
        return body, signature

    def post_event(self, body, signature=""):
        return self.client.post(
            "/api/public/payments/webhook/",
            data=body,
            content_type="application/json",
            HTTP_X_WEBHOOK_SIGNATURE=signature,
        )

    def test_disabled_without_a_secret(self):
        body, signature = self.signed(
            {"event_id": "evt-1", "invoice_id": self.invoice.id, "status": "paid"}
        )
        self.assertEqual(self.post_event(body, signature).status_code, 503)

    def test_rejects_an_invalid_signature(self):
        body, _ = self.signed({"event_id": "evt-1", "invoice_id": self.invoice.id, "status": "paid"})
        with override_settings(PAYMENT_WEBHOOK_SECRET=self.secret):
            response = self.post_event(body, "deadbeef")
        self.assertEqual(response.status_code, 403)
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.status, PlanInvoice.Status.PENDING)

    def test_paid_event_is_applied_once(self):
        body, signature = self.signed(
            {"event_id": "evt-42", "invoice_id": self.invoice.id, "status": "paid"}
        )
        with override_settings(PAYMENT_WEBHOOK_SECRET=self.secret):
            first = self.post_event(body, signature)
            duplicate = self.post_event(body, signature)
        self.assertEqual(first.status_code, 200, first.data)
        self.assertEqual(duplicate.status_code, 200)
        self.assertEqual(duplicate.data["detail"], "duplicate")

        self.invoice.refresh_from_db()
        self.subscription.refresh_from_db()
        self.assertEqual(self.invoice.status, PlanInvoice.Status.PAID)
        self.assertEqual(self.subscription.status, Subscription.Status.ACTIVE)
        self.assertGreater(self.subscription.current_period_end, timezone.localdate())
        self.assertEqual(PaymentEvent.objects.filter(event_id="evt-42").count(), 1)

    def test_failed_event_keeps_the_invoice_unpaid(self):
        body, signature = self.signed(
            {"event_id": "evt-43", "invoice_id": self.invoice.id, "status": "failed"}
        )
        with override_settings(PAYMENT_WEBHOOK_SECRET=self.secret):
            response = self.post_event(body, signature)
        self.assertEqual(response.status_code, 200, response.data)
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.status, PlanInvoice.Status.FAILED)
        self.assertNotEqual(self.invoice.status, PlanInvoice.Status.PAID)
