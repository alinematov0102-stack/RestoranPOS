from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import Count, Sum
from django.utils import timezone

from .models import DailyClosure, Order, Transaction


def close_day(day, user=None, force=False):
    """Freeze one day's non-cancelled sales. Returns (closure, created) or (None, False)."""
    today = timezone.localdate()
    if day > today or (day == today and not force):
        raise ValueError("Only past days can be closed.")
    existing = DailyClosure.objects.filter(closing_date=day).first()
    if existing:
        return existing, False
    orders = Order.objects.filter(created_at__date=day).exclude(status=Order.Status.CANCELLED)
    totals = orders.aggregate(amount=Sum("total"), count=Count("id"))
    amount = totals["amount"] or Decimal("0")
    count = totals["count"] or 0
    if not count:
        return None, False
    # New payments already create an income transaction. Only book orders that
    # have none yet (legacy imports, unpaid day-close sales), so closing is safe.
    unbooked = orders.exclude(transactions__type=Transaction.Type.INCOME)
    booked_amount = unbooked.aggregate(total=Sum("total"))["total"] or Decimal("0")
    with transaction.atomic():
        # The unique closing_date makes concurrent close attempts safe.
        try:
            with transaction.atomic():
                closure = DailyClosure.objects.create(
                    closing_date=day,
                    amount=amount,
                    orders_count=count,
                    created_by=user if getattr(user, "is_authenticated", False) else None,
                )
                if booked_amount > 0:
                    Transaction.objects.create(
                        type=Transaction.Type.INCOME,
                        amount=booked_amount,
                        category="daily_sales",
                        description=f"Kunlik savdo - {day}",
                        occurred_on=day,
                        created_by=user if getattr(user, "is_authenticated", False) else None,
                    )
        except IntegrityError:
            return DailyClosure.objects.get(closing_date=day), False
    return closure, True


def close_pending_days(user=None, until=None):
    """Close every past day with sales that does not have a snapshot yet."""
    until = until or timezone.localdate()
    days = (
        Order.objects.exclude(status=Order.Status.CANCELLED)
        .filter(created_at__date__lt=until)
        .values_list("created_at__date", flat=True)
        .distinct()
        .order_by("created_at__date")
    )
    closed = []
    for day in days:
        closure, created = close_day(day, user=user)
        if created:
            closed.append(closure)
    return closed


def pending_days(until=None):
    until = until or timezone.localdate()
    closed = set(DailyClosure.objects.values_list("closing_date", flat=True))
    return [
        day
        for day in (
            Order.objects.exclude(status=Order.Status.CANCELLED)
            .filter(created_at__date__lt=until)
            .values_list("created_at__date", flat=True)
            .distinct()
            .order_by("created_at__date")
        )
        if day not in closed
    ]
