import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Tuple

from jose import jwt
from passlib.context import CryptContext

from app.config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)


def create_access_token(user_id: str) -> Tuple[str, int]:
    """Short-lived JWT carrying just the user id. Kept in memory client-side.
    Includes "iat" so logout can invalidate tokens issued before it, even
    though the token itself is otherwise stateless."""
    now = datetime.now(timezone.utc)
    expire_delta = timedelta(minutes=settings.access_token_expire_minutes)
    payload = {"sub": user_id, "iat": now, "exp": now + expire_delta, "type": "access"}
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token, int(expire_delta.total_seconds())


def decode_token(token: str) -> dict:
    return jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])


def generate_refresh_token() -> str:
    """High-entropy opaque token - deliberately NOT a JWT. Only its hash is stored,
    so a database read alone can never yield a usable token."""
    return secrets.token_urlsafe(48)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def refresh_token_expiry() -> datetime:
    return datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days)