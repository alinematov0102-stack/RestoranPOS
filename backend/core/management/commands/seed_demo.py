"""Create staff accounts, a full demo catalog and realistic demo history.

This is demo/bootstrap data, not real restaurant data. Run it explicitly:

    python manage.py seed_demo --password 'StrongPass!23'

The command is safe to re-run: catalog rows are reused, demo 3D models and
demo card images are generated only when missing, and sales history is created
only when the database has no orders yet (``--force-orders`` recreates it).

Besides the accounts and catalog it creates:

* glTF 2.0 (``.glb``) 3D models for the signature dishes, generated locally by
  :mod:`core.demo_media` (no external downloads);
* colorful food-card images for every product;
* 14 days of orders with items, payments and finance transactions;
* customers with visit/spend history, reservations, stock movements,
  notifications and audit entries so every screen has something to show.
"""
from __future__ import annotations

import random
import re
import struct
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from core.demo_media import DISPLAY_DISHES, dish_glb, dish_png
from core.models import (
    AuditLog,
    Category,
    Customer,
    Ingredient,
    Notification,
    Order,
    OrderItem,
    Payment,
    Product,
    Reservation,
    RestaurantSettings,
    RestaurantTable,
    RecipeItem,
    Role,
    StockMovement,
    Transaction,
    User,
)

STAFF = [
    ("admin", "Administrator", Role.ADMIN),
    ("manager", "Manager", Role.MANAGER),
    ("cashier", "Cashier", Role.CASHIER),
    ("waiter", "Waiter", Role.WAITER),
    ("kitchen", "Kitchen", Role.KITCHEN),
]

CATEGORIES = [
    ("Taomlar", "Блюда", "Main dishes", "🍲", 1),
    ("Ichimliklar", "Напитки", "Drinks", "🥤", 2),
    ("Salatlar", "Салаты", "Salads", "🥗", 3),
    ("Desertlar", "Десерты", "Desserts", "🍰", 4),
    ("Non va pishiriqlar", "Выпечка", "Bakery", "🥖", 5),
]

# name_uz, name_ru, name_en, price, prep, category, description_uz, ru, en
PRODUCTS = [
    (
        "Osh", "Плов", "Pilaf", 38000, 18, "Taomlar",
        "Tandirda dimlangan an'anaviy o‘zbek palovi, qazi va quail tuxumi bilan",
        "Классический узбекский плов с казы и перепелиным яйцом",
        "Traditional Uzbek pilaf with qazi and quail egg",
    ),
    (
        "Lag'mon", "Лагман", "Lagman", 32000, 15, "Taomlar",
        "Qo‘l bilan cho‘zilgan lag'mon, mol go‘shti va sabzavotlar bilan",
        "Лапша ручной вытяжки с говядиной и овощами",
        "Hand-pulled noodle soup with beef and vegetables",
    ),
    (
        "Shashlik", "Шашлык", "Kebab", 25000, 12, "Taomlar",
        "Cho‘g‘da pishirilgan mol go‘shti shashligi, ko‘k piyoz bilan",
        "Шашлык из говядины на углях с зелёным луком",
        "Charcoal-grilled beef kebab with spring onion",
    ),
    (
        "Manti", "Манты", "Manti", 28000, 20, "Taomlar",
        "Bug‘da pishirilgan manti, qatiq va qizil qalampir sousi bilan",
        "Манты на пару с катыком и соусом из красного перца",
        "Steamed dumplings with yogurt and red pepper sauce",
    ),
    (
        "Shurpa", "Шурпа", "Shurpa", 30000, 22, "Taomlar",
        "Qo‘y go‘shtidan to‘yimli shurpa, yangi ko‘katlar bilan",
        "Наваристая шурпа из баранины со свежей зеленью",
        "Hearty lamb soup with fresh herbs",
    ),
    (
        "Ko‘k choy", "Зелёный чай", "Green tea", 8000, 5, "Ichimliklar",
        "Choynak ko‘k choy, an‘anaviy choy marosimi uchun",
        "Чайник зелёного чая для традиционной чайной церемонии",
        "Pot of green tea for a traditional tea ceremony",
    ),
    (
        "Cola 0.5", "Кола 0.5", "Cola 0.5", 12000, 2, "Ichimliklar",
        "Muz bilan sovuq gazlangan ichimlik",
        "Холодный газированный напиток со льдом",
        "Chilled sparkling drink with ice",
    ),
    (
        "Ayron", "Айран", "Ayran", 10000, 3, "Ichimliklar",
        "Uy ayroni, yangi yalpiz barglari bilan",
        "Домашний айран со свежей мятой",
        "Homemade ayran with fresh mint",
    ),
    (
        "Limonad", "Лимонад", "Lemonade", 15000, 4, "Ichimliklar",
        "Limon, yalpiz va tabiiy asal bilan tayyorlangan limonad",
        "Лимонад из лимона, мяты и натурального мёда",
        "Lemonade with lemon, mint and natural honey",
    ),
    (
        "Achichuq salat", "Салат ачичук", "Achichuk salad", 15000, 7, "Salatlar",
        "Pomidor va piyoz, yangi ko‘katlar bilan",
        "Помидоры и лук со свежей зеленью",
        "Tomato and onion salad with fresh herbs",
    ),
    (
        "Sezar salat", "Салат Цезарь", "Caesar salad", 28000, 10, "Salatlar",
        "Tovuq, parmezan va kruton bilan klassik Sezar",
        "Классический Цезарь с курицей, пармезаном и крутонами",
        "Classic Caesar with chicken, parmesan and croutons",
    ),
    (
        "Toshkent salati", "Ташкентский салат", "Tashkent salad", 18000, 8, "Salatlar",
        "Qazi, tuxum va yangi sabzavotlardan salat",
        "Салат из казы, яйца и свежих овощей",
        "Salad with qazi, egg and fresh vegetables",
    ),
    (
        "Chak-chak", "Чак-чак", "Chak-chak", 18000, 6, "Desertlar",
        "Asalli qarsildoq chak-chak, pista bilan",
        "Хрустящий чак-чак с мёдом и фисташками",
        "Crispy chak-chak with honey and pistachio",
    ),
    (
        "Medovik", "Медовик", "Honey cake", 22000, 5, "Desertlar",
        "Yumshoq asal tort, qaymoqli qatlamlar bilan",
        "Нежный медовик со сливочными слоями",
        "Soft honey cake with cream layers",
    ),
    (
        "Tiramisu", "Тирамису", "Tiramisu", 26000, 5, "Desertlar",
        "Klassik tiramisu, espresso va mascarpone bilan",
        "Классический тирамису с эспрессо и маскарпоне",
        "Classic tiramisu with espresso and mascarpone",
    ),
    (
        "Tandir non", "Тандырный хлеб", "Tandoor bread", 5000, 4, "Non va pishiriqlar",
        "Issiq tandir non, kunjut bilan",
        "Горячий тандырный хлеб с кунжутом",
        "Fresh tandoor bread with sesame",
    ),
    (
        "Patir", "Патыр", "Patir bread", 7000, 5, "Non va pishiriqlar",
        "Yumshoq qatlamli patir, sariyog‘ bilan",
        "Мягкий слоёный патыр с маслом",
        "Soft flaky patir bread with butter",
    ),
    (
        "Somsa", "Самса", "Samsa", 12000, 10, "Non va pishiriqlar",
        "Tandirda pishirilgan go‘shtli somsa",
        "Самса с мясом, запечённая в тандыре",
        "Tandoor-baked meat samsa",
    ),
]

INGREDIENTS = [
    ("Guruch", "g", "120000", "20000", "12"),
    ("Mol go‘shti", "g", "60000", "15000", "85"),
    ("Qo‘y go‘shti", "g", "42000", "12000", "92"),
    ("Tovuq", "g", "38000", "10000", "46"),
    ("Piyoz", "g", "40000", "8000", "4"),
    ("Sabzi", "g", "50000", "10000", "5"),
    ("Kartoshka", "g", "46000", "9000", "6"),
    ("Un", "g", "90000", "15000", "6"),
    ("Pomidor", "g", "30000", "6000", "9"),
    ("Ko‘kat", "g", "4500", "2000", "18"),
    ("Ziravorlar", "g", "3200", "1500", "120"),
]

RECIPES = {
    "Osh": [("Guruch", "200"), ("Mol go‘shti", "120"), ("Piyoz", "40"), ("Sabzi", "80"), ("Ziravorlar", "4")],
    "Lag'mon": [("Un", "180"), ("Mol go‘shti", "100"), ("Pomidor", "50"), ("Ko‘kat", "10")],
    "Shashlik": [("Mol go‘shti", "180"), ("Piyoz", "30"), ("Ziravorlar", "3")],
    "Manti": [("Un", "150"), ("Qo‘y go‘shti", "120"), ("Piyoz", "50")],
    "Shurpa": [("Qo‘y go‘shti", "150"), ("Kartoshka", "90"), ("Sabzi", "60"), ("Ko‘kat", "12")],
    "Tandir non": [("Un", "150")],
    "Patir": [("Un", "160")],
    "Somsa": [("Un", "120"), ("Mol go‘shti", "80"), ("Piyoz", "40")],
    "Achichuq salat": [("Pomidor", "150"), ("Piyoz", "40"), ("Ko‘kat", "8")],
    "Sezar salat": [("Tovuq", "120"), ("Pomidor", "40"), ("Ko‘kat", "8")],
    "Toshkent salati": [("Mol go‘shti", "90"), ("Pomidor", "60"), ("Ko‘kat", "6")],
}

DEMO_CUSTOMERS = [
    ("Dilnoza Karimova", "+998 90 123 45 67", "dilnoza@example.com"),
    ("Sardor Rahimov", "+998 91 234 56 78", "sardor@example.com"),
    ("Malika Yusupova", "+998 93 345 67 89", ""),
    ("Javohir Tursunov", "+998 94 456 78 90", "javohir@example.com"),
    ("Nodira Abdullayeva", "+998 95 567 89 01", ""),
    ("Bekzod Ismoilov", "+998 97 678 90 12", "bekzod@example.com"),
    ("Shaxnoza Qodirova", "+998 88 789 01 23", ""),
    ("Aziz Mirzayev", "+998 90 890 12 34", "aziz@example.com"),
    ("Gulnora Salimova", "+998 91 901 23 45", ""),
    ("Rustam Nazarov", "+998 93 012 34 56", "rustam@example.com"),
    ("Zulfiya Ergasheva", "+998 94 111 22 33", ""),
    ("Sanjar Yo‘ldoshev", "+998 95 222 33 44", "sanjar@example.com"),
]

RESERVATION_NOTES = [
    "Tug‘ilgan kun, tort bilan keling.",
    "Deraza yonidagi stol bo‘lsa yaxshi bo‘ladi.",
    "Ish uchrashuvi uchun tinch joy.",
    "Bolalar bilan, stul kerak.",
    "Yubileyni nishonlaymiz.",
    "Menyu bo‘yicha oldindan maslahat kerak.",
]

EXPENSES = [
    ("Ijara", "Oylik ijara to‘lovi", 8000000),
    ("Xarid", "Go‘sht va sabzavotlar xaridi", 2450000),
    ("Xarid", "Ichimliklar zaxirasi", 980000),
    ("Kommunal", "Elektr va suv to‘lovi", 1250000),
    ("Oylik", "Xodimlar uchun avans", 6000000),
    ("Marketing", "Ijtimoiy tarmoqlarda reklama", 750000),
    ("Xizmat", "Idish-tovoq yuvish xizmati", 450000),
    ("Xarid", "Un va ziravorlar", 1320000),
]

NOTIFICATIONS = [
    ("order", "Yangi buyurtma qabul qilindi", "Stol 4 · QR menyu orqali buyurtma"),
    ("stock", "Zaxira kamaymoqda", "Pomidor minimal zaxiradan pastga tushdi"),
    ("reservation", "Yangi bron so‘rovi", "Bugun 19:30 · 4 mehmon"),
    ("finance", "Kunlik hisobot tayyor", "Kechagi savdo hisoboti shakllantirildi"),
]


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


class Command(BaseCommand):
    help = "Create staff roles, demo catalog, 3D models, images, sales history and settings."

    def add_arguments(self, parser):
        parser.add_argument("--password", default="Admin12345!", help="Password for new staff accounts.")
        parser.add_argument("--reset-passwords", action="store_true", help="Reset passwords of existing accounts.")
        parser.add_argument("--tables", type=int, default=14, help="Number of tables to create.")
        parser.add_argument("--no-orders", action="store_true", help="Skip demo sales history.")
        parser.add_argument("--force-orders", action="store_true", help="Create sales history even if orders exist.")
        parser.add_argument("--no-media", action="store_true", help="Skip generated demo images and 3D models.")

    @transaction.atomic
    def handle(self, *args, **options):
        from ...models import Restaurant
        from ...tenancy import set_current_restaurant

        restaurant = Restaurant.objects.order_by("id").first()
        if restaurant is None:
            restaurant = Restaurant.objects.create(name="Restoran3D", slug="restoran3d")
        # Seed everything into the default tenant so it stays visible after scoping.
        set_current_restaurant(restaurant)
        self.rnd = random.Random(20261127)
        self._staff(options)
        self._settings()
        categories = self._categories()
        products = self._products(categories, options["no_media"])
        self._ingredients()
        self._recipes(products)
        tables = self._tables(options["tables"])
        customers = self._customers()
        if not options["no_orders"] and (options["force_orders"] or not Order.objects.exists()):
            self._orders(products, tables, customers)
        self._reservations(tables)
        self._finance()
        self._stock_movements()
        self._notifications()
        self._audit()

        self.stdout.write(self.style.SUCCESS("Demo data ready."))
        if options["no_media"]:
            self.stdout.write(self.style.WARNING("Media skipped (--no-media)."))
        self.stdout.write(self.style.WARNING("Change the default password before going live."))

    # ------------------------------------------------------------------ staff
    def _staff(self, options):
        password = options["password"]
        created_users = []
        for username, full_name, role in STAFF:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={
                    "full_name": full_name,
                    "role": role,
                    "is_staff": role == Role.ADMIN,
                    "is_superuser": role == Role.ADMIN,
                    "phone": "+998 71 200 03 03",
                },
            )
            changed = False
            if created or options["reset_passwords"]:
                user.set_password(password)
                changed = True
            if not created and user.role != role:
                user.role = role
                changed = True
            if changed:
                user.save()
            if created:
                created_users.append(username)
        if created_users:
            self.stdout.write(f"Created accounts: {', '.join(created_users)}")

    def _settings(self):
        settings_obj = RestaurantSettings.load()
        settings_obj.name = settings_obj.name or "Restoran3D"
        settings_obj.legal_name = settings_obj.legal_name or "Restoran3D MChJ"
        settings_obj.address = settings_obj.address or "Toshkent, Amir Temur ko‘chasi 15"
        settings_obj.phone = settings_obj.phone or "+998 71 200 03 03"
        settings_obj.email = settings_obj.email or "hello@restoran3d.uz"
        if settings_obj.service_fee_percent == 0:
            settings_obj.service_fee_percent = Decimal("5")
        settings_obj.receipt_footer = settings_obj.receipt_footer or "Rahmat! / Спасибо! / Thank you!"
        settings_obj.save()

    # ---------------------------------------------------------------- catalog
    def _categories(self):
        for name_uz, name_ru, name_en, icon, order in CATEGORIES:
            Category.objects.get_or_create(
                name_uz=name_uz,
                defaults={
                    "name_ru": name_ru,
                    "name_en": name_en,
                    "icon": icon,
                    "sort_order": order,
                    "slug": name_en.lower().replace(" ", "-"),
                },
            )
        return {category.name_uz: category for category in Category.objects.all()}

    def _products(self, categories, skip_media):
        products = {}
        for index, row in enumerate(PRODUCTS):
            (
                name_uz, name_ru, name_en, price, prep, category_name,
                desc_uz, desc_ru, desc_en,
            ) = row
            product, _ = Product.objects.get_or_create(
                name_uz=name_uz,
                defaults={
                    "name_ru": name_ru,
                    "name_en": name_en,
                    "description_uz": desc_uz,
                    "description_ru": desc_ru,
                    "description_en": desc_en,
                    "price": Decimal(price),
                    "cost_price": (Decimal(price) * Decimal("0.42")).quantize(Decimal("0.01")),
                    "category": categories[category_name],
                    "prep_minutes": prep,
                    "sort_order": index,
                    "sku": f"R3D-{1000 + index}",
                },
            )
            products[name_uz] = product
            if not skip_media:
                self._apply_media(product)
        # keep existing demo rows in sync with the current copy/prices
        for index, row in enumerate(PRODUCTS):
            name_uz, name_ru, name_en, price, prep, category_name, desc_uz, desc_ru, desc_en = row
            product = products[name_uz]
            updates = {}
            if product.name_ru != name_ru:
                updates["name_ru"] = name_ru
            if product.name_en != name_en:
                updates["name_en"] = name_en
            if product.description_uz != desc_uz:
                updates["description_uz"] = desc_uz
            if product.description_ru != desc_ru:
                updates["description_ru"] = desc_ru
            if product.description_en != desc_en:
                updates["description_en"] = desc_en
            if updates:
                Product.objects.filter(pk=product.pk).update(**updates)
        return {product.name_uz: product for product in Product.objects.all()}

    def _apply_media(self, product):
        slug = _slug(product.name_en or product.name_uz)
        image_name = getattr(product.image, "name", "") or ""
        if not image_name or ("demo-" in image_name and not self._file_exists(product.image)):
            if product.image:
                product.image.delete(save=False)
            product.image.save(f"demo-{slug}.png", ContentFile(dish_png(product.name_uz)), save=False)
        if product.name_uz in DISPLAY_DISHES:
            model_name = getattr(product.model_3d, "name", "") or ""
            missing = bool(model_name) and not self._file_exists(product.model_3d)
            if not model_name or missing or ("demo-" in model_name and not self._valid_glb(product)):
                if product.model_3d:
                    product.model_3d.delete(save=False)
                product.model_3d.save(f"demo-{slug}.glb", ContentFile(dish_glb(product.name_uz)), save=False)
        product.save()

    @staticmethod
    def _file_exists(field):
        if not field:
            return False
        try:
            return field.storage.exists(field.name)
        except Exception:
            return False

    @staticmethod
    def _valid_glb(product):
        """True when the attached model is a readable GLB container."""
        if not product.model_3d:
            return False
        try:
            with product.model_3d.open("rb") as handle:
                head = handle.read(12)
        except Exception:
            return False
        if len(head) < 12 or head[:4] != b"glTF":
            return False
        return struct.unpack("<I", head[8:12])[0] > 20

    def _ingredients(self):
        ingredients = {}
        for name, unit, stock, min_stock, cost in INGREDIENTS:
            ingredient, _ = Ingredient.objects.get_or_create(
                name=name,
                defaults={
                    "unit": unit,
                    "stock": Decimal(stock),
                    "min_stock": Decimal(min_stock),
                    "cost_per_unit": Decimal(cost),
                },
            )
            ingredients[name] = ingredient
        # keep the low-stock dashboard alive: tomato below its minimum
        tomato = ingredients["Pomidor"]
        if tomato.stock > tomato.min_stock:
            tomato.stock = tomato.min_stock - Decimal("1200")
            tomato.save(update_fields=["stock", "updated_at"])
        self.ingredients = ingredients

    def _recipes(self, products):
        for product_name, rows in RECIPES.items():
            product = products.get(product_name)
            if not product:
                continue
            for ingredient_name, quantity in rows:
                ingredient = self.ingredients.get(ingredient_name)
                if ingredient:
                    RecipeItem.objects.get_or_create(
                        product=product, ingredient=ingredient, defaults={"quantity": Decimal(quantity)}
                    )

    def _tables(self, count):
        zones = [("Asosiy zal", 1, 6), ("Terrasa", 7, 10), ("VIP xona", 11, 14)]
        tables = []
        for number in range(1, count + 1):
            zone = next((name for name, start, end in zones if start <= number <= end), "Asosiy zal")
            table, _ = RestaurantTable.objects.get_or_create(
                number=str(number),
                defaults={"seats": 6 if number % 4 == 0 else 4, "zone": zone},
            )
            if not table.zone:
                table.zone = zone
                table.save(update_fields=["zone"])
            tables.append(table)
        # visual variety on the tables screen
        for table, status in ((tables[1], RestaurantTable.Status.OCCUPIED), (tables[3], RestaurantTable.Status.OCCUPIED), (tables[6], RestaurantTable.Status.RESERVED)):
            if table.status != status:
                table.status = status
                table.save(update_fields=["status"])
        return tables

    def _customers(self):
        customers = []
        for name, phone, email in DEMO_CUSTOMERS:
            customer, _ = Customer.objects.get_or_create(
                phone=phone, defaults={"name": name, "email": email}
            )
            customers.append(customer)
        return customers

    # ----------------------------------------------------------------- orders
    def _orders(self, products, tables, customers):
        waiters = list(User.objects.filter(role__in=[Role.WAITER, Role.MANAGER]))
        cashiers = list(User.objects.filter(role__in=[Role.CASHIER, Role.MANAGER, Role.ADMIN]))
        pool = [p for p in products.values() if p.is_active]
        today = timezone.localdate()
        tz = timezone.get_current_timezone()
        counts = {}

        taken_numbers = set(Order.objects.values_list("number", flat=True))

        def next_number(day):
            seq = counts.get(day, 0) + 1
            candidate = f"{day:%y%m%d}-{seq:04d}"
            while candidate in taken_numbers:
                seq += 1
                candidate = f"{day:%y%m%d}-{seq:04d}"
            counts[day] = seq
            taken_numbers.add(candidate)
            return candidate

        def make_order(day, hour, minute, status, order_type, items, customer, table, paid, source):
            created = datetime.combine(day, time(hour, minute), tzinfo=tz)
            order = Order.objects.create(
                type=order_type,
                status=status,
                source=source,
                table=table if order_type == Order.Type.DINE_IN else None,
                customer=customer,
                customer_name=customer.name if customer else "",
                phone=customer.phone if customer else "",
                address="Toshkent, Chilonzor 12-kvartal, 24-uy" if order_type == Order.Type.DELIVERY else "",
                waiter=self.rnd.choice(waiters) if waiters and order_type == Order.Type.DINE_IN else None,
                cashier=self.rnd.choice(cashiers) if paid and cashiers else None,
                note=self.rnd.choice(["", "", "Tez tayyorlansin", "Sous alohida", "Kam tuz"]) if self.rnd.random() < 0.3 else "",
                delivery_fee=Decimal("12000") if order_type == Order.Type.DELIVERY else Decimal("0"),
            )
            for product, quantity in items:
                OrderItem.objects.create(
                    order=order, product=product, name=product.name_uz, price=product.price, quantity=quantity
                )
            if status == Order.Status.CANCELLED:
                order.cancel_reason = "Mijoz buyurtmani bekor qildi"
            order.recalculate()
            if paid and status != Order.Status.CANCELLED:
                method = self.rnd.choices([Payment.Method.CASH, Payment.Method.CARD], [0.45, 0.55])[0]
                received = order.total if method == Payment.Method.CARD else order.total + Decimal("10000")
                payment = Payment.objects.create(
                    order=order,
                    method=method,
                    amount=order.total,
                    received=received,
                    change=received - order.total,
                    created_by=order.cashier,
                )
                Payment.objects.filter(pk=payment.pk).update(created_at=created + timedelta(minutes=8))
                order.payment_status = Order.PaymentStatus.PAID
                order.paid_amount = order.total
                order.save(update_fields=["payment_status", "paid_amount", "updated_at"])
                Transaction.objects.create(
                    type=Transaction.Type.INCOME,
                    amount=order.total,
                    category="Savdo",
                    description=f"Buyurtma #{order.number}",
                    order=order,
                    created_by=order.cashier,
                    occurred_on=day,
                )
            order.number = next_number(day)
            accepted = created + timedelta(minutes=self.rnd.randint(1, 4))
            ready = accepted + timedelta(minutes=self.rnd.randint(8, 22))
            completed = ready + timedelta(minutes=self.rnd.randint(4, 18))
            Order.objects.filter(pk=order.pk).update(
                number=order.number,
                created_at=created,
                updated_at=completed,
                accepted_at=accepted if status != Order.Status.NEW else None,
                ready_at=ready if status in {Order.Status.READY, Order.Status.COMPLETED, Order.Status.DELIVERING} else None,
                completed_at=completed if status == Order.Status.COMPLETED else None,
            )
            if customer:
                Customer.objects.filter(pk=customer.pk).update(
                    visits=customer.visits + 1,
                    total_spent=customer.total_spent + order.total,
                    bonus_points=customer.bonus_points + (order.total * Decimal("0.01")).quantize(Decimal("0.01")),
                )
                customer.refresh_from_db()
            return order

        statuses_past = [
            Order.Status.COMPLETED,
            Order.Status.COMPLETED,
            Order.Status.COMPLETED,
            Order.Status.COMPLETED,
            Order.Status.COMPLETED,
            Order.Status.COMPLETED,
            Order.Status.CANCELLED,
        ]
        for offset in range(13, -1, -1):
            day = today - timedelta(days=offset)
            base = 5 if offset else 4
            daily = base + self.rnd.randint(0, 5)
            for _ in range(daily):
                hour = self.rnd.choice([12, 13, 14, 18, 19, 20, 21, 22])
                minute = self.rnd.randint(0, 59)
                type_roll = self.rnd.random()
                order_type = (
                    Order.Type.DINE_IN if type_roll < 0.62
                    else Order.Type.TAKEAWAY if type_roll < 0.85
                    else Order.Type.DELIVERY
                )
                items = []
                for product in self.rnd.sample(pool, self.rnd.randint(1, 4)):
                    items.append((product, self.rnd.choices([1, 2, 3], [0.64, 0.26, 0.1])[0]))
                customer = self.rnd.choice(customers) if self.rnd.random() < 0.55 else None
                status = self.rnd.choice(statuses_past)
                table = self.rnd.choice(tables) if order_type == Order.Type.DINE_IN else None
                source = self.rnd.choices([Order.Source.POS, Order.Source.QR, Order.Source.WEB], [0.6, 0.28, 0.12])[0]
                make_order(day, hour, minute, status, order_type, items, customer, table, status != Order.Status.CANCELLED, source)

        # a live service right now for the kitchen board / dashboard
        live = [
            (12, 35, Order.Status.NEW, Order.Type.DINE_IN),
            (12, 41, Order.Status.PREPARING, Order.Type.DINE_IN),
            (12, 48, Order.Status.ACCEPTED, Order.Type.TAKEAWAY),
            (12, 52, Order.Status.READY, Order.Type.DINE_IN),
        ]
        for hour, minute, status, order_type in live:
            items = [(self.rnd.choice(pool), self.rnd.randint(1, 2)) for _ in range(2)]
            make_order(today, hour, minute, status, order_type, items, self.rnd.choice(customers), self.rnd.choice(tables) if order_type == Order.Type.DINE_IN else None, False, Order.Source.POS)

        self.stdout.write(f"Orders ready: {Order.objects.count()} total, {OrderItem.objects.count()} items.")

    # ----------------------------------------------------------- other demos
    def _reservations(self, tables):
        if Reservation.objects.exists():
            return
        today = timezone.localdate()
        statuses = [
            Reservation.Status.CONFIRMED,
            Reservation.Status.PENDING,
            Reservation.Status.CONFIRMED,
            Reservation.Status.PENDING,
            Reservation.Status.SEATED,
            Reservation.Status.COMPLETED,
        ]
        for index, status in enumerate(statuses):
            name, phone, email = DEMO_CUSTOMERS[index]
            offset = 0 if index % 2 else 1
            Reservation.objects.create(
                name=name,
                phone=phone,
                email=email,
                date=today + timedelta(days=offset),
                time=time(12 + index * 2 if index < 5 else 20, 0 if index % 2 else 30),
                guests=2 + (index % 4) * 2,
                table=tables[index % len(tables)],
                note=RESERVATION_NOTES[index],
                status=status,
            )

    def _finance(self):
        today = timezone.localdate()
        for index, (category, description, amount) in enumerate(EXPENSES):
            occurred = today - timedelta(days=index * 2 + 1)
            if Transaction.objects.filter(
                type=Transaction.Type.EXPENSE, category=category, description=description, occurred_on=occurred
            ).exists():
                continue
            Transaction.objects.create(
                type=Transaction.Type.EXPENSE,
                amount=Decimal(amount),
                category=category,
                description=description,
                occurred_on=occurred,
            )

    def _stock_movements(self):
        if StockMovement.objects.exists():
            return
        kitchen = User.objects.filter(role=Role.KITCHEN).first()
        for index, (name, _, _, _, _) in enumerate(INGREDIENTS[:6]):
            ingredient = self.ingredients[name]
            StockMovement.objects.create(
                ingredient=ingredient,
                type=StockMovement.Type.IN,
                quantity=Decimal(self.rnd.randint(5, 30) * 1000),
                note="Yetkazib beruvchidan qabul qilindi",
                created_by=kitchen,
            )
            StockMovement.objects.create(
                ingredient=ingredient,
                type=StockMovement.Type.OUT if index % 3 else StockMovement.Type.WASTE,
                quantity=Decimal(self.rnd.randint(200, 900)),
                note="Kunlik ishlab chiqarish",
                created_by=kitchen,
            )

    def _notifications(self):
        if Notification.objects.exists():
            return
        for kind, title, body in NOTIFICATIONS:
            Notification.objects.create(kind=kind, title=title, body=body)

    def _audit(self):
        if AuditLog.objects.exists():
            return
        admin = User.objects.filter(role=Role.ADMIN).first()
        orders = list(Order.objects.order_by("-id")[:6])
        for order in orders:
            AuditLog.objects.create(
                actor=admin,
                action="order.paid" if order.payment_status == Order.PaymentStatus.PAID else "order.created",
                entity="order",
                entity_id=str(order.id),
                data={"number": order.number, "total": str(order.total)},
                ip="127.0.0.1",
            )
