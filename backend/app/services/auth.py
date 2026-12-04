"""Admin passwords (Argon2id) and login sessions (random token in an HttpOnly cookie)."""
import hashlib
import secrets
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import delete, select

from ..models import Admin, AdminSession
from ..timeutil import utcnow

_ph = PasswordHasher()  # argon2-cffi defaults to Argon2id
COOKIE_NAME = "ayt_session"
_DUMMY_HASH = _ph.hash("timing-equaliser-not-a-real-password")


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(stored_hash: str, password: str) -> bool:
    try:
        return _ph.verify(stored_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def authenticate(db, username: str, password: str) -> Admin | None:
    admin = db.scalar(select(Admin).where(Admin.username == username))
    if admin is None:
        verify_password(_DUMMY_HASH, password)  # same time taken whether or not the user exists
        return None
    return admin if verify_password(admin.password_hash, password) else None


def create_session(db, admin: Admin, hours: int) -> tuple[str, str]:
    token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    now = utcnow()
    db.execute(delete(AdminSession).where(AdminSession.expires_at < now))
    db.add(AdminSession(token_hash=_token_hash(token), admin_id=admin.id, csrf_token=csrf,
                        created_at=now, expires_at=now + timedelta(hours=hours)))
    admin.last_login_at = now
    db.commit()
    return token, csrf


def get_session(db, token: str | None) -> tuple[AdminSession, Admin] | None:
    if not token:
        return None
    s = db.get(AdminSession, _token_hash(token))
    if s is None or s.expires_at < utcnow():
        return None
    admin = db.get(Admin, s.admin_id)
    if admin is None:
        return None
    return s, admin


def end_session(db, token: str | None) -> None:
    if token:
        db.execute(delete(AdminSession).where(AdminSession.token_hash == _token_hash(token)))
        db.commit()


def end_all_sessions(db, admin_id: int) -> None:
    db.execute(delete(AdminSession).where(AdminSession.admin_id == admin_id))
