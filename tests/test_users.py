import os
from datetime import UTC, datetime, timedelta

import jwt
from sqlmodel import Session, select

from database import engine
from models.otp import EmailOTP
from models.users import User
from utils.security import verify_password

OTP_CODE = "012345"
PASSWORD = "correct-horse-battery"


def register_user(client, email: str = "new-user@example.com") -> dict:
    request_response = client.post(
        "/users/register/request-otp",
        json={"email": email, "password": PASSWORD},
    )
    assert request_response.status_code == 202
    verify_response = client.post(
        "/users/register/verify-otp",
        json={"email": email.upper(), "otp_code": OTP_CODE},
    )
    assert verify_response.status_code == 201
    return verify_response.json()


def test_registration_request_and_verification_create_user_and_consume_otp(
    client, sent_messages
):
    email = "New.User@example.com"
    response = client.post(
        "/users/register/request-otp",
        json={"email": email, "password": PASSWORD},
    )

    assert response.status_code == 202
    assert response.json()["email"] == email.lower()
    assert len(sent_messages) == 1
    assert OTP_CODE in sent_messages[0].body
    assert sent_messages[0].recipients[0].email == email.lower()

    with Session(engine) as session:
        assert session.exec(select(User)).first() is None
        otp_record = session.exec(select(EmailOTP)).one()
        assert otp_record.email == email.lower()
        assert otp_record.purpose == "register"
        assert otp_record.pending_password_hash is not None
        assert otp_record.pending_password_hash != PASSWORD

    verified = client.post(
        "/users/register/verify-otp",
        json={"email": email, "otp_code": OTP_CODE},
    )

    assert verified.status_code == 201
    assert verified.json()["email"] == email.lower()
    assert "hashed_password" not in verified.json()
    with Session(engine) as session:
        user = session.exec(select(User)).one()
        assert verify_password(PASSWORD, user.hashed_password)
        assert session.exec(select(EmailOTP)).first() is None


def test_duplicate_registration_request_returns_conflict(client):
    register_user(client, "duplicate@example.com")

    response = client.post(
        "/users/register/request-otp",
        json={"email": "duplicate@example.com", "password": PASSWORD},
    )

    assert response.status_code == 409


def test_duplicate_registration_verification_returns_conflict_before_otp_lookup(
    client,
):
    register_user(client, "duplicate-verify@example.com")

    response = client.post(
        "/users/register/verify-otp",
        json={
            "email": "DUPLICATE-VERIFY@example.com",
            "otp_code": OTP_CODE,
        },
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Email already registered"


def test_invalid_otp_counts_attempts_and_locks_out_after_five(client):
    request = client.post(
        "/users/register/request-otp",
        json={"email": "attempts@example.com", "password": PASSWORD},
    )
    assert request.status_code == 202

    for _ in range(5):
        response = client.post(
            "/users/register/verify-otp",
            json={"email": "attempts@example.com", "otp_code": "999999"},
        )
        assert response.status_code == 400

    with Session(engine) as session:
        otp_record = session.exec(select(EmailOTP)).one()
        assert otp_record.attempts == 5

    locked_response = client.post(
        "/users/register/verify-otp",
        json={"email": "attempts@example.com", "otp_code": OTP_CODE},
    )
    assert locked_response.status_code == 429


def test_expired_otp_is_rejected_and_deleted(client):
    request = client.post(
        "/users/register/request-otp",
        json={"email": "expired@example.com", "password": PASSWORD},
    )
    assert request.status_code == 202

    with Session(engine) as session:
        otp_record = session.exec(select(EmailOTP)).one()
        otp_record.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        session.add(otp_record)
        session.commit()

    response = client.post(
        "/users/register/verify-otp",
        json={"email": "expired@example.com", "otp_code": OTP_CODE},
    )

    assert response.status_code == 400
    with Session(engine) as session:
        assert session.exec(select(EmailOTP)).first() is None


def test_login_uses_generic_errors_and_queues_login_alert(client, sent_messages):
    register_user(client, "login@example.com")
    sent_messages.clear()

    response = client.post(
        "/users/login",
        json={"email": "LOGIN@EXAMPLE.COM", "password": PASSWORD},
    )

    assert response.status_code == 200
    assert response.json()["email"] == "login@example.com"
    assert len(sent_messages) == 1
    assert sent_messages[0].subject == "Login Notification - Flight Service"
    assert sent_messages[0].recipients[0].email == "login@example.com"
    assert "UTC" in sent_messages[0].body

    invalid_responses = [
        client.post(
            "/users/login",
            json={"email": "login@example.com", "password": "wrong-password"},
        ),
        client.post(
            "/users/login",
            json={"email": "unknown@example.com", "password": PASSWORD},
        ),
    ]
    assert [response.status_code for response in invalid_responses] == [401, 401]
    assert invalid_responses[0].json() == invalid_responses[1].json()
    assert invalid_responses[0].json()["detail"] == "Invalid email or password"
    assert len(sent_messages) == 1


def test_token_login_and_current_user_require_a_valid_access_token(client):
    register_user(client, "token-user@example.com")

    token_response = client.post(
        "/users/token",
        data={"username": "TOKEN-USER@example.com", "password": PASSWORD},
    )

    assert token_response.status_code == 200
    token_data = token_response.json()
    assert token_data["token_type"] == "bearer"
    assert token_data["access_token"]

    current_user_response = client.get(
        "/users/me",
        headers={"Authorization": f"Bearer {token_data['access_token']}"},
    )
    assert current_user_response.status_code == 200
    assert current_user_response.json()["email"] == "token-user@example.com"
    assert "hashed_password" not in current_user_response.json()

    invalid_token = token_data["access_token"][:-1] + (
        "A" if token_data["access_token"][-1] != "A" else "B"
    )
    invalid_token_response = client.get(
        "/users/me",
        headers={"Authorization": f"Bearer {invalid_token}"},
    )
    assert invalid_token_response.status_code == 401

    missing_token_response = client.get("/users/me")
    assert missing_token_response.status_code == 401
    assert missing_token_response.headers["www-authenticate"] == "Bearer"

    token_without_expiration = jwt.encode(
        {"sub": "token-user@example.com"},
        os.environ["SECRET_KEY"],
        algorithm="HS256",
    )
    missing_expiration_response = client.get(
        "/users/me",
        headers={"Authorization": f"Bearer {token_without_expiration}"},
    )
    assert missing_expiration_response.status_code == 401

    expired_token = jwt.encode(
        {
            "sub": "token-user@example.com",
            "exp": datetime.now(UTC) - timedelta(seconds=1),
        },
        os.environ["SECRET_KEY"],
        algorithm="HS256",
    )
    expired_token_response = client.get(
        "/users/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert expired_token_response.status_code == 401


def test_forgot_password_and_reset_update_password_hash(client, sent_messages):
    register_user(client, "reset@example.com")
    sent_messages.clear()

    unknown_response = client.post(
        "/users/forgot-password",
        json={"email": "unknown@example.com"},
    )
    assert unknown_response.status_code == 200
    assert sent_messages == []

    forgot_response = client.post(
        "/users/forgot-password",
        json={"email": "RESET@EXAMPLE.COM"},
    )

    assert forgot_response.status_code == 200
    assert forgot_response.json() == unknown_response.json()
    assert forgot_response.json()["message"] == (
        "If that email is registered, a password reset code has been sent."
    )
    assert len(sent_messages) == 1
    assert sent_messages[0].subject == "Password Reset Code"
    assert sent_messages[0].recipients[0].email == "reset@example.com"
    with Session(engine) as session:
        reset_record = session.exec(select(EmailOTP)).one()
        assert reset_record.purpose == "reset"
        assert reset_record.pending_password_hash is None

    reset_response = client.post(
        "/users/reset-password",
        json={
            "email": "RESET@EXAMPLE.COM",
            "otp_code": OTP_CODE,
            "new_password": "new-correct-password",
        },
    )

    assert reset_response.status_code == 200
    with Session(engine) as session:
        user = session.exec(select(User)).one()
        assert verify_password("new-correct-password", user.hashed_password)
        assert session.exec(select(EmailOTP)).first() is None

    old_password_response = client.post(
        "/users/login",
        json={"email": "reset@example.com", "password": PASSWORD},
    )
    new_password_response = client.post(
        "/users/login",
        json={"email": "reset@example.com", "password": "new-correct-password"},
    )
    assert old_password_response.status_code == 401
    assert new_password_response.status_code == 200

    reused_response = client.post(
        "/users/reset-password",
        json={
            "email": "reset@example.com",
            "otp_code": OTP_CODE,
            "new_password": "another-new-password",
        },
    )
    assert reused_response.status_code == 400
    assert reused_response.json()["detail"] == "Invalid or expired OTP code"


def test_reset_password_invalid_otp_locks_after_five_attempts(client):
    register_user(client, "reset-attempts@example.com")
    client.post(
        "/users/forgot-password",
        json={"email": "reset-attempts@example.com"},
    )

    for _ in range(5):
        response = client.post(
            "/users/reset-password",
            json={
                "email": "reset-attempts@example.com",
                "otp_code": "999999",
                "new_password": "new-correct-password",
            },
        )
        assert response.status_code == 400

    with Session(engine) as session:
        otp_record = session.exec(select(EmailOTP)).one()
        assert otp_record.purpose == "reset"
        assert otp_record.attempts == 5

    locked_response = client.post(
        "/users/reset-password",
        json={
            "email": "reset-attempts@example.com",
            "otp_code": OTP_CODE,
            "new_password": "new-correct-password",
        },
    )
    assert locked_response.status_code == 429
    assert locked_response.json()["detail"] == "Too many failed OTP attempts"


def test_expired_reset_otp_is_rejected_and_deleted(client):
    register_user(client, "expired-reset@example.com")
    client.post(
        "/users/forgot-password",
        json={"email": "expired-reset@example.com"},
    )

    with Session(engine) as session:
        otp_record = session.exec(select(EmailOTP)).one()
        otp_record.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        session.add(otp_record)
        session.commit()

    response = client.post(
        "/users/reset-password",
        json={
            "email": "expired-reset@example.com",
            "otp_code": OTP_CODE,
            "new_password": "new-correct-password",
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "OTP code has expired"
    with Session(engine) as session:
        assert session.exec(select(EmailOTP)).first() is None
