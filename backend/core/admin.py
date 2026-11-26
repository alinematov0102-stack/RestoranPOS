from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import (
    AuditLog,
    Category,
    Customer,
    DailyClosure,
    Ingredient,
    Notification,
    Order,
    OrderItem,
    Payment,
    Product,
    Reservation,
    RestaurantSettings,
    RestaurantTable,
    StockMovement,
    Transaction,
    User,
)


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    fieldsets = BaseUserAdmin.fieldsets + (
        ("Restoran3D", {"fields": ("role", "full_name", "phone", "language", "extra_modules")}),
    )
    list_display = ("username", "full_name", "role", "is_active", "is_staff")
    list_filter = ("role", "is_active", "is_staff")


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0


class PaymentInline(admin.TabularInline):
    model = Payment
    extra = 0


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("number", "type", "status", "payment_status", "total", "created_at")
    list_filter = ("status", "type", "payment_status")
    search_fields = ("number", "customer_name", "phone")
    inlines = [OrderItemInline, PaymentInline]


admin.site.register(Category)
admin.site.register(Product)
admin.site.register(RestaurantTable)
admin.site.register(Reservation)
admin.site.register(Customer)
admin.site.register(Ingredient)
admin.site.register(Transaction)
admin.site.register(DailyClosure)
admin.site.register(StockMovement)
admin.site.register(AuditLog)
admin.site.register(Notification)
admin.site.register(RestaurantSettings)

admin.site.site_header = "Restoran3D administration"
admin.site.site_title = "Restoran3D"
