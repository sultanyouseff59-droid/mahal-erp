import base64
import hashlib
from datetime import timedelta
from functools import lru_cache

import bcrypt
import jwt

from app.core.config import settings
from app.core.timeutil import utcnow


def _prehash(password: str) -> bytes:
    # SHA-256 first so bcrypt's 72-byte limit never silently truncates long passwords.
    return base64.b64encode(hashlib.sha256(password.encode("utf-8")).digest())


def hash_password(password: str) -> str:
    return bcrypt.hashpw(_prehash(password), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(_prehash(password), hashed.encode())
    except ValueError:
        return False


@lru_cache(maxsize=1)
def _dummy_hash() -> str:
    return hash_password("not-a-real-password-0")


def verify_password_constant_time(password: str, hashed: str | None) -> bool:
    """Always performs one bcrypt check so unknown usernames cost the same as known ones."""
    if hashed is None:
        verify_password(password, _dummy_hash())
        return False
    return verify_password(password, hashed)


def create_access_token(user_id: int, token_version: int, remember: bool = False) -> str:
    now = utcnow()
    lifetime = timedelta(days=settings.remember_token_days) if remember else timedelta(minutes=settings.access_token_minutes)
    payload = {"sub": str(user_id), "tv": token_version, "iat": now,
               "exp": now + lifetime}
    return jwt.encode(payload, settings.secret_key, algorithm="HS256")


def decode_access_token(token: str) -> tuple[int, int] | None:
    """Returns (user_id, token_version) or None if the token is invalid/expired."""
    try:
        data = jwt.decode(token, settings.secret_key, algorithms=["HS256"],
                          options={"require": ["exp", "sub"]})
        return int(data["sub"]), int(data.get("tv", 0))
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        return None
