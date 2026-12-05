"""Server-side role matrix. The frontend only mirrors this; it never grants.

A module name is exposed to the client so the SPA hides unreachable menus, but
every API view declares its module and rejects requests without access.
"""
from django.utils import timezone
from rest_framework.permissions import BasePermission, SAFE_METHODS

from .models import Role, Subscription

MODULES = [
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
    "tenants",
    "help",
]

ROLE_MODULES = {
    Role.ADMIN: set(MODULES),
    Role.MANAGER: {
        "dashboard",
        "pos",
        "orders",
        "products",
        "categories",
        "tables",
        "reservations",
        "kitchen",
        "customers",
        "inventory",
        "finance",
        "reports",
        "audit",
        "settings",
        "hr",
        "help",
    },
    Role.CASHIER: {"pos", "orders", "tables", "reservations", "customers", "finance", "products", "categories"},
    Role.WAITER: {"pos", "orders", "tables", "reservations", "customers", "products", "categories", "kitchen"},
    Role.KITCHEN: {"kitchen", "orders"},
}


def plan_modules(user):
    """Modules included in the restaurant's subscription plan."""
    if not user or not getattr(user, "is_authenticated", False):
        return None
    if getattr(user, "is_superuser", False):
        return None
    restaurant = getattr(user, "restaurant", None)
    if restaurant is None:
        return None
    subscription = Subscription.objects.filter(restaurant=restaurant).select_related("plan").first()
    if subscription is None or subscription.plan is None:
        return None
    return subscription.plan.normalized_modules or None


def user_modules(user):
    if not user or not user.is_authenticated:
        return []
    plan = plan_modules(user)
    if user.is_superuser and user.role == Role.ADMIN:
        return list(MODULES) if plan is None else [m for m in MODULES if m in plan]
    base = ROLE_MODULES.get(user.role, set())
    extra = set(user.extra_modules or [])
    allowed = [module for module in MODULES if module in base or module in extra]
    if plan is not None:
        allowed = [module for module in allowed if module in plan]
    return allowed


def has_module(user, module):
    if not user or not user.is_authenticated:
        return False
    plan = plan_modules(user)
    if plan is not None and module not in plan:
        return False
    if user.role == Role.ADMIN or user.is_superuser:
        return True
    return module in user_modules(user)


def effective_plan(restaurant):
    """Plan currently governing a restaurant (None for platform defaults)."""
    if restaurant is None:
        return None
    subscription = Subscription.objects.filter(restaurant=restaurant).select_related("plan").first()
    if subscription is None or not subscription.is_current:
        return None
    return subscription.plan


def subscription_allows_writes(user):
    """False when the restaurant's subscription lapsed.

    ``is_current`` already excludes trial/active periods that ended and the
    PAST_DUE, CANCELLED and EXPIRED statuses, so a failed payment stops writes
    at once instead of waiting for the paid period to run out.
    """
    restaurant = getattr(user, "restaurant", None)
    if restaurant is None or getattr(user, "is_superuser", False):
        return True
    subscription = Subscription.objects.filter(restaurant=restaurant).first()
    if subscription is None:
        return True
    return subscription.is_current


class ModulePermission(BasePermission):
    """Requires `module` on the view (or `module_map` for method-specific rules)."""

    message = "You do not have permission to access this section."

    def has_permission(self, request, view):
        module = getattr(view, "module", None)
        if module is None:
            return bool(request.user and request.user.is_authenticated)
        module_map = getattr(view, "module_map", None)
        if module_map:
            method = "read" if request.method in SAFE_METHODS else "write"
            module = module_map.get(method, module)
        if request.method not in SAFE_METHODS and not subscription_allows_writes(request.user):
            self.message = "Subscription is not active. Renew it to change data."
            return False
        return has_module(request.user, module)


class IsPlatformOwner(BasePermission):
    """Whole-database operations (backups) belong to the platform owner only."""

    message = "Platform owner access required."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and getattr(user, "is_superuser", False))


class IsAdmin(BasePermission):
    message = "Administrator access required."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and (user.role == Role.ADMIN or user.is_superuser))


class ReadOnlyForManager(BasePermission):
    """Managers may read; only admins may write."""

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if user.role == Role.ADMIN or user.is_superuser:
            return True
        return request.method in SAFE_METHODS and user.role == Role.MANAGER
