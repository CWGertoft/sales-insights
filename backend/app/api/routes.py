import os
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import (
    COOKIE_NAME,
    SESSION_LIFETIME_SECONDS,
    AuthContext,
    allowed_brands,
    create_login_session,
    get_auth_context,
    require_allowed_brand,
    require_local_origin,
    verify_login,
)
from app.db.database import database_is_available, get_db
from app.db.models import Brand, User

router = APIRouter()


class HealthStatus(BaseModel):
    status: str
    database: str


class LoginRequest(BaseModel):
    email: str = Field(
        min_length=3, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    )
    password: str = Field(min_length=1, max_length=256)


class UserInfo(BaseModel):
    user_id: str
    full_name: str
    email: str
    company: str
    role: str


class AuthState(BaseModel):
    user: UserInfo
    csrf_token: str


class BrandInfo(BaseModel):
    brand_id: str
    brand_name: str
    supplier: str


def user_info(user: User) -> UserInfo:
    return UserInfo.model_validate(user, from_attributes=True)


def brand_info(brand: Brand) -> BrandInfo:
    return BrandInfo.model_validate(brand, from_attributes=True)


@router.get("/api/health", response_model=HealthStatus)
def health() -> HealthStatus | JSONResponse:
    if not database_is_available():
        return JSONResponse(
            status_code=503,
            content=HealthStatus(status="error", database="unavailable").model_dump(),
        )
    return HealthStatus(status="ok", database="connected")


@router.post("/api/auth/login", response_model=AuthState)
def login(
    credentials: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthState:
    require_local_origin(request)
    user = verify_login(db, credentials.email, credentials.password)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    token, login_session = create_login_session(db, user)
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=SESSION_LIFETIME_SECONDS,
        httponly=True,
        secure=os.getenv("COOKIE_SECURE", "false").lower() == "true",
        samesite="strict",
        path="/api",
    )
    response.headers["Cache-Control"] = "no-store"
    return AuthState(user=user_info(user), csrf_token=login_session.csrf_token)


@router.get("/api/auth/me", response_model=AuthState)
def me(response: Response, auth: AuthContext = Depends(get_auth_context)) -> AuthState:
    response.headers["Cache-Control"] = "no-store"
    return AuthState(user=user_info(auth.user), csrf_token=auth.session.csrf_token)


@router.post("/api/auth/logout", status_code=204)
def logout(
    request: Request,
    response: Response,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> None:
    require_local_origin(request)
    supplied_token = request.headers.get("x-csrf-token", "")
    if not secrets.compare_digest(supplied_token, auth.session.csrf_token):
        raise HTTPException(status_code=403, detail="Invalid CSRF token")
    db.delete(auth.session)
    db.commit()
    response.delete_cookie(COOKIE_NAME, path="/api")
    response.headers["Cache-Control"] = "no-store"


@router.get("/api/brands", response_model=list[BrandInfo])
def brands(
    response: Response,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[BrandInfo]:
    response.headers["Cache-Control"] = "no-store"
    return [brand_info(brand) for brand in allowed_brands(db, auth.user.user_id)]


@router.get("/api/brands/{brand_id}", response_model=BrandInfo)
def brand(
    brand_id: str,
    response: Response,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> BrandInfo:
    response.headers["Cache-Control"] = "no-store"
    return brand_info(require_allowed_brand(db, auth.user.user_id, brand_id))
