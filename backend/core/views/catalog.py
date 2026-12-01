from django.db.models import Count, Prefetch, Q
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.response import Response

from ..models import Category, Order, Product, RecipeItem, RestaurantTable, Role
from ..pagination import LargePagination
from ..permissions import ModulePermission, has_module
from ..serializers import CategorySerializer, ProductSerializer, TableSerializer
from ..translation import translate_text
from ..utils import audit


def require_catalog_write(request):
    if request.method in SAFE_METHODS:
        return
    if request.user.role not in (Role.ADMIN, Role.MANAGER) and not request.user.is_superuser:
        raise PermissionDenied("Only admins and managers can change the menu.")


class CategoryViewSet(viewsets.ModelViewSet):
    module = "categories"
    permission_classes = [IsAuthenticated, ModulePermission]
    serializer_class = CategorySerializer
    pagination_class = None
    search_fields = ["name_uz", "name_ru", "name_en"]
    ordering_fields = ["sort_order", "name_uz"]

    def get_queryset(self):
        qs = Category.objects.annotate(
            product_count=Count("products", filter=Q(products__is_active=True))
        )
        if self.request.query_params.get("active") == "1":
            qs = qs.filter(is_active=True)
        return qs

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        require_catalog_write(request)

    def perform_create(self, serializer):
        require_catalog_write(self.request)
        obj = serializer.save()
        audit(self.request.user, "category.created", "Category", obj.id, {"name": obj.name_uz}, self.request)

    def perform_update(self, serializer):
        require_catalog_write(self.request)
        obj = serializer.save()
        audit(self.request.user, "category.updated", "Category", obj.id, {"name": obj.name_uz}, self.request)

    def perform_destroy(self, instance):
        require_catalog_write(self.request)
        if instance.products.exists():
            from rest_framework.exceptions import ValidationError

            raise ValidationError({"detail": "Move or delete the products in this category first."})
        audit(self.request.user, "category.deleted", "Category", instance.id, {"name": instance.name_uz}, self.request)
        instance.delete()

    @action(detail=True, methods=["post"], url_path="translate")
    def translate(self, request, pk=None):
        category = self.get_object()
        changed = []
        attempted = 0
        for lang in ("ru", "en"):
            field = f"name_{lang}"
            if not getattr(category, field):
                attempted += 1
                value = translate_text(category.name_uz, lang)
                if value:
                    setattr(category, field, value)
                    changed.append(field)
        if changed:
            category.save(update_fields=changed)
            audit(request.user, "category.translated", "Category", category.id, {"fields": changed}, request)
        if attempted and not changed:
            return Response(
                {"detail": "Translation service is unavailable.", "code": "translation_unavailable"},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response(
            {
                "updated": len(changed),
                "attempted": attempted,
                "failed": attempted - len(changed),
                "category": CategorySerializer(category).data,
            }
        )


class ProductViewSet(viewsets.ModelViewSet):
    module = "products"
    permission_classes = [IsAuthenticated, ModulePermission]
    serializer_class = ProductSerializer
    pagination_class = LargePagination
    search_fields = ["name_uz", "name_ru", "name_en", "sku", "description_uz"]
    ordering_fields = ["name_uz", "price", "sort_order", "created_at"]
    ordering = ["sort_order", "name_uz"]

    def get_queryset(self):
        qs = (
            Product.objects.select_related("category")
            .prefetch_related(Prefetch("recipe", queryset=RecipeItem.objects.select_related("ingredient")))
            .filter(is_active=True)
        )
        params = self.request.query_params
        if params.get("category"):
            qs = qs.filter(category_id=params["category"])
        if params.get("available") == "1":
            qs = qs.filter(is_available=True)
        if params.get("all") == "1":
            if not has_module(self.request.user, "products"):
                raise PermissionDenied()
            qs = Product.objects.select_related("category").prefetch_related("recipe__ingredient")
        q = params.get("q") or params.get("search")
        if q:
            qs = qs.filter(
                Q(name_uz__icontains=q) | Q(name_ru__icontains=q) | Q(name_en__icontains=q) | Q(sku__icontains=q)
            )
        return qs

    def list(self, request, *args, **kwargs):
        # POS asks for a compact full list; keep the response small and flat.
        if request.query_params.get("compact") == "1":
            qs = self.get_queryset()[:500]
            data = [
                {
                    "id": p.id,
                    "name": p.name_uz,
                    "names": {"uz": p.name_uz, "ru": p.name_ru, "en": p.name_en},
                    "price": str(p.price),
                    "category": p.category_id,
                    "image_url": p.external_image_url or (request.build_absolute_uri(p.image.url) if p.image else None),
                    "is_available": p.is_available,
                }
                for p in qs
            ]
            return Response({"results": data, "count": len(data)})
        return super().list(request, *args, **kwargs)

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        require_catalog_write(request)

    def perform_create(self, serializer):
        from ..subscriptions import plan_limit
        from ..tenancy import get_current_restaurant

        require_catalog_write(self.request)
        restaurant = get_current_restaurant() or getattr(self.request.user, "restaurant", None)
        limit = plan_limit(restaurant, "max_products") if restaurant else None
        if limit is not None and Product.objects.filter(restaurant=restaurant, is_active=True).count() >= limit:
            from rest_framework.exceptions import ValidationError

            raise ValidationError(
                {"detail": f"Tarifingizda {limit} ta mahsulot chegarasi bor. Tarifni oshiring."}
            )
        obj = serializer.save()
        audit(self.request.user, "product.created", "Product", obj.id, {"name": obj.name_uz}, self.request)

    def perform_update(self, serializer):
        require_catalog_write(self.request)
        obj = serializer.save()
        audit(self.request.user, "product.updated", "Product", obj.id, {"name": obj.name_uz}, self.request)

    def perform_destroy(self, instance):
        require_catalog_write(self.request)
        instance.is_active = False
        instance.is_available = False
        instance.save(update_fields=["is_active", "is_available"])
        audit(self.request.user, "product.archived", "Product", instance.id, {"name": instance.name_uz}, self.request)

    @action(detail=True, methods=["post"], url_path="toggle-availability")
    def toggle_availability(self, request, pk=None):
        if request.user.role not in (Role.ADMIN, Role.MANAGER, Role.KITCHEN) and not request.user.is_superuser:
            raise PermissionDenied("Not allowed.")
        product = self.get_object()
        product.is_available = not product.is_available
        product.save(update_fields=["is_available"])
        audit(request.user, "product.availability", "Product", product.id, {"available": product.is_available}, request)
        return Response({"id": product.id, "is_available": product.is_available})

    @action(detail=True, methods=["post"], url_path="translate")
    def translate(self, request, pk=None):
        product = self.get_object()
        changed = []
        attempted = 0
        for lang in ("ru", "en"):
            name_field = f"name_{lang}"
            if not getattr(product, name_field):
                attempted += 1
                value = translate_text(product.name_uz, lang)
                if value:
                    setattr(product, name_field, value)
                    changed.append(name_field)
            desc_field = f"description_{lang}"
            if product.description_uz and not getattr(product, desc_field):
                attempted += 1
                value = translate_text(product.description_uz, lang)
                if value:
                    setattr(product, desc_field, value)
                    changed.append(desc_field)
        if changed:
            product.save(update_fields=changed)
            audit(request.user, "product.translated", "Product", product.id, {"fields": changed}, request)
        if attempted and not changed:
            return Response(
                {"detail": "Translation service is unavailable.", "code": "translation_unavailable"},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response(
            {
                "updated": len(changed),
                "attempted": attempted,
                "failed": attempted - len(changed),
                "product": ProductSerializer(product, context={"request": request}).data,
            }
        )


class TableViewSet(viewsets.ModelViewSet):
    module = "tables"
    permission_classes = [IsAuthenticated, ModulePermission]
    serializer_class = TableSerializer
    pagination_class = None
    search_fields = ["number", "zone"]

    def get_queryset(self):
        return RestaurantTable.objects.prefetch_related(
            Prefetch(
                "orders",
                queryset=Order.objects.exclude(
                    status__in=[Order.Status.COMPLETED, Order.Status.CANCELLED]
                ).order_by("-created_at"),
                to_attr="active_orders",
            )
        ).order_by("number")

    def perform_create(self, serializer):
        from ..subscriptions import plan_limit
        from ..tenancy import get_current_restaurant

        if self.request.user.role not in (Role.ADMIN, Role.MANAGER):
            raise PermissionDenied("Only admins and managers can add tables.")
        restaurant = get_current_restaurant() or getattr(self.request.user, "restaurant", None)
        limit = plan_limit(restaurant, "max_tables") if restaurant else None
        if limit is not None and RestaurantTable.objects.filter(restaurant=restaurant).count() >= limit:
            from rest_framework.exceptions import ValidationError

            raise ValidationError({"detail": f"Tarifingizda {limit} ta stol chegarasi bor."})
        obj = serializer.save()
        audit(self.request.user, "table.created", "RestaurantTable", obj.id, {"number": obj.number}, self.request)

    def perform_update(self, serializer):
        if self.request.user.role not in (Role.ADMIN, Role.MANAGER, Role.WAITER):
            raise PermissionDenied("Not allowed.")
        serializer.save()

    def perform_destroy(self, instance):
        if self.request.user.role != Role.ADMIN:
            raise PermissionDenied("Only admins can delete tables.")
        if instance.orders.exclude(status__in=[Order.Status.COMPLETED, Order.Status.CANCELLED]).exists():
            from rest_framework.exceptions import ValidationError

            raise ValidationError({"detail": "This table has open orders."})
        audit(self.request.user, "table.deleted", "RestaurantTable", instance.id, {"number": instance.number}, self.request)
        instance.delete()

    @action(detail=True, methods=["post"], url_path="status")
    def set_status(self, request, pk=None):
        table = self.get_object()
        new_status = request.data.get("status")
        if new_status not in RestaurantTable.Status.values:
            return Response({"detail": "Invalid table status."}, status=status.HTTP_400_BAD_REQUEST)
        table.status = new_status
        table.save(update_fields=["status"])
        audit(request.user, "table.status", "RestaurantTable", table.id, {"status": new_status}, request)
        return Response(TableSerializer(table, context={"request": request}).data)
