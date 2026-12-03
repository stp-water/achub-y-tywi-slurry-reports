"""Shared helpers for the route files."""
from fastapi import Depends, Request

from .errors import ApiError
from .services import auth


def get_db(request: Request):
    db = request.app.state.SessionLocal()
    try:
        yield db
    finally:
        db.close()


def client_ip(request: Request) -> str:
    # Behind a hosting provider's proxy, uvicorn's --proxy-headers sets this correctly.
    return request.client.host if request.client else "unknown"


def require_admin(request: Request, db=Depends(get_db)):
    found = auth.get_session(db, request.cookies.get(auth.COOKIE_NAME))
    if found is None:
        raise ApiError(401, "NOT_LOGGED_IN")
    session, admin = found
    if not admin.is_active:
        raise ApiError(403, "ACCOUNT_DISABLED")
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        sent = request.headers.get("X-CSRF-Token", "")
        import hmac
        if not hmac.compare_digest(sent, session.csrf_token):
            raise ApiError(403, "CSRF_FAILED")
    return session, admin
