"""Password hashing, JWT creation/decoding, and FastAPI auth dependencies."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
from typing import Callable

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt

from app import db
from app.config import settings

PBKDF2_ITERATIONS = 200_000
JWT_ALGORITHM = "HS256"

# HTTPBearer makes Swagger UI (/docs) show a simple token box under Authorize.
bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a random salt (salt$hash)."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        PBKDF2_ITERATIONS,
    ).hex()
    return f"{salt}${digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plain password against a stored salt$hash using constant-time compare."""
    if not stored_hash or "$" not in stored_hash:
        return False
    salt, expected_hex = stored_hash.split("$", 1)
    if not salt or not expected_hex:
        return False
    actual_hex = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        PBKDF2_ITERATIONS,
    ).hex()
    return hmac.compare_digest(actual_hex, expected_hex)


def sanitize_user(user: dict) -> dict:
    """Return a copy of the user record without password_hash."""
    return {
        "id": user["id"],
        "email": user["email"],
        "role": user["role"],
        "org_name": user.get("org_name"),
        "org_type": user.get("org_type"),
        "city": user.get("city", ""),
        "verified": bool(user.get("verified", 0)),
        "created_at": user.get("created_at"),
        "lat": user.get("lat"),
        "lng": user.get("lng"),
        "address_text": user.get("address_text"),
        "accepts_categories": db.parse_categories_or_none(user.get("accepts_categories")),
        "opening_hours": user.get("opening_hours"),
        "public_phone": user.get("public_phone"),
        "source_url": user.get("source_url"),
        "verified_on": user.get("verified_on"),
    }


def create_token(
    user: dict,
    expires_hours: float | None = None,
    issued_at: datetime | None = None,
) -> str:
    """Create a signed HS256 JWT for the given user record."""
    now = issued_at or datetime.now(timezone.utc)
    hours = float(settings.JWT_EXPIRE_HOURS) if expires_hours is None else float(expires_hours)
    exp = now + timedelta(hours=hours)
    payload = {
        "sub": user["id"],
        "role": user["role"],
        "verified": bool(user.get("verified", 0)),
        "iat": now.timestamp(),
        "exp": int(exp.timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=JWT_ALGORITHM)


def _token_invalidated_by_password_change(payload: dict, user: dict) -> bool:
    """Return True when the token was issued before the user's password_changed_at timestamp."""
    changed_raw = user.get("password_changed_at")
    if not changed_raw:
        return False
    try:
        changed_dt = datetime.fromisoformat(str(changed_raw).replace("Z", "+00:00"))
        if changed_dt.tzinfo is None:
            changed_dt = changed_dt.replace(tzinfo=timezone.utc)
        changed_ts = changed_dt.timestamp()
    except ValueError:
        return True

    iat_raw = payload.get("iat")
    if iat_raw is None:
        return True
    try:
        return float(iat_raw) < changed_ts
    except (TypeError, ValueError):
        return True


def decode_token(token: str) -> dict:
    """Decode and validate an HS256 JWT, raising 401 on invalid or expired tokens."""
    headers = {"WWW-Authenticate": "Bearer"}
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired.",
            headers=headers,
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
            headers=headers,
        ) from exc

    if not isinstance(payload, dict) or not payload.get("sub"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
            headers=headers,
        )
    return payload


def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict | None:
    """Return the authenticated user dict if a Bearer token is provided, else None."""
    if credentials is None:
        return None
    if credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication scheme.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_token(credentials.credentials)
    user = db.get_user(str(payload["sub"]))
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if _token_invalidated_by_password_change(payload, user):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired due to password change. Please log in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return sanitize_user(user)


def get_current_user(user: dict | None = Depends(get_optional_user)) -> dict:
    """Require a valid Bearer token and return the sanitized user dict."""
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def require_role(role: str) -> Callable[[dict], dict]:
    """Dependency factory that enforces user['role'] == role."""

    def _check_role(user: dict = Depends(get_current_user)) -> dict:
        if user["role"] != role:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"This action requires the '{role}' role.",
            )
        return user

    return _check_role


def require_verified_partner(user: dict = Depends(get_current_user)) -> dict:
    """Require an authenticated partner account that has been verified."""
    if user["role"] != "partner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This action requires a partner account.",
        )
    if not user.get("verified"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your organisation is waiting for verification by the SecondLife team.",
        )
    return user
