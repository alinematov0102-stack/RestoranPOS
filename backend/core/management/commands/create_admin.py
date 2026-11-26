"""Create (or update) the production administrator from environment variables.

    ADMIN_USERNAME=owner ADMIN_PASSWORD='long-random-password' python manage.py create_admin

Idempotent: if the user already exists, the password is only changed with --reset-password.
Unlike `seed_demo`, this creates no demo data and is safe to run in production.
"""
import os

from django.core.management.base import BaseCommand, CommandError

from core.models import Role, User


class Command(BaseCommand):
    help = "Create the ADMIN account from ADMIN_USERNAME / ADMIN_PASSWORD (or flags)."

    def add_arguments(self, parser):
        parser.add_argument("--username", default=os.environ.get("ADMIN_USERNAME"))
        parser.add_argument("--password", default=os.environ.get("ADMIN_PASSWORD"))
        parser.add_argument("--full-name", default=os.environ.get("ADMIN_FULL_NAME", "Administrator"))
        parser.add_argument("--reset-password", action="store_true")

    def handle(self, *args, **opts):
        username, password = opts["username"], opts["password"]
        if not username or not password:
            raise CommandError("ADMIN_USERNAME and ADMIN_PASSWORD are required.")
        if len(password) < 10:
            raise CommandError("Admin password must be at least 10 characters.")
        user, created = User.objects.get_or_create(
            username=username,
            defaults={"role": Role.ADMIN, "full_name": opts["full_name"], "is_staff": True, "is_superuser": True},
        )
        if created or opts["reset_password"]:
            user.set_password(password)
            user.role, user.is_staff, user.is_superuser, user.is_active = Role.ADMIN, True, True, True
            user.save()
            self.stdout.write(self.style.SUCCESS(f"Admin '{username}' {'created' if created else 'password reset'}."))
        else:
            self.stdout.write(f"Admin '{username}' already exists; nothing changed.")
