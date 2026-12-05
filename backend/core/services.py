"""Order business rules shared by REST views and mobile clients."""
import logging
import uuid
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError as DRFValidationError

from .models import (
    Customer,
    Ingredient,
    Notification,
    Order,
    OrderItem,
    Payment,
    Product,
    RestaurantSettings,
    RestaurantTable,
    StockMovement,
    Transaction,
)
from .permissions import has_module
from .realtime import group_name, restaurant_groups
from .utils import audit, cache_key

logger = logging.getLogger("core")

ALLOWED_TRANSITIONS = {
    Order.Status.NEW: {Order.Status.ACCEPTED, Order.Status.CANCELLED},
    Order.Status.ACCEPTED: {Order.Status.PREPARING, Order.Status.CANCELLED},
    Order.Status.PREPARING: {Order.Status.READY, Order.Status.CANCELLED},
    Order.Status.READY: {Order.Status.COMPLETED, Order.Status.DELIVERING, Order.Status.CANCELLED},
    Order.Status.DELIVERING: {Order.Status.COMPLETED, Order.Status.CANCELLED},
    Order.Status.COMPLETED: set(),
    Order.Status.CANCELLED: set(),
}


def _group_send(groups, message):
    """Best-effort channel-layer send; an outage must not fail the request."""
    from asgiref.sync import async_to_sync
    from channels.layers import get_channel_layer

    channel_layer = get_channel_layer()
    if channel_layer is None:
        return
    for group in groups:
        try:
            async_to_sync(channel_layer.group_send)(group, message)
        except Exception:
            logger.exception("Realtime broadcast failed for %s", group)


def broadcast(event, payload):
    """Send a realtime event to the groups of the event's own restaurant.

    The tenant always comes from the payload/order, never from the client, so a
    message for one restaurant can never reach another restaurant's staff.
    """
    restaurant_id = payload.get("restaurant_id")
    if not restaurant_id:
        logger.warning("Skipped %s broadcast: no restaurant on the payload", event)
        return
    # Every staff socket joins the "orders" group, kitchen staff included, so one
    # send is enough. Sending to the "notifications" group as well delivered each
    # event twice to clients that joined both.
    _group_send(
        [group_name(restaurant_id, "orders")],
        {"type": "order.event", "event": event, "payload": payload},
    )


def broadcast_notification(notification):
    if not notification.restaurant_id:
        return
    payload = {
        "id": notification.id,
        "kind": notification.kind,
        "title": notification.title,
        "body": notification.body,
        "data": notification.data,
        "created_at": notification.created_at.isoformat(),
    }
    _group_send(
        [group_name(notification.restaurant_id, "notifications")],
        {"type": "notification.event", "payload": payload},
    )


def notify(title, body="", kind="info", data=None, user=None):
    from .tenancy import current_restaurant_id

    notification = Notification.objects.create(
        title=title, body=body, kind=kind, data=data or {}, user=user, restaurant_id=current_restaurant_id()
    )
    broadcast_notification(notification)
    return notification


def order_payload(order):
    """Compact payload for realtime consumers; clients fetch details if needed."""
    return {
        "id": order.id,
        "restaurant_id": order.restaurant_id,
        "number": order.number,
        "status": order.status,
        "payment_status": order.payment_status,
        "type": order.type,
        "total": str(order.total),
        "table": order.table.number if order.table else None,
        "customer_name": order.customer_name,
        "items_count": getattr(order, "items_count", None),
        "updated_at": order.updated_at.isoformat(),
    }


def _resolve_table(data):
    table = data.get("table")
    if isinstance(table, RestaurantTable):
        return table
    if table:
        try:
            return RestaurantTable.objects.get(pk=table)
        except (RestaurantTable.DoesNotExist, TypeError, ValueError):
            raise DRFValidationError({"table": "Table not found."})
    number = data.get("table_number")
    if isinstance(number, str) and number.strip():
        try:
            return RestaurantTable.objects.get(number=number.strip())
        except RestaurantTable.DoesNotExist:
            raise DRFValidationError({"table": "Table not found."})
    return None


def _resolve_customer(data):
    customer = data.get("customer")
    if isinstance(customer, Customer):
        return customer
    if customer:
        try:
            return Customer.objects.get(pk=customer)
        except (Customer.DoesNotExist, TypeError, ValueError):
            raise DRFValidationError({"customer": "Customer not found."})
    phone = (data.get("phone") or "").strip() or None
    name = (data.get("customer_name") or "").strip()
    if not phone and not name:
        return None
    if phone:
        customer, created = Customer.objects.get_or_create(phone=phone, defaults={"name": name or phone})
        if not created and name and customer.name != name:
            customer.name = name
            customer.save(update_fields=["name"])
        return customer
    return Customer.objects.create(name=name)


def _deduct_stock(order, user=None):
    """Consume recipe ingredients and raise a low-stock notification if needed."""
    low = []
    items = order.items.select_related("product")
    for item in items:
        if not item.product_id:
            continue
        for recipe in item.product.recipe.select_related("ingredient"):
            needed = recipe.quantity * item.quantity
            if needed <= 0:
                continue
            ingredient = Ingredient.objects.select_for_update().get(pk=recipe.ingredient_id)
            ingredient.stock = ingredient.stock - needed
            ingredient.save(update_fields=["stock", "updated_at"])
            StockMovement.objects.create(
                ingredient=ingredient,
                type=StockMovement.Type.OUT,
                quantity=needed,
                note=f"Order #{order.number}",
                order=order,
                created_by=user,
            )
            if ingredient.stock <= ingredient.min_stock:
                low.append(ingredient)
    settings_obj = RestaurantSettings.load()
    if settings_obj.low_stock_alerts:
        for ingredient in low:
            notify(
                title=f"Low stock: {ingredient.name}",
                body=f"{ingredient.stock} {ingredient.unit} left (min {ingredient.min_stock})",
                kind="stock",
                data={"ingredient_id": ingredient.id},
            )


def _restore_stock(order, user=None):
    for movement in order.stock_movements.filter(type=StockMovement.Type.OUT):
        ingredient = Ingredient.objects.select_for_update().get(pk=movement.ingredient_id)
        ingredient.stock = ingredient.stock + movement.quantity
        ingredient.save(update_fields=["stock", "updated_at"])
        StockMovement.objects.create(
            ingredient=ingredient,
            type=StockMovement.Type.IN,
            quantity=movement.quantity,
            note=f"Cancelled order #{order.number}",
            order=order,
            created_by=user,
        )


@transaction.atomic
def create_order(data, user=None, source=Order.Source.POS, request=None):
    """Create an order exactly once. Returns (order, created).

    Prices, totals and table state are always computed server-side; the client
    only chooses products and quantities.
    """
    from .tenancy import current_restaurant_id, unscoped_access

    client_uuid = data.get("client_uuid")
    if client_uuid:
        # The uuid is globally unique: check it across tenants so a guest device
        # reused at another restaurant can never collide or leak an order.
        with unscoped_access():
            existing = Order.objects.filter(client_uuid=client_uuid).first()
        if existing is not None:
            if existing.restaurant_id == current_restaurant_id():
                return existing, False
            client_uuid = uuid.uuid4()

    items_data = data.get("items") or []
    if not items_data:
        raise DRFValidationError({"items": "Order must contain at least one item."})

    product_ids = []
    for row in items_data:
        product_id = row.get("product") or row.get("product_id")
        try:
            product_ids.append(int(product_id))
        except (TypeError, ValueError):
            raise DRFValidationError({"items": "Each item needs a valid product id."})
        quantity = int(row.get("quantity") or 0)
        if quantity < 1 or quantity > 999:
            raise DRFValidationError({"items": "Quantity must be between 1 and 999."})

    products = {
        product.id: product
        for product in Product.objects.select_related("category").filter(id__in=product_ids, is_active=True)
    }
    missing = set(product_ids) - set(products)
    if missing:
        raise DRFValidationError({"items": f"Unavailable product(s): {sorted(missing)}"})

    table = _resolve_table(data)
    order_type = data.get("type") or Order.Type.DINE_IN
    if isinstance(order_type, str) and order_type.lower() in ("zal", "dine_in", "dine-in", "hall"):
        order_type = Order.Type.DINE_IN
    elif isinstance(order_type, str) and order_type.lower() in ("takeaway", "olib ketish"):
        order_type = Order.Type.TAKEAWAY
    elif isinstance(order_type, str) and order_type.lower() in ("delivery", "yetkazib berish"):
        order_type = Order.Type.DELIVERY
    if order_type == Order.Type.DINE_IN and not table:
        raise DRFValidationError({"table": "Dine-in orders require a table."})
    if order_type == Order.Type.DELIVERY and not (data.get("address") or "").strip():
        raise DRFValidationError({"address": "Delivery orders require an address."})

    customer = _resolve_customer(data)
    settings_obj = RestaurantSettings.load()

    order = Order(
        restaurant_id=current_restaurant_id(),
        client_uuid=client_uuid,
        type=order_type,
        source=source,
        table=table,
        customer=customer,
        customer_name=(data.get("customer_name") or (customer.name if customer else ""))[:150],
        phone=(data.get("phone") or (customer.phone if customer else "") or "")[:30],
        address=data.get("address") or "",
        waiter=user if user and getattr(user, "is_authenticated", False) else None,
        note=data.get("note") or "",
        discount_percent=Decimal(str(data.get("discount_percent") or 0)),
        discount_amount=Decimal(str(data.get("discount_amount") or 0)),
        delivery_fee=Decimal(str(data.get("delivery_fee") or 0)),
        status=Order.Status.NEW,
    )
    order.save()

    for row in items_data:
        product = products[int(row.get("product") or row.get("product_id"))]
        quantity = int(row.get("quantity"))
        OrderItem.objects.create(
            order=order,
            product=product,
            name=product.name_uz,
            price=product.price,
            quantity=quantity,
            note=(row.get("note") or "")[:255],
        )

    order.recalculate()
    if table:
        table.status = RestaurantTable.Status.OCCUPIED
        table.save(update_fields=["status"])
    _deduct_stock(order, user)

    audit(
        user,
        "order.created",
        "Order",
        order.id,
        {"number": order.number, "total": str(order.total)},
        request,
    )
    setattr(order, "items_count", sum(item.quantity for item in order.items.all()))
    broadcast("order.created", order_payload(order))
    return order, True


def can_transition(order, new_status):
    return new_status in ALLOWED_TRANSITIONS.get(order.status, set())


@transaction.atomic
def transition_order(order, new_status, user=None, request=None, reason="", force=False):
    order = Order.objects.select_for_update().get(pk=order.pk)
    if new_status == order.status:
        return order
    if new_status == Order.Status.COMPLETED and order.payment_status != Order.PaymentStatus.PAID:
        raise DRFValidationError({"detail": "The order must be paid before it can be completed."})
    if not force and not can_transition(order, new_status):
        raise DRFValidationError(
            {"status": f"Cannot change status from {order.status} to {new_status}."}
        )
    if new_status == Order.Status.CANCELLED and order.payment_status == Order.PaymentStatus.PAID:
        raise DRFValidationError({"detail": "Paid orders must be refunded before cancellation."})
    now = timezone.now()
    if new_status == Order.Status.ACCEPTED:
        order.accepted_at = now
    elif new_status == Order.Status.READY:
        order.ready_at = now
    elif new_status == Order.Status.COMPLETED:
        order.completed_at = now
    if new_status == Order.Status.CANCELLED:
        if not reason:
            raise DRFValidationError({"reason": "Cancellation reason is required."})
        if order.payment_status == Order.PaymentStatus.PAID:
            raise DRFValidationError({"detail": "Paid orders must be refunded before cancellation."})
        order.cancel_reason = reason[:255]
        _restore_stock(order, user)
        if order.table:
            order.table.status = RestaurantTable.Status.FREE
            order.table.save(update_fields=["status"])
    if new_status == Order.Status.COMPLETED:
        if order.table:
            order.table.status = RestaurantTable.Status.FREE
            order.table.save(update_fields=["status"])
        if order.customer:
            order.customer.visits += 1
            order.customer.total_spent += order.total
            order.customer.save(update_fields=["visits", "total_spent"])

    order.status = new_status
    order.save(update_fields=["status", "accepted_at", "ready_at", "completed_at", "cancel_reason", "updated_at"])
    audit(user, f"order.{new_status}", "Order", order.id, {"number": order.number}, request)
    broadcast("order.updated", order_payload(order))
    if new_status == Order.Status.READY:
        notify(
            title=f"Order #{order.number} is ready",
            body=order.customer_name or (f"Table {order.table.number}" if order.table else ""),
            kind="order_ready",
            data={"order_id": order.id},
        )
    return order


@transaction.atomic
def pay_order(order, data, user=None, request=None):
    order = Order.objects.select_for_update().get(pk=order.pk)
    if order.status == Order.Status.CANCELLED:
        raise DRFValidationError({"detail": "Cancelled orders cannot be paid."})
    method = data.get("method") or Payment.Method.CASH
    if method not in Payment.Method.values:
        raise DRFValidationError({"method": "Unsupported payment method."})
    remaining = order.total - order.paid_amount
    amount = Decimal(str(data.get("amount") if data.get("amount") is not None else remaining))
    if amount <= 0:
        raise DRFValidationError({"amount": "Payment amount must be greater than zero."})
    if amount > remaining:
        amount = remaining
    received = Decimal(str(data.get("received") if data.get("received") is not None else amount))
    if received < amount:
        raise DRFValidationError({"received": "Received amount is less than the payment amount."})

    payment = Payment.objects.create(
        order=order,
        method=method,
        amount=amount,
        received=received,
        change=received - amount,
        created_by=user if getattr(user, "is_authenticated", False) else None,
    )
    order.paid_amount += amount
    if order.paid_amount >= order.total:
        order.payment_status = Order.PaymentStatus.PAID
        order.cashier = user if getattr(user, "is_authenticated", False) else None
    order.save(update_fields=["paid_amount", "payment_status", "cashier", "updated_at"])

    Transaction.objects.create(
        type=Transaction.Type.INCOME,
        amount=amount,
        category="order",
        description=f"Order #{order.number} · {method}",
        order=order,
        created_by=user if getattr(user, "is_authenticated", False) else None,
    )
    audit(user, "order.paid", "Order", order.id, {"amount": str(amount), "method": method}, request)
    broadcast("order.paid", {**order_payload(order), "payment_id": payment.id, "method": method})

    if data.get("complete"):
        order = transition_order(order, Order.Status.COMPLETED, user, request, force=True)
    return order, payment


@transaction.atomic
def refund_order(order, user=None, request=None, reason="Refund"):
    order = Order.objects.select_for_update().get(pk=order.pk)
    if order.payment_status != Order.PaymentStatus.PAID:
        raise DRFValidationError({"detail": "Only paid orders can be refunded."})
    paid = sum((payment.amount for payment in order.payments.filter(is_refunded=False)), Decimal("0"))
    order.payments.update(is_refunded=True)
    order.payment_status = Order.PaymentStatus.REFUNDED
    order.save(update_fields=["payment_status", "updated_at"])
    if paid:
        Transaction.objects.create(
            type=Transaction.Type.EXPENSE,
            amount=paid,
            category="refund",
            description=f"Refund #{order.number}: {reason}",
            order=order,
            created_by=user if getattr(user, "is_authenticated", False) else None,
        )
    audit(user, "order.refunded", "Order", order.id, {"amount": str(paid)}, request)
    broadcast("order.refunded", order_payload(order))
    return order
