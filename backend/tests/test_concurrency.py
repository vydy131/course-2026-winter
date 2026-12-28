import hashlib
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.main import app
from app.models import (
    Ballot,
    Election,
    ElectionOption,
    ElectionStatus,
    Eligibility,
    ParticipationToken,
    TokenStatus,
    User,
    UserRole,
)
from app.modules.verification.crypto import KeyProvider, config_snapshot, hash_bytes
from app.modules.verification.service import register_public_key, verify_chain


def test_parallel_submissions_create_only_one_ballot() -> None:
    raw_token = f"parallel-test-token-with-enough-entropy-{uuid.uuid4()}"
    with SessionLocal() as db:
        user = User(
            email=f"parallel-{uuid.uuid4()}@example.org",
            display_name="Parallel",
            password_hash=hash_password("parallel-password"),
            role=UserRole.VOTER,
        )
        db.add(user)
        db.flush()
        election = Election(
            organizer_id=user.id,
            title="Concurrency",
            opens_at=datetime.now(UTC) - timedelta(minutes=1),
            closes_at=datetime.now(UTC) + timedelta(minutes=5),
        )
        db.add(election)
        db.flush()
        option = ElectionOption(election_id=election.id, label="A", position=1)
        second = ElectionOption(election_id=election.id, label="B", position=2)
        eligibility = Eligibility(election_id=election.id, user_id=user.id)
        db.add_all([option, second, eligibility])
        db.flush()
        register_public_key(db, KeyProvider())
        election.config_hash = hash_bytes(config_snapshot(election, [option, second]))
        election.head_hash = election.config_hash
        election.signing_key_id = KeyProvider().key_id
        election.status = ElectionStatus.ACTIVE
        token = ParticipationToken(
            eligibility_id=eligibility.id,
            token_hash=hashlib.sha256(raw_token.encode()).digest(),
            status=TokenStatus.ISSUED,
        )
        db.add(token)
        db.commit()
        election_id = election.id
        option_id = option.id

    def submit(_: int) -> int:
        with TestClient(app) as client:
            response = client.post(
                f"/api/v1/elections/{election_id}/ballots",
                json={
                    "ballot_id": str(uuid.uuid4()),
                    "option_id": str(option_id),
                    "token": raw_token,
                },
            )
            return response.status_code

    with ThreadPoolExecutor(max_workers=10) as pool:
        statuses = list(pool.map(submit, range(10)))

    assert statuses.count(201) == 1
    assert all(status == 409 for status in statuses if status != 201)
    with SessionLocal() as db:
        count = db.scalar(
            select(func.count()).select_from(Ballot).where(Ballot.election_id == election_id)
        )
        assert count == 1
        election = db.get(Election, election_id)
        assert election is not None
        assert election.last_ballot_sequence == 1
        verify_chain(db, election)
        ballot_id = db.scalar(select(Ballot.id).where(Ballot.election_id == election_id))
        with pytest.raises(DBAPIError):
            db.execute(
                text("UPDATE ballots SET option_id = option_id WHERE id = :id"), {"id": ballot_id}
            )
        db.rollback()
