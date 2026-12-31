"""TOTP-based MFA enrollment/verification.

The TOTP secret must be recoverable to verify future codes, so it is stored
XOR-encrypted with a keystream derived from the backend JWT_SECRET (which
never leaves the server) and base64-encoded with an ``enc:v1:`` prefix in
the `secret_hash` column. Rows written by an earlier version of this module
stored a one-way hash and cannot be verified — those users must re-enroll.
"""
import base64
import hashlib
import hmac
import logging
import os
import time
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .models import MfaSecret, User
from .security import SECRET

log = logging.getLogger("interniq.mfa")

try:
    import pyotp  # type: ignore
    _PYOTP_AVAILABLE = True
except Exception:  # pragma: no cover - stdlib fallback below
    pyotp = None  # type: ignore
    _PYOTP_AVAILABLE = False


def _b32encode(data: bytes) -> str:
    return base64.b32encode(data).decode().rstrip("=")


def _b32decode(data: str) -> bytes:
    return base64.b32decode(data + "=" * (-len(data) % 8))


def _keystream(length: int) -> bytes:
    out = b""
    counter = 0
    while len(out) < length:
        out += hashlib.sha256(SECRET + b":mfa:" + str(counter).encode()).digest()
        counter += 1
    return out[:length]


def _encrypt_secret(secret: str) -> str:
    raw = secret.encode()
    cipher = bytes(b ^ k for b, k in zip(raw, _keystream(len(raw))))
    return "enc:v1:" + base64.urlsafe_b64encode(cipher).decode()


def _decrypt_secret(stored: str) -> str:
    if not stored.startswith("enc:v1:"):
        raise HTTPException(409, "MFA secret was stored insecurely by an older version; please re-enroll")
    cipher = base64.urlsafe_b64decode(stored[len("enc:v1:"):])
    raw = bytes(b ^ k for b, k in zip(cipher, _keystream(len(cipher))))
    return raw.decode()


def _generate_secret() -> str:
    return _b32encode(os.urandom(20))


def _totp_at(secret: str, counter: int) -> str:
    key = _b32decode(secret)
    digest = hmac.new(key, counter.to_bytes(8, "big"), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code = (int.from_bytes(digest[offset:offset + 4], "big") & 0x7FFFFFFF) % 1_000_000
    return f"{code:06d}"


def _totp_now(secret: str) -> str:
    return _totp_at(secret, int(time.time()) // 30)


def _verify_totp(secret: str, code: str, window: int = 1) -> bool:
    code = (code or "").strip()
    if _PYOTP_AVAILABLE:
        return pyotp.TOTP(secret).verify(code, valid_window=window)
    counter = int(time.time()) // 30
    return any(_totp_at(secret, counter + offset) == code
               for offset in range(-window, window + 1))


def generate_recovery_codes(count: int = 8) -> list[str]:
    # Returned once at enrollment. Persisting verifiable recovery-code hashes
    # needs a dedicated column; until then codes are shown once only.
    return [base64.urlsafe_b64encode(os.urandom(6)).decode().rstrip("=") for _ in range(count)]


def mfa_provisioning_uri(user_email: str, secret: str) -> str:
    from urllib.parse import quote
    return f"otpauth://totp/InternIQ%20BD:{quote(user_email)}?secret={secret}&issuer=InternIQ%20BD"


def enroll_mfa(user: User, db: Session) -> dict:
    """Generate a TOTP secret (stored encrypted) and return URI + recovery codes."""
    if user.mfa_secret and user.mfa_secret.enabled:
        raise HTTPException(409, "MFA already enabled")
    secret = _generate_secret()
    codes = generate_recovery_codes()
    if user.mfa_secret:
        user.mfa_secret.secret_hash = _encrypt_secret(secret)
        user.mfa_secret.enabled = False
        user.mfa_secret.enrolled_at = None
    else:
        db.add(MfaSecret(user_id=user.id, secret_hash=_encrypt_secret(secret), enabled=False))
    db.commit()
    return {
        "provisioning_uri": mfa_provisioning_uri(user.email, secret),
        "secret": secret,  # enrollment-time only; never returned again
        "recovery_codes": codes,
    }


def verify_mfa_code(user: User, code: str, db: Session) -> bool:
    """Verify a TOTP code against the enrolled secret. Raises 401 when invalid."""
    if not user.mfa_secret or not user.mfa_secret.secret_hash:
        raise HTTPException(409, "MFA not enrolled")
    secret = _decrypt_secret(user.mfa_secret.secret_hash)
    if not _verify_totp(secret, code):
        raise HTTPException(401, "Invalid MFA code")
    return True


def enable_mfa(user: User, db: Session) -> None:
    if not user.mfa_secret:
        raise HTTPException(409, "MFA not enrolled")
    user.mfa_secret.enabled = True
    user.mfa_secret.enrolled_at = datetime.now(timezone.utc)
    db.commit()


def disable_mfa(user: User, db: Session) -> None:
    if not user.mfa_secret:
        raise HTTPException(409, "MFA not enrolled")
    user.mfa_secret.enabled = False
    # Clearing the stored hash when MFA is disabled; this is not a credential.
    user.mfa_secret.secret_hash = ""  # nosec B105
    user.mfa_secret.enrolled_at = None
    db.commit()


def is_mfa_required_for_action(action: str) -> bool:
    """Actions that require MFA for admins (enforcement wiring is tracked in docs)."""
    return action in {
        "subscription.manually_assigned",
        "company.archived",
        "company.created",
        "internship.status_changed",
        "source.synced",
        "users.status_changed",
    }
