import logging
import os
from datetime import UTC, datetime
from html import escape
from pathlib import Path

from dotenv import dotenv_values, load_dotenv
from fastapi_mail import ConnectionConfig, FastMail, MessageSchema, MessageType
from pydantic import EmailStr, SecretStr

logger = logging.getLogger(__name__)

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"
MAIL_SETTING_NAMES = ("MAIL_USERNAME", "MAIL_PASSWORD", "MAIL_FROM")


def _load_mail_settings() -> None:
    load_dotenv(dotenv_path=ENV_FILE)
    dotenv_settings = dotenv_values(ENV_FILE)
    for setting_name in MAIL_SETTING_NAMES:
        if not os.getenv(setting_name, "").strip():
            setting_value = dotenv_settings.get(setting_name)
            if setting_value and setting_value.strip():
                os.environ[setting_name] = setting_value


_load_mail_settings()


def _clean_password(value: str) -> str:
    cleaned = value.strip()
    if len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in {"'", '"'}:
        cleaned = cleaned[1:-1]
    return "".join(cleaned.split())


def _required_setting(name: str) -> str:
    value = os.getenv(name)
    value = value.strip() if value else ""
    if name == "MAIL_PASSWORD":
        value = _clean_password(value)
    if not value:
        raise RuntimeError(f"Email setting {name} is required to send email")
    return value


def _mail_config() -> ConnectionConfig:
    return ConnectionConfig(
        MAIL_USERNAME=_required_setting("MAIL_USERNAME"),
        MAIL_PASSWORD=SecretStr(_required_setting("MAIL_PASSWORD")),
        MAIL_FROM=_required_setting("MAIL_FROM"),
        MAIL_PORT=587,
        MAIL_SERVER="smtp.gmail.com",
        MAIL_STARTTLS=True,
        MAIL_SSL_TLS=False,
        USE_CREDENTIALS=True,
    )


async def send_email_async(subject: str, recipient: EmailStr, body: str) -> None:
    try:
        message = MessageSchema(
            subject=subject,
            recipients=[recipient],
            body=body,
            subtype=MessageType.html,
        )
        await FastMail(_mail_config()).send_message(message)
    except Exception as error:
        logger.exception(
            "Email delivery failed (%s): %s",
            type(error).__name__,
            error,
        )
        raise


async def send_otp_email(email: EmailStr, code: str, purpose: str) -> None:
    if purpose == "register":
        subject = "Verify your Flight Service account"
    elif purpose == "reset":
        subject = "Password Reset Code"
    else:
        raise ValueError("OTP purpose must be 'register' or 'reset'")

    body = f"""
    <h3>{subject}</h3>
    <p>Your verification code is: <b>{escape(code)}</b></p>
    <p>This code expires in 10 minutes. Do not share it with anyone.</p>
    """
    await send_email_async(subject, email, body)


async def send_login_alert(email: EmailStr, username: str) -> None:
    login_time = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    body = f"""
    <p>Dear {escape(username)},</p>
    <p>Welcome back. This confirms your login to our Flight Service platform
    on <b>{login_time}</b>.</p>
    <p>If this was not you, please reset your password immediately.</p>
    <p>Regards,<br>Flight Service Team</p>
    """
    await send_email_async("Login Notification - Flight Service", email, body)
