import uuid
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models import User, UserRole

client = TestClient(app)


class Clock(datetime):
    fixed: datetime

    @classmethod
    def now(cls, tz=None):  # type: ignore[no-untyped-def]
        return cls.fixed if tz is None else cls.fixed.astimezone(tz)


def auth_header(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user)}"}


def test_complete_voting_flow(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    suffix = uuid.uuid4()
    with SessionLocal() as db:
        organizer = User(
            email=f"organizer-{suffix}@example.org",
            display_name="Организатор",
            password_hash=hash_password("organizer-password"),
            role=UserRole.ORGANIZER,
        )
        voter = User(
            email=f"voter-{suffix}@example.org",
            display_name="Избиратель",
            password_hash=hash_password("voter-password-123"),
            role=UserRole.VOTER,
        )
        db.add_all([organizer, voter])
        db.commit()
        organizer_token = create_access_token(organizer)
        voter_token = create_access_token(voter)
        voter_id = voter.id

    opens_at = datetime.now(UTC) + timedelta(minutes=5)
    closes_at = opens_at + timedelta(minutes=5)
    created = client.post(
        "/api/v1/elections",
        headers={"Authorization": f"Bearer {organizer_token}"},
        json={
            "title": "Тестовое голосование",
            "description": "Интеграционный тест",
            "opens_at": opens_at.isoformat(),
            "closes_at": closes_at.isoformat(),
        },
    )
    assert created.status_code == 201, created.text
    election_id = created.json()["id"]
    options = client.put(
        f"/api/v1/elections/{election_id}/options",
        headers={"Authorization": f"Bearer {organizer_token}"},
        json={"options": [{"label": "А", "position": 1}, {"label": "Б", "position": 2}]},
    )
    assert options.status_code == 200, options.text
    option_id = options.json()["options"][0]["id"]
    eligibility = client.post(
        f"/api/v1/elections/{election_id}/eligibilities",
        headers={"Authorization": f"Bearer {organizer_token}"},
        json={"user_ids": [str(voter_id)]},
    )
    assert eligibility.status_code == 200, eligibility.text
    scheduled = client.post(
        f"/api/v1/elections/{election_id}/schedule",
        headers={"Authorization": f"Bearer {organizer_token}"},
    )
    assert scheduled.status_code == 200, scheduled.text

    Clock.fixed = opens_at + timedelta(seconds=1)
    monkeypatch.setattr("app.modules.elections.router.datetime", Clock)
    monkeypatch.setattr("app.modules.ballots.router.datetime", Clock)
    issued = client.post(
        f"/api/v1/elections/{election_id}/participation-token",
        headers={"Authorization": f"Bearer {voter_token}"},
    )
    assert issued.status_code == 201, issued.text
    ballot_id = uuid.uuid4()
    cast = client.post(
        f"/api/v1/elections/{election_id}/ballots",
        json={"ballot_id": str(ballot_id), "option_id": option_id, "token": issued.json()["token"]},
    )
    assert cast.status_code == 201, cast.text
    receipt = cast.json()
    assert receipt["payload"]["sequence"] == 1

    repeated = client.post(
        f"/api/v1/elections/{election_id}/ballots",
        json={"ballot_id": str(ballot_id), "option_id": option_id, "token": issued.json()["token"]},
    )
    assert repeated.status_code == 200, repeated.text
    assert repeated.json() == receipt
    checked = client.post("/api/v1/receipts/verify", json=receipt)
    assert checked.status_code == 200
    assert checked.json()["valid"] is True

    Clock.fixed = closes_at + timedelta(seconds=1)
    published = client.post(
        f"/api/v1/elections/{election_id}/publish",
        headers={"Authorization": f"Bearer {organizer_token}"},
    )
    assert published.status_code == 200, published.text
    assert published.json()["ballot_count"] == 1
    exported = client.get(f"/api/v1/public/elections/{election_id}/export.json")
    assert exported.status_code == 200, exported.text
    document = exported.json()
    assert len(document["ballots"]) == 1
    assert document["results"]["counts"][0]["votes"] == 1
    assert "email" not in exported.text
