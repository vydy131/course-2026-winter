import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.api.errors import DomainError
from app.core.database import get_db
from app.models import (
    AuditEvent,
    Ballot,
    Election,
    ElectionOption,
    ElectionResult,
    ElectionStatus,
    Eligibility,
    User,
    UserRole,
)
from app.modules.elections.schemas import CancelInput, ElectionInput, EligibilityInput, OptionsInput
from app.modules.insights.service import generate_summary
from app.modules.verification.crypto import KeyProvider, config_snapshot, hash_bytes
from app.modules.verification.service import ensure_checkpoint, register_public_key, verify_chain

router = APIRouter(prefix="/api/v1/elections", tags=["elections"])


def audit(
    db: Session,
    actor: User,
    election: Election,
    action: str,
    details: dict[str, object] | None = None,
) -> None:
    db.add(
        AuditEvent(
            actor_user_id=actor.id,
            election_id=election.id,
            action=action,
            entity_type="election",
            entity_id=election.id,
            request_id=uuid.uuid4(),
            details=details or {},
        )
    )


def synchronize(db: Session, election: Election) -> Election:
    now = datetime.now(UTC)
    changed = False
    if election.status == ElectionStatus.SCHEDULED and now >= election.opens_at:
        election.status = ElectionStatus.ACTIVE
        changed = True
    if election.status == ElectionStatus.ACTIVE and now >= election.closes_at:
        election.status = ElectionStatus.CLOSED
        ensure_checkpoint(db, election, KeyProvider())
        changed = True
    if changed:
        db.commit()
        db.refresh(election)
    return election


def get_owned(db: Session, election_id: uuid.UUID, user: User) -> Election:
    election = db.get(Election, election_id)
    if election is None or (election.organizer_id != user.id and user.role != UserRole.ADMIN):
        raise DomainError(404, "NOT_FOUND", "Голосование не найдено")
    return synchronize(db, election)


def election_data(db: Session, election: Election) -> dict[str, object]:
    options = db.scalars(
        select(ElectionOption)
        .where(ElectionOption.election_id == election.id)
        .order_by(ElectionOption.position)
    ).all()
    return {
        "id": str(election.id),
        "title": election.title,
        "description": election.description,
        "status": election.status.value,
        "opens_at": election.opens_at.isoformat(),
        "closes_at": election.closes_at.isoformat(),
        "config_hash": election.config_hash.hex() if election.config_hash else None,
        "head_hash": election.head_hash.hex() if election.head_hash else None,
        "ballot_count": election.last_ballot_sequence,
        "options": [
            {"id": str(option.id), "label": option.label, "position": option.position}
            for option in options
        ],
    }


@router.post("", status_code=201)
def create_election(
    data: ElectionInput,
    user: User = Depends(require_roles(UserRole.ORGANIZER)),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    if data.closes_at <= data.opens_at:
        raise DomainError(422, "VALIDATION_ERROR", "Дата закрытия должна быть позже открытия")
    election = Election(
        organizer_id=user.id,
        title=data.title.strip(),
        description=data.description,
        opens_at=data.opens_at,
        closes_at=data.closes_at,
    )
    db.add(election)
    db.flush()
    audit(db, user, election, "ELECTION_CREATED")
    db.commit()
    return election_data(db, election)


@router.get("")
def list_elections(
    scope: str = "available",
    offset: int = 0,
    limit: int = 50,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    query = select(Election)
    if scope == "available":
        query = query.join(Eligibility).where(Eligibility.user_id == user.id)
    elif scope == "organized":
        query = query.where(Election.organizer_id == user.id)
    elif scope == "all" and user.role == UserRole.ADMIN:
        pass
    elif scope != "available":
        raise DomainError(403, "FORBIDDEN", "Недоступный scope")
    elections = list(
        db.scalars(query.order_by(Election.created_at.desc()).offset(offset).limit(min(limit, 200)))
    )
    for election in elections:
        synchronize(db, election)
    return {
        "items": [election_data(db, item) for item in elections],
        "offset": offset,
        "limit": limit,
    }


@router.get("/{election_id}")
def get_election(
    election_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    election = db.get(Election, election_id)
    if election is None:
        raise DomainError(404, "NOT_FOUND", "Голосование не найдено")
    if election.organizer_id != user.id and user.role != UserRole.ADMIN:
        eligible = db.scalar(
            select(Eligibility).where(
                Eligibility.election_id == election.id, Eligibility.user_id == user.id
            )
        )
        if eligible is None and election.status != ElectionStatus.PUBLISHED:
            raise DomainError(404, "NOT_FOUND", "Голосование не найдено")
    data = election_data(db, synchronize(db, election))
    eligibility = db.scalar(
        select(Eligibility).where(
            Eligibility.election_id == election.id, Eligibility.user_id == user.id
        )
    )
    data["participation_status"] = (
        "VOTED" if eligibility and eligibility.has_voted else "ELIGIBLE" if eligibility else None
    )
    return data


@router.patch("/{election_id}")
def update_election(
    election_id: uuid.UUID,
    data: ElectionInput,
    user: User = Depends(require_roles(UserRole.ORGANIZER)),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    election = get_owned(db, election_id, user)
    if election.status != ElectionStatus.DRAFT:
        raise DomainError(409, "ELECTION_INVALID_STATE", "Можно редактировать только черновик")
    election.title = data.title.strip()
    election.description = data.description
    election.opens_at = data.opens_at
    election.closes_at = data.closes_at
    audit(db, user, election, "ELECTION_UPDATED")
    db.commit()
    return election_data(db, election)


@router.delete("/{election_id}", status_code=204)
def delete_election(
    election_id: uuid.UUID,
    user: User = Depends(require_roles(UserRole.ORGANIZER)),
    db: Session = Depends(get_db),
) -> None:
    election = get_owned(db, election_id, user)
    if election.status != ElectionStatus.DRAFT:
        raise DomainError(409, "ELECTION_INVALID_STATE", "Можно удалить только черновик")
    db.delete(election)
    db.commit()


@router.put("/{election_id}/options")
def replace_options(
    election_id: uuid.UUID,
    data: OptionsInput,
    user: User = Depends(require_roles(UserRole.ORGANIZER)),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    election = get_owned(db, election_id, user)
    if election.status != ElectionStatus.DRAFT:
        raise DomainError(409, "ELECTION_INVALID_STATE", "Можно редактировать только черновик")
    positions = [item.position for item in data.options]
    labels = [item.label.strip().casefold() for item in data.options]
    if positions != list(range(1, len(data.options) + 1)) or len(set(labels)) != len(labels):
        raise DomainError(422, "VALIDATION_ERROR", "Позиции или варианты некорректны")
    for option in db.scalars(
        select(ElectionOption).where(ElectionOption.election_id == election.id)
    ):
        db.delete(option)
    db.flush()
    for item in data.options:
        db.add(
            ElectionOption(
                id=item.id or uuid.uuid4(),
                election_id=election.id,
                label=item.label.strip(),
                position=item.position,
            )
        )
    audit(db, user, election, "ELECTION_OPTIONS_UPDATED")
    db.commit()
    return election_data(db, election)


@router.post("/{election_id}/eligibilities")
def add_eligibilities(
    election_id: uuid.UUID,
    data: EligibilityInput,
    user: User = Depends(require_roles(UserRole.ORGANIZER)),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    election = get_owned(db, election_id, user)
    if election.status != ElectionStatus.DRAFT:
        raise DomainError(409, "ELECTION_INVALID_STATE", "Допуск изменяется только в черновике")
    users = list(db.scalars(select(User).where(User.id.in_(data.user_ids))))
    if len(users) != len(set(data.user_ids)):
        raise DomainError(404, "NOT_FOUND", "Некоторые пользователи не найдены")
    added = 0
    for user_id in set(data.user_ids):
        exists = db.scalar(
            select(Eligibility).where(
                Eligibility.election_id == election.id, Eligibility.user_id == user_id
            )
        )
        if exists is None:
            db.add(Eligibility(election_id=election.id, user_id=user_id))
            added += 1
    audit(db, user, election, "ELIGIBILITY_ADDED", {"added": added})
    db.commit()
    return {"added": added, "existing": len(set(data.user_ids)) - added}


@router.get("/{election_id}/eligibilities")
def list_eligibilities(
    election_id: uuid.UUID,
    user: User = Depends(require_roles(UserRole.ORGANIZER)),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    election = get_owned(db, election_id, user)
    rows = db.execute(
        select(Eligibility, User)
        .join(User, User.id == Eligibility.user_id)
        .where(Eligibility.election_id == election.id)
    ).all()
    return {
        "items": [
            {
                "user_id": str(item.User.id),
                "email": item.User.email,
                "display_name": item.User.display_name,
                "has_voted": item.Eligibility.has_voted,
            }
            for item in rows
        ]
    }


@router.delete("/{election_id}/eligibilities/{user_id}", status_code=204)
def remove_eligibility(
    election_id: uuid.UUID,
    user_id: uuid.UUID,
    user: User = Depends(require_roles(UserRole.ORGANIZER)),
    db: Session = Depends(get_db),
) -> None:
    election = get_owned(db, election_id, user)
    if election.status != ElectionStatus.DRAFT:
        raise DomainError(409, "ELECTION_INVALID_STATE", "Допуск изменяется только в черновике")
    eligibility = db.scalar(
        select(Eligibility).where(
            Eligibility.election_id == election.id, Eligibility.user_id == user_id
        )
    )
    if eligibility is not None:
        db.delete(eligibility)
        db.commit()


@router.post("/{election_id}/schedule")
def schedule_election(
    election_id: uuid.UUID,
    user: User = Depends(require_roles(UserRole.ORGANIZER)),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    election = get_owned(db, election_id, user)
    if election.status != ElectionStatus.DRAFT or election.opens_at <= datetime.now(UTC):
        raise DomainError(409, "ELECTION_INVALID_STATE", "Голосование нельзя запланировать")
    options = list(
        db.scalars(select(ElectionOption).where(ElectionOption.election_id == election.id))
    )
    eligible_count = db.scalar(
        select(func.count()).select_from(Eligibility).where(Eligibility.election_id == election.id)
    )
    if len(options) < 2 or not eligible_count:
        raise DomainError(
            409, "ELECTION_INVALID_STATE", "Нужны два варианта и хотя бы один участник"
        )
    register_public_key(db, KeyProvider())
    snapshot = config_snapshot(election, options)
    election.config_hash = hash_bytes(snapshot)
    election.head_hash = election.config_hash
    election.signing_key_id = KeyProvider().key_id
    election.status = ElectionStatus.SCHEDULED
    audit(db, user, election, "ELECTION_SCHEDULED")
    db.commit()
    return election_data(db, election)


@router.post("/{election_id}/cancel")
def cancel_election(
    election_id: uuid.UUID,
    data: CancelInput,
    user: User = Depends(require_roles(UserRole.ORGANIZER)),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    election = get_owned(db, election_id, user)
    if election.status in (ElectionStatus.PUBLISHED, ElectionStatus.CANCELLED):
        raise DomainError(409, "ELECTION_INVALID_STATE", "Голосование нельзя отменить")
    election.status = ElectionStatus.CANCELLED
    election.cancelled_at = datetime.now(UTC)
    election.cancellation_reason = data.reason.strip()
    audit(db, user, election, "ELECTION_CANCELLED", {"reason": data.reason.strip()})
    db.commit()
    return election_data(db, election)


@router.get("/{election_id}/turnout")
def turnout(
    election_id: uuid.UUID,
    user: User = Depends(require_roles(UserRole.ORGANIZER)),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    election = get_owned(db, election_id, user)
    eligible = (
        db.scalar(
            select(func.count())
            .select_from(Eligibility)
            .where(Eligibility.election_id == election.id)
        )
        or 0
    )
    voted = (
        db.scalar(
            select(func.count())
            .select_from(Eligibility)
            .where(Eligibility.election_id == election.id, Eligibility.has_voted)
        )
        or 0
    )
    return {
        "eligible_count": eligible,
        "voted_count": voted,
        "turnout_percent": round(voted * 100 / eligible, 2) if eligible else 0,
        "as_of": datetime.now(UTC).isoformat(),
    }


@router.post("/{election_id}/ai-summary")
def create_ai_summary(
    election_id: uuid.UUID,
    user: User = Depends(require_roles(UserRole.ORGANIZER)),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    election = get_owned(db, election_id, user)
    if election.status not in (ElectionStatus.CLOSED, ElectionStatus.PUBLISHED):
        raise DomainError(
            409, "ELECTION_INVALID_STATE", "Отчёт доступен после закрытия голосования"
        )
    return generate_summary(db, election)


@router.post("/{election_id}/publish")
def publish_election(
    election_id: uuid.UUID,
    user: User = Depends(require_roles(UserRole.ORGANIZER)),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    election = get_owned(db, election_id, user)
    if election.status == ElectionStatus.PUBLISHED:
        return db.get(ElectionResult, election.id).payload  # type: ignore[union-attr]
    if election.status != ElectionStatus.CLOSED:
        raise DomainError(409, "ELECTION_INVALID_STATE", "Публикация возможна после закрытия")
    verify_chain(db, election)
    ensure_checkpoint(db, election, KeyProvider())
    options = list(
        db.scalars(
            select(ElectionOption)
            .where(ElectionOption.election_id == election.id)
            .order_by(ElectionOption.position)
        )
    )
    counts = []
    maximum = 0
    for option in options:
        votes = (
            db.scalar(
                select(func.count())
                .select_from(Ballot)
                .where(Ballot.election_id == election.id, Ballot.option_id == option.id)
            )
            or 0
        )
        maximum = max(maximum, votes)
        counts.append({"option_id": str(option.id), "votes": votes})
    payload = {
        "ballot_count": election.last_ballot_sequence,
        "counts": counts,
        "leaders": [
            item["option_id"]
            for item in counts
            if election.last_ballot_sequence > 0 and item["votes"] == maximum
        ],
    }
    db.add(ElectionResult(election_id=election.id, payload=payload))
    election.status = ElectionStatus.PUBLISHED
    election.published_at = datetime.now(UTC)
    audit(db, user, election, "ELECTION_PUBLISHED")
    db.commit()
    return payload
