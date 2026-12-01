"""Bind the existing installation to its first restaurant (tenant)."""
from datetime import timedelta
from decimal import Decimal

from django.db import migrations
from django.utils import timezone

TENANT_MODELS = [
    "User",
    "Category",
    "Product",
    "Ingredient",
    "RestaurantTable",
    "Reservation",
    "Customer",
    "OrderSequence",
    "Order",
    "Transaction",
    "DailyClosure",
    "StockMovement",
    "AuditLog",
    "Notification",
]

PLANS = [
    ("basic", "Basic", "basic", "299000", 5, 60, 10, 1),
    ("standard", "Standard", "standard", "599000", 20, 300, 40, 2),
    ("premium", "Premium", "premium", "999000", 200, 5000, 200, 3),
]


def bootstrap(apps, schema_editor):
    Restaurant = apps.get_model("core", "Restaurant")
    RestaurantSettings = apps.get_model("core", "RestaurantSettings")
    SubscriptionPlan = apps.get_model("core", "SubscriptionPlan")
    Subscription = apps.get_model("core", "Subscription")

    settings_obj = RestaurantSettings.objects.order_by("pk").first()
    restaurant = Restaurant.objects.order_by("id").first()
    if restaurant is None:
        restaurant = Restaurant.objects.create(
            name=(getattr(settings_obj, "name", "") or "Restoran3D"),
            slug=(getattr(settings_obj, "public_slug", "") or "restoran3d"),
            owner_name="",
            phone=getattr(settings_obj, "phone", "") or "",
            email=getattr(settings_obj, "email", "") or "",
            address=getattr(settings_obj, "address", "") or "",
        )

    for name in TENANT_MODELS:
        model = apps.get_model("core", name)
        model._base_manager.filter(restaurant__isnull=True).update(restaurant=restaurant)

    if settings_obj is not None and settings_obj.restaurant_id is None:
        settings_obj.restaurant = restaurant
        settings_obj.name = settings_obj.name or restaurant.name
        settings_obj.public_slug = settings_obj.public_slug or restaurant.slug
        settings_obj.save(update_fields=["restaurant", "name", "public_slug"])

    for code, name, tier, price, staff, products, tables, order in PLANS:
        SubscriptionPlan.objects.get_or_create(
            code=code,
            defaults={
                "name": name,
                "tier": tier,
                "price_monthly": Decimal(price),
                "max_staff": staff,
                "max_products": products,
                "max_tables": tables,
                "sort_order": order,
                "modules": [],
                "features": [],
            },
        )

    if not Subscription.objects.filter(restaurant=restaurant).exists():
        plan = SubscriptionPlan.objects.filter(code="premium").first() or SubscriptionPlan.objects.first()
        if plan is not None:
            today = timezone.localdate()
            Subscription.objects.create(
                restaurant=restaurant,
                plan=plan,
                status="active",
                license_key="R3D-MIG-DEFAULT-0001",
                period_start=today,
                current_period_end=today + timedelta(days=365),
                note="Mavjud o'rnatish uchun bir yillik litsenziya",
            )


def unbind(apps, schema_editor):
    Restaurant = apps.get_model("core", "Restaurant")
    Restaurant.objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [("core", "0008_restaurant_alter_ordersequence_options_and_more")]

    operations = [migrations.RunPython(bootstrap, unbind)]
