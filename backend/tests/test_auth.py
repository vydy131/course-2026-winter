import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.database import SessionLocal
from app.main import app
from app.models import User

client = TestClient(app)


def test_register_login_and_me() -> None:
    email = f"test-{uuid.uuid4()}@example.org"
    password = "test-password-123"
    try:
        response = client.post(
            "/api/v1/auth/register",
            json={"email": email, "display_name": "Тест", "password": password},
        )
        assert response.status_code == 201
        user_id = response.json()["id"]

        duplicate = client.post(
            "/api/v1/auth/register",
            json={"email": email, "display_name": "Тест", "password": password},
        )
        assert duplicate.status_code == 409

        login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        assert login.status_code == 200
        token = login.json()["access_token"]

        me = client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {token}"})
        assert me.status_code == 200
        assert me.json()["email"] == email

        with SessionLocal() as db:
            stored = db.scalar(select(User).where(User.id == uuid.UUID(user_id)))
            assert stored is not None
            assert stored.password_hash != password
            db.delete(stored)
            db.commit()
    finally:
        with SessionLocal() as db:
            user = db.scalar(select(User).where(User.email == email))
            if user is not None:
                db.delete(user)
                db.commit()
