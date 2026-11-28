from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

import bcrypt
import jwt

from app.core.config import get_settings

ROLES = (
    "administrator",
    "data_analyst",
    "data_scientist",
    "business_manager",
    "executive_viewer",
)

ROLE_PERMISSIONS: Dict[str, set[str]] = {
    "administrator": {
        "datasets:read",
        "datasets:write",
        "analytics:read",
        "ml:train",
        "ml:predict",
        "dl:train",
        "dl:predict",
        "explainability:read",
        "optimization:run",
        "scenarios:run",
        "reports:generate",
        "registry:promote",
        "workspace:manage",
        "audit:read",
    },
    "data_scientist": {
        "datasets:read",
        "datasets:write",
        "analytics:read",
        "ml:train",
        "ml:predict",
        "dl:train",
        "dl:predict",
        "explainability:read",
        "optimization:run",
        "scenarios:run",
        "reports:generate",
        "registry:promote",
    },
    "data_analyst": {
        "datasets:read",
        "datasets:write",
        "analytics:read",
        "ml:predict",
        "dl:predict",
        "explainability:read",
        "scenarios:run",
        "reports:generate",
    },
    "business_manager": {
        "datasets:read",
        "analytics:read",
        "ml:predict",
        "dl:predict",
        "explainability:read",
        "optimization:run",
        "scenarios:run",
        "reports:generate",
    },
    "executive_viewer": {
        "datasets:read",
        "analytics:read",
        "explainability:read",
        "reports:generate",
    },
}


def has_permission(role: str, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, set())


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    if not password_hash:
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def create_access_token(
    subject: str,
    organization_id: str,
    role: str,
    email: str,
    expires_minutes: Optional[int] = None,
) -> str:
    settings = get_settings()
    expire_delta = timedelta(minutes=expires_minutes or settings.JWT_EXPIRE_MINUTES)
    now = datetime.now(timezone.utc)
    payload: Dict[str, Any] = {
        "sub": subject,
        "org_id": organization_id,
        "role": role,
        "email": email,
        "iat": int(now.timestamp()),
        "exp": int((now + expire_delta).timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> Dict[str, Any]:
    settings = get_settings()
    if settings.AUTH_MODE.lower() == "supabase" and settings.SUPABASE_JWT_SECRET:
        try:
            return jwt.decode(
                token,
                settings.SUPABASE_JWT_SECRET,
                algorithms=["HS256"],
                options={"verify_aud": False},
            )
        except jwt.PyJWTError:
            pass
    return jwt.decode(
        token,
        settings.JWT_SECRET,
        algorithms=[settings.JWT_ALGORITHM],
    )

