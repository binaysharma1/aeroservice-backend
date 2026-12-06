import hashlib
import hmac
import os
import secrets
from datetime import UTC, datetime, timedelta

OTP_TTL_MINUTES = 10
MAX_OTP_ATTEMPTS = 5
OTP_PEPPER = os.getenv("OTP_PEPPER")


def generate_otp_code(length: int = 6) -> str:
    """Generate a zero-padded numeric OTP using a CSPRNG."""
    upper_bound = 10**length
    return f"{secrets.randbelow(upper_bound):0{length}d}"


def hash_otp_code(code: str, email: str) -> str:
    """Hash an OTP scoped to a normalized email address."""
    pepper = os.getenv("OTP_PEPPER") or OTP_PEPPER
    if not pepper:
        raise RuntimeError("OTP_PEPPER must be configured")

    normalized_email = email.strip().lower()
    message = f"{normalized_email}:{code}".encode()
    return hmac.new(pepper.encode("utf-8"), message, hashlib.sha256).hexdigest()


def verify_otp_code(code: str, email: str, expected_hash: str) -> bool:
    """Compare a candidate OTP against a stored hash in constant time."""
    actual_hash = hash_otp_code(code, email)
    return hmac.compare_digest(actual_hash, expected_hash)


def otp_expiry_time(minutes: int = OTP_TTL_MINUTES) -> datetime:
    """Return the UTC expiration timestamp for a newly issued OTP."""
    return datetime.now(UTC) + timedelta(minutes=minutes)


def is_otp_expired(expires_at: datetime) -> bool:
    """Check whether an OTP timestamp has passed."""
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    return datetime.now(UTC) >= expires_at
