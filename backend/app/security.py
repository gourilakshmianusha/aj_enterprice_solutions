"""Password hashing, session tokens, CSRF and role checks.

Replaces the old Spring setup which had: plain-text passwords (NoOpPasswordEncoder),
a hard-coded JWT secret ("ajes"), and /ajes/user/** open to anonymous callers.
"""
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db
from .models import AuditLog, User

SESSION_COOKIE = "ajes_session"
CSRF_COOKIE = "ajes_csrf"
CSRF_HEADER = "X-CSRF-Token"
ALGO = "HS256"

# Used to keep login timing constant when the username does not exist
_DUMMY_HASH = bcrypt.hashpw(b"dummy-password", bcrypt.gensalt()).decode()


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode()[:72], bcrypt.gensalt(rounds=12)).decode()


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode()[:72], hashed.encode())
    except ValueError:
        return False


def dummy_verify(pw: str) -> None:
    verify_password(pw, _DUMMY_HASH)


def create_session(user: User) -> str:
    s = get_settings()
    now = datetime.now(timezone.utc)
    payload = {"sub": str(user.id), "ver": user.token_version, "role": user.role,
               "iat": now, "exp": now + timedelta(hours=s.session_hours)}
    return jwt.encode(payload, s.secret_key, algorithm=ALGO)


def set_session_cookies(resp: Response, token: str) -> None:
    s = get_settings()
    max_age = s.session_hours * 3600
    resp.set_cookie(SESSION_COOKIE, token, max_age=max_age, httponly=True, secure=s.cookie_secure,
                    samesite="strict", path="/")
    # Double-submit CSRF token: readable by JS, echoed back in a header
    resp.set_cookie(CSRF_COOKIE, secrets.token_urlsafe(32), max_age=max_age, httponly=False,
                    secure=s.cookie_secure, samesite="strict", path="/")


def clear_session_cookies(resp: Response) -> None:
    resp.delete_cookie(SESSION_COOKIE, path="/")
    resp.delete_cookie(CSRF_COOKIE, path="/")


def client_ip(request: Request) -> str:
    # uvicorn/gunicorn run with --proxy-headers so request.client is the real IP behind nginx
    return request.client.host if request.client else ""


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    try:
        data = jwt.decode(token, get_settings().secret_key, algorithms=[ALGO])
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired")
    user = db.get(User, int(data["sub"]))
    if not user or not user.is_active or user.token_version != data.get("ver"):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session no longer valid")

    if request.method not in ("GET", "HEAD", "OPTIONS"):
        cookie = request.cookies.get(CSRF_COOKIE, "")
        header = request.headers.get(CSRF_HEADER, "")
        if not cookie or not secrets.compare_digest(cookie, header):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "CSRF check failed")
    return user


def require_admin(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin role required")
    return user


def audit(db: Session, request: Request, user: User | None, action: str, entity: str = "",
          entity_id: str | int = "", detail: str = "") -> None:
    db.add(AuditLog(user_id=user.id if user else None, username=user.username if user else "",
                    action=action, entity=entity, entity_id=str(entity_id), detail=detail[:2000],
                    ip=client_ip(request)))
