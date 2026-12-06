import asyncio

import pytest
from fastapi_mail.schemas import MessageType

from utils import email


def test_send_email_builds_html_message_without_smtp_connection(monkeypatch):
    settings = {
        "MAIL_USERNAME": "test-user",
        "MAIL_PASSWORD": "test-password",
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
    assert configs[0].MAIL_PASSWORD.get_secret_value() == "test-password"
    assert len(sent_messages) == 1
    message = sent_messages[0]
    assert message.subject == "Welcome"
    assert message.recipients[0].email == "new-user@example.com"
    assert message.subtype is MessageType.html
    assert "Your account is ready." in message.body


def test_mail_config_reports_missing_settings(monkeypatch):
    monkeypatch.delenv("MAIL_USERNAME", raising=False)

    with pytest.raises(
        RuntimeError,
        match="Email setting MAIL_USERNAME is required to send email",
    ):
        email._mail_config()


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
