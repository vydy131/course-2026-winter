import hashlib
import secrets
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.api.errors import DomainError
from app.core.database import get_db
from app.models import (
    Ballot,
    Election,
    ElectionOption,
    ElectionStatus,
    Eligibility,
    ParticipationToken,
    Receipt,
    TokenStatus,
    User,
)
from app.modules.ballots.schemas import BallotInput, ReceiptInput
from app.modules.verification.crypto import KeyProvider, base64url, hash_bytes
from app.modules.verification.service import receipt_data, verify_chain

router = APIRouter(prefix="/api/v1", tags=["ballots"])


@router.post("/elections/{election_id}/participation-token", status_code=201)
def issue_token(
    election_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    election = db.get(Election, election_id)
    now = datetime.now(UTC)
    if election is None or not (
        (
            election.status == ElectionStatus.SCHEDULED
            and election.opens_at <= now < election.closes_at
        )
        or (election.status == ElectionStatus.ACTIVE and now < election.closes_at)
    ):
        raise DomainError(409, "ELECTION_NOT_ACTIVE", "Голосование не принимает участников")
    eligibility = db.scalar(
        select(Eligibility)
        .where(Eligibility.election_id == election.id, Eligibility.user_id == user.id)
        .with_for_update()
    )
    if eligibility is None:
        raise DomainError(403, "NOT_ELIGIBLE", "Пользователь не допущен")
    if eligibility.has_voted:
        raise DomainError(409, "TOKEN_ALREADY_USED", "Право участия уже использовано")
    issued = db.scalars(
        select(ParticipationToken).where(
            ParticipationToken.eligibility_id == eligibility.id,
            ParticipationToken.status == TokenStatus.ISSUED,
        )
    ).all()
    for token in issued:
        token.status = TokenStatus.REVOKED
        token.revoked_at = now
    raw_token = base64url(secrets.token_bytes(32))
    token = ParticipationToken(
        eligibility_id=eligibility.id,
        token_hash=hashlib.sha256(raw_token.encode("ascii")).digest(),
        status=TokenStatus.ISSUED,
    )
    db.add(token)
    if election.status == ElectionStatus.SCHEDULED:
        election.status = ElectionStatus.ACTIVE
    db.commit()
    return {
        "token": raw_token,
        "election_id": str(election.id),
        "expires_at": election.closes_at.isoformat(),
    }


@router.post("/elections/{election_id}/ballots", status_code=201)
def cast_ballot(
    election_id: uuid.UUID,
    data: BallotInput,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, object]:
    with db.begin():
        election = db.scalar(select(Election).where(Election.id == election_id).with_for_update())
        if election is None:
            raise DomainError(404, "NOT_FOUND", "Голосование не найдено")
        now = datetime.now(UTC)
        is_active = (
            election.status == ElectionStatus.ACTIVE
            or (election.status == ElectionStatus.SCHEDULED and election.opens_at <= now)
        ) and now < election.closes_at
        if not is_active:
            raise DomainError(
                409, "ELECTION_NOT_ACTIVE", "Голосование сейчас не принимает бюллетени"
            )

        existing = db.get(Ballot, data.ballot_id)
        if existing is not None:
            if existing.election_id != election.id or existing.option_id != data.option_id:
                raise DomainError(409, "BALLOT_ID_CONFLICT", "Идентификатор уже использован")
            receipt = db.get(Receipt, existing.id)
            if receipt is None:
                raise DomainError(409, "INTEGRITY_CHECK_FAILED", "Квитанция не найдена")
            response.status_code = 200
            return receipt_data(receipt)

        token_hash = hashlib.sha256(data.token.encode("ascii")).digest()
        row = db.execute(
            select(ParticipationToken, Eligibility)
            .join(Eligibility, Eligibility.id == ParticipationToken.eligibility_id)
            .where(
                ParticipationToken.token_hash == token_hash,
                Eligibility.election_id == election.id,
            )
            .with_for_update()
        ).first()
        if row is None:
            raise DomainError(409, "TOKEN_INVALID", "Токен участия недействителен")
        token, eligibility = row
        if eligibility.has_voted or token.status != TokenStatus.ISSUED:
            raise DomainError(409, "TOKEN_ALREADY_USED", "Право участия уже использовано")
        if (
            election.config_hash is None
            or election.head_hash is None
            or election.signing_key_id is None
        ):
            raise DomainError(409, "INTEGRITY_CHECK_FAILED", "Голосование не подписано")
        option = db.get(ElectionOption, data.option_id)
        if option is None or option.election_id != election.id:
            raise DomainError(422, "VALIDATION_ERROR", "Вариант не принадлежит голосованию")

        sequence = election.last_ballot_sequence + 1
        ballot = Ballot(
            id=data.ballot_id,
            election_id=election.id,
            option_id=data.option_id,
            sequence=sequence,
            previous_hash=election.head_hash,
            ballot_hash=b"",
        )
        payload = {
            "ballot_id": str(ballot.id),
            "election_id": str(ballot.election_id),
            "option_id": str(ballot.option_id),
            "previous_hash": ballot.previous_hash.hex(),
            "sequence": ballot.sequence,
        }
        ballot.ballot_hash = hash_bytes(payload)
        db.add(ballot)
        election.last_ballot_sequence = sequence
        election.head_hash = ballot.ballot_hash
        if election.status == ElectionStatus.SCHEDULED:
            election.status = ElectionStatus.ACTIVE
        token.status = TokenStatus.USED
        eligibility.has_voted = True

        keys = KeyProvider()
        receipt_payload = {
            "ballot_hash": ballot.ballot_hash.hex(),
            "ballot_id": str(ballot.id),
            "config_hash": election.config_hash.hex(),
            "election_id": str(election.id),
            "format": "transparent-vote-receipt",
            "key_id": election.signing_key_id,
            "sequence": sequence,
            "version": 1,
        }
        receipt = Receipt(
            ballot_id=ballot.id,
            payload=receipt_payload,
            signature=keys.sign(receipt_payload),
        )
        db.add(receipt)
        db.flush()
        return receipt_data(receipt)


@router.post("/receipts/verify")
def verify_receipt(data: ReceiptInput, db: Session = Depends(get_db)) -> dict[str, object]:
    try:
        ballot_id = uuid.UUID(str(data.payload["ballot_id"]))
    except (ValueError, KeyError, TypeError):
        return {"valid": False, "status": "MALFORMED"}
    ballot = db.get(Ballot, ballot_id)
    receipt = db.get(Receipt, ballot_id)
    if ballot is None or receipt is None:
        return {"valid": False, "status": "NOT_FOUND", "ballot_id": str(ballot_id)}
    hash_matches = (
        receipt.payload == data.payload and base64url(receipt.signature) == data.signature
    )
    if not hash_matches:
        return {"valid": False, "status": "HASH_MISMATCH", "ballot_id": str(ballot_id)}
    election = db.get(Election, ballot.election_id)
    chain_valid = None
    if election is not None and election.status == ElectionStatus.PUBLISHED:
        try:
            verify_chain(db, election)
            chain_valid = True
        except DomainError:
            chain_valid = False
    return {
        "valid": chain_valid is not False,
        "status": "VALID" if chain_valid is not False else "CHAIN_INVALID",
        "ballot_id": str(ballot_id),
        "sequence": ballot.sequence,
        "registry_published": chain_valid is not None,
        "checks": {
            "signature": True,
            "ballot_found": True,
            "hash_matches": True,
            "chain_valid": chain_valid,
        },
    }
