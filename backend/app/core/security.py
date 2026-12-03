"""Demo authentication and server-owned brand access checks."""

import hashlib
import os
import secrets
import time
from dataclasses import dataclass

from argon2 import PasswordHasher, Type
from argon2.exceptions import VerificationError
from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import Brand, LoginSession, User, UserBrandAccess, UserCredential

COOKIE_NAME = "sales_insights_session"
SESSION_LIFETIME_SECONDS = 8 * 60 * 60
password_hasher = PasswordHasher(type=Type.ID)
# Equalize password verification work when the submitted email is unknown.
_DUMMY_HASH = password_hasher.hash("not-a-real-demo-credential")


@dataclass(frozen=True)
class AuthContext:
    user: User
    session: LoginSession


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def verify_login(db: Session, email: str, password: str) -> User | None:
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    credential = db.get(UserCredential, user.user_id) if user else None
    stored_hash = credential.password_hash if credential else _DUMMY_HASH
    try:
        valid = password_hasher.verify(stored_hash, password)
    except VerificationError:
        valid = False
    return user if valid and credential else None


def create_login_session(db: Session, user: User) -> tuple[str, LoginSession]:
    token = secrets.token_urlsafe(32)
    session = LoginSession(
        token_hash=hash_token(token),
        user_id=user.user_id,
        csrf_token=secrets.token_urlsafe(32),
        expires_at_unix=int(time.time()) + SESSION_LIFETIME_SECONDS,
    )
    db.add(session)
    db.commit()
    return token, session


def require_local_origin(request: Request) -> None:
    # Browser JSON requests carry Origin; direct CLI clients may omit it.
    origin = request.headers.get("origin")
    allowed_origin = os.getenv("APP_ORIGIN", "http://localhost:5173")
    if origin is not None and origin != allowed_origin:
        raise HTTPException(status_code=403, detail="Invalid request origin")


def get_auth_context(request: Request, db: Session = Depends(get_db)) -> AuthContext:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        raise HTTPException(status_code=401, detail="Authentication required")
    login_session = db.get(LoginSession, hash_token(token))
    if login_session is None or login_session.expires_at_unix <= int(time.time()):
        raise HTTPException(status_code=401, detail="Session expired or invalid")
    user = db.get(User, login_session.user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="Session expired or invalid")
    return AuthContext(user=user, session=login_session)


def allowed_brands(db: Session, user_id: str) -> list[Brand]:
    return list(
        db.scalars(
            select(Brand)
            .join(UserBrandAccess, Brand.brand_id == UserBrandAccess.brand_id)
            .where(UserBrandAccess.user_id == user_id)
            .order_by(Brand.brand_name)
        )
    )


def require_allowed_brand(db: Session, user_id: str, brand_id: str) -> Brand:
    brand = db.scalar(
        select(Brand)
        .join(UserBrandAccess, Brand.brand_id == UserBrandAccess.brand_id)
        .where(
            UserBrandAccess.user_id == user_id,
            Brand.brand_id == brand_id,
        )
    )
    if brand is None:
        # Hide whether the brand exists when the caller has no access.
        raise HTTPException(status_code=404, detail="Brand not found")
    return brand
