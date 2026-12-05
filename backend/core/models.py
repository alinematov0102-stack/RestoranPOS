import uuid
from datetime import time
from decimal import Decimal

from django.contrib.auth.models import AbstractUser, UserManager as DjangoUserManager
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.utils import timezone
from django.utils.text import slugify

from .tenancy import TenantManager, current_restaurant_id, scope_to_tenant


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


class Restaurant(models.Model):
    """A tenant: one restaurant with its own staff, menu, sales and plan."""

    name = models.CharField(max_length=150)
    slug = models.SlugField(max_length=80, unique=True, blank=True)
    owner_name = models.CharField(max_length=150, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    email = models.EmailField(blank=True)
    address = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name)[:70] or "restaurant"
            slug, index = base, 2
            while Restaurant.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base}-{index}"
                index += 1
            self.slug = slug
        super().save(*args, **kwargs)


class SubscriptionPlan(models.Model):
    class Tier(models.TextChoices):
        BASIC = "basic", "Basic"
        STANDARD = "standard", "Standard"
        PREMIUM = "premium", "Premium"

    code = models.SlugField(max_length=30, unique=True)
    name = models.CharField(max_length=80)
    tier = models.CharField(max_length=20, choices=Tier.choices, default=Tier.BASIC)
    price_monthly = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    trial_days = models.PositiveSmallIntegerField(
        default=14, help_text="Free days granted when a new restaurant starts its trial."
    )
    max_staff = models.PositiveIntegerField(default=5)
    max_products = models.PositiveIntegerField(default=50)
    max_tables = models.PositiveIntegerField(default=10)
    modules = models.JSONField(default=list, blank=True)
    features = models.JSONField(default=list, blank=True)
    sort_order = models.IntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["sort_order", "price_monthly"]
        indexes = [models.Index(fields=["tier"])]

    def __str__(self):
        return f"{self.name} ({self.price_monthly})"

    @property
    def normalized_modules(self):
        return set(self.modules or [])

    @property
    def as_payload(self):
        return {
            "id": self.id,
            "code": self.code,
            "name": self.name,
            "tier": self.tier,
            "price_monthly": str(self.price_monthly),
            "trial_days": self.trial_days,
            "max_staff": self.max_staff,
            "max_products": self.max_products,
            "max_tables": self.max_tables,
            "modules": list(self.modules or []),
            "features": list(self.features or []),
        }


class Subscription(models.Model):
    class Status(models.TextChoices):
        TRIAL = "trial", "Trial"
        ACTIVE = "active", "Active"
        PAST_DUE = "past_due", "Past due"
        CANCELLED = "cancelled", "Cancelled"
        EXPIRED = "expired", "Expired"

    restaurant = models.OneToOneField(Restaurant, on_delete=models.CASCADE, related_name="subscription")
    plan = models.ForeignKey(SubscriptionPlan, on_delete=models.PROTECT, related_name="subscriptions")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.TRIAL, db_index=True)
    license_key = models.CharField(max_length=64, unique=True, blank=True, db_index=True)
    period_start = models.DateField(default=timezone.localdate)
    current_period_end = models.DateField(default=timezone.localdate, db_index=True)
    auto_renew = models.BooleanField(default=True)
    note = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.restaurant} · {self.plan} · {self.status}"

    @property
    def is_current(self):
        return (
            self.status in (self.Status.TRIAL, self.Status.ACTIVE)
            and self.current_period_end >= timezone.localdate()
        )

    @property
    def days_left(self):
        return (self.current_period_end - timezone.localdate()).days

    @property
    def as_payload(self):
        return {
            "id": self.id,
            "status": self.status,
            "is_current": self.is_current,
            "days_left": self.days_left,
            "license_key": self.license_key,
            "period_start": self.period_start.isoformat(),
            "current_period_end": self.current_period_end.isoformat(),
            "auto_renew": self.auto_renew,
            "note": self.note,
            "plan": self.plan.as_payload if self.plan_id else None,
        }


class PlanInvoice(models.Model):
    """Subscription payment / renewal record."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PAID = "paid", "Paid"
        FAILED = "failed", "Failed"
        REFUNDED = "refunded", "Refunded"

    subscription = models.ForeignKey(Subscription, on_delete=models.CASCADE, related_name="invoices")
    plan = models.ForeignKey(SubscriptionPlan, on_delete=models.PROTECT, related_name="invoices")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    months = models.PositiveSmallIntegerField(default=1)
    period_start = models.DateField()
    period_end = models.DateField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    method = models.CharField(max_length=30, blank=True)
    reference = models.CharField(max_length=120, blank=True)
    created_by = models.ForeignKey(
        "core.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="plan_invoices"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.subscription} · {self.amount}"


class PaymentEvent(models.Model):
    """A verified payment webhook delivery; ``event_id`` makes retries no-ops."""

    event_id = models.CharField(max_length=120, unique=True)
    kind = models.CharField(max_length=40, blank=True)
    invoice = models.ForeignKey(
        PlanInvoice, on_delete=models.SET_NULL, null=True, blank=True, related_name="payment_events"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.event_id


class WebSocketTicket(models.Model):
    """Single-use, short-lived ticket that authorises one WebSocket connection.

    Clients exchange their access token for a ticket over a normal authenticated
    request, so the JWT never travels in a WebSocket URL (where it would land in
    proxy and server logs). The stored digest is the hash of the ticket: a
    database leak does not expose usable tickets.
    """

    digest = models.CharField(max_length=64, unique=True)
    user = models.ForeignKey("core.User", on_delete=models.CASCADE, related_name="ws_tickets")
    expires_at = models.DateTimeField(db_index=True)
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"ticket {self.digest[:8]}…"


class TenantModel(models.Model):
    """Base for every row that belongs to exactly one restaurant."""

    restaurant = models.ForeignKey(
        Restaurant,
        on_delete=models.CASCADE,
        related_name="%(app_label)s_%(class)s_set",
        null=True,
        blank=True,
        default=current_restaurant_id,
        db_index=True,
    )

    objects = TenantManager()

    class Meta:
        abstract = True


class TenantSubject(models.Model):
    """Base for tenant rows that link a user to another tenant row (attendance, shifts)."""

    restaurant = models.ForeignKey(
        Restaurant,
        on_delete=models.CASCADE,
        related_name="%(app_label)s_%(class)s_set",
        null=True,
        blank=True,
        default=current_restaurant_id,
        db_index=True,
    )

    objects = TenantManager()

    class Meta:
        abstract = True


class TenantUserManager(DjangoUserManager):
    def get_queryset(self):
        return scope_to_tenant(super().get_queryset())


class User(TenantModel, AbstractUser):
    """Staff account. Username is the login, role drives server-side access."""

    objects = TenantUserManager()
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


class Category(TenantModel):
    name_uz = models.CharField(max_length=120)
    name_ru = models.CharField(max_length=120, blank=True)
    name_en = models.CharField(max_length=120, blank=True)
    slug = models.SlugField(max_length=140)
    icon = models.CharField(max_length=40, blank=True)
    sort_order = models.IntegerField(default=0)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["sort_order", "name_uz"]
        verbose_name_plural = "categories"
        unique_together = [("restaurant", "slug")]

    def __str__(self):
        return self.name_uz


class Product(TenantModel):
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


class Ingredient(TenantModel):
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


class RestaurantTable(TenantModel):
    class Status(models.TextChoices):
        FREE = "free", "Free"
        OCCUPIED = "occupied", "Occupied"
        RESERVED = "reserved", "Reserved"

    number = models.CharField(max_length=20)
    seats = models.PositiveSmallIntegerField(default=4)
    zone = models.CharField(max_length=60, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.FREE, db_index=True)
    qr_token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["number"]
        unique_together = [("restaurant", "number")]

    def __str__(self):
        return f"Table {self.number}"


class Reservation(TenantModel):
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


class Customer(TenantModel):
    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=30, blank=True, null=True)
    email = models.EmailField(blank=True)
    notes = models.TextField(blank=True)
    visits = models.PositiveIntegerField(default=0)
    total_spent = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0"))
    bonus_points = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["name"])]
        unique_together = [("restaurant", "phone")]

    def __str__(self):
        return f"{self.name} {self.phone or ''}".strip()


class OrderSequence(TenantModel):
    date = models.DateField()
    last_number = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = [("restaurant", "date")]
        ordering = ["date"]


class Order(TenantModel):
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


class Transaction(TenantModel):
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


class DailyClosure(TenantModel):
    """Frozen daily sales snapshot; payments are already booked as transactions."""

    closing_date = models.DateField()
    amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0"))
    orders_count = models.PositiveIntegerField(default=0)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-closing_date"]
        unique_together = [("restaurant", "closing_date")]

    def __str__(self):
        return f"{self.closing_date}: {self.amount}"


class StockMovement(TenantModel):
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


class AuditLog(TenantModel):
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


class Notification(TenantModel):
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
    restaurant = models.OneToOneField(
        Restaurant, on_delete=models.CASCADE, related_name="restaurant_settings", null=True, blank=True
    )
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

    @classmethod
    def load(cls, restaurant=None):
        """One settings row per restaurant (the active tenant by default)."""
        from .tenancy import get_current_restaurant

        restaurant = restaurant or get_current_restaurant()
        if restaurant is None:
            return cls.objects.order_by("pk").first() or cls()
        obj, _ = cls.objects.get_or_create(restaurant=restaurant)
        return obj


class RestaurantTheme(models.Model):
    """Brand colours chosen by each restaurant (light and dark palettes).

    Palettes are validated by ``core.theming`` so a tenant can only store HEX
    colours and known keys; defaults come from that module. This row is never
    readable or writable across restaurants.
    """

    class Mode(models.TextChoices):
        LIGHT = "light", "Light"
        DARK = "dark", "Dark"
        SYSTEM = "system", "System"

    restaurant = models.OneToOneField(
        Restaurant, on_delete=models.CASCADE, related_name="theme", null=True, blank=True
    )
    mode = models.CharField(max_length=10, choices=Mode.choices, default=Mode.SYSTEM)
    template = models.CharField(max_length=30, default="classic-green")
    light = models.JSONField(default=dict, blank=True)
    dark = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Theme · {self.restaurant or 'platform'}"

    @classmethod
    def load(cls, restaurant=None):
        from .tenancy import get_current_restaurant

        restaurant = restaurant or get_current_restaurant()
        if restaurant is None:
            return cls()
        obj, _ = cls.objects.get_or_create(restaurant=restaurant)
        return obj

    @property
    def as_payload(self):
        from .theming import default_palette

        return {
            "mode": self.mode,
            "template": self.template,
            "light": {**default_palette("light"), **(self.light or {})},
            "dark": {**default_palette("dark"), **(self.dark or {})},
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class Attendance(TenantSubject):
    """Daily attendance; drives payroll for hourly/daily staff."""

    class Status(models.TextChoices):
        PRESENT = "present", "Present"
        LATE = "late", "Late"
        ABSENT = "absent", "Absent"
        LEAVE = "leave", "Leave"
        DAY_OFF = "day_off", "Day off"

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="attendance")
    date = models.DateField(default=timezone.localdate, db_index=True)
    check_in = models.TimeField(null=True, blank=True)
    check_out = models.TimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PRESENT, db_index=True)
    note = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="attendance_created"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "user__full_name"]
        unique_together = [("restaurant", "user", "date")]
        indexes = [models.Index(fields=["date", "status"])]

    def __str__(self):
        return f"{self.user} {self.date} {self.status}"

    @property
    def hours(self):
        if not self.check_in or not self.check_out:
            return Decimal("0")
        start = self.check_in.hour * 60 + self.check_in.minute
        end = self.check_out.hour * 60 + self.check_out.minute
        if end < start:
            end += 24 * 60
        return (Decimal(end - start) / Decimal("60")).quantize(Decimal("0.01"))


class Shift(TenantSubject):
    """Planned shift per staff member; attendance records what actually happened."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="shifts")
    date = models.DateField(default=timezone.localdate, db_index=True)
    start_time = models.TimeField(default=time(9, 0))
    end_time = models.TimeField(default=time(18, 0))
    role_note = models.CharField(max_length=120, blank=True)
    is_published = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="shifts_created"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["date", "start_time", "user__full_name"]
        indexes = [models.Index(fields=["date"])]

    def __str__(self):
        return f"{self.user} {self.date} {self.start_time:%H:%M}-{self.end_time:%H:%M}"

    @property
    def hours(self):
        start = self.start_time.hour * 60 + self.start_time.minute
        end = self.end_time.hour * 60 + self.end_time.minute
        if end < start:
            end += 24 * 60
        return (Decimal(end - start) / Decimal("60")).quantize(Decimal("0.01"))
