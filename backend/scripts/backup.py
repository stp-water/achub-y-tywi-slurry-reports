"""Make a backup now and delete old ones. Schedule it daily on the host.

Usage (from the backend folder):  python -m scripts.backup
Restore: see docs/handover-guide.md, "Restoring a backup".
"""
from app.services import backup
from app.settings import Settings

if __name__ == "__main__":
    s = Settings()
    folder = backup.make_backup(s)
    removed = backup.remove_old(s)
    print(f"Backup saved: {folder}")
    print(f"Old backups removed: {len(removed)}")
