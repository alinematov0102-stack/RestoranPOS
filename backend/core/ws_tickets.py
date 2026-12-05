"""Short-lived, single-use WebSocket tickets.

A client asks for a ticket with an authenticated ``POST /api/auth/ws-ticket/``
and then opens ``/ws/orders/?ticket=<ticket>``. The ticket lives 30 seconds, can
be used once, and only its SHA-256 digest is stored, so a JWT no longer appears
in a WebSocket URL.
"""
import hashlib
import secrets
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from .models import WebSocketTicket

TICKET_TTL_SECONDS = 30


def _digest(raw):
    return hashlib.sha256((raw or "").encode("utf-8")).hexdigest()


def issue_ticket(user):
    """Create a ticket for ``user`` and return the opaque value (shown once)."""
    raw = secrets.token_urlsafe(32)
    now = timezone.now()
    WebSocketTicket.objects.create(
        digest=_digest(raw),
        user=user,
        expires_at=now + timedelta(seconds=TICKET_TTL_SECONDS),
    )
    # Tickets are worthless after a few minutes; keep the table from growing.
    WebSocketTicket.objects.filter(created_at__lt=now - timedelta(minutes=10)).delete()
    return raw


def consume_ticket(raw):
    """Return the ticket's user once, or ``None`` when invalid/used/expired.

    The claim is a single conditional UPDATE, so two simultaneous handshakes
    with the same ticket cannot both succeed.
    """
    if not raw:
        return None
    digest = _digest(raw)
    now = timezone.now()
    with transaction.atomic():
        claimed = WebSocketTicket.objects.filter(
            digest=digest, used_at__isnull=True, expires_at__gt=now
        ).update(used_at=now)
        if not claimed:
            return None
        ticket = WebSocketTicket.objects.select_related("user").filter(digest=digest).first()
    user = ticket.user if ticket else None
    if user is None or not user.is_active:
        return None
    return user
