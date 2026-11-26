"""Cache invalidation so catalog edits show up immediately."""
from django.core.cache import cache
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import Category, Product, RestaurantSettings, RestaurantTable


def _bump(name):
    try:
        cache.set(f"restoran3d:{name}:version", cache.get(f"restoran3d:{name}:version", 0) + 1, timeout=None)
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
