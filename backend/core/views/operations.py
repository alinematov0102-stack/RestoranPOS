from datetime import timedelta
from decimal import Decimal

from django.db.models import Count, F, Q, Sum
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from ..closing import close_day, close_pending_days
from ..models import Customer, DailyClosure, Ingredient, Order, Role, StockMovement, Transaction
from ..permissions import ModulePermission
from ..serializers import (
    CustomerSerializer,
    IngredientSerializer,
    StockMovementSerializer,
    TransactionSerializer,
)
from ..utils import audit


class CustomerViewSet(viewsets.ModelViewSet):
    module = "customers"
    permission_classes = [IsAuthenticated, ModulePermission]
    serializer_class = CustomerSerializer
    search_fields = ["name", "phone", "email"]
    ordering_fields = ["name", "created_at", "total_spent"]
    ordering = ["-created_at"]

    def get_queryset(self):
        return Customer.objects.annotate(orders_count=Count("orders"))

    def perform_create(self, serializer):
        customer = serializer.save()
        audit(self.request.user, "customer.created", "Customer", customer.id, {"name": customer.name}, self.request)

    def perform_destroy(self, instance):
        if self.request.user.role not in (Role.ADMIN, Role.MANAGER):
            raise PermissionDenied("Only managers and admins can delete customers.")
        instance.delete()


class IngredientViewSet(viewsets.ModelViewSet):
    module = "inventory"
    permission_classes = [IsAuthenticated, ModulePermission]
    serializer_class = IngredientSerializer
    pagination_class = None
    search_fields = ["name"]
    ordering_fields = ["name", "stock"]

    def get_queryset(self):
        qs = Ingredient.objects.filter(is_active=True)
        if self.request.query_params.get("low") == "1":
            qs = qs.filter(stock__lte=F("min_stock"))
        return qs.order_by("name")

    def perform_create(self, serializer):
        ingredient = serializer.save()
        audit(self.request.user, "ingredient.created", "Ingredient", ingredient.id, {}, self.request)

    @action(detail=False, methods=["get"], url_path="low-stock")
    def low_stock(self, request):
        qs = Ingredient.objects.filter(is_active=True, stock__lte=F("min_stock")).order_by("stock")
        return Response({"results": IngredientSerializer(qs, many=True).data, "count": qs.count()})


class StockMovementViewSet(viewsets.ModelViewSet):
    module = "inventory"
    permission_classes = [IsAuthenticated, ModulePermission]
    serializer_class = StockMovementSerializer
    http_method_names = ["get", "post", "head", "options"]
    search_fields = ["ingredient__name", "note"]
    ordering = ["-created_at"]

    def get_queryset(self):
        qs = StockMovement.objects.select_related("ingredient", "created_by", "order")
        if self.request.query_params.get("ingredient"):
            qs = qs.filter(ingredient_id=self.request.query_params["ingredient"])
        return qs

    def create(self, request, *args, **kwargs):
        serializer = StockMovementSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        movement_type = serializer.validated_data["type"]
        quantity = serializer.validated_data["quantity"]
        ingredient = serializer.validated_data["ingredient"]
        if quantity <= 0:
            raise ValidationError({"quantity": "Quantity must be greater than zero."})

        from django.db import transaction

        with transaction.atomic():
            locked = Ingredient.objects.select_for_update().get(pk=ingredient.pk)
            if movement_type == StockMovement.Type.IN:
                locked.stock += quantity
            elif movement_type in (StockMovement.Type.OUT, StockMovement.Type.WASTE):
                if locked.stock < quantity:
                    raise ValidationError({"quantity": "Not enough stock on hand."})
                locked.stock -= quantity
            elif movement_type == StockMovement.Type.ADJUST:
                locked.stock = quantity
            locked.save(update_fields=["stock", "updated_at"])
            movement = serializer.save(ingredient=locked, created_by=request.user)
        audit(
            request.user,
            "stock.movement",
            "StockMovement",
            movement.id,
            {"type": movement_type, "quantity": str(quantity)},
            request,
        )
        return Response(StockMovementSerializer(movement).data, status=status.HTTP_201_CREATED)


class TransactionViewSet(viewsets.ModelViewSet):
    module = "finance"
    permission_classes = [IsAuthenticated, ModulePermission]
    serializer_class = TransactionSerializer
    search_fields = ["description", "category"]
    ordering = ["-occurred_on", "-id"]

    def get_queryset(self):
        qs = Transaction.objects.select_related("created_by", "order")
        params = self.request.query_params
        if params.get("type"):
            qs = qs.filter(type=params["type"])
        date_from = parse_date(params.get("date_from") or "")
        date_to = parse_date(params.get("date_to") or "")
        if date_from:
            qs = qs.filter(occurred_on__gte=date_from)
        if date_to:
            qs = qs.filter(occurred_on__lte=date_to)
        return qs

    def perform_create(self, serializer):
        transaction = serializer.save(
            created_by=self.request.user,
            occurred_on=serializer.validated_data.get("occurred_on") or timezone.localdate(),
        )
        audit(self.request.user, "finance.transaction", "Transaction", transaction.id, {"type": transaction.type}, self.request)

    def perform_destroy(self, instance):
        if self.request.user.role not in (Role.ADMIN, Role.MANAGER):
            raise PermissionDenied("Only managers and admins can delete transactions.")
        if instance.order_id:
            raise ValidationError({"detail": "Order payments are removed through refunds, not here."})
        instance.delete()


class FinanceSummaryView(APIView):
    module = "finance"
    permission_classes = [IsAuthenticated, ModulePermission]

    def get(self, request):
        today = timezone.localdate()
        date_from = parse_date(request.query_params.get("date_from") or "") or today.replace(day=1)
        date_to = parse_date(request.query_params.get("date_to") or "") or today
        qs = Transaction.objects.filter(occurred_on__gte=date_from, occurred_on__lte=date_to)
        income = qs.filter(type=Transaction.Type.INCOME).aggregate(total=Sum("amount"))["total"] or Decimal("0")
        expense = qs.filter(type=Transaction.Type.EXPENSE).aggregate(total=Sum("amount"))["total"] or Decimal("0")
        by_category = list(
            qs.values("type", "category").annotate(total=Sum("amount")).order_by("-total")[:20]
        )
        daily = list(
            qs.values("occurred_on")
            .annotate(
                income=Sum("amount", filter=Q(type=Transaction.Type.INCOME), default=Decimal("0")),
                expense=Sum("amount", filter=Q(type=Transaction.Type.EXPENSE), default=Decimal("0")),
            )
            .order_by("occurred_on")
        )
        return Response(
            {
                "date_from": date_from,
                "date_to": date_to,
                "income": str(income),
                "expense": str(expense),
                "net": str(income - expense),
                "by_category": by_category,
                "daily": daily,
                "orders_paid": Order.objects.filter(
                    payment_status=Order.PaymentStatus.PAID,
                    created_at__date__gte=date_from,
                    created_at__date__lte=date_to,
                ).count(),
            }
        )


class DailyCloseView(APIView):
    module = "finance"
    permission_classes = [IsAuthenticated, ModulePermission]

    def post(self, request):
        if request.user.role not in (Role.ADMIN, Role.MANAGER) and not request.user.is_superuser:
            raise PermissionDenied("Only managers and admins can close the day.")
        raw_date = request.data.get("date")
        if raw_date:
            day = parse_date(str(raw_date))
            if not day:
                raise ValidationError({"date": "Expected YYYY-MM-DD."})
            try:
                closure, created = close_day(day, user=request.user, force=bool(request.data.get("force")))
            except ValueError as exc:
                raise ValidationError({"date": str(exc)}) from exc
            closed = [closure] if created else []
            already = bool(closure and not created)
        else:
            closed = close_pending_days(user=request.user)
            already = False
        total = sum((closure.amount for closure in closed), start=Decimal("0"))
        return Response(
            {
                "closed": [
                    {
                        "date": closure.closing_date,
                        "amount": str(closure.amount),
                        "orders_count": closure.orders_count,
                    }
                    for closure in closed
                ],
                "count": len(closed),
                "total": str(total),
                "already_closed": already,
                "last_closure": DailyClosure.objects.values(
                    "closing_date", "amount", "orders_count", "created_at"
                ).first(),
            }
        )
