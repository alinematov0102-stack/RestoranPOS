"""An invoice is only PAID after a verified webhook; manual grants are separate."""
import hashlib
import hmac
import json
from datetime import timedelta
from decimal import Decimal

from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from core.models import AuditLog, PlanInvoice, Restaurant, Role, Subscription, SubscriptionPlan, User
from core.tenancy import clear_current_restaurant
from core.tests.test_tenancy_security import TenantAPIClient

SECRET = "subscription-flow-secret"


class SubscriptionFlowTests(APITestCase):
    def setUp(self):
        cache.clear()
        from core.subscriptions import seed_plans

        seed_plans()
        self.plan = SubscriptionPlan.objects.filter(code="premium").first()
        self.restaurant = Restaurant.objects.create(name="Invoice Restoran")
        self.admin = User.objects.create_user(
            username="invoice_admin",
            password="Admin12345!",
            role=Role.ADMIN,
            full_name="Invoice Admin",
            restaurant=self.restaurant,
        )
        self.platform = User.objects.create_superuser(
            username="invoice_platform", password="Admin12345!", full_name="Platform"
        )
        self.platform.restaurant = None
        self.platform.save(update_fields=["restaurant"])

        from core.subscriptions import ensure_subscription

        ensure_subscription(self.restaurant)
        self.client = TenantAPIClient()
        self.client.restaurant = self.restaurant
        self.client.force_authenticate(self.admin)

    def tearDown(self):
        clear_current_restaurant()

    def test_self_service_renewal_creates_a_pending_invoice_only(self):
        subscription = Subscription.objects.get(restaurant=self.restaurant)
        before_end = subscription.current_period_end
        before_status = subscription.status

        response = self.client.post("/api/subscription/", {"plan": self.plan.id, "months": 1}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["invoice"]["status"], PlanInvoice.Status.PENDING)

        subscription.refresh_from_db()
        self.assertEqual(subscription.status, before_status)
        self.assertEqual(subscription.current_period_end, before_end)
        self.assertEqual(
            PlanInvoice.objects.filter(subscription=subscription, status=PlanInvoice.Status.PENDING).count(), 1
        )

    def test_webhook_activates_the_pending_invoice(self):
        self.client.post("/api/subscription/", {"plan": self.plan.id, "months": 1}, format="json")
        invoice = PlanInvoice.objects.filter(status=PlanInvoice.Status.PENDING).get()
        subscription = invoice.subscription

        def post(status, event_id):
            body = json.dumps({"event_id": event_id, "invoice_id": invoice.id, "status": status})
            signature = hmac.new(SECRET.encode(), body.encode(), hashlib.sha256).hexdigest()
            return self.client.post(
                "/api/public/payments/webhook/",
                data=body,
                content_type="application/json",
                HTTP_X_WEBHOOK_SIGNATURE=signature,
            )

        with override_settings(PAYMENT_WEBHOOK_SECRET=SECRET):
            response = post("paid", "evt-sub-1")
        self.assertEqual(response.status_code, 200, response.data)

        invoice.refresh_from_db()
        subscription.refresh_from_db()
        self.assertEqual(invoice.status, PlanInvoice.Status.PAID)
        self.assertEqual(subscription.status, Subscription.Status.ACTIVE)
        self.assertEqual(subscription.current_period_end, invoice.period_end)

    def test_failed_webhook_leaves_the_subscription_untouched(self):
        self.client.post("/api/subscription/", {"plan": self.plan.id, "months": 1}, format="json")
        invoice = PlanInvoice.objects.filter(status=PlanInvoice.Status.PENDING).get()
        subscription = invoice.subscription
        before_end = subscription.current_period_end

        body = json.dumps({"event_id": "evt-sub-fail", "invoice_id": invoice.id, "status": "failed"})
        signature = hmac.new(SECRET.encode(), body.encode(), hashlib.sha256).hexdigest()
        with override_settings(PAYMENT_WEBHOOK_SECRET=SECRET):
            response = self.client.post(
                "/api/public/payments/webhook/",
                data=body,
                content_type="application/json",
                HTTP_X_WEBHOOK_SIGNATURE=signature,
            )
        self.assertEqual(response.status_code, 200, response.data)

        invoice.refresh_from_db()
        subscription.refresh_from_db()
        self.assertEqual(invoice.status, PlanInvoice.Status.FAILED)
        self.assertEqual(subscription.current_period_end, before_end)
        self.assertNotEqual(subscription.status, Subscription.Status.ACTIVE)

    def test_manual_platform_grant_extends_without_a_paid_invoice(self):
        subscription = Subscription.objects.get(restaurant=self.restaurant)
        before_end = subscription.current_period_end
        before_invoices = PlanInvoice.objects.count()

        platform = APIClient()
        platform.force_authenticate(self.platform)
        response = platform.post(
            f"/api/tenants/{self.restaurant.id}/renew/",
            {"plan": self.plan.id, "months": 2, "mode": "extend"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertIsNone(response.data["invoice"])

        subscription.refresh_from_db()
        self.assertGreater(subscription.current_period_end, before_end)
        self.assertEqual(subscription.status, Subscription.Status.ACTIVE)
        self.assertEqual(PlanInvoice.objects.count(), before_invoices)
        self.assertTrue(AuditLog.objects.filter(action="tenant.renewed_manual").exists())


class ManualInvoiceAmountTests(APITestCase):
    """The invoice amount always comes from the plan, never the client."""

    def test_amount_matches_plan_price(self):
        from core.subscriptions import change_plan, ensure_subscription

        from core.subscriptions import seed_plans

        seed_plans()
        restaurant = Restaurant.objects.create(name="Amount Restoran")
        subscription = ensure_subscription(restaurant)
        plan = SubscriptionPlan.objects.filter(code="premium").first()
        _, invoice = change_plan(subscription, plan, months=3)
        self.assertEqual(invoice.status, PlanInvoice.Status.PENDING)
        self.assertEqual(invoice.amount, (plan.price_monthly * 3).quantize(Decimal("0.01")))
        self.assertEqual(invoice.period_end, invoice.period_start + timedelta(days=90))
        self.assertGreaterEqual(invoice.period_start, timezone.localdate())
