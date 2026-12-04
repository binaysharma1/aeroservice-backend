from sqlmodel import Session, select

from database import engine
from models.users import User
from utils.security import verify_password


def test_register_persists_hashed_password_and_safe_response(client):
    response = client.post(
        "/users/register",
        json={"email": "new-user@example.com", "password": "correct-horse-battery"},
    )

    assert response.status_code == 201
    assert response.json()["email"] == "new-user@example.com"
    assert "hashed_password" not in response.json()
    assert "password" not in response.json()

    with Session(engine) as session:
        user = session.exec(
            select(User).where(User.email == "new-user@example.com")
        ).one()

    assert user.hashed_password != "correct-horse-battery"
    assert verify_password("correct-horse-battery", user.hashed_password)


def test_register_rejects_duplicate_email(client):
    payload = {"email": "duplicate@example.com", "password": "correct-horse-battery"}

    first_response = client.post("/users/register", json=payload)
    second_response = client.post("/users/register", json=payload)

    assert first_response.status_code == 201
    assert second_response.status_code == 409


def test_login_successful(client):
    register_payload = {
        "email": "test@example.com",
        "password": "correct-horse-battery",
    }
    client.post("/users/register", json=register_payload)

    login_payload = {"email": "test@example.com", "password": "correct-horse-battery"}
    response = client.post("/users/login", json=login_payload)

    assert response.status_code == 200
    assert response.json()["email"] == "test@example.com"
