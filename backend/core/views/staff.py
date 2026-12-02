from django.db.models import Q
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from ..models import Role, User
from ..permissions import IsAdmin
from ..serializers import UserSerializer
from ..utils import audit


class StaffViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAdmin]
    module = "staff"
    serializer_class = UserSerializer
    pagination_class = None

    def get_queryset(self):
        # Evaluate the tenant filter per request; a class-level queryset would
        # be built once at import time, before any restaurant is selected.
        qs = User.objects.all().order_by("role", "full_name", "username")
        params = self.request.query_params
        if params.get("role"):
            qs = qs.filter(role=params["role"])
        if params.get("active") in ("0", "1"):
            qs = qs.filter(is_active=params["active"] == "1")
        search = params.get("search")
        if search:
            qs = qs.filter(Q(username__icontains=search) | Q(full_name__icontains=search) | Q(phone__icontains=search))
        return qs

    def perform_create(self, serializer):
        from ..subscriptions import plan_limit
        from ..tenancy import get_current_restaurant

        restaurant = get_current_restaurant() or getattr(self.request.user, "restaurant", None)
        limit = plan_limit(restaurant, "max_staff") if restaurant else None
        if limit is not None and User.objects.filter(restaurant=restaurant, is_active=True).count() >= limit:
            raise ValidationError(
                {"detail": f"Tarifingizda {limit} ta xodim chegarasi bor. Xodim qo'shish uchun tarifni oshiring."}
            )
        user = serializer.save(restaurant=restaurant)
        audit(self.request.user, "staff.created", "User", user.id, {"role": user.role}, self.request)

    def perform_update(self, serializer):
        target = self.get_object()
        new_role = serializer.validated_data.get("role", target.role)
        if target.pk == self.request.user.pk and new_role != Role.ADMIN:
            raise ValidationError({"role": "You cannot remove your own administrator role."})
        if target.role == Role.ADMIN and new_role != Role.ADMIN:
            if User.objects.filter(role=Role.ADMIN, is_active=True).exclude(pk=target.pk).count() == 0:
                raise ValidationError({"role": "At least one active administrator is required."})
        user = serializer.save()
        audit(self.request.user, "staff.updated", "User", user.id, {"role": user.role}, self.request)

    def perform_destroy(self, instance):
        if instance.pk == self.request.user.pk:
            raise ValidationError({"detail": "You cannot delete your own account."})
        if instance.role == Role.ADMIN and User.objects.filter(role=Role.ADMIN, is_active=True).count() <= 1:
            raise ValidationError({"detail": "At least one active administrator is required."})
        instance.is_active = False
        instance.save(update_fields=["is_active"])
        audit(self.request.user, "staff.deactivated", "User", instance.id, {}, self.request)

    @action(detail=True, methods=["post"], url_path="toggle-active")
    def toggle_active(self, request, pk=None):
        user = self.get_object()
        if user.pk == request.user.pk:
            return Response({"detail": "You cannot disable your own account."}, status=status.HTTP_400_BAD_REQUEST)
        if user.role == Role.ADMIN and user.is_active:
            if User.objects.filter(role=Role.ADMIN, is_active=True).exclude(pk=user.pk).count() == 0:
                return Response(
                    {"detail": "At least one active administrator is required."}, status=status.HTTP_400_BAD_REQUEST
                )
        user.is_active = not user.is_active
        user.save(update_fields=["is_active"])
        audit(request.user, "staff.toggled", "User", user.id, {"active": user.is_active}, request)
        return Response(UserSerializer(user).data)

    @action(detail=True, methods=["post"], url_path="reset-password")
    def reset_password(self, request, pk=None):
        user = self.get_object()
        password = request.data.get("password") or ""
        if len(password) < 8:
            return Response(
                {"detail": "Password must be at least 8 characters.", "fields": {"password": ["Too short."]}},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user.set_password(password)
        user.save(update_fields=["password"])
        audit(request.user, "staff.password_reset", "User", user.id, {}, request)
        return Response({"detail": "Password reset."})
