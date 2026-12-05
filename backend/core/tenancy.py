"""Per-restaurant (tenant) scoping.

One deployment serves many restaurants. The active restaurant lives in a
``contextvars`` context, not in a thread-local: every asyncio task, thread and
``sync_to_async`` call gets its own copy, so parallel requests can never see
each other's tenant. DRF authentication sets it from the authenticated user,
public menu code sets it from the resolved slug.

Management commands and migrations run without a tenant, so their querysets
stay unfiltered and can see every restaurant.
"""
from contextlib import contextmanager
from contextvars import ContextVar

from asgiref.sync import markcoroutinefunction
from django.db import models
from django.utils.deprecation import MiddlewareMixin

# Context variables are per task/thread copies: a value set in one request is
# invisible to another one running at the same time.
_restaurant = ContextVar("restoran3d_restaurant", default=None)
_in_request = ContextVar("restoran3d_in_request", default=False)
_bypass = ContextVar("restoran3d_bypass", default=False)


def set_current_restaurant(restaurant):
    _restaurant.set(restaurant)


def get_current_restaurant():
    return _restaurant.get()


def clear_current_restaurant():
    _restaurant.set(None)


def in_request():
    """True while a web request is being served (set by TenantMiddleware)."""
    return bool(_in_request.get())


def tenancy_bypassed():
    return bool(_bypass.get())


@contextmanager
def tenant_scope(restaurant):
    """Run a block (background job, websocket handler) as one restaurant.

    The previous tenant is restored on exit, so nesting and task hand-off stay
    predictable and nothing leaks into the caller's context.
    """
    token = _restaurant.set(restaurant)
    try:
        yield restaurant
    finally:
        _restaurant.reset(token)


@contextmanager
def unscoped_access():
    """Explicitly allow cross-tenant queries for login and maintenance work.

    Only authentication (a username must be resolved before the tenant is
    known) and management jobs may use this. Normal request code never does.
    """
    token = _bypass.set(True)
    try:
        yield
    finally:
        _bypass.reset(token)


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


class TenantMiddleware(MiddlewareMixin):
    """Marks the request context and clears the tenant when it ends.

    Sync (WSGI, tests) and async (ASGI) requests are both supported; in async
    mode the context is a task copy, so a slow request cannot overwrite the
    tenant another request is using.
    """

    def __init__(self, get_response):
        super().__init__(get_response)
        if self.async_mode:
            # MiddlewareMixin marked the instance; keep __call__ dispatch clear.
            markcoroutinefunction(self)

    def __call__(self, request):
        if self.async_mode:
            return self.__acall__(request)
        token = _in_request.set(True)
        try:
            return self.get_response(request)
        finally:
            _in_request.reset(token)
            # Clearing only on the way out keeps request-scoped state from
            # leaking into the next request in this context, while letting
            # authentication (or a test client) select the tenant first.
            clear_current_restaurant()

    async def __acall__(self, request):
        token = _in_request.set(True)
        try:
            return await self.get_response(request)
        finally:
            _in_request.reset(token)
            clear_current_restaurant()
