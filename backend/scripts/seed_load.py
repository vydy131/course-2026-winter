import hashlib
import json
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import (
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
from app.modules.verification.service import register_public_key


def main() -> None:
    suffix = uuid.uuid4()
    key_provider = KeyProvider()
    key_id = f"demo-{key_provider.fingerprint().hex()[:12]}"
    output_path = Path(__file__).parents[2] / "test-results" / "load-tokens.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with SessionLocal() as db:
        register_public_key(db, KeyProvider(key_id=key_id))
        shared_hash = hash_password("LoadTestPassword123!")
        organizer = User(
            email=f"load-organizer-{suffix}@example.org",
            display_name="Load Organizer",
            password_hash=shared_hash,
            role=UserRole.ORGANIZER,
        )
        db.add(organizer)
        db.flush()
        now = datetime.now(UTC)
        election = Election(
            organizer_id=organizer.id,
            title=f"LOAD: {suffix}",
            description="Автоматический нагрузочный тест",
            opens_at=now - timedelta(minutes=1),
            closes_at=now + timedelta(hours=1),
        )
        db.add(election)
        db.flush()
        options = [
            ElectionOption(election_id=election.id, label="Вариант А", position=1),
            ElectionOption(election_id=election.id, label="Вариант Б", position=2),
        ]
        db.add_all(options)
        db.flush()
        election.config_hash = hash_bytes(config_snapshot(election, options))
        election.head_hash = election.config_hash
        election.signing_key_id = key_id
        raw_tokens = []
        for index in range(1000):
            user = User(
                email=f"load-{suffix}-{index}@example.org",
                display_name=f"Load Voter {index}",
                password_hash=shared_hash,
                role=UserRole.VOTER,
            )
            db.add(user)
            db.flush()
            eligibility = Eligibility(election_id=election.id, user_id=user.id)
            db.add(eligibility)
            db.flush()
            raw_token = secrets.token_urlsafe(32)
            raw_tokens.append(raw_token)
            db.add(
                ParticipationToken(
                    eligibility_id=eligibility.id,
                    token_hash=hashlib.sha256(raw_token.encode("ascii")).digest(),
                    status=TokenStatus.ISSUED,
                )
            )
        election.status = ElectionStatus.ACTIVE
        published_id = db.scalar(
            select(Election.id).where(Election.title == "DEMO: Опубликованное голосование")
        )
        db.commit()
    output_path.write_text(
        json.dumps(
            {
                "election_id": str(election.id),
                "option_id": str(options[0].id),
                "published_election_id": str(published_id) if published_id else None,
                "tokens": raw_tokens,
            }
        ),
        encoding="utf-8",
    )
    print(output_path)


if __name__ == "__main__":
    main()
