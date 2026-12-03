"""Provider-agnostic subscription payment webhook.

The endpoint stays disabled unless ``PAYMENT_WEBHOOK_SECRET`` is configured and
accepts a delivery only with a valid ``X-Webhook-Signature`` (hex HMAC-SHA256 of
the raw body). A delivery is processed at most once: ``PaymentEvent.event_id``
is unique, so provider retries cannot mark an invoice twice. Nothing is marked
paid without a verified signature and an existing invoice.
"""
import hashlib
import hmac
import json
import logging

from django.conf import settings
from django.db import transaction
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import PaymentEvent, PlanInvoice, Subscription

logger = logging.getLogger("core")


class PaymentWebhookView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "public_write"

    def post(self, request):
        secret = getattr(settings, "PAYMENT_WEBHOOK_SECRET", "")
        if not secret:
            return Response({"detail": "Payment webhook is not configured."}, status=503)

        signature = (request.headers.get("X-Webhook-Signature") or "").strip().lower()
        expected = hmac.new(secret.encode("utf-8"), request.body, hashlib.sha256).hexdigest()
        if not signature or not hmac.compare_digest(expected, signature):
            return Response({"detail": "Invalid signature."}, status=403)

        try:
            payload = json.loads(request.body or b"{}")
        except ValueError:
            return Response({"detail": "Invalid JSON."}, status=400)
        if not isinstance(payload, dict):
            return Response({"detail": "Invalid payload."}, status=400)

        event_id = str(payload.get("event_id") or "").strip()
        if not event_id or len(event_id) > 120:
            return Response({"detail": "event_id is required."}, status=400)
        status = str(payload.get("status") or "").strip().lower()
        if status not in ("paid", "failed"):
            return Response({"detail": "status must be paid or failed."}, status=400)

        invoice = (
            PlanInvoice.objects.select_related("subscription")
            .filter(pk=payload.get("invoice_id"))
            .first()
        )
        if invoice is None:
            return Response({"detail": "Unknown invoice."}, status=404)

        with transaction.atomic():
            event, created = PaymentEvent.objects.get_or_create(
                event_id=event_id, defaults={"kind": status, "invoice": invoice}
            )
            if not created:
                return Response({"detail": "duplicate", "event_id": event_id}, status=200)
            if invoice.status == PlanInvoice.Status.PAID:
                return Response({"detail": "already paid", "invoice": invoice.pk}, status=200)

            if status == "paid":
                invoice.status = PlanInvoice.Status.PAID
                invoice.method = str(payload.get("method") or "webhook")[:30]
                invoice.reference = event_id[:120]
                invoice.save(update_fields=["status", "method", "reference"])

                subscription = invoice.subscription
                subscription.status = Subscription.Status.ACTIVE
                subscription.period_start = invoice.period_start
                if invoice.period_end > subscription.current_period_end:
                    subscription.current_period_end = invoice.period_end
                subscription.save(
                    update_fields=["status", "period_start", "current_period_end", "updated_at"]
                )
            else:
                invoice.status = PlanInvoice.Status.FAILED
                invoice.save(update_fields=["status"])

        logger.info("payment webhook %s -> invoice %s %s", event_id, invoice.pk, invoice.status)
        return Response({"detail": "ok", "invoice": invoice.pk, "status": invoice.status})
