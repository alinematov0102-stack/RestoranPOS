"""Per-restaurant (tenant) scoping.

One deployment serves many restaurants. The active restaurant lives in a
thread-local that is set by DRF authentication (staff requests) or resolved
from the public menu slug; every tenant model's default manager filters by it.

Management commands and migrations run without a tenant, so their querysets
stay unfiltered and can see every restaurant.
"""
import threading

from django.db import models

_state = threading.local()


def set_current_restaurant(restaurant):
    _state.restaurant = restaurant


def get_current_restaurant():
    return getattr(_state, "restaurant", None)


def clear_current_restaurant():
    set_current_restaurant(None)


def get_default_restaurant():
    """First restaurant, used to stamp rows created outside a request."""
    from django.apps import apps

    try:
        Restaurant = apps.get_model("core", "Restaurant")
        return Restaurant.objects.order_by("id").first()
    except Exception:
        # Model checks and migrations run before the table exists.
        return None


def current_restaurant_id():
    restaurant = get_current_restaurant() or get_default_restaurant()
    return restaurant.pk if restaurant else None


def activate_restaurant(restaurant):
    set_current_restaurant(restaurant)
    return restaurant


class TenantQuerySet(models.QuerySet):
    def for_restaurant(self, restaurant):
        return self.filter(restaurant=restaurant)


class TenantManager(models.Manager.from_queryset(TenantQuerySet)):
    def get_queryset(self):
        qs = super().get_queryset()
        restaurant = get_current_restaurant()
        if restaurant is not None:
            return qs.filter(restaurant=restaurant)
        return qs


class TenantMiddleware:
    """Clears the thread-local tenant around every request."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        clear_current_restaurant()
        try:
            return self.get_response(request)
        finally:
            clear_current_restaurant()
