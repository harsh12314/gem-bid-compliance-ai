from collections.abc import Callable
from uuid import UUID

import jwt
from fastapi import Depends, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import AppError
from app.core.security import decode_access_token
from app.models.entities import User

_bearer = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
) -> User:
    """Resolve and return the authenticated user from the Bearer JWT."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AppError(
            "unauthorized", "Missing bearer token", status_code=status.HTTP_401_UNAUTHORIZED
        )

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = UUID(str(payload["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise AppError(
            "unauthorized",
            "Invalid or expired token",
            status_code=status.HTTP_401_UNAUTHORIZED,
        ) from exc

    user = db.get(User, user_id)
    if user is None:
        raise AppError("unauthorized", "User not found", status_code=status.HTTP_401_UNAUTHORIZED)
    return user


def require_roles(*allowed_roles: str) -> Callable[[User], User]:
    """Dependency factory enforcing role-based access (admin can act as officer)."""
    expanded = set(allowed_roles)
    if "officer" in expanded:
        expanded.add("admin")

    def _checker(user: User = Depends(get_current_user)) -> User:  # noqa: B008
        if user.role not in expanded:
            raise AppError(
                "forbidden",
                "You do not have permission to perform this action",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        return user

    return _checker
