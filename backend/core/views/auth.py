from django.contrib.auth import authenticate
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

from ..models import RestaurantSettings, Role, User
from ..permissions import user_modules
from ..serializers import LoginSerializer, PasswordChangeSerializer, SettingsSerializer, UserSerializer
from ..tenancy import unscoped_access
from ..utils import audit


def tokens_for(user):
    refresh = RefreshToken.for_user(user)
    refresh["role"] = user.role
    refresh["name"] = user.display_name
    return {"access": str(refresh.access_token), "refresh": str(refresh)}


def home_for(role):
    return {
        Role.ADMIN: "dashboard",
        Role.MANAGER: "dashboard",
        Role.CASHIER: "pos",
        Role.WAITER: "pos",
        Role.KITCHEN: "kitchen",
    }.get(role, "pos")


class LoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "login"

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        username = serializer.validated_data["username"].strip()
        with unscoped_access():
            user = authenticate(
                request, username=username, password=serializer.validated_data["password"]
            )
            if user is None:
                # Allow login by phone number as well.
                account = User.objects.filter(phone=username).first()
                if account:
                    user = authenticate(
                        request, username=account.username, password=serializer.validated_data["password"]
                    )
        if user is None:
            return Response({"detail": "Invalid username or password."}, status=status.HTTP_401_UNAUTHORIZED)
        if not user.is_active:
            return Response({"detail": "This account is disabled."}, status=status.HTTP_403_FORBIDDEN)
        restaurant = getattr(user, "restaurant", None)
        if restaurant is not None and not restaurant.is_active:
            return Response({"detail": "Bu restoran vaqtincha to'xtatilgan."}, status=status.HTTP_403_FORBIDDEN)
        if restaurant is not None:
            from ..subscriptions import ensure_subscription

            ensure_subscription(restaurant)

        audit(user, "auth.login", "User", user.id, {"username": user.username}, request)
        return Response(
            {
                "tokens": tokens_for(user),
                "user": UserSerializer(user).data,
                "home": home_for(user.role),
            }
        )


class RefreshView(TokenRefreshView):
    """Refresh access tokens with their own rate limit."""

    throttle_scope = "token_refresh"


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        refresh = request.data.get("refresh")
        if refresh:
            from rest_framework_simplejwt.exceptions import TokenError
            from rest_framework_simplejwt.tokens import RefreshToken

            try:
                token = RefreshToken(refresh)
                # Only the owner may revoke a token that is presented here.
                if str(token.get("user_id")) == str(request.user.id):
                    token.blacklist()
            except TokenError:
                # Already expired or blacklisted: logging out still succeeds.
                pass
        audit(request.user, "auth.logout", "User", request.user.id, {}, request)
        return Response({"detail": "Logged out."})


class WebSocketTicketView(APIView):
    """Issue a one-time ticket for the WebSocket handshake.

    Keeping the JWT out of the WebSocket URL means it cannot end up in nginx,
    proxy or platform logs; a ticket expires in 30 seconds and works once.
    """

    permission_classes = [IsAuthenticated]
    throttle_scope = "ws_ticket"

    def post(self, request):
        from ..ws_tickets import TICKET_TTL_SECONDS, issue_ticket

        return Response({"ticket": issue_ticket(request.user), "expires_in": TICKET_TTL_SECONDS})


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from ..subscriptions import plan_snapshot

        restaurant = getattr(request.user, "restaurant", None)
        settings_obj = RestaurantSettings.load(restaurant)
        return Response(
            {
                "user": UserSerializer(request.user).data,
                "modules": user_modules(request.user),
                "settings": SettingsSerializer(settings_obj).data,
                "home": home_for(request.user.role),
                "restaurant": {
                    "id": restaurant.id,
                    "name": restaurant.name,
                    "slug": restaurant.slug,
                }
                if restaurant
                else None,
                "subscription": plan_snapshot(restaurant) if restaurant else None,
            }
        )

    def patch(self, request):
        allowed = {"full_name", "phone", "language"}
        data = {key: value for key, value in request.data.items() if key in allowed}
        serializer = UserSerializer(request.user, data=data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(UserSerializer(request.user).data)


class PasswordChangeView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if not request.user.check_password(serializer.validated_data["current_password"]):
            return Response({"detail": "Current password is incorrect.", "fields": {"current_password": ["Wrong password."]}}, status=400)
        request.user.set_password(serializer.validated_data["new_password"])
        request.user.save(update_fields=["password"])
        audit(request.user, "auth.password_changed", "User", request.user.id, {}, request)
        return Response({"detail": "Password updated."})
