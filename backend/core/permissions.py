"""Server-side role matrix. The frontend only mirrors this; it never grants.

A module name is exposed to the client so the SPA hides unreachable menus, but
every API view declares its module and rejects requests without access.
"""
from rest_framework.permissions import BasePermission, SAFE_METHODS

from .models import Role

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
    },
    Role.CASHIER: {"pos", "orders", "tables", "reservations", "customers", "finance", "products", "categories"},
    Role.WAITER: {"pos", "orders", "tables", "reservations", "customers", "products", "categories", "kitchen"},
    Role.KITCHEN: {"kitchen", "orders"},
}


def user_modules(user):
    if not user or not user.is_authenticated:
        return []
    if user.is_superuser and user.role == Role.ADMIN:
        return list(MODULES)
    base = ROLE_MODULES.get(user.role, set())
    extra = set(user.extra_modules or [])
    return [module for module in MODULES if module in base or module in extra]


def has_module(user, module):
    if not user or not user.is_authenticated:
        return False
    if user.role == Role.ADMIN or user.is_superuser:
        return True
    return module in user_modules(user)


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
        return has_module(request.user, module)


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
