from datetime import UTC, datetime

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


class EmailOTP(SQLModel, table=True):
    __tablename__ = "email_otps"
    __table_args__ = (UniqueConstraint("email", "purpose"),)

    id: int | None = Field(default=None, primary_key=True)
    email: str = Field(index=True, max_length=320)
    purpose: str = Field(index=True, max_length=16)
    code_hash: str
    pending_password_hash: str | None = None
    attempts: int = Field(default=0)
    expires_at: datetime
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
