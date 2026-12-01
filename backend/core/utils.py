"""Small shared helpers: audit trail, cache keys, localized labels."""
import logging
from decimal import Decimal

from django.core.cache import cache
from django.utils import timezone

logger = logging.getLogger("core")

LOCALIZED_LABELS = {
    "uz": {
        "order": "Buyurtma",
        "table": "Stol",
        "total": "Jami",
        "paid": "To‘langan",
        "cash": "Naqd",
        "card": "Karta",
        "cashier": "Kassir",
        "waiter": "Afitsant",
        "date": "Sana",
        "address": "Manzil",
        "phone": "Telefon",
        "receipt": "Chek",
        "thank_you": "Rahmat!",
        "dine_in": "Zalda",
        "takeaway": "Olib ketish",
        "delivery": "Yetkazib berish",
        "tax": "QQS",
        "service": "Xizmat haqi",
    },
    "ru": {
        "order": "Заказ",
        "table": "Стол",
        "total": "Итого",
        "paid": "Оплачено",
        "cash": "Наличные",
        "card": "Карта",
        "cashier": "Кассир",
        "waiter": "Официант",
        "date": "Дата",
        "address": "Адрес",
        "phone": "Телефон",
        "receipt": "Чек",
        "thank_you": "Спасибо!",
        "dine_in": "В зале",
        "takeaway": "С собой",
        "delivery": "Доставка",
        "tax": "НДС",
        "service": "Сервис",
    },
    "en": {
        "order": "Order",
        "table": "Table",
        "total": "Total",
        "paid": "Paid",
        "cash": "Cash",
        "card": "Card",
        "cashier": "Cashier",
        "waiter": "Waiter",
        "date": "Date",
        "address": "Address",
        "phone": "Phone",
        "receipt": "Receipt",
        "thank_you": "Thank you!",
        "dine_in": "Dine in",
        "takeaway": "Takeaway",
        "delivery": "Delivery",
        "tax": "VAT",
        "service": "Service fee",
    },
}


def labels_for(lang):
    return LOCALIZED_LABELS.get(lang, LOCALIZED_LABELS["en"])


def money(value):
    return Decimal(str(value or 0)).quantize(Decimal("0.01"))


def get_client_ip(request):
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def audit(user, action, entity="", entity_id="", data=None, request=None):
    from .models import AuditLog
    from .tenancy import current_restaurant_id, get_current_restaurant

    try:
        restaurant = get_current_restaurant() or getattr(user, "restaurant", None)
        AuditLog.objects.create(
            restaurant=restaurant,
            actor=user if getattr(user, "is_authenticated", False) else None,
            action=action,
            entity=entity,
            entity_id=str(entity_id or ""),
            data=data or {},
            ip=get_client_ip(request) if request else None,
        )
    except Exception:  # auditing must never break the operation
        logger.exception("Failed to write audit log for %s", action)


def cache_key(*parts):
    return "restoran3d:" + ":".join(str(part) for part in parts)


def bump_cache(*prefixes):
    """Invalidate list caches; LocMemCache has no pattern delete, so epochs are used."""
    today = timezone.localdate().isoformat()
    for prefix in prefixes:
        try:
            cache.set(cache_key(prefix, "epoch", today), timezone.now().timestamp(), timeout=86400)
        except Exception:
            logger.exception("Cache invalidation failed for %s", prefix)
