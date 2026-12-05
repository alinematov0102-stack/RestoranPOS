"""Plans, licences and subscription lifecycle for each restaurant."""
import secrets
from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from .models import PlanInvoice, Restaurant, Subscription, SubscriptionPlan

# Module sets per plan tier. Every plan keeps the whole POS; higher tiers add
# analytics, finance, payroll and platform controls.
ALL_MODULES = [
    "dashboard",
    "pos",
    "orders",
    "products",
    "categories",
    "tables",
    "reservations",
    "staff",
    "kitchen",
    "customers",
    "inventory",
    "finance",
    "reports",
    "backup",
    "settings",
    "audit",
    "hr",
    "help",
]

BASIC_MODULES = [
    "dashboard",
    "pos",
    "orders",
    "products",
    "categories",
    "tables",
    "kitchen",
    "customers",
    "help",
]

STANDARD_MODULES = [
    "dashboard",
    "pos",
    "orders",
    "products",
    "categories",
    "tables",
    "reservations",
    "staff",
    "kitchen",
    "customers",
    "inventory",
    "finance",
    "reports",
    "hr",
    "settings",
    "help",
]

PREMIUM_MODULES = ALL_MODULES

DEFAULT_PLANS = [
    {
        "code": "basic",
        "name": "Basic",
        "tier": SubscriptionPlan.Tier.BASIC,
        "price_monthly": Decimal("299000"),
        "trial_days": 20,
        "max_staff": 5,
        "max_products": 60,
        "max_tables": 10,
        "modules": BASIC_MODULES,
        "features": [
            "POS, buyurtmalar va oshxona",
            "Menyu, kategoriyalar, stollar",
            "Mijozlar bazasi",
            "1 restoran, 5 xodim",
        ],
        "sort_order": 1,
    },
    {
        "code": "standard",
        "name": "Standard",
        "tier": SubscriptionPlan.Tier.STANDARD,
        "price_monthly": Decimal("599000"),
        "trial_days": 14,
        "max_staff": 20,
        "max_products": 300,
        "max_tables": 40,
        "modules": STANDARD_MODULES,
        "features": [
            "Basic tarifidagi hamma narsa",
            "Moliya, hisobotlar va ombor",
            "HR: davomat, smena va oylik",
            "Bronlar va sozlamalar",
        ],
        "sort_order": 2,
    },
    {
        "code": "premium",
        "name": "Premium",
        "tier": SubscriptionPlan.Tier.PREMIUM,
        "price_monthly": Decimal("999000"),
        "trial_days": 10,
        "max_staff": 200,
        "max_products": 5000,
        "max_tables": 200,
        "modules": PREMIUM_MODULES,
        "features": [
            "Standard tarifidagi hamma narsa",
            "Audit jurnali va zaxira nusxalar",
            "Ko‘p filialli boshqaruv (multi-tenant)",
            "Ustuvor qo‘llab-quvvatlash",
        ],
        "sort_order": 3,
    },
]

TRIAL_DAYS = 14

# Platform owner may edit these two values; seed_plans must not overwrite them.
PLAN_EDITABLE_FIELDS = ("price_monthly", "trial_days")
PLAN_SEED_FIELDS = (
    "name",
    "tier",
    "max_staff",
    "max_products",
    "max_tables",
    "modules",
    "features",
    "sort_order",
)


def seed_plans():
    """Create plans and refresh their limits without overwriting prices."""
    plans = []
    for row in DEFAULT_PLANS:
        plan, created = SubscriptionPlan.objects.get_or_create(code=row["code"], defaults=row)
        if not created:
            for key in PLAN_SEED_FIELDS:
                setattr(plan, key, row[key])
            plan.save(update_fields=list(PLAN_SEED_FIELDS))
        plans.append(plan)
    return plans


def default_plan():
    seed_plans()
    return SubscriptionPlan.objects.filter(code="standard").first() or SubscriptionPlan.objects.first()


def new_license_key(plan=None):
    tier = (plan.tier if plan else "pro")[:3].upper()
    body = "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(20))
    return f"R3D-{tier}-{body[:5]}-{body[5:10]}-{body[10:15]}-{body[15:20]}"


def plan_trial_days(plan):
    """Free days for a plan; older rows without the field get the default."""
    return max(1, int(getattr(plan, "trial_days", 0) or TRIAL_DAYS))


def find_license(key):
    key = (key or "").strip().upper()
    if not key:
        return None
    return Subscription.objects.select_related("plan", "restaurant").filter(license_key=key).first()


def accepting_public(restaurant):
    """Whether guests may still place orders or bookings.

    A lapsed, cancelled or expired subscription stops new public activity; the
    staff keep read access so they can see why the site is closed.
    """
    if restaurant is None:
        return False
    subscription = Subscription.objects.filter(restaurant=restaurant).first()
    if subscription is None:
        return True
    return subscription.is_current


def ensure_subscription(restaurant, plan=None):
    """Every restaurant gets a trial subscription the first time it is needed."""
    subscription = Subscription.objects.filter(restaurant=restaurant).select_related("plan").first()
    if subscription:
        return subscription
    plan = plan or default_plan()
    if plan is None:
        return None
    today = timezone.localdate()
    return Subscription.objects.create(
        restaurant=restaurant,
        plan=plan,
        status=Subscription.Status.TRIAL,
        license_key=new_license_key(plan),
        period_start=today,
        current_period_end=today + timedelta(days=plan_trial_days(plan)),
        note="Sinov muddati",
    )


@transaction.atomic
def change_plan(subscription, plan, months=1, by=None, method="manual", reference="", mode="extend"):
    """Renew or upgrade a subscription and record the invoice.

    ``mode="extend"`` adds months after the current end and records a payment;
    ``mode="set"`` replaces the period from today (for example two months were
    activated by mistake and must become one) without booking a fake payment.
    """
    months = max(1, min(int(months or 1), 36))
    today = timezone.localdate()
    if mode == "set":
        subscription.plan = plan
        subscription.status = Subscription.Status.ACTIVE
        subscription.period_start = today
        subscription.current_period_end = today + timedelta(days=30 * months)
        subscription.note = ""
        subscription.save(
            update_fields=["plan", "status", "period_start", "current_period_end", "note", "updated_at"]
        )
        return subscription, None
    start = today
    if subscription.current_period_end and subscription.current_period_end > today:
        start = subscription.current_period_end
    end = start + timedelta(days=30 * months)
    amount = (plan.price_monthly * months).quantize(Decimal("0.01"))
    # A renewal only creates an invoice. The subscription is extended by the
    # verified payment webhook, never by this request on its own.
    invoice = PlanInvoice.objects.create(
        subscription=subscription,
        plan=plan,
        amount=amount,
        months=months,
        period_start=start,
        period_end=end,
        status=PlanInvoice.Status.PENDING,
        method=method,
        reference=reference,
        created_by=by if getattr(by, "is_authenticated", False) else None,
    )
    return subscription, invoice


@transaction.atomic
def manual_extend(subscription, plan, months=1, by=None, note=""):
    """Platform grant: extend a period without a payment.

    No invoice is marked PAID here; the manual grant is recorded in the audit
    log by the caller, so a payment record only ever comes from a webhook.
    """
    months = max(1, min(int(months or 1), 36))
    today = timezone.localdate()
    start = today
    if subscription.current_period_end and subscription.current_period_end > today:
        start = subscription.current_period_end
    subscription.plan = plan
    subscription.status = Subscription.Status.ACTIVE
    subscription.period_start = start
    subscription.current_period_end = start + timedelta(days=30 * months)
    subscription.note = (note or "")[:255]
    subscription.save(
        update_fields=["plan", "status", "period_start", "current_period_end", "note", "updated_at"]
    )
    return subscription


def _start_trial(subscription, plan, today, note="Sinov muddati"):
    """Reset a subscription onto a fresh trial with its own licence key."""
    subscription.plan = plan
    subscription.status = Subscription.Status.TRIAL
    subscription.license_key = new_license_key(plan)
    subscription.period_start = today
    subscription.current_period_end = today + timedelta(days=plan_trial_days(plan))
    subscription.note = note[:255]
    subscription.save(
        update_fields=[
            "plan",
            "status",
            "license_key",
            "period_start",
            "current_period_end",
            "note",
            "updated_at",
        ]
    )
    return subscription


@transaction.atomic
def activate_license(key, restaurant, allow_transfer=False):
    """Bind a licence key to a restaurant.

    A key belongs to one restaurant at a time. Moving it to a different
    restaurant transfers the remaining period and is a platform-only operation
    (``allow_transfer``); the previous restaurant keeps its invoices and falls
    back to a trial with a fresh key. Returns
    ``(subscription, error, previous_restaurant_name)``.
    """
    key = (key or "").strip().upper()
    source = find_license(key)
    if source is None:
        return None, "invalid", None
    moving = source.restaurant_id != restaurant.pk
    if moving and not allow_transfer:
        return None, "used", None

    today = timezone.localdate()
    plan = source.plan
    end = max(source.current_period_end or today, today + timedelta(days=30))
    target = Subscription.objects.filter(restaurant=restaurant).first()
    if target is not None and target.current_period_end and target.current_period_end > end:
        end = target.current_period_end

    previous = None
    if moving:
        previous = source.restaurant.name
        _start_trial(source, default_plan() or plan, today, f"Litsenziya {restaurant.name} restoraniga o‘tkazildi")

    if target is None:
        return Subscription.objects.create(
            restaurant=restaurant,
            plan=plan,
            status=Subscription.Status.ACTIVE,
            license_key=key,
            period_start=today,
            current_period_end=end,
        ), None, previous

    target.plan = plan
    target.status = Subscription.Status.ACTIVE
    target.license_key = key
    target.current_period_end = end
    target.note = ""
    target.save(
        update_fields=["plan", "status", "license_key", "current_period_end", "note", "updated_at"]
    )
    return target, None, previous


def plan_limit(restaurant, field):
    subscription = Subscription.objects.filter(restaurant=restaurant).select_related("plan").first()
    if subscription is None or subscription.plan is None:
        return None
    return getattr(subscription.plan, field, None)


def within_plan_limit(restaurant, field, current_count):
    limit = plan_limit(restaurant, field)
    if limit is None:
        return True
    return current_count < limit


def plan_snapshot(restaurant):
    subscription = Subscription.objects.filter(restaurant=restaurant).select_related("plan").first()
    if subscription is None:
        return None
    data = subscription.as_payload
    data["plan"] = subscription.plan.as_payload
    data["usage"] = {
        "staff": restaurant_user_count(restaurant),
        "products": restaurant_product_count(restaurant),
        "tables": restaurant_table_count(restaurant),
    }
    return data


def restaurant_user_count(restaurant):
    from .models import User

    return User.objects.filter(restaurant=restaurant).count()


def restaurant_product_count(restaurant):
    from .models import Product

    return Product.objects.filter(restaurant=restaurant, is_active=True).count()


def restaurant_table_count(restaurant):
    from .models import RestaurantTable

    return RestaurantTable.objects.filter(restaurant=restaurant).count()
