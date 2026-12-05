import uuid as uuid_lib

from django.core.cache import cache
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import Category, Order, Restaurant, RestaurantSettings, RestaurantTable, RestaurantTheme
from ..tenancy import set_current_restaurant, unscoped_access
from ..serializers import OrderSerializer, PublicReservationSerializer
from ..services import create_order, transition_order
from ..subscriptions import accepting_public


def pick(value):
    return value or ""


def public_order_payload(order):
    return {
        "client_uuid": str(order.client_uuid) if order.client_uuid else None,
        "number": order.number,
        "status": order.status,
        "payment_status": order.payment_status,
        "total": str(order.total),
        "type": order.type,
        "table": order.table.number if order.table else None,
        "customer_name": order.customer_name,
        "phone": order.phone,
        "address": order.address,
        "note": order.note,
        "cancel_reason": order.cancel_reason,
        "created_at": order.created_at.isoformat(),
        "updated_at": order.updated_at.isoformat(),
        "items": [
            {"name": item.name, "quantity": item.quantity, "price": str(item.price)} for item in order.items.all()
        ],
    }


class PublicMenuView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "public"

    def get(self, request):
        slug = request.query_params.get("slug")
        lang = (request.query_params.get("lang") or "uz").lower()
        if lang not in ("uz", "ru", "en"):
            lang = "uz"
        restaurant = None
        if slug:
            restaurant = Restaurant.objects.filter(slug=slug, is_active=True).first()
            if restaurant is None:
                return Response({"detail": "Menu not found."}, status=404)
        if restaurant is None:
            restaurant = Restaurant.objects.filter(is_active=True).order_by("id").first()
        set_current_restaurant(restaurant)
        settings_obj = RestaurantSettings.load(restaurant)
        theme_obj = RestaurantTheme.load(restaurant)
        menu_version = cache.get("restoran3d:menu:version", 0)
        cache_key = (
            f"restoran3d:public-menu:{restaurant.pk if restaurant else 0}:{menu_version}:"
            f"{settings_obj.updated_at.timestamp()}:"
            f"{theme_obj.updated_at.timestamp() if theme_obj.updated_at else 0}:{slug}:{lang}"
        )
        cached = cache.get(cache_key)
        if cached:
            return Response(cached)
        categories = Category.objects.filter(is_active=True, products__is_active=True).distinct()
        categories = categories.prefetch_related(
            "products",
        )
        data = {
            "restaurant": {
                "name": settings_obj.name,
                "logo": request.build_absolute_uri(settings_obj.logo.url) if settings_obj.logo else None,
                "address": settings_obj.address,
                "phone": settings_obj.phone,
                "currency": settings_obj.currency,
                "slug": settings_obj.public_slug,
                "default_language": settings_obj.default_language,
            },
            "theme": theme_obj.as_payload,
            "categories": [
                {
                    "id": category.id,
                    "name": getattr(category, f"name_{lang}") or category.name_uz,
                    "names": {"uz": category.name_uz, "ru": category.name_ru, "en": category.name_en},
                    "icon": category.icon,
                    "products": [
                        {
                            "id": product.id,
                            "name": getattr(product, f"name_{lang}") or product.name_uz,
                            "description": getattr(product, f"description_{lang}") or product.description_uz,
                            "names": {
                                "uz": product.name_uz,
                                "ru": product.name_ru,
                                "en": product.name_en,
                            },
                            "price": str(product.price),
                            "image_url": product.external_image_url or (request.build_absolute_uri(product.image.url) if product.image else None),
                            "model_3d_url": request.build_absolute_uri(product.model_3d.url) if product.model_3d else None,
                            "is_available": product.is_available,
                        }
                        for product in category.products.filter(is_active=True).order_by("sort_order", "name_uz")
                    ],
                }
                for category in categories
            ],
            "lang": lang,
        }
        cache.set(cache_key, data, timeout=60)
        return Response(data)


class PublicTableView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "public"

    def get(self, request, token):
        # A guest has no JWT yet, so the tenant is not known before the lookup.
        with unscoped_access():
            table = RestaurantTable.objects.select_related("restaurant").filter(qr_token=token).first()
        if not table:
            return Response({"detail": "Table not found."}, status=404)
        set_current_restaurant(table.restaurant)
        settings_obj = RestaurantSettings.load(table.restaurant)
        return Response(
            {
                "table": {"id": table.id, "number": table.number, "seats": table.seats, "status": table.status},
                "restaurant": {"name": settings_obj.name, "currency": settings_obj.currency},
            }
        )


class PublicTablesView(APIView):
    """Public list of tables so a guest can order from a chosen table."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "public"

    def get(self, request):
        slug = request.query_params.get("slug")
        restaurant = None
        if slug:
            restaurant = Restaurant.objects.filter(slug=slug, is_active=True).first()
            if restaurant is None:
                return Response({"detail": "Menu not found."}, status=404)
        if restaurant is None:
            restaurant = Restaurant.objects.filter(is_active=True).order_by("id").first()
        if restaurant is None:
            return Response({"results": []})
        set_current_restaurant(restaurant)
        tables = RestaurantTable.objects.order_by("number")
        return Response(
            {
                "results": [
                    {
                        "id": table.id,
                        "number": table.number,
                        "seats": table.seats,
                        "zone": table.zone,
                        "status": table.status,
                    }
                    for table in tables
                ]
            }
        )


class PublicOrderView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "public"

    def post(self, request):
        payload = dict(request.data)
        table_token = payload.pop("table_token", None)
        table = None
        restaurant = None
        table_id = payload.pop("table_id", None)
        with unscoped_access():
            if table_token:
                table = RestaurantTable.objects.select_related("restaurant").filter(qr_token=table_token).first()
                if not table:
                    return Response({"detail": "Table not found."}, status=404)
                restaurant = table.restaurant
            else:
                slug = (payload.get("slug") or "").strip()
                if slug:
                    restaurant = Restaurant.objects.filter(slug=slug, is_active=True).first()
                    if restaurant is None:
                        return Response({"detail": "Menu not found."}, status=404)
                if table_id:
                    table = RestaurantTable.objects.select_related("restaurant").filter(pk=table_id).first()
                    if table is None:
                        return Response({"table": "Table not found."}, status=400)
                    if restaurant is not None and table.restaurant_id != restaurant.pk:
                        return Response({"table": "Table not found."}, status=400)
                    restaurant = restaurant or table.restaurant
                if restaurant is None:
                    # Legacy clients send no restaurant at all: keep using the
                    # first active restaurant, exactly as the public menu does.
                    restaurant = Restaurant.objects.filter(is_active=True).order_by("id").first()
        if restaurant is None or not restaurant.is_active:
            return Response({"detail": "Menu not found."}, status=404)
        if not accepting_public(restaurant):
            return Response(
                {"detail": "This restaurant is not accepting orders right now."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        set_current_restaurant(restaurant)
        payload.pop("slug", None)
        payload["table"] = table.pk if table else None
        payload["client_uuid"] = payload.get("client_uuid") or uuid_lib.uuid4()
        payload["type"] = payload.get("type") or (Order.Type.DINE_IN if table else Order.Type.TAKEAWAY)
        if payload["type"] in (Order.Type.TAKEAWAY, Order.Type.DELIVERY):
            if not (payload.get("phone") or "").strip():
                return Response({"phone": "Phone number is required for takeaway and delivery."}, status=400)
            if not (payload.get("customer_name") or "").strip():
                return Response({"customer_name": "Name is required for takeaway and delivery."}, status=400)
        payload["customer_name"] = payload.get("customer_name") or (f"Table {table.number}" if table else "Guest")
        try:
            order, created = create_order(
                payload, user=None, source=Order.Source.QR if table else Order.Source.WEB, request=request
            )
        except Exception as exc:  # DRF validation errors carry a detail payload
            detail = getattr(exc, "detail", None)
            if detail is not None:
                return Response(detail, status=status.HTTP_400_BAD_REQUEST)
            raise
        return Response(
            {
                "client_uuid": str(order.client_uuid) if order.client_uuid else None,
                "order": OrderSerializer(order, context={"request": request}).data,
            },
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    def get(self, request):
        raw = (request.query_params.get("uuids") or "").split(",")
        ids = []
        for value in raw[:50]:
            try:
                ids.append(uuid_lib.UUID(value.strip()))
            except (ValueError, AttributeError):
                continue
        if not ids:
            return Response({"results": []})
        # Guest devices are identified by their own uuid only; the lookup spans
        # tenants but the response is limited to the requested uuids.
        with unscoped_access():
            orders = list(
                Order.objects.filter(client_uuid__in=ids)
                .select_related("table")
                .prefetch_related("items")
                .order_by("-created_at")
            )
            return Response({"results": [public_order_payload(order) for order in orders]})


class PublicOrderStatusView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "public"

    def get(self, request, client_uuid):
        with unscoped_access():
            order = Order.objects.select_related("table").filter(client_uuid=client_uuid).first()
            if not order:
                return Response({"detail": "Order not found."}, status=404)
            return Response(public_order_payload(order))


class PublicOrderCancelView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "public"

    def post(self, request, client_uuid):
        with unscoped_access():
            order = Order.objects.select_related("restaurant", "table").filter(client_uuid=client_uuid).first()
        if not order:
            return Response({"detail": "Order not found."}, status=404)
        set_current_restaurant(order.restaurant)
        if order.status in (Order.Status.COMPLETED, Order.Status.CANCELLED):
            return Response({"detail": "This order can no longer be cancelled."}, status=400)
        if order.payment_status == Order.PaymentStatus.PAID:
            return Response({"detail": "Paid orders must be refunded by the restaurant."}, status=400)
        reason = (request.data.get("reason") or "").strip()
        if len(reason) < 3:
            return Response({"reason": "Please provide a cancellation reason."}, status=400)
        try:
            order = transition_order(order, Order.Status.CANCELLED, user=None, request=request, reason=reason[:255])
        except Exception as exc:
            detail = getattr(exc, "detail", None)
            if detail is not None:
                return Response(detail, status=status.HTTP_400_BAD_REQUEST)
            raise
        return Response(public_order_payload(order))


class PublicReservationView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "public"

    def post(self, request):
        # The restaurant must be the one the guest is looking at: guessing the
        # first active restaurant attached bookings to the wrong tenant.
        slug = (request.data.get("slug") or "").strip()
        if slug:
            restaurant = Restaurant.objects.filter(slug=slug, is_active=True).first()
            if restaurant is None:
                return Response({"detail": "Menu not found."}, status=404)
        else:
            active = list(Restaurant.objects.filter(is_active=True).order_by("id")[:2])
            if not active:
                return Response({"detail": "Menu not found."}, status=404)
            if len(active) > 1:
                return Response(
                    {"slug": "Restaurant slug is required."}, status=status.HTTP_400_BAD_REQUEST
                )
            restaurant = active[0]
        set_current_restaurant(restaurant)
        if not accepting_public(restaurant):
            return Response(
                {"detail": "This restaurant is not accepting bookings right now."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        serializer = PublicReservationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        table = serializer.validated_data.get("table")
        if table is not None and table.restaurant_id != restaurant.pk:
            return Response({"table": "Table not found."}, status=status.HTTP_400_BAD_REQUEST)
        reservation = serializer.save(restaurant=restaurant)
        return Response(PublicReservationSerializer(reservation).data, status=status.HTTP_201_CREATED)
