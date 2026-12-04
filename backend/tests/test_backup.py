"""Backups: complete copy of reports and photos, restorable, old ones removed."""
import sqlite3
import zipfile
from datetime import timedelta

from app.services import backup
from app.timeutil import utcnow
from tests.conftest import jpeg_bytes, post_report


def test_backup_copies_all_reports_and_photos(client, settings, tmp_path):
    settings.backup_dir = tmp_path / "backups"
    for _ in range(3):
        post_report(client, photos=[("a.jpg", jpeg_bytes((200, 150)), "image/jpeg")])
    folder = backup.make_backup(settings)
    db = sqlite3.connect(folder / "reports.db")
    assert db.execute("select count(*) from reports").fetchone()[0] == 3
    assert db.execute("pragma integrity_check").fetchone()[0] == "ok"
    with zipfile.ZipFile(folder / "photos.zip") as z:
        assert len(z.namelist()) == 3 and z.testzip() is None


def test_backup_works_while_site_is_in_use(client, settings, tmp_path):
    settings.backup_dir = tmp_path / "backups"
    post_report(client)
    folder = backup.make_backup(settings)
    post_report(client)  # site keeps working after the backup
    assert sqlite3.connect(folder / "reports.db").execute("select count(*) from reports").fetchone()[0] == 1


def test_old_backups_are_removed_and_others_kept(settings, tmp_path):
    settings.backup_dir = tmp_path / "backups"
    settings.backup_keep_days = 14
    old = settings.backup_dir / f"backup-{utcnow() - timedelta(days=20):%Y%m%d-%H%M%S}"
    new = settings.backup_dir / f"backup-{utcnow() - timedelta(days=2):%Y%m%d-%H%M%S}"
    other = settings.backup_dir / "my-own-folder"
    for f in (old, new, other):
        f.mkdir(parents=True)
        (f / "x").write_text("x")
    assert backup.remove_old(settings) == [old.name]
    assert new.exists() and other.exists() and not old.exists()
