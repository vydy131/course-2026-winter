import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import (
    Ballot,
    Election,
    ElectionOption,
    ElectionResult,
    ElectionStatus,
    Eligibility,
    Receipt,
    User,
    UserRole,
)
from app.modules.verification.crypto import KeyProvider, config_snapshot, hash_bytes
from app.modules.verification.service import ensure_checkpoint, register_public_key

USERS = {
    "admin@demo.example": ("Администратор Demo", UserRole.ADMIN, "DemoAdmin123!"),
    "organizer@demo.example": ("Организатор Demo", UserRole.ORGANIZER, "DemoOrganizer123!"),
    "voter1@demo.example": ("Избиратель Один", UserRole.VOTER, "DemoVoter123!"),
    "voter2@demo.example": ("Избиратель Два", UserRole.VOTER, "DemoVoter123!"),
    "voter3@demo.example": ("Избиратель Три", UserRole.VOTER, "DemoVoter123!"),
}
ACTIVE_TITLE = "DEMO: Активное голосование"
PUBLISHED_TITLE = "DEMO: Опубликованное голосование"
DEMO_KEY_ID = f"demo-{KeyProvider().fingerprint().hex()[:12]}"


def user_map(db) -> dict[str, User]:  # type: ignore[no-untyped-def]
    result = {}
    for email, (name, role, password) in USERS.items():
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(
                email=email,
                display_name=name,
                password_hash=hash_password(password),
                role=role,
            )
            db.add(user)
            db.flush()
        result[email] = user
    return result


def base_election(organizer: User, title: str, opens_at: datetime, closes_at: datetime) -> Election:
    return Election(
        organizer_id=organizer.id,
        title=title,
        description="Демонстрационные данные без реальных персональных сведений",
        opens_at=opens_at,
        closes_at=closes_at,
    )


def add_options_and_voters(db, election: Election, users: list[User]) -> list[ElectionOption]:  # type: ignore[no-untyped-def]
    options = [
        ElectionOption(election_id=election.id, label="Прозрачное голосование", position=1),
        ElectionOption(election_id=election.id, label="Анализ данных", position=2),
    ]
    db.add_all(options)
    for user in users:
        db.add(Eligibility(election_id=election.id, user_id=user.id))
    db.flush()
    return options


def configure(election: Election, options: list[ElectionOption], status: ElectionStatus) -> None:
    election.config_hash = hash_bytes(config_snapshot(election, options))
    election.head_hash = election.config_hash
    election.signing_key_id = DEMO_KEY_ID
    election.status = status


def create_active(db, organizer: User, voters: list[User]) -> None:  # type: ignore[no-untyped-def]
    if db.scalar(select(Election).where(Election.title == ACTIVE_TITLE)):
        return
    now = datetime.now(UTC)
    election = base_election(
        organizer, ACTIVE_TITLE, now - timedelta(hours=1), now + timedelta(days=7)
    )
    db.add(election)
    db.flush()
    options = add_options_and_voters(db, election, voters)
    configure(election, options, ElectionStatus.ACTIVE)


def create_published(db, organizer: User, voters: list[User]) -> None:  # type: ignore[no-untyped-def]
    if db.scalar(select(Election).where(Election.title == PUBLISHED_TITLE)):
        return
    now = datetime.now(UTC)
    election = base_election(
        organizer,
        PUBLISHED_TITLE,
        now - timedelta(days=2),
        now - timedelta(days=1),
    )
    db.add(election)
    db.flush()
    options = add_options_and_voters(db, election, voters)
    configure(election, options, ElectionStatus.CLOSED)
    keys = KeyProvider(key_id=DEMO_KEY_ID)
    choices = [options[0], options[0], options[1]]
    for sequence, (voter, option) in enumerate(zip(voters, choices, strict=True), 1):
        ballot = Ballot(
            id=uuid.uuid4(),
            election_id=election.id,
            option_id=option.id,
            sequence=sequence,
            previous_hash=election.head_hash,
            ballot_hash=b"",
        )
        payload = {
            "ballot_id": str(ballot.id),
            "election_id": str(election.id),
            "option_id": str(ballot.option_id),
            "previous_hash": ballot.previous_hash.hex(),
            "sequence": sequence,
        }
        ballot.ballot_hash = hash_bytes(payload)
        db.add(ballot)
        election.head_hash = ballot.ballot_hash
        election.last_ballot_sequence = sequence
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
        db.add(
            Receipt(
                ballot_id=ballot.id, payload=receipt_payload, signature=keys.sign(receipt_payload)
            )
        )
        eligibility = db.scalar(
            select(Eligibility).where(
                Eligibility.election_id == election.id,
                Eligibility.user_id == voter.id,
            )
        )
        eligibility.has_voted = True
    ensure_checkpoint(db, election, keys)
    result = {
        "ballot_count": 3,
        "counts": [
            {"option_id": str(options[0].id), "votes": 2},
            {"option_id": str(options[1].id), "votes": 1},
        ],
        "leaders": [str(options[0].id)],
    }
    db.add(ElectionResult(election_id=election.id, payload=result))
    election.status = ElectionStatus.PUBLISHED
    election.published_at = now


def main() -> None:
    with SessionLocal() as db:
        users = user_map(db)
        register_public_key(db, KeyProvider(key_id=DEMO_KEY_ID))
        organizer = users["organizer@demo.example"]
        voters = [users[f"voter{index}@demo.example"] for index in range(1, 4)]
        create_active(db, organizer, voters)
        create_published(db, organizer, voters)
        db.commit()
        print("Демонстрационные данные готовы")
        for email, (_, _, password) in USERS.items():
            print(f"{email} / {password}")


if __name__ == "__main__":
    main()
