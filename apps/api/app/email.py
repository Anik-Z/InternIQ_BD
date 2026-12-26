"""Email identity flows (verification / password reset) and SMTP sending."""
import hashlib
import logging
import os
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .matching import ensure_utc
from .models import EmailVerification, PasswordReset, User
from .security import hash_password

log = logging.getLogger("interniq.email")

SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "25") or "25")
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASS = os.getenv("SMTP_PASS", "")
FROM_EMAIL = os.getenv("FROM_EMAIL", "noreply@interniq.bd")
FROM_NAME = os.getenv("FROM_NAME", "InternIQ BD")
APP_ENV = os.getenv("APP_ENV", "development").lower()
BASE_URL = os.getenv("BASE_URL", "http://localhost:3000")
REQUIRE_EMAIL_VERIFY = os.getenv("REQUIRE_EMAIL_VERIFY", "false").lower() == "true"

TOKEN_MINUTES_VERIFY = int(os.getenv("EMAIL_VERIFY_TOKEN_MINUTES", "60"))
TOKEN_MINUTES_RESET = int(os.getenv("PASSWORD_RESET_TOKEN_MINUTES", "60"))


def delivery_mode() -> str:
    """`smtp` when a real host is configured, else `dev_log` (logged, not sent)."""
    return "smtp" if SMTP_HOST and SMTP_HOST != "localhost" else "dev_log"


def send_email(to: str, subject: str, body: str) -> bool:
    """Send via SMTP. In dev/no-SMTP mode, log the message and report success."""
    if delivery_mode() == "dev_log":
        log.info("Dev-mode email (not sent): to=%s subject=%s\n%s", to, subject, body)
        return True
    try:
        import smtplib
        from email.message import EmailMessage
        from email.utils import formataddr

        msg = EmailMessage()
        msg["From"] = formataddr((FROM_NAME, FROM_EMAIL))
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(body)
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as smtp:
            if SMTP_USER and SMTP_PASS:
                smtp.starttls()
                smtp.login(SMTP_USER, SMTP_PASS)
            smtp.send_message(msg)
        return True
    except Exception as exc:
        log.exception("Failed to send email to %s: %s", to, exc)
        return False


_send_email = send_email


def _make_token() -> str:
    import base64
    return base64.urlsafe_b64encode(os.urandom(32)).decode().rstrip("=")


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _expires(minutes: int) -> datetime:
    return _now() + timedelta(minutes=minutes)


def _invalidate(db: Session, model, user_id: str) -> None:
    db.execute(
        update(model)
        .where(model.user_id == user_id, model.used_at.is_(None))
        .values(used_at=_now())
    )


def _consume(db: Session, model, token: str, label: str):
    row = db.scalar(select(model).where(
        model.token_hash == _hash_token(token),
        model.used_at.is_(None),
    ))
    if not row:
        raise HTTPException(400, f"Invalid or expired {label} token")
    if ensure_utc(row.expires_at) <= _now():
        raise HTTPException(400, f"{label.capitalize()} token has expired")
    user = db.get(User, row.user_id)
    if not user:
        raise HTTPException(404, "User not found")
    row.used_at = _now()
    return row, user


def send_verification_email(user: User, db: Session) -> str:
    """Create + send a verification token. Returns raw token in development only."""
    if user.is_verified:
        raise HTTPException(409, "Email already verified")
    _invalidate(db, EmailVerification, user.id)
    token = _make_token()
    db.add(EmailVerification(
        user_id=user.id, token_hash=_hash_token(token), expires_at=_expires(TOKEN_MINUTES_VERIFY),
    ))
    db.commit()
    body = (
        f"Hello {user.full_name},\n\n"
        f"Use this verification code to confirm your email: {token}\n"
        f"It expires in {TOKEN_MINUTES_VERIFY} minutes.\n\n"
        f"If you did not request this, ignore this email.\n"
    )
    send_email(user.email, "Verify your InternIQ BD email address", body)
    return token if APP_ENV == "development" else ""


def verify_email_token(token: str, db: Session) -> User:
    _row, user = _consume(db, EmailVerification, token, "verification")
    user.is_verified = True
    db.commit()
    return user


def resend_verification(email: str, db: Session) -> bool:
    """Resend if needed. Always returns True to avoid account enumeration."""
    user = db.scalar(select(User).where(User.email == email.lower().strip()))
    if user and not user.is_verified:
        try:
            send_verification_email(user, db)
        except HTTPException:
            pass
    return True


def send_password_reset(user: User, db: Session) -> str:
    """Create + send a reset token. Returns raw token in development only."""
    _invalidate(db, PasswordReset, user.id)
    token = _make_token()
    db.add(PasswordReset(
        user_id=user.id, token_hash=_hash_token(token), expires_at=_expires(TOKEN_MINUTES_RESET),
    ))
    db.commit()
    body = (
        f"Hello {user.full_name},\n\n"
        f"Use this code to reset your password: {token}\n"
        f"It expires in {TOKEN_MINUTES_RESET} minutes.\n\n"
        f"If you did not request this, ignore this email.\n"
    )
    send_email(user.email, "Reset your InternIQ BD password", body)
    return token if APP_ENV == "development" else ""


def reset_password(token: str, password: str, db: Session) -> User:
    _row, user = _consume(db, PasswordReset, token, "password reset")
    user.password_hash = hash_password(password)
    db.commit()
    return user
