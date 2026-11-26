"""Create a timestamped JSON backup and prune old ones.

Add to cron (or a scheduler) for automatic backups:
    0 3 * * * cd /app && python manage.py auto_backup --keep 14
"""
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone


class Command(BaseCommand):
    help = "Create a JSON backup of all Restoran3D data and keep the newest N files."

    def add_arguments(self, parser):
        parser.add_argument("--keep", type=int, default=14)

    def handle(self, *args, **options):
        directory = Path(settings.BACKUP_DIR)
        directory.mkdir(parents=True, exist_ok=True)
        name = f"backup-{timezone.localtime():%Y%m%d-%H%M%S}.json"
        path = directory / name
        call_command("dumpdata", "core", indent=1, output=str(path))
        self.stdout.write(self.style.SUCCESS(f"Backup written: {path}"))

        backups = sorted(directory.glob("backup-*.json"), key=lambda item: item.stat().st_mtime, reverse=True)
        for old in backups[options["keep"]:]:
            old.unlink()
            self.stdout.write(f"Removed old backup: {old.name}")
