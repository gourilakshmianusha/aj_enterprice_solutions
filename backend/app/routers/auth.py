from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..models import User
from ..ratelimit import limit
from ..schemas import LoginIn, PasswordChangeIn, UserOut
from ..security import (audit, clear_session_cookies, create_session, current_user, dummy_verify,
                        hash_password, set_session_cookies, verify_password)

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=UserOut, dependencies=[Depends(limit("login", 10, 900))])
def login(data: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    s = get_settings()
    now = datetime.now(timezone.utc)
    user = db.scalar(select(User).where(User.username == data.username.strip()))
    if not user:
        dummy_verify(data.password)
        raise HTTPException(401, "Invalid username or password")
    if user.locked_until and user.locked_until > now:
        mins = int((user.locked_until - now).total_seconds() // 60) + 1
        raise HTTPException(423, f"Account locked after repeated failures. Try again in {mins} min.")
    if not verify_password(data.password, user.password_hash) or not user.is_active:
        user.failed_logins += 1
        if user.failed_logins >= s.max_login_failures:
            user.locked_until = now + timedelta(minutes=s.lockout_minutes)
            user.failed_logins = 0
            audit(db, request, user, "lockout", "user", user.id)
        db.commit()
        raise HTTPException(401, "Invalid username or password")

    user.failed_logins = 0
    user.locked_until = None
    user.last_login_at = now
    audit(db, request, user, "login", "user", user.id)
    db.commit()
    set_session_cookies(response, create_session(user))
    return user


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db),
           user: User = Depends(current_user)):
    audit(db, request, user, "logout", "user", user.id)
    db.commit()
    clear_session_cookies(response)
    return {"ok": True}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user


@router.post("/change-password")
def change_password(data: PasswordChangeIn, request: Request, response: Response,
                    db: Session = Depends(get_db), user: User = Depends(current_user)):
    if not verify_password(data.current_password, user.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    user.password_hash = hash_password(data.new_password)
    user.token_version += 1  # signs out other sessions
    audit(db, request, user, "change_password", "user", user.id)
    db.commit()
    set_session_cookies(response, create_session(user))
    return {"ok": True}
