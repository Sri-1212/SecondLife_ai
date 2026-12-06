"""Authentication router: register, login, and current-user profile."""

import re
import sqlite3
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator, model_validator

from app import db
from app.auth import (
    create_token,
    get_current_user,
    hash_password,
    sanitize_user,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


class RegisterRequest(BaseModel):
    """Request body for POST /api/auth/register."""

    email: str
    password: str = Field(min_length=8)
    role: Literal["citizen", "partner"] = "citizen"
    org_name: str | None = None
    org_type: Literal["ngo", "recycler", "buyer"] | None = None
    city: str = ""

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        """Normalize and validate basic email format."""
        cleaned = value.strip().lower()
        if not EMAIL_RE.match(cleaned):
            raise ValueError("Please enter a valid email address.")
        return cleaned

    @field_validator("city")
    @classmethod
    def clean_city(cls, value: str) -> str:
        """Trim city name."""
        return value.strip()

    @model_validator(mode="after")
    def validate_partner_fields(self) -> "RegisterRequest":
        """Require org_name, org_type, and city for partner accounts."""
        if self.role == "partner":
            if not self.org_name or not self.org_name.strip():
                raise ValueError("Partners must provide org_name.")
            if self.org_type not in ("ngo", "recycler", "buyer"):
                raise ValueError("Partners must provide org_type (ngo, recycler, or buyer).")
            if not self.city:
                raise ValueError("Partners must provide city.")
            self.org_name = self.org_name.strip()
        else:
            # Keep citizen records clean without organisation fields.
            self.org_name = None
            self.org_type = None
        return self


class LoginRequest(BaseModel):
    """Request body for POST /api/auth/login."""

    email: str
    password: str = Field(min_length=1)

    @field_validator("email")
    @classmethod
    def clean_email(cls, value: str) -> str:
        """Normalize email before lookup."""
        return value.strip().lower()


class UserPublic(BaseModel):
    """Public user representation returned by auth endpoints (never contains password_hash)."""

    id: str
    email: str
    role: Literal["citizen", "partner"]
    org_name: str | None = None
    org_type: Literal["ngo", "recycler", "buyer"] | None = None
    city: str = ""
    verified: bool = False
    created_at: str | None = None


class AuthResponse(BaseModel):
    """Token and public user payload returned by register and login."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserPublic


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(req: RegisterRequest) -> AuthResponse:
    """Register a citizen or partner account (partners start with verified=0)."""
    if db.get_user_by_email(req.email) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    password_hash = hash_password(req.password)
    verified = 0 if req.role == "partner" else 1
    try:
        created = db.create_user(
            email=req.email,
            password_hash=password_hash,
            role=req.role,
            city=req.city,
            org_name=req.org_name,
            org_type=req.org_type,
            verified=verified,
        )
    except sqlite3.IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from exc

    token = create_token(created)
    return AuthResponse(access_token=token, user=UserPublic(**sanitize_user(created)))


@router.post("/login", response_model=AuthResponse)
def login(req: LoginRequest) -> AuthResponse:
    """Verify email/password and return a JWT bearer token."""
    user = db.get_user_by_email(req.email)
    if user is None or not verify_password(req.password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_token(user)
    return AuthResponse(access_token=token, user=UserPublic(**sanitize_user(user)))


@router.get("/me", response_model=UserPublic)
def me(current_user: dict = Depends(get_current_user)) -> UserPublic:
    """Return the authenticated user's profile without password_hash."""
    return UserPublic(**current_user)
