import uuid
from decimal import Decimal

from django.contrib.auth.models import AbstractUser
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.utils import timezone


class Role(models.TextChoices):
    ADMIN = "admin", "Administrator"
    MANAGER = "manager", "Manager"
    CASHIER = "cashier", "Cashier"
    WAITER = "waiter", "Waiter"
    KITCHEN = "kitchen", "Kitchen"


class SalaryType(models.TextChoices):
    DAILY = "daily", "Daily"
    WEEKLY = "weekly", "Weekly"
    MONTHLY = "monthly", "Monthly"


class User(AbstractUser):
    """Staff account. Username is the login, role drives server-side access."""

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.WAITER, db_index=True)
    full_name = models.CharField(max_length=150, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    language = models.CharField(max_length=5, default="uz")
    salary_type = models.CharField(max_length=10, choices=SalaryType.choices, default=SalaryType.MONTHLY)
    salary_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    extra_modules = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["full_name", "username"]

    @property
    def display_name(self):
        return self.full_name or self.username

    @property
    def initials(self):
        parts = (self.full_name or self.username).split()
        return "".join(part[:1].upper() for part in parts[:2]) or "?"


class Category(models.Model):
    name_uz = models.CharField(max_length=120)
    name_ru = models.CharField(max_length=120, blank=True)
    name_en = models.CharField(max_length=120, blank=True)
    slug = models.SlugField(max_length=140, unique=True)
    icon = models.CharField(max_length=40, blank=True)
    sort_order = models.IntegerField(default=0)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["sort_order", "name_uz"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name_uz


class Product(models.Model):
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="products")
    name_uz = models.CharField(max_length=150)
    name_ru = models.CharField(max_length=150, blank=True)
    name_en = models.CharField(max_length=150, blank=True)
    description_uz = models.TextField(blank=True)
    description_ru = models.TextField(blank=True)
    description_en = models.TextField(blank=True)
    price = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0"))])
    cost_price = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    sku = models.CharField(max_length=60, blank=True)
    image = models.FileField(upload_to="products/%Y/%m/", blank=True, null=True)
    external_image_url = models.URLField(max_length=1000, blank=True)
    model_3d = models.FileField(upload_to="models/%Y/%m/", blank=True, null=True)
    is_available = models.BooleanField(default=True, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)
    prep_minutes = models.PositiveSmallIntegerField(default=10)
    sort_order = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sort_order", "name_uz"]
        indexes = [models.Index(fields=["category", "is_available"])]

    def __str__(self):
        return self.name_uz


class Ingredient(models.Model):
    name = models.CharField(max_length=150)
    unit = models.CharField(max_length=20, default="g")
    stock = models.DecimalField(max_digits=12, decimal_places=3, default=Decimal("0"))
    min_stock = models.DecimalField(max_digits=12, decimal_places=3, default=Decimal("0"))
    cost_per_unit = models.DecimalField(max_digits=12, decimal_places=4, default=Decimal("0"))
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.unit})"

    @property
    def is_low(self):
        return self.stock <= self.min_stock


class RecipeItem(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="recipe")
    ingredient = models.ForeignKey(Ingredient, on_delete=models.PROTECT, related_name="recipes")
    quantity = models.DecimalField(max_digits=12, decimal_places=3, default=Decimal("0"))

    class Meta:
        unique_together = [("product", "ingredient")]

    def __str__(self):
        return f"{self.product} · {self.ingredient} × {self.quantity}"


class RestaurantTable(models.Model):
    class Status(models.TextChoices):
        FREE = "free", "Free"
        OCCUPIED = "occupied", "Occupied"
        RESERVED = "reserved", "Reserved"

    number = models.CharField(max_length=20, unique=True)
    seats = models.PositiveSmallIntegerField(default=4)
    zone = models.CharField(max_length=60, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.FREE, db_index=True)
    qr_token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["number"]

    def __str__(self):
        return f"Table {self.number}"


class Reservation(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        CONFIRMED = "confirmed", "Confirmed"
        SEATED = "seated", "Seated"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=30)
    email = models.EmailField(blank=True)
    date = models.DateField(db_index=True)
    time = models.TimeField()
    guests = models.PositiveSmallIntegerField(default=2, validators=[MinValueValidator(1)])
    table = models.ForeignKey(
        RestaurantTable, on_delete=models.SET_NULL, null=True, blank=True, related_name="reservations"
    )
    note = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["date", "time", "id"]
        indexes = [
            models.Index(fields=["date", "status"]),
            models.Index(fields=["phone"]),
        ]

    def __str__(self):
        return f"{self.name} · {self.date} {self.time:%H:%M}"


class Customer(models.Model):
    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=30, blank=True, null=True, unique=True)
    email = models.EmailField(blank=True)
    notes = models.TextField(blank=True)
    visits = models.PositiveIntegerField(default=0)
    total_spent = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0"))
    bonus_points = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["name"])]

    def __str__(self):
        return f"{self.name} {self.phone or ''}".strip()


class OrderSequence(models.Model):
    date = models.DateField(unique=True)
    last_number = models.PositiveIntegerField(default=0)


class Order(models.Model):
    class Type(models.TextChoices):
        DINE_IN = "dine_in", "Dine in"
        TAKEAWAY = "takeaway", "Takeaway"
        DELIVERY = "delivery", "Delivery"

    class Status(models.TextChoices):
        NEW = "new", "New"
        ACCEPTED = "accepted", "Accepted"
        PREPARING = "preparing", "Preparing"
        READY = "ready", "Ready"
        DELIVERING = "delivering", "Delivering"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    class PaymentStatus(models.TextChoices):
        UNPAID = "unpaid", "Unpaid"
        PAID = "paid", "Paid"
        REFUNDED = "refunded", "Refunded"

    class Source(models.TextChoices):
        POS = "pos", "POS"
        ADMIN = "admin", "Admin"
        QR = "qr", "QR menu"
        WEB = "web", "Website"
        MOBILE = "mobile", "Mobile app"

    number = models.CharField(max_length=24, unique=True, editable=False)
    client_uuid = models.UUIDField(null=True, blank=True, unique=True)
    type = models.CharField(max_length=20, choices=Type.choices, default=Type.DINE_IN, db_index=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NEW, db_index=True)
    payment_status = models.CharField(
        max_length=20, choices=PaymentStatus.choices, default=PaymentStatus.UNPAID, db_index=True
    )
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.POS)

    table = models.ForeignKey(RestaurantTable, on_delete=models.SET_NULL, null=True, blank=True, related_name="orders")
    customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, null=True, blank=True, related_name="orders")
    customer_name = models.CharField(max_length=150, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    address = models.TextField(blank=True)

    waiter = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="served_orders"
    )
    cashier = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="cashier_orders"
    )

    subtotal = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    discount_percent = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0"))
    discount_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    service_fee = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    delivery_fee = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    total = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    paid_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))

    note = models.TextField(blank=True)
    cancel_reason = models.CharField(max_length=255, blank=True)

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    ready_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "created_at"]),
            models.Index(fields=["type", "status"]),
            models.Index(fields=["payment_status", "created_at"]),
        ]

    def __str__(self):
        return f"#{self.number}"

    def save(self, *args, **kwargs):
        if not self.number:
            self.number = self._next_number()
        super().save(*args, **kwargs)

    @staticmethod
    def _next_number():
        today = timezone.localdate()
        with transaction.atomic():
            seq, _ = OrderSequence.objects.select_for_update().get_or_create(date=today)
            seq.last_number += 1
            seq.save(update_fields=["last_number"])
            return f"{today:%y%m%d}-{seq.last_number:04d}"

    def recalculate(self):
        subtotal = sum((item.price * item.quantity for item in self.items.all()), Decimal("0"))
        discount = (subtotal * self.discount_percent / Decimal("100")).quantize(Decimal("0.01"))
        discount += self.discount_amount
        discount = min(discount, subtotal)
        fee = Decimal("0")
        if self.type == Order.Type.DINE_IN and self.service_fee == 0:
            percent = RestaurantSettings.load().service_fee_percent
            fee = (subtotal * percent / Decimal("100")).quantize(Decimal("0.01"))
        else:
            fee = self.service_fee
        self.subtotal = subtotal
        self.service_fee = fee
        self.total = subtotal - discount + fee + self.delivery_fee
        if self.total < 0:
            self.total = Decimal("0")
        self.save(update_fields=["subtotal", "service_fee", "total", "updated_at"])
        return self.total


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True, blank=True, related_name="order_items")
    name = models.CharField(max_length=150)
    price = models.DecimalField(max_digits=12, decimal_places=2)
    quantity = models.PositiveIntegerField(default=1)
    note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["id"]
        indexes = [models.Index(fields=["order"])]

    @property
    def line_total(self):
        return self.price * self.quantity

    def __str__(self):
        return f"{self.name} × {self.quantity}"


class Payment(models.Model):
    class Method(models.TextChoices):
        CASH = "cash", "Cash"
        CARD = "card", "Card"
        OTHER = "other", "Other"

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="payments")
    method = models.CharField(max_length=20, choices=Method.choices, default=Method.CASH)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    received = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    change = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    is_refunded = models.BooleanField(default=False)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"#{self.order_id} {self.method} {self.amount}"


class Transaction(models.Model):
    class Type(models.TextChoices):
        INCOME = "income", "Income"
        EXPENSE = "expense", "Expense"

    type = models.CharField(max_length=20, choices=Type.choices, db_index=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    category = models.CharField(max_length=60, blank=True)
    description = models.CharField(max_length=255, blank=True)
    employee = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="salary_payments"
    )
    salary_kind = models.CharField(max_length=10, choices=SalaryType.choices, blank=True)
    order = models.ForeignKey(Order, on_delete=models.SET_NULL, null=True, blank=True, related_name="transactions")
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    occurred_on = models.DateField(default=timezone.localdate, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-occurred_on", "-id"]
        indexes = [models.Index(fields=["type", "occurred_on"])]

    def __str__(self):
        return f"{self.type} {self.amount}"


class DailyClosure(models.Model):
    """Frozen daily sales snapshot; payments are already booked as transactions."""

    closing_date = models.DateField(unique=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0"))
    orders_count = models.PositiveIntegerField(default=0)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-closing_date"]

    def __str__(self):
        return f"{self.closing_date}: {self.amount}"


class StockMovement(models.Model):
    class Type(models.TextChoices):
        IN = "in", "Stock in"
        OUT = "out", "Stock out"
        WASTE = "waste", "Waste"
        ADJUST = "adjust", "Adjustment"

    ingredient = models.ForeignKey(Ingredient, on_delete=models.CASCADE, related_name="movements")
    type = models.CharField(max_length=20, choices=Type.choices)
    quantity = models.DecimalField(max_digits=12, decimal_places=3)
    note = models.CharField(max_length=255, blank=True)
    order = models.ForeignKey(Order, on_delete=models.SET_NULL, null=True, blank=True, related_name="stock_movements")
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["ingredient", "created_at"])]

    def __str__(self):
        return f"{self.ingredient} {self.type} {self.quantity}"


class AuditLog(models.Model):
    actor = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="audit_logs")
    action = models.CharField(max_length=60, db_index=True)
    entity = models.CharField(max_length=60, blank=True)
    entity_id = models.CharField(max_length=60, blank=True)
    data = models.JSONField(default=dict, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["action", "created_at"])]

    def __str__(self):
        return f"{self.action} {self.entity}#{self.entity_id}"


class Notification(models.Model):
    """In-app notification; user=None means broadcast to all staff."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True, related_name="notifications")
    kind = models.CharField(max_length=40, default="info")
    title = models.CharField(max_length=150)
    body = models.CharField(max_length=255, blank=True)
    data = models.JSONField(default=dict, blank=True)
    is_read = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title


class RestaurantSettings(models.Model):
    name = models.CharField(max_length=150, default="Restoran3D")
    logo = models.ImageField(upload_to="restaurant/branding/", blank=True, null=True)
    legal_name = models.CharField(max_length=200, blank=True)
    address = models.CharField(max_length=255, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    email = models.EmailField(blank=True)
    currency = models.CharField(max_length=8, default="UZS")
    tax_percent = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("12"))
    service_fee_percent = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0"))
    receipt_footer = models.CharField(max_length=255, blank=True, default="Rahmat! / Спасибо! / Thank you!")
    public_slug = models.SlugField(max_length=80, default="restoran3d")
    default_language = models.CharField(max_length=5, default="uz")
    low_stock_alerts = models.BooleanField(default=True)
    auto_backup = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "restaurant settings"

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj
