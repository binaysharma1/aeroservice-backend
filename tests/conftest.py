import os

import pytest
from fastapi.testclient import TestClient


def pytest_configure() -> None:
    os.environ["DATABASE_URL"] = "sqlite://"
    os.environ["OTP_PEPPER"] = "pytest-only-otp-pepper"
    os.environ.setdefault(
        "SECRET_KEY", "pytest-only-secret-key-that-is-at-least-32-bytes"
    )
    os.environ.setdefault("ACCESS_TOKEN_EXPIRE_MINUTES", "30")


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch, sent_messages: list):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.delenv("SMTP_FROM", raising=False)
    monkeypatch.setenv("MAIL_USERNAME", "pytest")
    monkeypatch.setenv("MAIL_PASSWORD", "pytest-password")
    monkeypatch.setenv("MAIL_FROM", "noreply@example.com")

    from fastapi_mail import FastMail
    from sqlmodel import SQLModel

    import routers.users as users_router
    from database import engine
    from main import app

    async def capture_message(self, message):
        sent_messages.append(message)

    monkeypatch.setattr(FastMail, "send_message", capture_message)
    monkeypatch.setattr(users_router, "generate_otp_code", lambda: "012345")

    SQLModel.metadata.drop_all(engine)

    with TestClient(app) as test_client:
        yield test_client

    SQLModel.metadata.drop_all(engine)


@pytest.fixture
def sent_messages() -> list:
    return []
