from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_access_token
from app.models import User
from app.services.access import get_scope, has_permission

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    decoded = decode_access_token(token)
    user = db.get(User, decoded[0]) if decoded else None
    if user is None or not user.is_active or user.token_version != decoded[1]:
        raise HTTPException(401, "Invalid or expired credentials",
                            headers={"WWW-Authenticate": "Bearer"})
    return user


def require_permission(code: str, *, unrestricted: bool = False):
    """unrestricted=True additionally demands company-wide (not brand/branch-limited) access."""
    def checker(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
        if not has_permission(db, user, code):
            raise HTTPException(403, f"Missing permission: {code}")
        if unrestricted and not get_scope(db, user, code).unrestricted:
            raise HTTPException(403, f"{code} requires company-wide access")
        return user
    return checker


def require_any_permission(*codes: str):
    """Passes when the user holds at least one of `codes` (e.g. reference lists several modules read)."""
    def checker(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
        if not any(has_permission(db, user, c) for c in codes):
            raise HTTPException(403, "Missing permission: " + " or ".join(codes))
        return user
    return checker
