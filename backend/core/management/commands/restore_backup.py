"""Restore a JSON backup. Destructive: requires --confirm and a fresh backup first.

Encrypted backups (``.json.enc``) are decrypted in memory with
``BACKUP_ENCRYPTION_KEY`` and loaded through a temporary fixture file.
"""
import tempfile
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from core.backup import read_backup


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
        try:
            data = read_backup(path)
        except ValueError as exc:
            raise CommandError(str(exc)) from exc

        handle = tempfile.NamedTemporaryFile("wb", suffix=".json", delete=False)
        try:
            with handle:
                handle.write(data)
            call_command("flush", interactive=False)
            call_command("loaddata", handle.name)
        finally:
            Path(handle.name).unlink(missing_ok=True)
        self.stdout.write(self.style.SUCCESS(f"Restored {path.name}"))
