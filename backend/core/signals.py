"""Cache invalidation so catalog edits show up immediately."""
from django.core.cache import cache
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import Category, Product, RestaurantSettings, RestaurantTable


def _bump(name):
    from .tenancy import get_current_restaurant

    restaurant = get_current_restaurant()
    tenant = restaurant.pk if restaurant else 0
    try:
        key = f"restoran3d:{tenant}:{name}:version"
        cache.set(key, cache.get(key, 0) + 1, timeout=None)
    except Exception:  # pragma: no cover - cache backend hiccup must not break writes
        pass


@receiver(post_save, sender=Product)
@receiver(post_delete, sender=Product)
def product_changed(sender, **kwargs):
    _bump("menu")


@receiver(post_save, sender=Category)
@receiver(post_delete, sender=Category)
def category_changed(sender, **kwargs):
    _bump("menu")


@receiver(post_save, sender=RestaurantTable)
@receiver(post_delete, sender=RestaurantTable)
def table_changed(sender, **kwargs):
    _bump("tables")


@receiver(post_save, sender=RestaurantSettings)
def settings_changed(sender, **kwargs):
    _bump("settings")
    _bump("menu")
