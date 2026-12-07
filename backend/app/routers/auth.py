"""Authentication router: register, login, and current-user profile."""

from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import hashlib
import logging
import math
import re
import secrets
import smtplib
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
from app.config import settings

logger = logging.getLogger("secondlife.auth")
router = APIRouter(prefix="/api/auth", tags=["auth"])

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
GENERIC_FORGOT_PASSWORD_MESSAGE = "If that account exists, a reset link has been created"
INVALID_RESET_TOKEN_MESSAGE = "This password reset link is invalid or has expired."
RESET_TOKEN_TTL_MINUTES = 15


class RegisterRequest(BaseModel):
    """Request body for POST /api/auth/register."""

    email: str
    password: str = Field(min_length=8)
    role: Literal["citizen", "partner"] = "citizen"
    org_name: str | None = None
    org_type: Literal["ngo", "recycler", "buyer"] | None = None
    city: str = ""
    lat: float | None = None
    lng: float | None = None
    address_text: str | None = None
    accepts_categories: list[str] | None = None
    opening_hours: str | None = None
    public_phone: str | None = None
    source_url: str | None = None
    verified_on: str | None = None

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        """Normalize and validate basic email format."""
        cleaned = value.strip().lower()
        if len(cleaned) > 254 or not EMAIL_RE.match(cleaned):
            raise ValueError("Please enter a valid email address.")
        return cleaned

    @field_validator("city")
    @classmethod
    def clean_city(cls, value: str) -> str:
        """Trim city name and enforce max length."""
        cleaned = value.strip()
        if len(cleaned) > 100:
            raise ValueError("city must be at most 100 characters.")
        return cleaned

    @field_validator("lat")
    @classmethod
    def validate_lat(cls, value: float | None) -> float | None:
        """Validate latitude is finite and within -90..90."""
        if value is None:
            return None
        num = float(value)
        if not math.isfinite(num) or num < -90.0 or num > 90.0:
            raise ValueError("lat must be between -90 and 90.")
        return num

    @field_validator("lng")
    @classmethod
    def validate_lng(cls, value: float | None) -> float | None:
        """Validate longitude is finite and within -180..180."""
        if value is None:
            return None
        num = float(value)
        if not math.isfinite(num) or num < -180.0 or num > 180.0:
            raise ValueError("lng must be between -180 and 180.")
        return num

    @staticmethod
    def _validate_optional_text(value: str | None, field_name: str, max_len: int) -> str | None:
        """Trim optional text, normalize empty strings to None, and check max length."""
        if value is None:
            return None
        cleaned = value.strip()
        if len(cleaned) > max_len:
            raise ValueError(f"{field_name} must be at most {max_len} characters.")
        return cleaned if cleaned else None

    @field_validator("org_name")
    @classmethod
    def clean_org_name(cls, value: str | None) -> str | None:
        return cls._validate_optional_text(value, "org_name", 150)

    @field_validator("address_text")
    @classmethod
    def clean_address_text(cls, value: str | None) -> str | None:
        return cls._validate_optional_text(value, "address_text", 300)

    @field_validator("opening_hours")
    @classmethod
    def clean_opening_hours(cls, value: str | None) -> str | None:
        return cls._validate_optional_text(value, "opening_hours", 120)

    @field_validator("public_phone")
    @classmethod
    def clean_public_phone(cls, value: str | None) -> str | None:
        return cls._validate_optional_text(value, "public_phone", 30)

    @field_validator("source_url")
    @classmethod
    def clean_source_url(cls, value: str | None) -> str | None:
        return cls._validate_optional_text(value, "source_url", 300)

    @field_validator("verified_on")
    @classmethod
    def clean_verified_on(cls, value: str | None) -> str | None:
        return cls._validate_optional_text(value, "verified_on", 40)

    @field_validator("accepts_categories")
    @classmethod
    def clean_accepts_categories(cls, value: list[str] | None) -> list[str] | None:
        """Validate list length, normalize category names, and deduplicate."""
        if value is None:
            return None
        if len(value) > 20:
            raise ValueError("accepts_categories can contain at most 20 categories.")
        seen: set[str] = set()
        cleaned: list[str] = []
        for item in value:
            cat = item.strip().lower()
            if not cat:
                raise ValueError("accepts_categories cannot contain blank entries.")
            if len(cat) > 50:
                raise ValueError("Each category in accepts_categories must be at most 50 characters.")
            if cat not in seen:
                seen.add(cat)
                cleaned.append(cat)
        return cleaned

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
            # Keep citizen records clean without organisation or location fields.
            self.org_name = None
            self.org_type = None
            self.lat = None
            self.lng = None
            self.address_text = None
            self.accepts_categories = None
            self.opening_hours = None
            self.public_phone = None
            self.source_url = None
            self.verified_on = None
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
    lat: float | None = None
    lng: float | None = None
    address_text: str | None = None
    accepts_categories: list[str] | None = None
    opening_hours: str | None = None
    public_phone: str | None = None
    source_url: str | None = None
    verified_on: str | None = None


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
            lat=req.lat,
            lng=req.lng,
            address_text=req.address_text,
            accepts_categories=req.accepts_categories,
            opening_hours=req.opening_hours,
            public_phone=req.public_phone,
            source_url=req.source_url,
            verified_on=req.verified_on,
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


class ChangePasswordRequest(BaseModel):
    """Request body for POST /api/auth/change-password."""

    current_password: str = Field(min_length=1)
    new_password: str = Field(min_length=8)


class ForgotPasswordRequest(BaseModel):
    """Request body for POST /api/auth/forgot-password."""

    email: str = Field(min_length=1)

    @field_validator("email")
    @classmethod
    def clean_email(cls, value: str) -> str:
        """Trim and lowercase email."""
        return value.strip().lower()


class ResetPasswordRequest(BaseModel):
    """Request body for POST /api/auth/reset-password."""

    token: str = Field(min_length=1)
    new_password: str = Field(min_length=8)


def _smtp_is_configured() -> bool:
    """Return True when all required SMTP settings are present."""
    return all(
        str(val).strip()
        for val in (
            settings.SMTP_HOST,
            settings.SMTP_USER,
            settings.SMTP_PASSWORD,
            settings.SMTP_FROM,
        )
    )


def _send_reset_email(recipient: str, reset_link: str) -> None:
    """Send password reset email via configured SMTP server."""
    msg = EmailMessage()
    msg["Subject"] = "SecondLife AI — Password Reset"
    msg["From"] = settings.SMTP_FROM.strip()
    msg["To"] = recipient
    msg.set_content(
        "Use the link below within 15 minutes to reset your SecondLife AI password:\n\n"
        f"{reset_link}\n\n"
        "If you did not request this, you can safely ignore this message."
    )

    host = settings.SMTP_HOST.strip()
    port = int(settings.SMTP_PORT)
    user = settings.SMTP_USER.strip()
    password = settings.SMTP_PASSWORD

    if port == 465:
        with smtplib.SMTP_SSL(host, port, timeout=15) as smtp:
            smtp.login(user, password)
            smtp.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=15) as smtp:
            smtp.ehlo()
            smtp.starttls()
            smtp.ehlo()
            smtp.login(user, password)
            smtp.send_message(msg)


def _parse_utc_iso(raw: str) -> datetime:
    """Parse an ISO-8601 UTC timestamp string into an aware UTC datetime."""
    cleaned = raw.strip()
    if cleaned.endswith("Z"):
        cleaned = f"{cleaned[:-1]}+00:00"
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


@router.post("/change-password")
def change_password(
    req: ChangePasswordRequest,
    current_user: dict = Depends(get_current_user),
) -> dict:
    """Verify current password, update hash and password_changed_at, and issue a fresh token."""
    user = db.get_user(current_user["id"])
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not verify_password(req.current_password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )

    if req.new_password == req.current_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be different from your current password.",
        )

    changed_at = datetime.now(timezone.utc)
    new_hash = hash_password(req.new_password)
    db.update_user_password(user["id"], new_hash, changed_at.isoformat())
    updated_user = db.get_user(user["id"]) or user
    fresh_token = create_token(updated_user, issued_at=changed_at)
    return {
        "status": "ok",
        "detail": "Password updated successfully.",
        "access_token": fresh_token,
        "token_type": "bearer",
    }


@router.post("/forgot-password")
def forgot_password(req: ForgotPasswordRequest) -> dict[str, str]:
    """Create a 15-minute reset token if the account exists and deliver/log the link."""
    user = db.get_user_by_email(req.email)
    if user is not None:
        raw_token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        now = datetime.now(timezone.utc)
        expires_at = (now + timedelta(minutes=RESET_TOKEN_TTL_MINUTES)).isoformat()
        db.create_password_reset(
            user_id=user["id"],
            token_hash=token_hash,
            expires_at=expires_at,
            now_iso=now.isoformat(),
        )

        frontend_base = settings.FRONTEND_URL.strip().rstrip("/") or "http://localhost:5173"
        reset_link = f"{frontend_base}/reset-password?token={raw_token}"

        if _smtp_is_configured():
            try:
                _send_reset_email(user["email"], reset_link)
            except Exception as exc:
                logger.error("Failed to send password reset email: %s", exc)
        else:
            logger.info("Password reset link (SMTP not configured): %s", reset_link)

    return {"message": GENERIC_FORGOT_PASSWORD_MESSAGE}


@router.post("/reset-password")
def reset_password(req: ResetPasswordRequest) -> dict[str, str]:
    """Consume an unused, unexpired reset token and set a new password."""
    cleaned_token = req.token.strip()
    if not cleaned_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=INVALID_RESET_TOKEN_MESSAGE,
        )

    token_hash = hashlib.sha256(cleaned_token.encode("utf-8")).hexdigest()
    reset_row = db.get_password_reset_by_hash(token_hash)
    if reset_row is None or reset_row.get("used_at") is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=INVALID_RESET_TOKEN_MESSAGE,
        )

    now = datetime.now(timezone.utc)
    try:
        expires_dt = _parse_utc_iso(str(reset_row["expires_at"]))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=INVALID_RESET_TOKEN_MESSAGE,
        ) from exc

    if expires_dt <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=INVALID_RESET_TOKEN_MESSAGE,
        )

    user = db.get_user(str(reset_row["user_id"]))
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=INVALID_RESET_TOKEN_MESSAGE,
        )

    new_hash = hash_password(req.new_password)
    consumed = db.consume_password_reset_and_update_password(
        reset_id=str(reset_row["id"]),
        user_id=user["id"],
        password_hash=new_hash,
        now_iso=now.isoformat(),
    )
    if not consumed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=INVALID_RESET_TOKEN_MESSAGE,
        )

    return {
        "status": "ok",
        "message": "Password has been reset. You can now log in with your new password.",
    }
