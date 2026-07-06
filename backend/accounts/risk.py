"""
Deterministic risk scoring for login attempts.

Factors (per FR-3):
- New IP: login from an IP the user has never successfully logged in from
- Failed attempts: number of consecutive failed login attempts (or similar threshold)

Formula: score = (new_ip_score if new_ip else 0) + (failed_attempts * failed_attempt_weight)
Threshold: when score >= RISK_THRESHOLD, trigger fraud analysis.
"""
import logging
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from .models import RiskAssessmentLog, UserKnownIP

logger = logging.getLogger(__name__)

# Scoring parameters (deterministic, documented)
NEW_IP_SCORE = 35
FAILED_ATTEMPT_WEIGHT = 10

# When login comes from OAuth, we overweight context because we do not see
# provider-side password failures and rely more heavily on behavior.
NEW_IP_SCORE_OAUTH = 60
# Per recent OAuth login in the last few minutes. With this weight:
#   - A small number of recent logins keeps the score below 40 (ALLOW).
#   - Several recent logins in a short window pushes the score into the 40-64 range (CHALLENGE).
#   - Many recent logins in a short window pushes the score above the lock threshold.

RISK_THRESHOLD = 40  # Score >= this triggers fraud analysis
RECENT_OAUTH_LOGIN_WEIGHT = 16


def _get_client_ip(request) -> str:
    """Extract client IP from request. Handles X-Forwarded-For behind proxies."""
    xff = request.META.get("HTTP_X_FORWARDED_FOR")
    if xff:
        return xff.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "127.0.0.1")


def is_new_ip(user, ip: str) -> bool:
    """True if this IP has never been used for a successful login by this user."""
    return not UserKnownIP.objects.filter(user=user, ip_address=ip).exists()


def add_known_ip(user, ip: str) -> None:
    """Record that this user successfully logged in from this IP."""
    UserKnownIP.objects.get_or_create(user=user, ip_address=ip)


def _recent_oauth_login_count(user, minutes: int = 5) -> int:
    """
    Count recent OAuth-related risk assessments in the last N minutes.
    We tag oauth=True in factors_json so this stays deterministic and auditable.
    """
    cutoff = timezone.now() - timedelta(minutes=minutes)
    return RiskAssessmentLog.objects.filter(
        user=user,
        created_at__gt=cutoff,
        factors_json__oauth=True,  # type: ignore[arg-type]
    ).count()


def compute_risk_score(user, ip: str, failed_attempts: int, *, is_oauth: bool = False) -> tuple[int, dict]:
    """
    Compute deterministic risk score for a login attempt.

    Returns (score, factors_dict) for logging.
    Formula (password logins):
        score = (35 if new_ip else 0) + (failed_attempts * 10)
    For OAuth logins we overweight new_ip and add a term for many
    recent OAuth logins in a short window.
    """
    new_ip = is_new_ip(user, ip)
    factors = {
        "new_ip": new_ip,
        "failed_attempts": failed_attempts,
        "oauth": is_oauth,
    }

    if is_oauth:
        recent_oauth_logins = _recent_oauth_login_count(user)
        factors["recent_oauth_logins"] = recent_oauth_logins
        score = (NEW_IP_SCORE_OAUTH if new_ip else 0) + (
            min(recent_oauth_logins, 5) * RECENT_OAUTH_LOGIN_WEIGHT
        )
    else:
        score = (NEW_IP_SCORE if new_ip else 0) + (failed_attempts * FAILED_ATTEMPT_WEIGHT)
    return min(score, 100), factors  # Cap at 100


def assess_and_log(request, user, failed_attempts: int, *, is_oauth: bool = False) -> tuple[int, dict]:
    """
    Compute risk score and log the assessment. Returns (score, factors).
    """
    ip = _get_client_ip(request)
    score, factors = compute_risk_score(user, ip, failed_attempts, is_oauth=is_oauth)
    # Persist every assessment so recent OAuth activity can be counted deterministically.
    # Final fraud decisions (ALLOW/CHALLENGE/LOCK/SUSPEND) are logged separately in
    # fraud_analysis._log_fraud_decision; here we record a lightweight "ASSESS" entry.
    try:
        RiskAssessmentLog.objects.create(
            user=user,
            score=score,
            factors_json=factors,
            decision="ASSESS",
            reason="pre-fraud assessment",
            llm_used=False,
        )
    except Exception:
        # Logging must never break auth flow; fall back to console only.
        logger.exception("Failed to persist RiskAssessmentLog entry for user %s", user.username)

    # Also log to console so it appears in dev output.
    logger.warning(
        "Risk assessment: user=%s ip=%s score=%d factors=%s",
        user.username,
        ip,
        score,
        factors,
    )
    return score, factors


def get_client_ip(request) -> str:
    """Public helper for use in views."""
    return _get_client_ip(request)
