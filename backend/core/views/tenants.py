"""Multi-tenant platform: restaurants, plans, licences and subscriptions."""
from django.db import transaction
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import PlanInvoice, Restaurant, RestaurantSettings, Role, Subscription, SubscriptionPlan, User
from ..permissions import ModulePermission
from ..serializers_tenancy import PlanInvoiceSerializer, RestaurantSerializer, SubscriptionPlanSerializer
from ..subscriptions import (
    activate_license,
    change_plan,
    manual_extend,
    ensure_subscription,
    new_license_key,
    plan_snapshot,
    seed_plans,
)
from ..tenancy import get_current_restaurant, unscoped_access
from ..utils import audit


def is_platform_admin(user):
    return bool(user and user.is_authenticated and (user.is_superuser or getattr(user, "is_platform_admin", False)))


class RestaurantViewSet(viewsets.ModelViewSet):
    """Only the platform owner manages tenants; a restaurant sees itself."""

    module = "tenants"
    permission_classes = [IsAuthenticated, ModulePermission]
    serializer_class = RestaurantSerializer
    pagination_class = None
    search_fields = ["name", "slug", "owner_name", "phone"]

    def get_queryset(self):
        if is_platform_admin(self.request.user):
            return Restaurant.objects.order_by("name")
        current = get_current_restaurant() or getattr(self.request.user, "restaurant", None)
        return Restaurant.objects.filter(pk=current.pk) if current else Restaurant.objects.none()

    def perform_create(self, serializer):
        if not is_platform_admin(self.request.user):
            raise PermissionDenied("Only the platform owner can add restaurants.")
        with transaction.atomic():
            restaurant = serializer.save()
            settings_obj = RestaurantSettings.load(restaurant)
            settings_obj.name = restaurant.name
            settings_obj.public_slug = restaurant.slug
            settings_obj.phone = restaurant.phone
            settings_obj.email = restaurant.email
            settings_obj.address = restaurant.address
            settings_obj.save()
            subscription = ensure_subscription(restaurant)
            if subscription:
                subscription.license_key = subscription.license_key or new_license_key(subscription.plan)
                subscription.save(update_fields=["license_key"])
            admin_username = (self.request.data.get("admin_username") or "").strip()
            admin_password = self.request.data.get("admin_password") or ""
            if admin_username and admin_password:
                with unscoped_access():
                    if User.objects.filter(username=admin_username).exists():
                        raise ValidationError({"admin_username": "Bu login allaqachon band."})
                User.objects.create_user(
                    username=admin_username,
                    password=admin_password,
                    role=Role.ADMIN,
                    full_name=self.request.data.get("admin_name") or restaurant.name,
                    restaurant=restaurant,
                )
        audit(self.request.user, "tenant.created", "Restaurant", restaurant.id, {"name": restaurant.name}, self.request)
        return Response(self.get_serializer(restaurant).data, status=status.HTTP_201_CREATED)

    def perform_update(self, serializer):
        if not is_platform_admin(self.request.user):
            raise PermissionDenied("Only the platform owner can edit restaurants.")
        restaurant = serializer.save()
        settings_obj = RestaurantSettings.load(restaurant)
        settings_obj.name = restaurant.name
        settings_obj.public_slug = restaurant.slug
        settings_obj.phone = restaurant.phone
        settings_obj.email = restaurant.email
        settings_obj.address = restaurant.address
        settings_obj.save()
        audit(
            self.request.user,
            "tenant.updated",
            "Restaurant",
            restaurant.id,
            {"name": restaurant.name, "slug": restaurant.slug},
            self.request,
        )

    @action(detail=True, methods=["post"], url_path="toggle-active")
    def toggle_active(self, request, pk=None):
        if not is_platform_admin(request.user):
            raise PermissionDenied("Only the platform owner can suspend restaurants.")
        restaurant = self.get_object()
        restaurant.is_active = not restaurant.is_active
        restaurant.save(update_fields=["is_active"])
        audit(request.user, "tenant.toggled", "Restaurant", restaurant.id, {"active": restaurant.is_active}, request)
        return Response(self.get_serializer(restaurant).data)

    @action(detail=True, methods=["post"], url_path="renew")
    def renew(self, request, pk=None):
        if not is_platform_admin(request.user):
            raise PermissionDenied("Only the platform owner can renew a subscription.")
        restaurant = self.get_object()
        plan = SubscriptionPlan.objects.filter(pk=request.data.get("plan")).first()
        if plan is None:
            raise ValidationError({"plan": "Tarif topilmadi."})
        mode = request.data.get("mode") or "extend"
        if mode not in ("extend", "set"):
            raise ValidationError({"mode": "Noto'g'ri rejim. extend yoki set bo'lishi kerak."})
        subscription = ensure_subscription(restaurant, plan)
        months = request.data.get("months") or 1
        if mode == "set":
            # Correction of a mistaken period; the invoice stays untouched.
            subscription, invoice = change_plan(
                subscription, plan, months=months, by=request.user, mode=mode
            )
            action = "tenant.duration_set"
        else:
            # A manual platform grant is not a payment: extend the period and
            # record it in the audit log, never as a PAID invoice.
            subscription = manual_extend(
                subscription,
                plan,
                months=months,
                by=request.user,
                note=f"Platform tomonidan qo'lda uzaytirildi ({months} oy)",
            )
            invoice = None
            action = "tenant.renewed_manual"
        audit(
            request.user,
            action,
            "Subscription",
            subscription.id,
            {"plan": plan.code, "months": months, "mode": mode},
            request,
        )
        return Response(
            {
                "subscription": subscription.as_payload,
                "invoice": PlanInvoiceSerializer(invoice).data if invoice else None,
            }
        )

    @action(detail=True, methods=["delete"], url_path="subscription")
    def delete_subscription(self, request, pk=None):
        if not is_platform_admin(request.user):
            raise PermissionDenied("Only the platform owner can delete a subscription.")
        restaurant = self.get_object()
        subscription = Subscription.objects.filter(restaurant=restaurant).first()
        if subscription is None:
            return Response(status=status.HTTP_204_NO_CONTENT)
        audit(
            request.user,
            "tenant.subscription_deleted",
            "Subscription",
            subscription.id,
            {"plan": subscription.plan.code if subscription.plan_id else None},
            request,
        )
        subscription.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"], url_path="license")
    def rotate_license(self, request, pk=None):
        if not is_platform_admin(request.user):
            raise PermissionDenied("Only the platform owner can issue licences.")
        restaurant = self.get_object()
        subscription = ensure_subscription(restaurant)
        subscription.license_key = new_license_key(subscription.plan)
        subscription.save(update_fields=["license_key", "updated_at"])
        audit(request.user, "tenant.license", "Subscription", subscription.id, {}, request)
        return Response({"license_key": subscription.license_key})


class PlanViewSet(viewsets.ModelViewSet):
    """Public plan catalogue; only the platform owner may edit prices."""

    permission_classes = [IsAuthenticated]
    serializer_class = SubscriptionPlanSerializer
    pagination_class = None
    http_method_names = ["get", "patch", "put", "head", "options"]

    def get_queryset(self):
        seed_plans()
        return SubscriptionPlan.objects.filter(is_active=True)

    def update(self, request, *args, **kwargs):
        if not is_platform_admin(request.user):
            raise PermissionDenied("Only the platform owner can edit plans.")
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        if not is_platform_admin(request.user):
            raise PermissionDenied("Only the platform owner can edit plans.")
        return super().partial_update(request, *args, **kwargs)

    def perform_update(self, serializer):
        plan = serializer.save()
        audit(
            self.request.user,
            "plan.updated",
            "SubscriptionPlan",
            plan.id,
            {"price_monthly": str(plan.price_monthly), "trial_days": plan.trial_days},
            self.request,
        )


class SubscriptionView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        restaurant = get_current_restaurant() or getattr(request.user, "restaurant", None)
        if restaurant is None:
            return Response({"subscription": None, "plans": [], "invoices": []})
        subscription = ensure_subscription(restaurant)
        if subscription is None:
            return Response({"subscription": None, "plans": [], "invoices": []})
        invoices = subscription.invoices.select_related("plan")[:12]
        return Response(
            {
                "restaurant": RestaurantSerializer(restaurant).data,
                "subscription": plan_snapshot(restaurant),
                "invoices": PlanInvoiceSerializer(invoices, many=True).data,
                "plans": SubscriptionPlanSerializer(
                    SubscriptionPlan.objects.filter(is_active=True), many=True
                ).data,
            }
        )

    def post(self, request):
        """Start a renewal for the current restaurant (requires plan change rights)."""
        restaurant = get_current_restaurant() or getattr(request.user, "restaurant", None)
        if restaurant is None or (request.user.role != Role.ADMIN and not request.user.is_superuser):
            raise PermissionDenied("Faqat administrator obunani yangilay oladi.")
        subscription = ensure_subscription(restaurant)
        plan = SubscriptionPlan.objects.filter(pk=request.data.get("plan")).first() or subscription.plan
        months = request.data.get("months") or 1
        subscription, invoice = change_plan(
            subscription, plan, months=months, by=request.user, method=request.data.get("method") or "manual"
        )
        audit(
            request.user,
            "subscription.renewal_requested",
            "Subscription",
            subscription.id,
            {"plan": plan.code, "invoice": invoice.id, "status": invoice.status},
            request,
        )
        return Response(
            {
                "subscription": subscription.as_payload,
                "invoice": PlanInvoiceSerializer(invoice).data,
                "detail": "To'lov tasdiqlangach obuna faollashadi.",
            }
        )


class LicenseActivateView(APIView):
    """Bind a licence key to the signed-in restaurant.

    A key already bound to another restaurant can only be transferred by the
    platform owner; the transfer is written to the audit trail.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):
        restaurant = get_current_restaurant() or getattr(request.user, "restaurant", None)
        if restaurant is None:
            raise ValidationError({"license_key": "Restoran topilmadi."})
        if request.user.role != Role.ADMIN and not is_platform_admin(request.user):
            raise PermissionDenied("Faqat administrator litsenziyani faollashtira oladi.")
        key = (request.data.get("license_key") or "").strip()
        subscription, error, previous = activate_license(
            key, restaurant, allow_transfer=is_platform_admin(request.user)
        )
        if error == "invalid":
            return Response(
                {"license_key": "Litsenziya kaliti topilmadi.", "code": "invalid"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if error == "used":
            return Response(
                {
                    "license_key": "Bu kalit boshqa restoranga biriktirilgan. Faqat platforma administratori o‘tkaza oladi.",
                    "code": "used",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        data = {"license_key": subscription.license_key}
        if previous:
            data["transferred_from"] = previous
        audit(request.user, "subscription.license_activated", "Subscription", subscription.id, data, request)
        return Response({"subscription": plan_snapshot(restaurant)})


class HelpView(APIView):
    """In-app manual in the three supported languages."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({"topics": HELP_TOPICS})


HELP_TOPICS = [
    {
        "id": "start",
        "title": {"uz": "Tez boshlash", "ru": "Быстрый старт", "en": "Quick start"},
        "body": {
            "uz": "1) Sozlamalarda restoran nomi, logo va valyutani kiriting. 2) Kategoriya va mahsulotlarni qo'shing. 3) Stollarni yarating. 4) POS kassada buyurtma oching va to'lovni qabul qiling.",
            "ru": "1) В настройках укажите название, логотип и валюту. 2) Добавьте категории и блюда. 3) Создайте столы. 4) Откройте заказ в POS и примите оплату.",
            "en": "1) Set the restaurant name, logo and currency in Settings. 2) Add categories and products. 3) Create tables. 4) Open an order in POS and take payment.",
        },
    },
    {
        "id": "pos",
        "title": {"uz": "POS va buyurtmalar", "ru": "POS и заказы", "en": "POS and orders"},
        "body": {
            "uz": "Mahsulotni bosib savatga qo'shing, «− 1 +» bilan miqdorni o'zgartiring. Buyurtma zaldagi, olib ketish yoki yetkazib berish bo'lishi mumkin. To'lov naqd yoki karta orqali qabul qilinadi, chek brauzer oynasisiz chop etiladi.",
            "ru": "Нажмите на блюдо, чтобы добавить его в корзину, «− 1 +» меняет количество. Заказ может быть в зале, на вынос или с доставкой. Оплата наличными или картой, чек печатается без всплывающего окна.",
            "en": "Tap a product to add it to the cart, use “− 1 +” to change quantity. Orders can be dine-in, takeaway or delivery. Take cash or card payment; receipts print without a popup window.",
        },
    },
    {
        "id": "menu",
        "title": {"uz": "Menyu va QR", "ru": "Меню и QR", "en": "Menu and QR"},
        "body": {
            "uz": "Menyu public sahifada uch tilda ko'rinadi: /menu. Har bir stol uchun QR kod yaratiladi, mijoz skanerlab o'zi buyurtma berishi mumkin. Mahsulot rasmi va narxini admin panelda o'zgartiring — o'zgarish darhol ko'rinadi.",
            "ru": "Меню доступно публично на трёх языках: /menu. Для каждого стола создаётся QR-код, гость может заказать сам. Фото и цену меняйте в админке — изменения видны сразу.",
            "en": "The public menu is available in three languages at /menu. Every table has a QR code so guests can order themselves. Change photos and prices in the admin panel — updates appear immediately.",
        },
    },
    {
        "id": "hr",
        "title": {"uz": "HR: davomat, smena, oylik", "ru": "HR: явка, смены, зарплата", "en": "HR: attendance, shifts, payroll"},
        "body": {
            "uz": "HR bo'limida kunlik davomatni belgilang (keldi, kechikdi, yo'q, ta'til), haftalik smenalarni rejalashtiring. Hisobotlardagi «Ishchilar oyligi» bo'limida kunlik/haftalik/oylik stavkani kiritib to'lov qiling — to'lov xarajat sifatida moliyaga tushadi.",
            "ru": "В разделе HR отмечайте явку (пришёл, опоздал, отсутствует, отпуск) и планируйте смены. В «Зарплате сотрудников» укажите ставку и выплатите — выплата попадёт в расходы.",
            "en": "In HR mark daily attendance (present, late, absent, leave) and plan weekly shifts. In the salaries report set the daily/weekly/monthly rate and pay — the payment is booked as an expense.",
        },
    },
    {
        "id": "subscription",
        "title": {"uz": "Tarif va litsenziya", "ru": "Тариф и лицензия", "en": "Plan and licence"},
        "body": {
            "uz": "Basic, Standard va Premium tariflari mavjud. Har bir restoran alohida tenant: o'z menyusi, xodimlari va hisobotlari. Litsenziya kaliti Sozlamalar → Obuna bo'limida faollashtiriladi, muddat tugasa faqat o'qish rejimi qoladi.",
            "ru": "Доступны тарифы Basic, Standard и Premium. Каждый ресторан — отдельный тенант со своим меню, сотрудниками и отчётами. Ключ активируется в Настройки → Подписка; после окончания срока остаётся только чтение.",
            "en": "Basic, Standard and Premium plans. Each restaurant is a separate tenant with its own menu, staff and reports. Activate the licence key in Settings → Subscription; after expiry only read access remains.",
        },
    },
    {
        "id": "backup",
        "title": {"uz": "Zaxira va tiklash", "ru": "Резервная копия и восстановление", "en": "Backup and restore"},
        "body": {
            "uz": "Zaxira bo'limida «Yangi zaxira» tugmasi bazani JSON faylga saqlaydi. Tiklash: serverda `python manage.py restore_backup <fayl>`. Har kuni avtomatik zaxira uchun `python manage.py auto_backup` ni cron/kampanchiya orqali rejalashtiring.",
            "ru": "В разделе «Резерв» кнопка «Новая копия» сохраняет базу в JSON. Восстановление: `python manage.py restore_backup <файл>`. Автоматически — `python manage.py auto_backup` по cron.",
            "en": "In Backup, “New backup” dumps the database to JSON. Restore with `python manage.py restore_backup <file>`. Schedule `python manage.py auto_backup` with cron for daily copies.",
        },
    },
]
