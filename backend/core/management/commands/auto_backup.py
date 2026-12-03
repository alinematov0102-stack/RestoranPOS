"""Create a timestamped JSON backup and prune old ones.

Add to cron (or a scheduler) for automatic backups:
    0 3 * * * cd /app && python manage.py auto_backup --keep 14

With ``BACKUP_ENCRYPTION_KEY`` set the file is encrypted (``.json.enc``);
``restore_backup`` decrypts it automatically.
"""
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from core.backup import PREFIX, SUFFIXES, dump_backup, new_backup_path


class Command(BaseCommand):
    help = "Create a JSON backup of all Restoran3D data and keep the newest N files."

    def add_arguments(self, parser):
        parser.add_argument("--keep", type=int, default=14)

    def handle(self, *args, **options):
        directory = Path(settings.BACKUP_DIR)
        path = new_backup_path(directory)
        dump_backup(path)
        self.stdout.write(self.style.SUCCESS(f"Backup written: {path}"))

        backups = sorted(
            (
                item
                for item in directory.iterdir()
                if item.name.startswith(PREFIX) and item.name.endswith(SUFFIXES)
            ),
            key=lambda item: item.name,
            reverse=True,
        )
        for old in backups[options["keep"] :]:
            old.unlink()
            self.stdout.write(f"Removed old backup: {old.name}")
