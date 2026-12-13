from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.errors import DomainError
from app.models import (
    Ballot,
    Election,
    ElectionOption,
    ElectionResult,
    Receipt,
    SignedCheckpoint,
    VerificationKey,
)
from app.modules.verification.crypto import (
    KeyProvider,
    base64url,
    config_snapshot,
    format_time,
    hash_bytes,
)


def register_public_key(db: Session, keys: KeyProvider) -> None:
    existing = db.get(VerificationKey, keys.key_id)
    if existing is not None:
        if existing.public_key != keys.public_bytes():
            raise DomainError(409, "KEY_MISMATCH", "Идентификатор уже связан с другим ключом")
        return
    db.add(
        VerificationKey(
            key_id=keys.key_id,
            algorithm="Ed25519",
            public_key=keys.public_bytes(),
            fingerprint=keys.fingerprint(),
        )
    )
    db.commit()


def ensure_checkpoint(db: Session, election: Election, keys: KeyProvider) -> SignedCheckpoint:
    existing = db.get(SignedCheckpoint, election.id)
    if existing is not None:
        return existing
    if (
        election.config_hash is None
        or election.head_hash is None
        or election.signing_key_id is None
    ):
        raise DomainError(409, "INTEGRITY_CHECK_FAILED", "Конфигурация голосования не подписана")
    payload = {
        "ballot_count": election.last_ballot_sequence,
        "closed_at": format_time(election.closes_at),
        "config_hash": election.config_hash.hex(),
        "election_id": str(election.id),
        "format": "transparent-vote-checkpoint",
        "head_hash": election.head_hash.hex(),
        "key_id": election.signing_key_id,
        "version": 1,
    }
    checkpoint = SignedCheckpoint(
        election_id=election.id, payload=payload, signature=keys.sign(payload)
    )
    db.add(checkpoint)
    return checkpoint


def receipt_data(receipt: Receipt) -> dict[str, object]:
    return {"payload": receipt.payload, "signature": base64url(receipt.signature)}


def checkpoint_data(checkpoint: SignedCheckpoint) -> dict[str, object]:
    return {"payload": checkpoint.payload, "signature": base64url(checkpoint.signature)}


def public_key_data(db: Session, election: Election) -> dict[str, str]:
    key = db.get(VerificationKey, election.signing_key_id)
    if key is None:
        raise DomainError(409, "INTEGRITY_CHECK_FAILED", "Публичный ключ не найден")
    return {
        "algorithm": key.algorithm,
        "fingerprint": key.fingerprint.hex(),
        "key_id": key.key_id,
        "value": base64url(key.public_key),
    }


def build_export(db: Session, election: Election) -> dict[str, object]:
    options = list(
        db.scalars(select(ElectionOption).where(ElectionOption.election_id == election.id))
    )
    ballots = list(
        db.scalars(
            select(Ballot).where(Ballot.election_id == election.id).order_by(Ballot.sequence)
        )
    )
    checkpoint = db.get(SignedCheckpoint, election.id)
    result = db.get(ElectionResult, election.id)
    if checkpoint is None or result is None or election.config_hash is None:
        raise DomainError(409, "INTEGRITY_CHECK_FAILED", "Итоговый снимок не сформирован")
    from app.modules.verification.crypto import ballot_payload

    return {
        "format": "transparent-vote-export",
        "version": 1,
        "exported_at": format_time(datetime.now(UTC)),
        "election": config_snapshot(election, options),
        "config_hash": election.config_hash.hex(),
        "ballots": [
            {**ballot_payload(ballot), "ballot_hash": ballot.ballot_hash.hex()}
            for ballot in ballots
        ],
        "results": result.payload,
        "checkpoint": checkpoint_data(checkpoint),
        "public_key": public_key_data(db, election),
    }


def verify_chain(db: Session, election: Election) -> None:
    ballots = list(
        db.scalars(
            select(Ballot).where(Ballot.election_id == election.id).order_by(Ballot.sequence)
        )
    )
    previous = election.config_hash
    for index, ballot in enumerate(ballots, 1):
        if (
            ballot.sequence != index
            or ballot.previous_hash != previous
            or hash_bytes(ballot_payload_for(ballot)) != ballot.ballot_hash
        ):
            raise DomainError(409, "INTEGRITY_CHECK_FAILED", "Хеш-цепочка повреждена")
        previous = ballot.ballot_hash
    if len(ballots) != election.last_ballot_sequence or previous != election.head_hash:
        raise DomainError(
            409, "INTEGRITY_CHECK_FAILED", "Контрольные значения реестра не совпадают"
        )


def ballot_payload_for(ballot: Ballot) -> dict[str, object]:
    from app.modules.verification.crypto import ballot_payload

    return ballot_payload(ballot)
