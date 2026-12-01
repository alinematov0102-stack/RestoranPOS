import json
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.utils.text import slugify
from django.utils import timezone
from rest_framework import serializers

from .models import (
    Attendance,
    AuditLog,
    Category,
    Customer,
    Ingredient,
    Notification,
    PlanInvoice,
    Restaurant,
    Shift,
    Subscription,
    SubscriptionPlan,
    Order,
    OrderItem,
    Payment,
    Product,
    RecipeItem,
    Reservation,
    RestaurantSettings,
    RestaurantTable,
    StockMovement,
    Transaction,
    User,
)


MODEL_3D_MAX_BYTES = 30 * 1024 * 1024  # 30 MB


def validate_glb(upload):
    """Accept only real binary glTF 2.0 files (.glb), up to 30 MB."""
    name = (getattr(upload, "name", "") or "").lower()
    if not name.endswith(".glb"):
        raise serializers.ValidationError("Faqat .glb formatdagi 3D model qabul qilinadi.")
    if upload.size > MODEL_3D_MAX_BYTES:
        raise serializers.ValidationError("3D model juda katta. Maksimal 30 MB (tavsiya: 5–15 MB).")
    head = upload.read(12)
    upload.seek(0)
    if len(head) < 12 or head[:4] != b"glTF" or int.from_bytes(head[4:8], "little") != 2:
        raise serializers.ValidationError("Fayl to'g'ri .glb (glTF 2.0) emas yoki buzilgan.")
    return upload


def request_lang(serializer):
    request = serializer.context.get("request")
    if not request:
        return "uz"
    lang = request.query_params.get("lang") or request.headers.get("Accept-Language", "uz")
    lang = (lang or "uz").split(",")[0].split("-")[0].lower()
    return lang if lang in ("uz", "ru", "en") else "uz"


class LocalizedNameMixin:
    """Adds localized `name`/`description` plus all three translations."""

    name_fields = {"uz": "name_uz", "ru": "name_ru", "en": "name_en"}

    def localized(self, obj, prefix, lang):
        value = getattr(obj, f"{prefix}_{lang}", "")
        return value or getattr(obj, f"{prefix}_uz", "")

    def all_names(self, obj):
        return {lang: getattr(obj, field) for lang, field in self.name_fields.items()}


class UserSerializer(LocalizedNameMixin, serializers.ModelSerializer):
    display_name = serializers.CharField(read_only=True)
    initials = serializers.CharField(read_only=True)
    modules = serializers.SerializerMethodField()
    password = serializers.CharField(write_only=True, required=False, min_length=8)

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "full_name",
            "display_name",
            "initials",
            "role",
            "phone",
            "language",
            "salary_type",
            "salary_amount",
            "is_active",
            "is_superuser",
            "extra_modules",
            "modules",
            "last_login",
            "password",
        ]
        read_only_fields = ["last_login", "is_superuser"]

    def get_modules(self, obj):
        from .permissions import user_modules

        return user_modules(obj)

    def validate_password(self, value):
        validate_password(value)
        return value

    def create(self, validated_data):
        password = validated_data.pop("password", None)
        if not password:
            raise serializers.ValidationError({"password": "Password is required."})
        user = User(**validated_data)
        user.set_password(password)
        user.save()
        return user

    def update(self, instance, validated_data):
        password = validated_data.pop("password", None)
        instance = super().update(instance, validated_data)
        if password:
            instance.set_password(password)
            instance.save(update_fields=["password"])
        return instance


class CategorySerializer(LocalizedNameMixin, serializers.ModelSerializer):
    name = serializers.SerializerMethodField()
    names = serializers.SerializerMethodField()
    product_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Category
        fields = [
            "id",
            "name",
            "names",
            "name_uz",
            "name_ru",
            "name_en",
            "slug",
            "icon",
            "sort_order",
            "is_active",
            "product_count",
        ]
        extra_kwargs = {"slug": {"required": False, "allow_blank": True}}

    def get_name(self, obj):
        return self.localized(obj, "name", request_lang(self))

    def get_names(self, obj):
        return self.all_names(obj)

    def validate(self, attrs):
        if not attrs.get("slug"):
            base = slugify(attrs.get("name_uz") or "category")
            slug = base
            index = 2
            qs = Category.objects.exclude(pk=getattr(self.instance, "pk", None))
            while qs.filter(slug=slug).exists():
                slug = f"{base}-{index}"
                index += 1
            attrs["slug"] = slug
        return attrs


class RecipeItemSerializer(serializers.ModelSerializer):
    ingredient_name = serializers.CharField(source="ingredient.name", read_only=True)
    unit = serializers.CharField(source="ingredient.unit", read_only=True)

    class Meta:
        model = RecipeItem
        fields = ["id", "ingredient", "ingredient_name", "unit", "quantity"]


class ProductSerializer(LocalizedNameMixin, serializers.ModelSerializer):
    name = serializers.SerializerMethodField()
    description = serializers.SerializerMethodField()
    names = serializers.SerializerMethodField()
    category_name = serializers.SerializerMethodField()
    image_url = serializers.SerializerMethodField()
    external_image_url = serializers.URLField(required=False, allow_blank=True)
    model_3d_url = serializers.SerializerMethodField()
    remove_model_3d = serializers.BooleanField(write_only=True, required=False, default=False)
    remove_image = serializers.BooleanField(write_only=True, required=False, default=False)
    recipe = RecipeItemSerializer(many=True, required=False)
    recipe_json = serializers.CharField(write_only=True, required=False, allow_blank=True)
    is_low_stock = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            "id",
            "name",
            "names",
            "name_uz",
            "name_ru",
            "name_en",
            "description",
            "description_uz",
            "description_ru",
            "description_en",
            "price",
            "cost_price",
            "sku",
            "category",
            "category_name",
            "image",
            "image_url",
            "external_image_url",
            "model_3d",
            "model_3d_url",
            "remove_model_3d",
            "remove_image",
            "is_available",
            "is_active",
            "prep_minutes",
            "sort_order",
            "recipe",
            "recipe_json",
            "is_low_stock",
        ]
        extra_kwargs = {
            "image": {"write_only": True, "required": False},
            "model_3d": {"write_only": True, "required": False, "allow_null": True, "validators": [validate_glb]},
        }

    def get_name(self, obj):
        return self.localized(obj, "name", request_lang(self))

    def get_description(self, obj):
        return self.localized(obj, "description", request_lang(self))

    def get_names(self, obj):
        return self.all_names(obj)

    def get_model_3d_url(self, obj):
        if not obj.model_3d:
            return None
        request = self.context.get("request")
        url = obj.model_3d.url
        return request.build_absolute_uri(url) if request else url

    def get_category_name(self, obj):
        return self.localized(obj.category, "name", request_lang(self)) if obj.category_id else ""

    def validate_image(self, value):
        if not value:
            return value
        content_type = getattr(value, "content_type", "")
        allowed = {"image/jpeg", "image/png", "image/webp", "image/gif"}
        if content_type and content_type not in allowed:
            raise serializers.ValidationError("Rasm JPG, PNG, WEBP yoki GIF formatida bo'lishi kerak.")
        if value.size > 8 * 1024 * 1024:
            raise serializers.ValidationError("Rasm hajmi 8 MB dan oshmasligi kerak.")
        return value

    def get_image_url(self, obj):
        if obj.external_image_url:
            return obj.external_image_url
        if obj.image:
            request = self.context.get("request")
            url = obj.image.url
            return request.build_absolute_uri(url) if request else url
        return None

    def get_is_low_stock(self, obj):
        return any(item.ingredient.stock <= item.ingredient.min_stock for item in obj.recipe.all())

    def _take_recipe(self, validated_data, default=None):
        """Recipe is accepted as nested JSON or as a JSON string from multipart forms."""
        if "recipe_json" in validated_data:
            raw = validated_data.pop("recipe_json")
            if not raw:
                return []
            try:
                parsed = json.loads(raw) if isinstance(raw, str) else raw
            except (TypeError, ValueError):
                raise serializers.ValidationError({"recipe_json": "Invalid recipe payload."})
            if not isinstance(parsed, list):
                raise serializers.ValidationError({"recipe_json": "Recipe must be a list."})
            return parsed
        return validated_data.pop("recipe", default)

    def _save_recipe_items(self, product, recipe):
        """Resolve ingredient IDs from multipart recipe_json before saving rows."""
        for index, row in enumerate(recipe or []):
            if not isinstance(row, dict):
                raise serializers.ValidationError({"recipe": {index: "Ingredient row must be an object."}})
            ingredient_value = row.get("ingredient", row.get("ingredient_id"))
            if isinstance(ingredient_value, dict):
                ingredient_value = ingredient_value.get("id")
            if isinstance(ingredient_value, Ingredient):
                ingredient = ingredient_value
            else:
                try:
                    ingredient = Ingredient.objects.get(pk=int(ingredient_value))
                except (TypeError, ValueError, Ingredient.DoesNotExist):
                    raise serializers.ValidationError({"recipe": {index: "Tanlangan ingredient topilmadi."}})
            try:
                quantity = Decimal(str(row.get("quantity", 0)))
            except Exception:
                raise serializers.ValidationError({"recipe": {index: "Ingredient miqdori noto‘g‘ri."}})
            if not quantity.is_finite() or quantity <= 0:
                raise serializers.ValidationError({"recipe": {index: "Ingredient miqdori noldan katta bo‘lishi kerak."}})
            RecipeItem.objects.update_or_create(
                product=product, ingredient=ingredient, defaults={"quantity": quantity}
            )

    @transaction.atomic
    def create(self, validated_data):
        validated_data.pop("remove_model_3d", None)
        validated_data.pop("remove_image", None)
        # DRF reads a boolean that is absent from a multipart form as False, so a
        # product created from FormData (the admin panel always sends FormData)
        # would be saved archived and vanish from the product list.
        if "is_active" not in (self.initial_data or {}):
            validated_data["is_active"] = True
        if validated_data.get("image"):
            validated_data["external_image_url"] = ""
        recipe = self._take_recipe(validated_data, default=[])
        product = Product.objects.create(**validated_data)
        self._save_recipe_items(product, recipe)
        return product

    @transaction.atomic
    def update(self, instance, validated_data):
        if validated_data.pop("remove_image", False) and "image" not in validated_data:
            if instance.image:
                instance.image.delete(save=False)
            instance.image = None
            instance.external_image_url = ""
        if validated_data.get("image"):
            if instance.image:
                instance.image.delete(save=False)
            validated_data["external_image_url"] = ""
        elif validated_data.get("external_image_url"):
            if instance.image:
                instance.image.delete(save=False)
            instance.image = None
        if validated_data.pop("remove_model_3d", False) and "model_3d" not in validated_data:
            if instance.model_3d:
                instance.model_3d.delete(save=False)
            instance.model_3d = None
        recipe = self._take_recipe(validated_data, default=None)
        instance = super().update(instance, validated_data)
        if recipe is not None:
            instance.recipe.all().delete()
            self._save_recipe_items(instance, recipe)
        return instance

    def validate(self, attrs):
        price = attrs.get("price", getattr(self.instance, "price", Decimal("0")))
        cost = attrs.get("cost_price", getattr(self.instance, "cost_price", Decimal("0")))
        if price is not None and price < 0:
            raise serializers.ValidationError({"price": "Price cannot be negative."})
        if cost is not None and cost < 0:
            raise serializers.ValidationError({"cost_price": "Cost cannot be negative."})
        return attrs


class TableSerializer(serializers.ModelSerializer):
    active_order = serializers.SerializerMethodField()
    qr_url = serializers.SerializerMethodField()

    class Meta:
        model = RestaurantTable
        fields = ["id", "number", "seats", "zone", "status", "qr_token", "qr_url", "active_order"]

    def get_active_order(self, obj):
        prefetched = getattr(obj, "active_orders", None)
        if prefetched is not None:
            order = prefetched[0] if prefetched else None
        else:
            order = (
                obj.orders.exclude(status__in=[Order.Status.COMPLETED, Order.Status.CANCELLED])
                .order_by("-created_at")
                .first()
            )
        if not order:
            return None
        return {
            "id": order.id,
            "number": order.number,
            "status": order.status,
            "total": str(order.total),
            "payment_status": order.payment_status,
        }

    def get_qr_url(self, obj):
        request = self.context.get("request")
        path = f"/menu/{obj.qr_token}"
        return request.build_absolute_uri(path) if request else path


class CustomerSerializer(serializers.ModelSerializer):
    orders_count = serializers.IntegerField(read_only=True, default=0)
    phone = serializers.CharField(required=False, allow_blank=True, allow_null=True)

    class Meta:
        model = Customer
        fields = [
            "id",
            "name",
            "phone",
            "email",
            "notes",
            "visits",
            "total_spent",
            "bonus_points",
            "orders_count",
            "created_at",
        ]

    def validate_phone(self, value):
        value = (value or "").strip()
        if not value:
            return None
        qs = Customer.objects.filter(phone=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A customer with this phone already exists.")
        return value


class ReservationSerializer(serializers.ModelSerializer):
    table_number = serializers.CharField(source="table.number", read_only=True, default=None)

    class Meta:
        model = Reservation
        fields = [
            "id",
            "name",
            "phone",
            "email",
            "date",
            "time",
            "guests",
            "table",
            "table_number",
            "note",
            "status",
            "created_at",
            "updated_at",
        ]

    def validate_name(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("Name is required.")
        return value[:150]

    def validate_phone(self, value):
        value = (value or "").strip()
        digits = sum(char.isdigit() for char in value)
        if digits < 7:
            raise serializers.ValidationError("Enter a valid phone number.")
        return value[:30]

    def validate_date(self, value):
        today = timezone.localdate()
        if self.instance and value == self.instance.date:
            return value
        if value < today:
            raise serializers.ValidationError("Reservation date cannot be in the past.")
        if value > today + timedelta(days=90):
            raise serializers.ValidationError("Reservations can be made up to 90 days ahead.")
        return value

    def validate_time(self, value):
        if value < time(9, 0) or value > time(23, 30):
            raise serializers.ValidationError("Reservations are accepted between 09:00 and 23:30.")
        return value

    def validate(self, attrs):
        instance = self.instance
        date = attrs.get("date", instance.date if instance else None)
        start = attrs.get("time", instance.time if instance else None)
        guests = attrs.get("guests", instance.guests if instance else 2)
        table = attrs.get("table", instance.table if instance else None)
        if table and table.seats < guests:
            raise serializers.ValidationError({"table": "This table does not have enough seats."})
        if table and date and start:
            active = Reservation.objects.filter(
                table=table, date=date, status__in=[Reservation.Status.PENDING, Reservation.Status.CONFIRMED]
            )
            if instance:
                active = active.exclude(pk=instance.pk)
            moment = datetime.combine(date, start)
            for reservation in active:
                other = datetime.combine(reservation.date, reservation.time)
                if abs((other - moment).total_seconds()) < 2 * 3600:
                    raise serializers.ValidationError({"table": "This table is already reserved around that time."})
        return attrs


class PublicReservationSerializer(ReservationSerializer):
    class Meta(ReservationSerializer.Meta):
        fields = ["id", "name", "phone", "email", "date", "time", "guests", "note", "status", "created_at"]
        read_only_fields = ["status", "created_at"]


class OrderItemSerializer(serializers.ModelSerializer):
    line_total = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = OrderItem
        fields = ["id", "product", "name", "price", "quantity", "note", "line_total", "image_url"]

    def get_image_url(self, obj):
        if not obj.product or not obj.product.image:
            return None
        request = self.context.get("request")
        url = obj.product.image.url
        return request.build_absolute_uri(url) if request else url


class PaymentSerializer(serializers.ModelSerializer):
    created_by_name = serializers.CharField(source="created_by.display_name", read_only=True, default="")

    class Meta:
        model = Payment
        fields = [
            "id",
            "method",
            "amount",
            "received",
            "change",
            "is_refunded",
            "created_by",
            "created_by_name",
            "created_at",
        ]


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    payments = PaymentSerializer(many=True, read_only=True)
    table_number = serializers.CharField(source="table.number", read_only=True, default=None)
    waiter_name = serializers.CharField(source="waiter.display_name", read_only=True, default="")
    cashier_name = serializers.CharField(source="cashier.display_name", read_only=True, default="")
    customer_label = serializers.SerializerMethodField()
    items_count = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = [
            "id",
            "number",
            "client_uuid",
            "type",
            "status",
            "payment_status",
            "source",
            "table",
            "table_number",
            "customer",
            "customer_name",
            "customer_label",
            "phone",
            "address",
            "waiter",
            "waiter_name",
            "cashier",
            "cashier_name",
            "subtotal",
            "discount_percent",
            "discount_amount",
            "service_fee",
            "delivery_fee",
            "total",
            "paid_amount",
            "note",
            "cancel_reason",
            "items",
            "items_count",
            "payments",
            "created_at",
            "updated_at",
            "accepted_at",
            "ready_at",
            "completed_at",
        ]

    def get_customer_label(self, obj):
        if obj.customer_id:
            return obj.customer.name
        return obj.customer_name or (f"#{obj.table.number}" if obj.table_id else "")

    def get_items_count(self, obj):
        return sum(item.quantity for item in obj.items.all())


class OrderListSerializer(serializers.ModelSerializer):
    table_number = serializers.CharField(source="table.number", read_only=True, default=None)
    items_count = serializers.IntegerField(read_only=True, default=0)
    customer_label = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = [
            "id",
            "number",
            "type",
            "status",
            "payment_status",
            "table",
            "table_number",
            "customer_name",
            "customer_label",
            "total",
            "paid_amount",
            "items_count",
            "source",
            "created_at",
            "updated_at",
        ]

    def get_customer_label(self, obj):
        if obj.customer_id:
            return obj.customer.name
        return obj.customer_name or (f"#{obj.table.number}" if obj.table_id else "")


class OrderItemInputSerializer(serializers.Serializer):
    product = serializers.IntegerField(min_value=1)
    quantity = serializers.IntegerField(min_value=1, max_value=999)
    note = serializers.CharField(required=False, allow_blank=True, max_length=255)


class OrderCreateSerializer(serializers.Serializer):
    client_uuid = serializers.UUIDField(required=False, allow_null=True)
    type = serializers.ChoiceField(choices=Order.Type.choices, default=Order.Type.DINE_IN)
    table = serializers.IntegerField(required=False, allow_null=True)
    customer = serializers.IntegerField(required=False, allow_null=True)
    customer_name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    phone = serializers.CharField(required=False, allow_blank=True, max_length=30)
    address = serializers.CharField(required=False, allow_blank=True)
    note = serializers.CharField(required=False, allow_blank=True)
    discount_percent = serializers.DecimalField(max_digits=5, decimal_places=2, required=False, default=0)
    discount_amount = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, default=0)
    delivery_fee = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, default=0)
    items = OrderItemInputSerializer(many=True)

    def validate_discount_percent(self, value):
        if value < 0 or value > 100:
            raise serializers.ValidationError("Discount percent must be between 0 and 100.")
        return value

    def validate(self, attrs):
        if attrs.get("table"):
            if not RestaurantTable.objects.filter(pk=attrs["table"]).exists():
                raise serializers.ValidationError({"table": "Table not found."})
        if attrs.get("customer") and not Customer.objects.filter(pk=attrs["customer"]).exists():
            raise serializers.ValidationError({"customer": "Customer not found."})
        return attrs


class StatusUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Order.Status.choices)
    reason = serializers.CharField(required=False, allow_blank=True, max_length=255)


class CancelSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=255)


class PaySerializer(serializers.Serializer):
    method = serializers.ChoiceField(choices=Payment.Method.choices, default=Payment.Method.CASH)
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, allow_null=True)
    received = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, allow_null=True)
    complete = serializers.BooleanField(default=False)


class IngredientSerializer(serializers.ModelSerializer):
    is_low = serializers.BooleanField(read_only=True)
    value = serializers.SerializerMethodField()

    class Meta:
        model = Ingredient
        fields = ["id", "name", "unit", "stock", "min_stock", "cost_per_unit", "is_active", "is_low", "value", "updated_at"]

    def get_value(self, obj):
        return str((obj.stock * obj.cost_per_unit).quantize(Decimal("0.01")))


class StockMovementSerializer(serializers.ModelSerializer):
    ingredient_name = serializers.CharField(source="ingredient.name", read_only=True)
    unit = serializers.CharField(source="ingredient.unit", read_only=True)
    created_by_name = serializers.CharField(source="created_by.display_name", read_only=True, default="")

    class Meta:
        model = StockMovement
        fields = [
            "id",
            "ingredient",
            "ingredient_name",
            "unit",
            "type",
            "quantity",
            "note",
            "order",
            "created_by",
            "created_by_name",
            "created_at",
        ]
        read_only_fields = ["created_by"]


class TransactionSerializer(serializers.ModelSerializer):
    created_by_name = serializers.CharField(source="created_by.display_name", read_only=True, default="")
    employee_name = serializers.CharField(source="employee.display_name", read_only=True, default="")
    order_number = serializers.CharField(source="order.number", read_only=True, default="")

    class Meta:
        model = Transaction
        fields = [
            "id",
            "type",
            "amount",
            "category",
            "description",
            "employee",
            "employee_name",
            "salary_kind",
            "order",
            "order_number",
            "created_by",
            "created_by_name",
            "occurred_on",
            "created_at",
        ]
        read_only_fields = ["created_by", "order"]


class AuditLogSerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.display_name", read_only=True, default="")

    class Meta:
        model = AuditLog
        fields = ["id", "actor", "actor_name", "action", "entity", "entity_id", "data", "ip", "created_at"]


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ["id", "kind", "title", "body", "data", "is_read", "created_at"]


class SettingsSerializer(serializers.ModelSerializer):
    logo = serializers.SerializerMethodField()

    def get_logo(self, obj):
        if not obj.logo:
            return None
        request = self.context.get("request")
        url = obj.logo.url
        return request.build_absolute_uri(url) if request else url

    class Meta:
        model = RestaurantSettings
        fields = [
            "name",
            "logo",
            "legal_name",
            "address",
            "phone",
            "email",
            "currency",
            "tax_percent",
            "service_fee_percent",
            "receipt_footer",
            "public_slug",
            "default_language",
            "low_stock_alerts",
            "auto_backup",
            "updated_at",
        ]
        read_only_fields = ["updated_at"]


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField()
    new_password = serializers.CharField(min_length=8)

    def validate_new_password(self, value):
        validate_password(value)
        return value


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(trim_whitespace=False)
