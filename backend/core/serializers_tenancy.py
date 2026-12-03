"""Serializers for multi-tenant platform, plans and HR."""
from rest_framework import serializers

from .models import (
    Attendance,
    PlanInvoice,
    Product,
    Restaurant,
    RestaurantTable,
    RestaurantTheme,
    Shift,
    Subscription,
    SubscriptionPlan,
    User,
)
from .theming import TEMPLATES_BY_CODE, validate_palette


class SubscriptionPlanSerializer(serializers.ModelSerializer):
    class Meta:
        model = SubscriptionPlan
        fields = [
            "id",
            "code",
            "name",
            "tier",
            "price_monthly",
            "trial_days",
            "max_staff",
            "max_products",
            "max_tables",
            "modules",
            "features",
            "sort_order",
            "is_active",
        ]

    def validate_price_monthly(self, value):
        if value < 0:
            raise serializers.ValidationError("Oylik narx manfiy bo'lishi mumkin emas.")
        return value

    def validate_trial_days(self, value):
        if not 0 <= value <= 365:
            raise serializers.ValidationError("Bepul kunlar 0 va 365 orasida bo'lishi kerak.")
        return value


class PlanInvoiceSerializer(serializers.ModelSerializer):
    plan_name = serializers.CharField(source="plan.name", read_only=True)

    class Meta:
        model = PlanInvoice
        fields = [
            "id",
            "plan",
            "plan_name",
            "amount",
            "months",
            "period_start",
            "period_end",
            "status",
            "method",
            "reference",
            "created_at",
        ]


class RestaurantSerializer(serializers.ModelSerializer):
    subscription = serializers.SerializerMethodField()
    stats = serializers.SerializerMethodField()

    class Meta:
        model = Restaurant
        fields = [
            "id",
            "name",
            "slug",
            "owner_name",
            "phone",
            "email",
            "address",
            "is_active",
            "created_at",
            "subscription",
            "stats",
        ]
        extra_kwargs = {"slug": {"required": False, "allow_blank": True}}

    def get_subscription(self, obj):
        subscription = Subscription.objects.filter(restaurant=obj).select_related("plan").first()
        return subscription.as_payload if subscription else None

    def get_stats(self, obj):
        return {
            "staff": User.objects.filter(restaurant=obj).count(),
            "products": Product.objects.filter(restaurant=obj, is_active=True).count(),
            "tables": RestaurantTable.objects.filter(restaurant=obj).count(),
        }


class RestaurantThemeSerializer(serializers.ModelSerializer):
    """Validate a tenant's brand palette; only known HEX keys are stored."""

    class Meta:
        model = RestaurantTheme
        fields = ["mode", "template", "light", "dark", "updated_at"]
        read_only_fields = ["updated_at"]

    def validate_template(self, value):
        if value not in TEMPLATES_BY_CODE:
            raise serializers.ValidationError("Unknown theme template.")
        return value

    def validate(self, attrs):
        template_code = attrs.get("template")
        if template_code and template_code != "custom":
            template = TEMPLATES_BY_CODE[template_code]
            # Picking a template also previews its palette unless the client
            # sends explicit colours in the same request.
            attrs.setdefault("light", dict(template["light"]))
            attrs.setdefault("dark", dict(template["dark"]))
        for mode in ("light", "dark"):
            if mode in attrs:
                try:
                    attrs[mode] = validate_palette(attrs[mode], mode)
                except ValueError as exc:
                    raise serializers.ValidationError({mode: str(exc)})
        return attrs


class AttendanceSerializer(serializers.ModelSerializer):
    user_name = serializers.CharField(source="user.display_name", read_only=True)
    hours = serializers.DecimalField(max_digits=6, decimal_places=2, read_only=True)

    class Meta:
        model = Attendance
        fields = [
            "id",
            "user",
            "user_name",
            "date",
            "check_in",
            "check_out",
            "status",
            "note",
            "hours",
            "created_at",
        ]
        read_only_fields = ["created_at"]

    def validate(self, attrs):
        check_in = attrs.get("check_in")
        check_out = attrs.get("check_out")
        if check_in and check_out and check_out <= check_in:
            # Overnight shifts are allowed; only reject identical times.
            if check_out == check_in:
                raise serializers.ValidationError({"check_out": "Check-out must differ from check-in."})
        return attrs


class ShiftSerializer(serializers.ModelSerializer):
    user_name = serializers.CharField(source="user.display_name", read_only=True)
    hours = serializers.DecimalField(max_digits=6, decimal_places=2, read_only=True)

    class Meta:
        model = Shift
        fields = [
            "id",
            "user",
            "user_name",
            "date",
            "start_time",
            "end_time",
            "role_note",
            "is_published",
            "hours",
            "created_at",
        ]
        read_only_fields = ["created_at"]

    def validate(self, attrs):
        start = attrs.get("start_time")
        end = attrs.get("end_time")
        if start and end and start == end:
            raise serializers.ValidationError({"end_time": "Shift must have a length."})
        return attrs
