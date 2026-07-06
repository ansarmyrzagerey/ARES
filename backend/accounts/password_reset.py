"""
Password reset code handling for the forgot-password flow.
- Codes are stored in DB with validity (expires_at) and usage (used_at).
- Mock send = log email/code to backend console only; no real email is sent.
"""
import logging
import random
from datetime import timedelta

from django.utils import timezone

from .models import PasswordResetCode

logger = logging.getLogger(__name__)

PASSWORD_RESET_CODE_TTL_SECONDS = 900


def create_and_send_password_reset_code(user) -> str:
    """
    Create a password reset code, store it in DB, and mock-send (log to console).
    Returns the code.
    """
    code = "".join(str(random.randint(0, 9)) for _ in range(6))
    expires_at = timezone.now() + timedelta(seconds=PASSWORD_RESET_CODE_TTL_SECONDS)
    PasswordResetCode.objects.create(
        user=user,
        code=code,
        expires_at=expires_at,
    )
    email = getattr(user, "email", None) or getattr(user, "username", "")
    logger.info(
        "Mock password reset email sent to %s. Reset code: %s (valid for %s seconds, expires %s)",
        email,
        code,
        PASSWORD_RESET_CODE_TTL_SECONDS,
        expires_at.isoformat(),
    )
    print(
        f"\n[MOCK PASSWORD RESET EMAIL] To: {email} | Code: {code} | Valid for {PASSWORD_RESET_CODE_TTL_SECONDS}s\n",
        flush=True,
    )
    return code


def verify_password_reset_code(user, code: str) -> tuple[bool, str]:
    """
    Verify a password reset code for a user. Returns (success, error_message).
    On success: marks code as used.
    """
    code = (code or "").strip()
    if not code:
        return False, "Please enter the password reset code."

    now = timezone.now()
    record = (
        PasswordResetCode.objects.filter(
            user=user,
            code=code,
            used_at__isnull=True,
            expires_at__gt=now,
        )
        .order_by("-created_at")
        .first()
    )
    if not record:
        expired = (
            PasswordResetCode.objects.filter(user=user, code=code)
            .exclude(expires_at__gt=now)
            .exists()
        )
        if expired:
            return False, "Password reset code has expired. Request a new one from the forgot password page."
        return False, "Invalid or expired password reset code."

    record.used_at = now
    record.save(update_fields=["used_at"])
    return True, ""

