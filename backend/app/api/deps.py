import uuid
from collections.abc import Callable

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.api.errors import DomainError
from app.core.database import get_db
from app.core.security import decode_access_token
from app.models import User, UserRole

bearer = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise DomainError(401, "UNAUTHORIZED", "Требуется аутентификация")
    try:
        payload = decode_access_token(credentials.credentials)
        user_id = uuid.UUID(str(payload["sub"]))
    except (jwt.InvalidTokenError, ValueError, KeyError):
        raise DomainError(401, "UNAUTHORIZED", "Недействительный токен доступа") from None
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise DomainError(401, "UNAUTHORIZED", "Недействительный токен доступа")
    return user


def require_roles(*roles: UserRole) -> Callable[..., User]:
    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise DomainError(403, "FORBIDDEN", "Недостаточно прав")
        return user

    return dependency
