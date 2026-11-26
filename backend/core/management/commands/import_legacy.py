"""Import the legacy PHP/MySQL database into the new schema.

Reads the old `foodadmin` database (see docs/legacy_schema.sql) with PyMySQL. Staff
password hashes cannot be reused (PHP password_hash vs Django), so imported
accounts get an unusable password and must be reset:

    python manage.py import_legacy --confirm
    python manage.py changepassword admin

Every imported order keeps a deterministic client_uuid, so the command is
idempotent and can be re-run while the legacy site is still live.
"""
import hashlib
import shutil
import uuid
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core.models import (
    Category,
    Customer,
    Order,
    OrderItem,
    Product,
    RestaurantTable,
    Role,
    Transaction,
    User,
)

STATUS_MAP = {
    "yangi": Order.Status.NEW,
    "qabul qilingan": Order.Status.ACCEPTED,
    "tayyorlanmoqda": Order.Status.PREPARING,
    "tayyor": Order.Status.READY,
    "yetkazilmoqda": Order.Status.DELIVERING,
    "yakunlangan": Order.Status.COMPLETED,
    "bekor qilindi": Order.Status.CANCELLED,
    "bekor qilingan": Order.Status.CANCELLED,
}
ROLE_MAP = {"admin": Role.ADMIN, "manager": Role.MANAGER, "waiter": Role.WAITER, "kitchen": Role.KITCHEN, "cashier": Role.CASHIER}
TYPE_MAP = {
    "table": Order.Type.DINE_IN,
    "zal": Order.Type.DINE_IN,
    "olib ketish": Order.Type.TAKEAWAY,
    "takeaway": Order.Type.TAKEAWAY,
    "yetkazib berish": Order.Type.DELIVERY,
    "delivery": Order.Type.DELIVERY,
}
LEGACY_NAMESPACE = uuid.UUID("6f9619ff-8b86-d011-b42d-00c04fc964ff")


class Command(BaseCommand):
    help = "Import legacy FastFood MySQL data into the new PostgreSQL/SQLite schema."

    def add_arguments(self, parser):
        parser.add_argument("--host", default="127.0.0.1")
        parser.add_argument("--port", type=int, default=3306)
        parser.add_argument("--user", default="root")
        parser.add_argument("--password", default="")
        parser.add_argument("--database", default="foodadmin")
        parser.add_argument(
            "--images",
            default="",
            help="Legacy uploads directory. Photos are read from it (or its products/ subfolder), "
            ".glb 3D models from its models/ subfolder.",
        )
        parser.add_argument("--confirm", action="store_true", help="Required to actually write data.")

    def handle(self, *args, **options):
        if not options["confirm"]:
            self.stdout.write("Dry run. Add --confirm to import.")
        try:
            import pymysql
        except ImportError:
            raise CommandError("PyMySQL is required: pip install PyMySQL")

        try:
            connection = pymysql.connect(
                host=options["host"],
                port=options["port"],
                user=options["user"],
                password=options["password"],
                database=options["database"],
                charset="utf8mb4",
                cursorclass=pymysql.cursors.DictCursor,
                connect_timeout=10,
            )
        except Exception as exc:
            raise CommandError(f"Cannot connect to the legacy database: {exc}")

        with connection, connection.cursor() as cursor:
            counter = {"users": 0, "categories": 0, "products": 0, "tables": 0, "orders": 0, "customers": 0}
            with transaction.atomic():
                counter["users"] = self.import_users(cursor)
                counter["categories"] = self.import_categories(cursor)
                counter["products"] = self.import_products(cursor, options["images"])
                counter["tables"] = self.import_tables(cursor)
                counter["customers"] = self.import_customers(cursor)
                counter["orders"] = self.import_orders(cursor)
                counter["transactions"] = self.import_transactions(cursor)
            for key, value in counter.items():
                self.stdout.write(f"{key}: {value}")
        self.stdout.write(self.style.SUCCESS("Legacy import finished."))
        self.stdout.write("Imported staff need a new password: manage.py changepassword <username>")

    def table_exists(self, cursor, name):
        cursor.execute("SHOW TABLES LIKE %s", (name,))
        return cursor.fetchone() is not None

    def import_users(self, cursor):
        if not self.table_exists(cursor, "admin"):
            return 0
        cursor.execute("SELECT * FROM admin")
        count = 0
        for row in cursor.fetchall():
            user, created = User.objects.get_or_create(
                username=row["username"],
                defaults={
                    "full_name": row.get("full_name") or "",
                    "role": ROLE_MAP.get(row.get("role") or "admin", Role.ADMIN),
                    "is_active": bool(int(row.get("is_active", 1) or 0)),
                    "is_staff": (row.get("role") or "admin") == "admin",
                },
            )
            if created:
                user.set_unusable_password()
                user.save()
                count += 1
        return count

    def import_categories(self, cursor):
        if not self.table_exists(cursor, "categories"):
            return 0
        cursor.execute("SELECT * FROM categories")
        count = 0
        for row in cursor.fetchall():
            name = (row.get("name") or "").strip()
            if not name:
                continue
            _, created = Category.objects.get_or_create(
                name_uz=name,
                defaults={
                    "name_ru": row.get("name_ru") or "",
                    "name_en": row.get("name_en") or "",
                    "slug": f"legacy-{row['id']}",
                },
            )
            count += int(created)
        return count

    @staticmethod
    def copy_legacy_file(base_dir, value, subdirs, target_dir, legacy_id, media_prefix, suffix=None):
        """Copy a legacy upload into MEDIA_ROOT and return its media-relative path ("" if not found)."""
        if not base_dir or not value:
            return ""
        name = Path(str(value)).name
        if suffix and not name.lower().endswith(suffix):
            return ""
        for sub in subdirs:
            source = Path(base_dir) / sub / name
            if source.is_file():
                target = Path(target_dir) / f"legacy-{legacy_id}-{name}"
                if not target.exists():
                    shutil.copy2(source, target)
                return f"{media_prefix}/{target.name}"
        return ""

    def import_products(self, cursor, images_dir):
        if not self.table_exists(cursor, "products"):
            return 0
        cursor.execute("SELECT * FROM products")
        count = 0
        media_root = Path(settings.MEDIA_ROOT) / "products"
        models_root = Path(settings.MEDIA_ROOT) / "models"
        media_root.mkdir(parents=True, exist_ok=True)
        models_root.mkdir(parents=True, exist_ok=True)
        for row in cursor.fetchall():
            name = (row.get("name") or "").strip()
            if not name:
                continue
            category = Category.objects.filter(name_uz=row.get("category_name") or "").first()
            if not category:
                legacy_category = None
                if self.table_exists(cursor, "categories"):
                    cursor.execute("SELECT name FROM categories WHERE id=%s", (row.get("category_id"),))
                    legacy_category = cursor.fetchone()
                category_name = (legacy_category or {}).get("name") or "Taomlar"
                category, _ = Category.objects.get_or_create(
                    name_uz=category_name, defaults={"slug": f"legacy-{row.get('category_id') or 0}"}
                )
            saved_image = self.copy_legacy_file(images_dir, row.get("image"), ("", "products"), media_root, row["id"], "products")
            saved_model = self.copy_legacy_file(
                images_dir, row.get("model_3d"), ("models", ""), models_root, row["id"], "models", suffix=".glb"
            )
            product, created = Product.objects.get_or_create(
                name_uz=name,
                defaults={
                    "name_ru": row.get("name_ru") or "",
                    "name_en": row.get("name_en") or "",
                    "description_uz": row.get("description") or "",
                    "description_ru": row.get("description_ru") or "",
                    "description_en": row.get("description_en") or "",
                    "price": Decimal(str(row.get("price") or 0)),
                    "category": category,
                    "image": saved_image or None,
                    "model_3d": saved_model or None,
                },
            )
            if not created and saved_model and not product.model_3d:
                # Re-running the import after 3D support was added: attach missing models.
                product.model_3d = saved_model
                product.save(update_fields=["model_3d"])
            count += int(created)
        return count

    def import_tables(self, cursor):
        if not self.table_exists(cursor, "restaurant_tables"):
            return 0
        cursor.execute("SELECT * FROM restaurant_tables")
        count = 0
        for row in cursor.fetchall():
            number = str(row.get("table_number") or "").strip()
            if not number:
                continue
            _, created = RestaurantTable.objects.get_or_create(
                number=number,
                defaults={
                    "seats": int(row.get("seats") or 4),
                    "status": RestaurantTable.Status.OCCUPIED if row.get("status") == "band" else RestaurantTable.Status.FREE,
                },
            )
            count += int(created)
        return count

    def import_customers(self, cursor):
        if not self.table_exists(cursor, "orders"):
            return 0
        cursor.execute(
            "SELECT customer_name, phone, COUNT(*) AS total FROM orders WHERE phone IS NOT NULL AND phone <> '' GROUP BY phone, customer_name"
        )
        count = 0
        for row in cursor.fetchall():
            phone = (row.get("phone") or "").strip()
            if not phone:
                continue
            _, created = Customer.objects.get_or_create(
                phone=phone, defaults={"name": (row.get("customer_name") or phone)[:150]}
            )
            count += int(created)
        return count

    def import_orders(self, cursor):
        if not self.table_exists(cursor, "orders"):
            return 0
        cursor.execute("SELECT * FROM orders ORDER BY id")
        orders = cursor.fetchall()
        items_by_order = {}
        if self.table_exists(cursor, "order_items"):
            cursor.execute("SELECT * FROM order_items ORDER BY id")
            for item in cursor.fetchall():
                items_by_order.setdefault(item["order_id"], []).append(item)
        count = 0
        for row in orders:
            client_uuid = uuid.uuid5(LEGACY_NAMESPACE, f"legacy-order-{row['id']}")
            if Order.objects.filter(client_uuid=client_uuid).exists():
                continue
            status_value = (row.get("status") or "").strip().lower()
            legacy_type = (row.get("order_type") or "").strip().lower()
            customer = Customer.objects.filter(phone=row.get("phone") or "").first() if row.get("phone") else None
            order = Order(
                client_uuid=client_uuid,
                type=TYPE_MAP.get(legacy_type, Order.Type.DINE_IN),
                status=STATUS_MAP.get(status_value, Order.Status.NEW),
                source=Order.Source.ADMIN,
                customer=customer,
                customer_name=(row.get("customer_name") or "")[:150],
                phone=(row.get("phone") or "")[:30],
                address=row.get("address") or "",
                note="legacy",
                subtotal=Decimal(str(row.get("total") or 0)),
                total=Decimal(str(row.get("total") or 0)),
            )
            order.save()
            Order.objects.filter(pk=order.pk).update(
                number=f"L{int(row['id']):06d}",
                created_at=row.get("created_at") or timezone.now(),
            )
            order.refresh_from_db()
            for item in items_by_order.get(row["id"], []):
                product = Product.objects.filter(name_uz=(item.get("product_name") or "").strip()).first()
                OrderItem.objects.create(
                    order=order,
                    product=product,
                    name=(item.get("product_name") or "Item")[:150],
                    price=Decimal(str(item.get("price") or 0)),
                    quantity=int(item.get("quantity") or 1),
                )
            if status_value in ("yakunlangan", "yetkazilmoqda", "tayyor"):
                order.payment_status = Order.PaymentStatus.PAID
                order.paid_amount = order.total
                order.save(update_fields=["payment_status", "paid_amount"])
            count += 1
        return count

    def import_transactions(self, cursor):
        if not self.table_exists(cursor, "transactions"):
            return 0
        cursor.execute("SELECT * FROM transactions ORDER BY id")
        count = 0
        for row in cursor.fetchall():
            try:
                occurred = timezone.datetime.fromisoformat(str(row.get("created_at"))).date()
            except (TypeError, ValueError):
                occurred = timezone.localdate()
            Transaction.objects.create(
                type=Transaction.Type.INCOME if row.get("type") == "kirim" else Transaction.Type.EXPENSE,
                amount=Decimal(str(row.get("amount") or 0)),
                category="legacy",
                description=(row.get("description") or "")[:255],
                occurred_on=occurred,
            )
            count += 1
        return count
