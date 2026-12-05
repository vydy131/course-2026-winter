import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.api.errors import DomainError
from app.core.database import get_db
from app.models import AuditEvent, User, UserRole

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


class UserPatch(BaseModel):
    role: UserRole | None = None
    is_active: bool | None = None


def user_data(user: User) -> dict[str, object]:
    return {
        "id": str(user.id),
        "email": user.email,
        "display_name": user.display_name,
        "role": user.role.value,
        "is_active": user.is_active,
    }


@router.get("/users")
def users(
    offset: int = 0,
    limit: int = 50,
    admin: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    del admin
    items = db.scalars(select(User).order_by(User.created_at).offset(offset).limit(min(limit, 200)))
    return {
        "items": [user_data(user) for user in items],
        "total": db.scalar(select(func.count()).select_from(User)),
    }


@router.patch("/users/{user_id}")
def patch_user(
    user_id: uuid.UUID,
    data: UserPatch,
    admin: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    user = db.get(User, user_id)
    if user is None:
        raise DomainError(404, "NOT_FOUND", "Пользователь не найден")
    if (
        user.role == UserRole.ADMIN
        and user.is_active
        and (data.is_active is False or (data.role is not None and data.role != UserRole.ADMIN))
    ):
        count = db.scalar(
            select(func.count())
            .select_from(User)
            .where(User.role == UserRole.ADMIN, User.is_active)
        )
        if count == 1:
            raise DomainError(409, "LAST_ADMIN", "Нельзя изменить последнего администратора")
    if data.role is not None:
        user.role = data.role
    if data.is_active is not None:
        user.is_active = data.is_active
    db.add(
        AuditEvent(
            actor_user_id=admin.id,
            action="USER_UPDATED",
            entity_type="user",
            entity_id=user.id,
            request_id=uuid.uuid4(),
            details={"role": user.role.value, "is_active": user.is_active},
        )
    )
    db.commit()
    return user_data(user)


@router.get("/audit")
def audit(
    offset: int = 0,
    limit: int = 50,
    admin: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    del admin
    events = db.scalars(
        select(AuditEvent)
        .order_by(AuditEvent.created_at.desc())
        .offset(offset)
        .limit(min(limit, 200))
    )
    return {
        "items": [
            {
                "id": str(event.id),
                "actor_user_id": str(event.actor_user_id) if event.actor_user_id else None,
                "election_id": str(event.election_id) if event.election_id else None,
                "action": event.action,
                "entity_type": event.entity_type,
                "entity_id": str(event.entity_id) if event.entity_id else None,
                "details": event.details,
                "created_at": event.created_at.isoformat(),
            }
            for event in events
        ]
    }
