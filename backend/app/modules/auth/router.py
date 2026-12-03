from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.api.errors import DomainError
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import create_access_token, hash_password, verify_password
from app.models import User
from app.modules.auth.schemas import LoginRequest, LoginResponse, RegisterRequest, UserResponse

router = APIRouter(prefix="/api/v1", tags=["auth"])


@router.post("/auth/register", response_model=UserResponse, status_code=201)
def register(data: RegisterRequest, db: Session = Depends(get_db)) -> User:
    email = str(data.email).lower()
    if db.scalar(select(User).where(User.email == email)) is not None:
        raise DomainError(409, "EMAIL_EXISTS", "Email уже зарегистрирован")
    user = User(
        email=email,
        display_name=data.display_name.strip(),
        password_hash=hash_password(data.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.post("/auth/login", response_model=LoginResponse)
def login(data: LoginRequest, db: Session = Depends(get_db)) -> LoginResponse:
    user = db.scalar(select(User).where(User.email == str(data.email).lower()))
    if user is None or not user.is_active or not verify_password(data.password, user.password_hash):
        raise DomainError(401, "UNAUTHORIZED", "Неверный email или пароль")
    return LoginResponse(
        access_token=create_access_token(user),
        expires_in=get_settings().jwt_expire_seconds,
        user=UserResponse.model_validate(user),
    )


@router.get("/users/me", response_model=UserResponse)
def me(user: User = Depends(get_current_user)) -> User:
    return user
