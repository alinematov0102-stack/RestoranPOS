from datetime import datetime, time

from django.db.models import Prefetch, Q, Sum
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import Order, OrderItem, Payment, RestaurantSettings, Role
from ..permissions import ModulePermission, has_module
from ..serializers import (
    CancelSerializer,
    OrderCreateSerializer,
    OrderItemSerializer,
    OrderListSerializer,
    OrderSerializer,
    PaySerializer,
    StatusUpdateSerializer,
)
from ..services import (
    create_order,
    pay_order,
    refund_order,
    transition_order,
)
from ..utils import audit, labels_for

STATUS_ACTORS = {
    Order.Status.ACCEPTED: {Role.ADMIN, Role.MANAGER, Role.CASHIER, Role.WAITER, Role.KITCHEN},
    Order.Status.PREPARING: {Role.ADMIN, Role.MANAGER, Role.KITCHEN},
    Order.Status.READY: {Role.ADMIN, Role.MANAGER, Role.KITCHEN},
    Order.Status.DELIVERING: {Role.ADMIN, Role.MANAGER, Role.WAITER, Role.CASHIER},
    Order.Status.COMPLETED: {Role.ADMIN, Role.MANAGER, Role.CASHIER, Role.WAITER},
    Order.Status.CANCELLED: {Role.ADMIN, Role.MANAGER},
}


class OrderViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAuthenticated, ModulePermission]
    module = "orders"
    search_fields = ["number", "customer_name", "phone", "table__number"]
    ordering_fields = ["created_at", "total", "status"]
    ordering = ["-created_at"]

    def get_serializer_class(self):
        if self.action == "list":
            return OrderListSerializer
        return OrderSerializer

    def get_queryset(self):
        items = OrderItem.objects.select_related("product")
        payments = Payment.objects.select_related("created_by")
        qs = (
            Order.objects.select_related("table", "customer", "waiter", "cashier")
            .prefetch_related(Prefetch("items", queryset=items), Prefetch("payments", queryset=payments))
            .annotate(items_count=Sum("items__quantity"))
        )
        params = self.request.query_params
        if params.get("status"):
            statuses = [value for value in params["status"].split(",") if value]
            qs = qs.filter(status__in=statuses)
        if params.get("type"):
            qs = qs.filter(type=params["type"])
        if params.get("payment_status"):
            qs = qs.filter(payment_status=params["payment_status"])
        if params.get("table"):
            qs = qs.filter(table_id=params["table"])
        if params.get("customer"):
            qs = qs.filter(customer_id=params["customer"])
        if params.get("today") == "1":
            qs = qs.filter(created_at__date=timezone.localdate())
        date_from = parse_date(params.get("date_from") or "")
        date_to = parse_date(params.get("date_to") or "")
        if date_from:
            qs = qs.filter(created_at__date__gte=date_from)
        if date_to:
            qs = qs.filter(created_at__date__lte=date_to)
        return qs

    def create(self, request, *args, **kwargs):
        if request.user.role not in (Role.ADMIN, Role.MANAGER, Role.CASHIER, Role.WAITER) and not request.user.is_superuser:
            raise PermissionDenied("Your role cannot create orders.")
        serializer = OrderCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payload = dict(serializer.validated_data)
        payload["table"] = serializer.validated_data.get("table")
        order, created = create_order(
            payload, user=request.user, source=Order.Source.POS, request=request
        )
        # Reload with relations so the receipt/notification payload is complete.
        order = self.get_queryset().get(pk=order.pk)
        return Response(
            OrderSerializer(order, context={"request": request}).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    def update(self, request, *args, **kwargs):
        raise ValidationError({"detail": "Use /status/, /pay/ or /cancel/ to change an order."})

    def destroy(self, request, *args, **kwargs):
        raise ValidationError({"detail": "Orders are never deleted; cancel them instead."})

    def _reload(self, pk):
        return self.get_queryset().get(pk=pk)

    @action(detail=True, methods=["post"], url_path="status")
    def set_status(self, request, pk=None):
        order = self.get_object()
        serializer = StatusUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_status = serializer.validated_data["status"]
        if request.user.role not in STATUS_ACTORS.get(new_status, set()) and not request.user.is_superuser:
            raise PermissionDenied("Your role cannot set this order status.")
        order = transition_order(
            order,
            new_status,
            request.user,
            request,
            serializer.validated_data.get("reason", ""),
        )
        return Response(OrderSerializer(self._reload(order.pk), context={"request": request}).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        order = self.get_object()
        serializer = CancelSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if request.user.role not in (Role.ADMIN, Role.MANAGER) and not request.user.is_superuser:
            if order.payment_status == Order.PaymentStatus.PAID or order.status not in (
                Order.Status.NEW,
                Order.Status.ACCEPTED,
            ):
                raise PermissionDenied("Ask a manager to cancel this order.")
        order = transition_order(
            order, Order.Status.CANCELLED, request.user, request, serializer.validated_data["reason"]
        )
        return Response(OrderSerializer(self._reload(order.pk), context={"request": request}).data)

    @action(detail=True, methods=["post"])
    def pay(self, request, pk=None):
        if not has_module(request.user, "finance"):
            raise PermissionDenied("Only cashiers, managers and admins can take payments.")
        order = self.get_object()
        serializer = PaySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order, payment = pay_order(order, serializer.validated_data, request.user, request)
        data = OrderSerializer(self._reload(order.pk), context={"request": request}).data
        data["last_payment"] = {
            "id": payment.id,
            "method": payment.method,
            "amount": str(payment.amount),
            "received": str(payment.received),
            "change": str(payment.change),
        }
        return Response(data)

    @action(detail=True, methods=["post"])
    def refund(self, request, pk=None):
        if request.user.role not in (Role.ADMIN, Role.MANAGER) and not request.user.is_superuser:
            raise PermissionDenied("Only managers and admins can refund.")
        order = refund_order(self.get_object(), request.user, request, request.data.get("reason", "Refund"))
        return Response(OrderSerializer(self._reload(order.pk), context={"request": request}).data)

    @action(detail=True, methods=["get"])
    def receipt(self, request, pk=None):
        order = self._reload(pk)
        lang = request.query_params.get("lang", "uz")
        settings_obj = RestaurantSettings.load()
        response = render(
            request,
            "receipt.html",
            {
                "order": order,
                "settings": settings_obj,
                "t": labels_for(lang),
                "lang": lang,
                "printed_at": timezone.localtime(),
                "items": order.items.all(),
                "payments": order.payments.all(),
            },
        )
        response["Cache-Control"] = "no-store"
        response["Content-Type"] = "text/html; charset=utf-8"
        return response

    @action(detail=True, methods=["get"])
    def ticket(self, request, pk=None):
        """Kitchen ticket: no prices, large enough to read from the pass."""
        order = self._reload(pk)
        lang = request.query_params.get("lang", "uz")
        response = render(
            request,
            "ticket.html",
            {
                "order": order,
                "t": labels_for(lang),
                "lang": lang,
                "printed_at": timezone.localtime(),
                "items": order.items.all(),
            },
        )
        response["Cache-Control"] = "no-store"
        response["Content-Type"] = "text/html; charset=utf-8"
        return response


class KitchenQueueView(APIView):
    permission_classes = [IsAuthenticated, ModulePermission]
    module = "kitchen"

    def get(self, request):
        qs = (
            Order.objects.filter(
                status__in=[Order.Status.NEW, Order.Status.ACCEPTED, Order.Status.PREPARING, Order.Status.READY]
            )
            .select_related("table")
            .prefetch_related("items")
            .order_by("created_at")
        )
        data = []
        for order in qs:
            minutes = int((timezone.now() - order.created_at).total_seconds() // 60)
            data.append(
                {
                    "id": order.id,
                    "number": order.number,
                    "status": order.status,
                    "type": order.type,
                    "table": order.table.number if order.table else None,
                    "customer_name": order.customer_name,
                    "note": order.note,
                    "created_at": order.created_at.isoformat(),
                    "waiting_minutes": minutes,
                    "items": OrderItemSerializer(order.items.all(), many=True, context={"request": request}).data,
                }
            )
        return Response({"results": data, "count": len(data)})
