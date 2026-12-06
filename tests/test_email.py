import asyncio
import logging
import os

import pytest
from fastapi_mail.schemas import MessageType

from utils import email


def test_send_email_builds_html_message_without_smtp_connection(monkeypatch):
    settings = {
        "MAIL_USERNAME": "test-user",
        "MAIL_PASSWORD": '  "abcd efgh ijkl mnop"  ',
        "MAIL_FROM": "noreply@example.com",
        "MAIL_PORT": "587",
        "MAIL_SERVER": "smtp.example.com",
        "MAIL_SSL_TLS": "false",
        "MAIL_STARTTLS": "true",
    }
    for name, value in settings.items():
        monkeypatch.setenv(name, value)

    sent_messages = []
    configs = []

    class FakeFastMail:
        def __init__(self, config):
            configs.append(config)

        async def send_message(self, message):
            sent_messages.append(message)

    monkeypatch.setattr(email, "FastMail", FakeFastMail)

    asyncio.run(
        email.send_email_async(
            subject="Welcome",
            recipient="new-user@example.com",
            body="Your account is ready.",
        )
    )

    assert len(configs) == 1
    assert configs[0].MAIL_PORT == 587
    assert configs[0].MAIL_SERVER == "smtp.gmail.com"
    assert configs[0].MAIL_SSL_TLS is False
    assert configs[0].MAIL_STARTTLS is True
    assert configs[0].MAIL_PASSWORD.get_secret_value() == "abcdefghijklmnop"
    assert len(sent_messages) == 1
    message = sent_messages[0]
    assert message.subject == "Welcome"
    assert message.recipients[0].email == "new-user@example.com"
    assert message.subtype is MessageType.html
    assert "Your account is ready." in message.body


def test_send_email_logs_smtp_exception_with_traceback(monkeypatch, caplog):
    monkeypatch.setenv("MAIL_USERNAME", "test-user")
    monkeypatch.setenv("MAIL_PASSWORD", "test-password")
    monkeypatch.setenv("MAIL_FROM", "noreply@example.com")

    class FailingFastMail:
        def __init__(self, config):
            del config

        async def send_message(self, message):
            del message
            raise RuntimeError("SMTP authentication failed")

    monkeypatch.setattr(email, "FastMail", FailingFastMail)

    with caplog.at_level(logging.ERROR, logger=email.__name__):
        with pytest.raises(RuntimeError, match="SMTP authentication failed"):
            asyncio.run(
                email.send_email_async(
                    subject="Welcome",
                    recipient="new-user@example.com",
                    body="Your account is ready.",
                )
            )

    error_record = next(
        record for record in caplog.records if record.name == email.__name__
    )
    assert error_record.exc_info is not None
    assert "Email delivery failed (RuntimeError): SMTP authentication failed" in (
        error_record.getMessage()
    )


def test_mail_config_reports_missing_settings(monkeypatch):
    monkeypatch.delenv("MAIL_USERNAME", raising=False)

    with pytest.raises(
        RuntimeError,
        match="Email setting MAIL_USERNAME is required to send email",
    ):
        email._mail_config()


def test_mail_settings_load_from_backend_env_without_overriding_other_settings(
    tmp_path,
    monkeypatch,
):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "MAIL_USERNAME=file-user\n"
        "MAIL_PASSWORD='abcd efgh'\n"
        "MAIL_FROM=noreply@example.com\n"
        "DATABASE_URL=postgresql://from-file\n"
    )
    monkeypatch.setattr(email, "ENV_FILE", env_file)
    monkeypatch.setenv("MAIL_USERNAME", "")
    monkeypatch.setenv("MAIL_PASSWORD", "")
    monkeypatch.setenv("MAIL_FROM", "")
    monkeypatch.setenv("DATABASE_URL", "sqlite://")

    email._load_mail_settings()

    assert email._required_setting("MAIL_USERNAME") == "file-user"
    assert email._required_setting("MAIL_PASSWORD") == "abcdefgh"
    assert email._required_setting("MAIL_FROM") == "noreply@example.com"
    assert os.environ["DATABASE_URL"] == "sqlite://"


def test_mail_config_uses_fixed_gmail_tls_settings(monkeypatch):
    monkeypatch.setenv("MAIL_USERNAME", "test-user")
    monkeypatch.setenv("MAIL_PASSWORD", "test-password")
    monkeypatch.setenv("MAIL_FROM", "noreply@example.com")
    for name in ("MAIL_PORT", "MAIL_SERVER", "MAIL_STARTTLS", "MAIL_SSL_TLS"):
        monkeypatch.delenv(name, raising=False)

    config = email._mail_config()

    assert config.MAIL_PORT == 587
    assert config.MAIL_SERVER == "smtp.gmail.com"
    assert config.MAIL_STARTTLS is True
    assert config.MAIL_SSL_TLS is False
    assert config.USE_CREDENTIALS is True
