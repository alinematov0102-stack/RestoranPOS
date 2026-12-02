"""JWT authentication that also resolves the tenant and enforces the plan."""
from django.utils import timezone
from rest_framework.exceptions import APIException
from rest_framework_simplejwt.authentication import JWTAuthentication

from .tenancy import set_current_restaurant, unscoped_access

# Paths that stay usable when a subscription has expired.
ALLOWED_PREFIXES = (
    "/api/auth/",
    "/api/subscription/",
    "/api/public/",
    "/api/tenants/",
    "/api/help/",
    "/admin/",
)


class SubscriptionInactive(APIException):
    status_code = 402
    default_detail = "Obuna muddati tugagan. Davom etish uchun tarifni yangilang."
    default_code = "subscription_inactive"


def subscription_problem(restaurant):
    """Return 'cancelled'/'expired' when the restaurant may not write, else None."""
    from .models import Subscription

    if restaurant is None:
        return None
    subscription = Subscription.objects.filter(restaurant=restaurant).first()
    if subscription is None:
        return None
    if subscription.status == Subscription.Status.CANCELLED:
        return "cancelled"
    if subscription.current_period_end and subscription.current_period_end < timezone.localdate():
        return "expired"
    return None


class TenantJWTAuthentication(JWTAuthentication):
    def authenticate(self, request):
        # The JWT payload only carries the user id; the tenant is unknown
        # until the user is loaded, so this lookup must ignore tenant scoping.
        with unscoped_access():
            result = super().authenticate(request)
        if result is None:
            return None
        user, token = result
        restaurant = getattr(user, "restaurant", None)
        if restaurant is None and getattr(user, "is_superuser", False):
            # Platform owner works inside a selected restaurant.
            header = (request.headers.get("X-Restaurant-Id") or "").strip()
            if header.isdigit():
                from .models import Restaurant

                restaurant = Restaurant.objects.filter(pk=int(header), is_active=True).first()
        set_current_restaurant(restaurant)
        request.restaurant = restaurant

        if restaurant is not None and request.method not in ("GET", "HEAD", "OPTIONS"):
            if subscription_problem(restaurant) and not request.path.startswith(ALLOWED_PREFIXES):
                raise SubscriptionInactive()
        return result
