"""
Challenge verification for CHALLENGED state.
- Codes are stored in DB with validity (expires_at) and usage (used_at).
- Mock send = log email/code to backend console only; no real email is sent.
"""
import logging
import random
from datetime import timedelta

from django.utils import timezone

from .models import ChallengeVerificationCode

logger = logging.getLogger(__name__)

CHALLENGE_CODE_TTL_SECONDS = 600


def create_and_send_verification_code(user) -> str:
    """
    Create a verification code, store it in DB, and mock-send (log to console).
    Returns the code.
    """
    code = "".join(str(random.randint(0, 9)) for _ in range(6))
    expires_at = timezone.now() + timedelta(seconds=CHALLENGE_CODE_TTL_SECONDS)
    ChallengeVerificationCode.objects.create(
        user=user,
        code=code,
        expires_at=expires_at,
    )
    email = getattr(user, "email", None) or getattr(user, "username", "")
    logger.info(
        "Mock verification email sent to %s. Verification code: %s (valid for %s seconds, expires %s)",
        email,
        code,
        CHALLENGE_CODE_TTL_SECONDS,
        expires_at.isoformat(),
    )
    # Always print to stdout so the code appears in the runserver console
    print(
        f"\n[MOCK VERIFICATION EMAIL] To: {email} | Code: {code} | Valid for {CHALLENGE_CODE_TTL_SECONDS}s\n",
        flush=True,
    )
    return code


def verify_code(user, code: str) -> tuple[bool, str]:
    """
    Verify a code for a CHALLENGED user. Returns (success, error_message).
    On success: marks code as used.
    """
    code = (code or "").strip()
    if not code:
        return False, "Please enter the verification code."

    now = timezone.now()
    record = (
        ChallengeVerificationCode.objects.filter(
            user=user,
            code=code,
            used_at__isnull=True,
            expires_at__gt=now,
        )
        .order_by("-created_at")
        .first()
    )
    if not record:
        # Check if expired vs wrong code for better error
        expired = (
            ChallengeVerificationCode.objects.filter(user=user, code=code)
            .exclude(expires_at__gt=now)
            .exists()
        )
        if expired:
            return False, "Verification code has expired. Request a new one by trying to log in again."
        return False, "Invalid or expired verification code."

    record.used_at = now
    record.save(update_fields=["used_at"])
    return True, ""

