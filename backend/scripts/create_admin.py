"""Create the FIRST admin account (later admins are added in the admin area).

Usage (from the backend folder):
    python -m scripts.create_admin <username>
You will be asked to type the password twice; it is never shown or stored in plain text.
"""
import getpass
import sys

from sqlalchemy import select

from app.db import init_db, make_engine
from app.models import Admin
from app.services.auth import hash_password
from app.settings import Settings
from app.timeutil import utcnow


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 1
    username = sys.argv[1]
    s = Settings()
    SessionLocal = init_db(make_engine(s.database_url))
    with SessionLocal() as db:
        if db.scalar(select(Admin).where(Admin.username == username)):
            print(f"An admin called '{username}' already exists.")
            return 1
        pw = getpass.getpass("Password: ")
        if len(pw) < s.min_password_length:
            print(f"Password must be at least {s.min_password_length} characters.")
            return 1
        if pw != getpass.getpass("Type it again: "):
            print("The passwords did not match.")
            return 1
        db.add(Admin(username=username, password_hash=hash_password(pw), is_active=True, created_at=utcnow()))
        db.commit()
    print(f"Admin '{username}' created.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
