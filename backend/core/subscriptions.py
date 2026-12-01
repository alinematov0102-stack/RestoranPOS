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


def seed_plans():
    """Create or refresh the three plans; safe to call on every deploy."""
    plans = []
    for row in DEFAULT_PLANS:
        plan, _ = SubscriptionPlan.objects.update_or_create(
            code=row["code"],
            defaults={key: value for key, value in row.items() if key != "code"},
        )
        plans.append(plan)
    return plans


def default_plan():
    seed_plans()
    return SubscriptionPlan.objects.filter(code="standard").first() or SubscriptionPlan.objects.first()


def new_license_key(plan=None):
    tier = (plan.tier if plan else "pro")[:3].upper()
    body = "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(20))
    return f"R3D-{tier}-{body[:5]}-{body[5:10]}-{body[10:15]}-{body[15:20]}"


def find_license(key):
    key = (key or "").strip().upper()
    if not key:
        return None
    return Subscription.objects.select_related("plan", "restaurant").filter(license_key=key).first()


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
        current_period_end=today + timedelta(days=TRIAL_DAYS),
        note="Sinov muddati",
    )


@transaction.atomic
def change_plan(subscription, plan, months=1, by=None, method="manual", reference=""):
    """Renew or upgrade a subscription and record the invoice."""
    months = max(1, min(int(months or 1), 36))
    today = timezone.localdate()
    start = today
    if subscription.current_period_end and subscription.current_period_end > today:
        start = subscription.current_period_end
    end = start + timedelta(days=30 * months)
    amount = (plan.price_monthly * months).quantize(Decimal("0.01"))
    subscription.plan = plan
    subscription.status = Subscription.Status.ACTIVE
    subscription.period_start = start
    subscription.current_period_end = end
    subscription.note = ""
    subscription.save(
        update_fields=["plan", "status", "period_start", "current_period_end", "note", "updated_at"]
    )
    invoice = PlanInvoice.objects.create(
        subscription=subscription,
        plan=plan,
        amount=amount,
        months=months,
        period_start=start,
        period_end=end,
        status=PlanInvoice.Status.PAID,
        method=method,
        reference=reference,
        created_by=by if getattr(by, "is_authenticated", False) else None,
    )
    return subscription, invoice


@transaction.atomic
def activate_license(key, restaurant, by=None):
    """Bind an issued licence key to a restaurant (or re-check an existing one)."""
    key = (key or "").strip().upper()
    subscription = Subscription.objects.select_related("plan", "restaurant").filter(license_key=key).first()
    if subscription is None:
        return None, "invalid"
    if subscription.restaurant_id not in (None, restaurant.pk):
        return None, "used"
    if subscription.restaurant_id is None:
        subscription.restaurant = restaurant
    today = timezone.localdate()
    if subscription.current_period_end is None or subscription.current_period_end < today:
        subscription.period_start = today
        subscription.current_period_end = today + timedelta(days=30)
    subscription.status = Subscription.Status.ACTIVE
    subscription.save(
        update_fields=["restaurant", "status", "period_start", "current_period_end", "updated_at"]
    )
    ensure_subscription_default(restaurant, subscription)
    return subscription, None


def ensure_subscription_default(restaurant, subscription):
    """Keep one subscription row per restaurant after licence binding."""
    existing = Subscription.objects.filter(restaurant=restaurant).exclude(pk=subscription.pk).first()
    if existing:
        existing.delete()
    return subscription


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
