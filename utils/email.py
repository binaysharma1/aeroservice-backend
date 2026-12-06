import os
from datetime import UTC, datetime
from html import escape

from dotenv import load_dotenv
from fastapi_mail import ConnectionConfig, FastMail, MessageSchema, MessageType
from pydantic import EmailStr, SecretStr

load_dotenv()


def _required_setting(name: str) -> str:
    value = os.getenv(name)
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
    message = MessageSchema(
        subject=subject,
        recipients=[recipient],
        body=body,
        subtype=MessageType.html,
    )
    await FastMail(_mail_config()).send_message(message)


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
