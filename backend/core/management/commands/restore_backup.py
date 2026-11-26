"""Restore a JSON backup. Destructive: requires --confirm and a fresh backup first."""
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Restore data from a backup JSON file (destructive)."

    def add_arguments(self, parser):
        parser.add_argument("name", help="Backup file name inside the backups directory.")
        parser.add_argument("--confirm", action="store_true")

    def handle(self, *args, **options):
        if not options["confirm"]:
            raise CommandError("Refusing to overwrite data without --confirm. Create a backup first.")
        path = Path(settings.BACKUP_DIR) / Path(options["name"]).name
        if not path.is_file():
            raise CommandError(f"Backup not found: {path}")
        call_command("flush", interactive=False)
        call_command("loaddata", str(path))
        self.stdout.write(self.style.SUCCESS(f"Restored {path.name}"))
