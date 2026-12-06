import csv
import io
import json
import uuid

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.errors import DomainError
from app.core.database import get_db
from app.models import (
    Ballot,
    Election,
    ElectionOption,
    ElectionResult,
    ElectionStatus,
    SignedCheckpoint,
)
from app.modules.verification.crypto import KeyProvider
from app.modules.verification.service import build_export, checkpoint_data, verify_chain

router = APIRouter(prefix="/api/v1/public/elections/{election_id}", tags=["public"])


def published(db: Session, election_id: uuid.UUID) -> Election:
    election = db.get(Election, election_id)
    if election is None or election.status != ElectionStatus.PUBLISHED:
        raise DomainError(404, "RESULTS_NOT_PUBLISHED", "Результаты не опубликованы")
    return election


@router.get("/results")
def results(election_id: uuid.UUID, db: Session = Depends(get_db)) -> dict[str, object]:
    election = published(db, election_id)
    result = db.get(ElectionResult, election.id)
    checkpoint = db.get(SignedCheckpoint, election.id)
    if result is None or checkpoint is None:
        raise DomainError(409, "INTEGRITY_CHECK_FAILED", "Итоговый снимок не найден")
    options = db.scalars(
        select(ElectionOption)
        .where(ElectionOption.election_id == election.id)
        .order_by(ElectionOption.position)
    )
    return {
        "election_id": str(election.id),
        "title": election.title,
        "options": [
            {"id": str(option.id), "label": option.label, "position": option.position}
            for option in options
        ],
        "results": result.payload,
        "checkpoint": checkpoint_data(checkpoint),
        "public_key": KeyProvider().public_data(),
    }


@router.get("/registry")
def registry(
    election_id: uuid.UUID,
    offset: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db),
) -> dict[str, object]:
    election = published(db, election_id)
    ballots = db.scalars(
        select(Ballot)
        .where(Ballot.election_id == election.id)
        .order_by(Ballot.sequence)
        .offset(offset)
        .limit(min(limit, 200))
    ).all()
    return {
        "items": [
            {
                "sequence": ballot.sequence,
                "ballot_id": str(ballot.id),
                "option_id": str(ballot.option_id),
                "previous_hash": ballot.previous_hash.hex(),
                "ballot_hash": ballot.ballot_hash.hex(),
            }
            for ballot in ballots
        ],
        "total": election.last_ballot_sequence,
        "offset": offset,
        "limit": limit,
    }


@router.get("/export.json")
def export_json(election_id: uuid.UUID, db: Session = Depends(get_db)) -> Response:
    election = published(db, election_id)
    document = build_export(db, election, KeyProvider())
    assert election.head_hash is not None
    return Response(
        content=json.dumps(document, ensure_ascii=False, indent=2),
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="election-{election.id}.json"',
            "ETag": f'"{election.head_hash.hex()}"',
        },
    )


@router.get("/export.csv")
def export_csv(election_id: uuid.UUID, db: Session = Depends(get_db)) -> Response:
    election = published(db, election_id)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["sequence", "ballot_id", "option_id", "previous_hash", "ballot_hash"])
    ballots = db.scalars(
        select(Ballot).where(Ballot.election_id == election.id).order_by(Ballot.sequence)
    )
    for ballot in ballots:
        writer.writerow(
            [
                ballot.sequence,
                ballot.id,
                ballot.option_id,
                ballot.previous_hash.hex(),
                ballot.ballot_hash.hex(),
            ]
        )
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="election-{election.id}.csv"'},
    )


@router.get("/verification-key")
def verification_key(election_id: uuid.UUID, db: Session = Depends(get_db)) -> dict[str, str]:
    published(db, election_id)
    return KeyProvider().public_data()


@router.post("/verify")
def verify(election_id: uuid.UUID, db: Session = Depends(get_db)) -> dict[str, object]:
    election = published(db, election_id)
    verify_chain(db, election)
    assert election.head_hash is not None
    return {
        "valid": True,
        "ballot_count": election.last_ballot_sequence,
        "head_hash": election.head_hash.hex(),
        "fingerprint": KeyProvider().fingerprint().hex(),
    }
