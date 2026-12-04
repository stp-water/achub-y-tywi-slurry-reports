"""Daily backups of the reports database and photos.

- The database is copied with SQLite's own online backup function, so the copy is
  complete and consistent even while the site is in use.
- Photos are added to a zip file next to it.
- Backups older than BACKUP_KEEP_DAYS are deleted. Backups contain personal data,
  so this must match the retention decision (Section 9 item 2).
"""
import sqlite3
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

from ..settings import Settings
from ..timeutil import utcnow

PREFIX = "backup-"


def _db_path(database_url: str) -> Path:
    if not database_url.startswith("sqlite:///"):
        raise ValueError("Backups only support the SQLite database")
    return Path(database_url.removeprefix("sqlite:///"))


def make_backup(s: Settings) -> Path:
    """Create one backup folder, e.g. backups/backup-20261204-0300/, and return its path."""
    folder = s.backup_dir / f"{PREFIX}{utcnow():%Y%m%d-%H%M%S}"
    folder.mkdir(parents=True, exist_ok=False)
    src = sqlite3.connect(_db_path(s.database_url))
    dst = sqlite3.connect(folder / "reports.db")
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    with zipfile.ZipFile(folder / "photos.zip", "w", zipfile.ZIP_STORED) as z:  # JPEGs are already compressed
        if s.photo_dir.exists():
            for photo in sorted(s.photo_dir.glob("*.jpg")):
                z.write(photo, photo.name)
    return folder


def remove_old(s: Settings) -> list[str]:
    """Delete backup folders older than BACKUP_KEEP_DAYS. Returns the names removed."""
    cutoff = utcnow() - timedelta(days=s.backup_keep_days)
    removed = []
    for folder in sorted(s.backup_dir.glob(f"{PREFIX}*")):
        try:
            made = folder.name.removeprefix(PREFIX)
            when = datetime.strptime(made, "%Y%m%d-%H%M%S")
        except ValueError:
            continue  # not one of ours: leave it alone
        if when < cutoff:
            for f in folder.iterdir():
                f.unlink()
            folder.rmdir()
            removed.append(folder.name)
    return removed
