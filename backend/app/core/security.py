"""
Password hashing (bcrypt via passlib) and JWT creation/verification.
Two separate secrets are used for access vs refresh tokens so that a leaked
access-token secret cannot be used to mint refresh tokens.
"""
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


# ---- Password hashing -------------------------------------------------------

def hash_password(plain_password: str) -> str:
    return pwd_context.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


# ---- JWT access / refresh tokens --------------------------------------------

def _create_token(data: Dict[str, Any], secret: str, expires_delta: timedelta) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + expires_delta
    to_encode.update({"exp": expire, "iat": datetime.now(timezone.utc)})
    return jwt.encode(to_encode, secret, algorithm=settings.JWT_ALGORITHM)


def create_access_token(subject: str, role: str, extra_claims: Optional[Dict[str, Any]] = None) -> str:
    payload = {"sub": subject, "role": role, "type": "access"}
    if extra_claims:
        payload.update(extra_claims)
    return _create_token(
        payload,
        settings.JWT_SECRET_KEY,
        timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    )


def create_refresh_token(subject: str, role: str) -> str:
    payload = {"sub": subject, "role": role, "type": "refresh", "jti": secrets.token_hex(16)}
    return _create_token(
        payload,
        settings.JWT_REFRESH_SECRET_KEY,
        timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )


def decode_token(token: str, secret: str) -> Optional[Dict[str, Any]]:
    try:
        return jwt.decode(token, secret, algorithms=[settings.JWT_ALGORITHM])
    except JWTError:
        return None


def decode_access_token(token: str) -> Optional[Dict[str, Any]]:
    return decode_token(token, settings.JWT_SECRET_KEY)


def decode_refresh_token(token: str) -> Optional[Dict[str, Any]]:
    return decode_token(token, settings.JWT_REFRESH_SECRET_KEY)


# ---- One-off tokens (email verification / password reset) -------------------

def generate_url_safe_token() -> str:
    return secrets.token_urlsafe(32)


def get_expiry(minutes: int) -> datetime:
    return datetime.now(timezone.utc) + timedelta(minutes=minutes)


def is_expired(expiry: Optional[datetime]) -> bool:
    if expiry is None:
        return True
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) > expiry
