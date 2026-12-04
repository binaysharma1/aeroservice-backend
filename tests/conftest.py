import os

import pytest
from fastapi.testclient import TestClient


def pytest_configure() -> None:
    os.environ["DATABASE_URL"] = "sqlite://"


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.delenv("SMTP_FROM", raising=False)

    from database import engine
    from main import app
    from sqlmodel import SQLModel

    SQLModel.metadata.drop_all(engine)

    with TestClient(app) as test_client:
        yield test_client

    SQLModel.metadata.drop_all(engine)
