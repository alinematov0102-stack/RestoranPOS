"""Create the staff accounts and starter catalog.

This is demo/bootstrap data, not real restaurant data. Run it explicitly:

    python manage.py seed_demo --password 'StrongPass!23'

Existing records are reused, so the command is safe to re-run.
"""
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from core.models import (
    Category,
    Ingredient,
    Product,
    RecipeItem,
    RestaurantSettings,
    RestaurantTable,
    Role,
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

PRODUCTS = [
    ("Osh", "Плов", "Pilaf", 38000, "An'anaviy o‘zbek palovi", "Классический узбекский плов", "Traditional Uzbek pilaf", 0),
    ("Lag'mon", "Лагман", "Lagman", 32000, "Qo‘l bilan cho‘zilgan lag'mon", "Лапша ручной вытяжки", "Hand-pulled noodle soup", 0),
    ("Shashlik", "Шашлык", "Kebab", 25000, "Mol go‘shtidan shashlik", "Шашлык из говядины", "Beef kebab", 0),
    ("Tandir non", "Тандырный хлеб", "Tandoor bread", 5000, "Issiq tandir non", "Свежий тандырный хлеб", "Fresh tandoor bread", 4),
    ("Achichuq salat", "Салат ачичук", "Achichuk salad", 15000, "Pomidor va piyoz", "Помидоры и лук", "Tomato and onion salad", 2),
    ("Ko‘k choy", "Зелёный чай", "Green tea", 8000, "Choynak ko‘k choy", "Чайник зелёного чая", "Pot of green tea", 1),
    ("Cola 0.5", "Кола 0.5", "Cola 0.5", 12000, "Sovuq ichimlik", "Холодный напиток", "Cold drink", 1),
    ("Chak-chak", "Чак-чак", "Chak-chak", 18000, "Asalli desert", "Десерт с мёдом", "Honey dessert", 3),
]

INGREDIENTS = [
    ("Guruch", "g", "120000", "20000", "12"),
    ("Mol go‘shti", "g", "60000", "15000", "85"),
    ("Piyoz", "g", "40000", "8000", "4"),
    ("Sabzi", "g", "50000", "10000", "5"),
    ("Un", "g", "90000", "15000", "6"),
    ("Pomidor", "g", "30000", "6000", "9"),
]

RECIPES = {
    "Osh": [("Guruch", "200"), ("Mol go‘shti", "120"), ("Piyoz", "40"), ("Sabzi", "80")],
    "Lag'mon": [("Un", "180"), ("Mol go‘shti", "100"), ("Pomidor", "50")],
    "Shashlik": [("Mol go‘shti", "180"), ("Piyoz", "30")],
    "Tandir non": [("Un", "150")],
    "Achichuq salat": [("Pomidor", "150"), ("Piyoz", "40")],
}


class Command(BaseCommand):
    help = "Create staff roles, starter categories/products, tables and settings."

    def add_arguments(self, parser):
        parser.add_argument("--password", default="Admin12345!", help="Password for new staff accounts.")
        parser.add_argument("--reset-passwords", action="store_true", help="Reset passwords of existing accounts.")
        parser.add_argument("--tables", type=int, default=12, help="Number of tables to create.")

    @transaction.atomic
    def handle(self, *args, **options):
        password = options["password"]
        created_users = []
        for username, full_name, role in STAFF:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={"full_name": full_name, "role": role, "is_staff": role == Role.ADMIN, "is_superuser": role == Role.ADMIN},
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

        settings_obj = RestaurantSettings.load()
        settings_obj.name = settings_obj.name or "Restoran3D"
        settings_obj.save()

        for name_uz, name_ru, name_en, icon, order in CATEGORIES:
            Category.objects.get_or_create(
                name_uz=name_uz,
                defaults={"name_ru": name_ru, "name_en": name_en, "icon": icon, "sort_order": order, "slug": name_en.lower().replace(" ", "-")},
            )

        categories = {category.name_uz: category for category in Category.objects.all()}
        default_category = categories.get("Taomlar") or Category.objects.first()
        for name_uz, name_ru, name_en, price, desc_uz, desc_ru, desc_en, cat_index in PRODUCTS:
            category = list(categories.values())[cat_index] if len(categories) > cat_index else default_category
            Product.objects.get_or_create(
                name_uz=name_uz,
                defaults={
                    "name_ru": name_ru,
                    "name_en": name_en,
                    "description_uz": desc_uz,
                    "description_ru": desc_ru,
                    "description_en": desc_en,
                    "price": Decimal(price),
                    "cost_price": (Decimal(price) * Decimal("0.45")).quantize(Decimal("0.01")),
                    "category": category,
                    "prep_minutes": 15,
                },
            )

        ingredients = {}
        for name, unit, stock, min_stock, cost in INGREDIENTS:
            ingredient, _ = Ingredient.objects.get_or_create(
                name=name,
                defaults={"unit": unit, "stock": Decimal(stock), "min_stock": Decimal(min_stock), "cost_per_unit": Decimal(cost)},
            )
            ingredients[name] = ingredient

        for product_name, rows in RECIPES.items():
            product = Product.objects.filter(name_uz=product_name).first()
            if not product:
                continue
            for ingredient_name, quantity in rows:
                ingredient = ingredients.get(ingredient_name)
                if ingredient:
                    RecipeItem.objects.get_or_create(
                        product=product, ingredient=ingredient, defaults={"quantity": Decimal(quantity)}
                    )

        for number in range(1, options["tables"] + 1):
            RestaurantTable.objects.get_or_create(number=str(number), defaults={"seats": 4 if number % 3 else 6})

        self.stdout.write(self.style.SUCCESS("Bootstrap data ready."))
        if created_users:
            self.stdout.write(f"Created accounts: {', '.join(created_users)}")
        self.stdout.write(self.style.WARNING("Change the default password before going live."))
