"""Per-restaurant (tenant) scoping.

One deployment serves many restaurants. The active restaurant lives in a
thread-local that is set by DRF authentication (staff requests) or resolved
from the public menu slug; every tenant model's default manager filters by it.

Management commands and migrations run without a tenant, so their querysets
stay unfiltered and can see every restaurant.
"""
import threading
from contextlib import contextmanager

from django.db import models

_state = threading.local()


def set_current_restaurant(restaurant):
    _state.restaurant = restaurant


def get_current_restaurant():
    return getattr(_state, "restaurant", None)


def clear_current_restaurant():
    set_current_restaurant(None)


def in_request():
    """True while a web request is being served (set by TenantMiddleware)."""
    return bool(getattr(_state, "in_request", False))


def tenancy_bypassed():
    return bool(getattr(_state, "bypass", False))


@contextmanager
def unscoped_access():
    """Explicitly allow cross-tenant queries for login and maintenance work.

    Only authentication (a username must be resolved before the tenant is
    known) and management jobs may use this. Normal request code never does.
    """
    previous = tenancy_bypassed()
    _state.bypass = True
    try:
        yield
    finally:
        _state.bypass = previous


def scope_to_tenant(queryset):
    """Apply the active restaurant; refuse to widen scope inside a request.

    Outside a request (management commands, migrations) rows stay unfiltered.
    Inside a request with no selected restaurant, only unassigned rows are
    returned, so a tenant can never read another tenant's data by omission.
    """
    if tenancy_bypassed():
        return queryset
    restaurant = get_current_restaurant()
    if restaurant is not None:
        return queryset.filter(restaurant=restaurant)
    if not in_request():
        return queryset
    return queryset.filter(restaurant__isnull=True)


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
        return scope_to_tenant(super().get_queryset())


class TenantMiddleware:
    """Clears the thread-local tenant around every request."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        _state.in_request = True
        try:
            return self.get_response(request)
        finally:
            _state.in_request = False
            # Clearing only on the way out keeps request-scoped state from
            # leaking into the next request on this thread, while letting
            # authentication (or a test client) select the tenant first.
            clear_current_restaurant()
