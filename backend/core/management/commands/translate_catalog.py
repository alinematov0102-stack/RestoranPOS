from django.core.management.base import BaseCommand

from core.models import Category, Product
from core.translation import translate_text


class Command(BaseCommand):
    help = "Fill missing RU/EN names and descriptions from the Uzbek source text."

    def add_arguments(self, parser):
        parser.add_argument("--langs", default="ru,en", help="Comma-separated target languages (ru,en).")
        parser.add_argument("--force", action="store_true", help="Overwrite existing translations.")
        parser.add_argument("--dry-run", action="store_true", help="Show what would change without saving.")
        parser.add_argument("--limit", type=int, default=0, help="Maximum products per run (0 = all).")

    def handle(self, *args, **options):
        langs = [value.strip() for value in options["langs"].split(",") if value.strip() in ("ru", "en")]
        force = options["force"]
        dry_run = options["dry_run"]
        changed = 0

        for category in Category.objects.all():
            updates = []
            for lang in langs:
                field = f"name_{lang}"
                if force or not getattr(category, field):
                    value = translate_text(category.name_uz, lang)
                    if value:
                        setattr(category, field, value)
                        updates.append(field)
            if updates:
                changed += 1
                self.stdout.write(f"Category {category.id} ({category.name_uz}): {', '.join(updates)}")
                if not dry_run:
                    category.save(update_fields=updates)

        products = Product.objects.all().order_by("id")
        if options["limit"]:
            products = products[: options["limit"]]
        for product in products:
            updates = []
            for lang in langs:
                name_field = f"name_{lang}"
                if force or not getattr(product, name_field):
                    value = translate_text(product.name_uz, lang)
                    if value:
                        setattr(product, name_field, value)
                        updates.append(name_field)
                desc_field = f"description_{lang}"
                if product.description_uz and (force or not getattr(product, desc_field)):
                    value = translate_text(product.description_uz, lang)
                    if value:
                        setattr(product, desc_field, value)
                        updates.append(desc_field)
            if updates:
                changed += 1
                self.stdout.write(f"Product {product.id} ({product.name_uz}): {', '.join(updates)}")
                if not dry_run:
                    product.save(update_fields=updates)

        suffix = " (dry run)" if dry_run else ""
        self.stdout.write(self.style.SUCCESS(f"Translated {changed} records{suffix}."))
