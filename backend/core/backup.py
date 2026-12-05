"""JSON backup helpers with optional encryption at rest.

``dumpdata`` output is written as-is when no key is configured. With
``BACKUP_ENCRYPTION_KEY`` (a Fernet key) the file is prefixed with ``MAGIC`` and
encrypted, so a stolen backup cannot be read without the key.
"""
import io
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.utils import timezone

from .tenancy import unscoped_access

MAGIC = b"R3DENC1\n"
PREFIX = "backup-"
SUFFIXES = (".json", ".json.enc")


def _fernet():
    key = getattr(settings, "BACKUP_ENCRYPTION_KEY", "")
    if not key:
        # A backup holds every restaurant's data; writing it as plain JSON would
        # leak all tenants, so a missing key is a hard error, not a fallback.
        raise RuntimeError(
            "BACKUP_ENCRYPTION_KEY is not configured; refusing to write an unencrypted backup."
        )
    from cryptography.fernet import Fernet

    return Fernet(key.encode() if isinstance(key, str) else key)


def encryption_enabled():
    return bool(getattr(settings, "BACKUP_ENCRYPTION_KEY", ""))


def new_backup_path(directory):
    """Timestamped path inside ``directory``, encrypted when a key is set."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    stamp = timezone.localtime().strftime("%Y%m%d-%H%M%S")
    suffix = ".json.enc" if encryption_enabled() else ".json"
    return directory / f"{PREFIX}{stamp}{suffix}"


def dump_backup(path):
    """Dump the ``core`` app to ``path``, encrypting it when configured."""
    buffer = io.StringIO()
    # A backup must cover every restaurant even when it is triggered from a
    # request that has no tenant selected.
    with unscoped_access():
        call_command("dumpdata", "core", indent=1, stdout=buffer)
    data = buffer.getvalue().encode("utf-8")
    fernet = _fernet()
    if fernet is not None:
        data = MAGIC + fernet.encrypt(data)
    path = Path(path)
    path.write_bytes(data)
    return path


def read_backup(path):
    """Return the JSON bytes of a backup, decrypting encrypted ones."""
    data = Path(path).read_bytes()
    if data.startswith(MAGIC):
        if not encryption_enabled():
            raise ValueError("BACKUP_ENCRYPTION_KEY is required to read this backup.")
        data = _fernet().decrypt(data[len(MAGIC) :])
    return data
