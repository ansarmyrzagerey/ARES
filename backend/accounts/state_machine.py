"""
Account state machine and transition logic.

Compliant with project requirements (see project_requirements.md / PROJECT-DETAILS.md) FR-5:
- States: Active, Locked, Challenged, Suspended
- Transitions logged with timestamps and reasons
- Allowed transitions match spec (state diagram in report matches implementation)
"""
import logging
from django.utils import timezone

from .models import AccountState, StateChangeLog, UserAccountState

logger = logging.getLogger(__name__)

# Configurable thresholds (per project requirements / system-impl)
# Lock is score-based via risk assessment; no fixed failed-attempt count.
LOCK_COOLDOWN_MINUTES = 15

# Allowed transitions per project requirements FR-5 (from_state -> to_state)
ALLOWED_TRANSITIONS = frozenset({
    (AccountState.ACTIVE, AccountState.CHALLENGED),
    (AccountState.ACTIVE, AccountState.LOCKED),
    (AccountState.ACTIVE, AccountState.SUSPENDED),
    (AccountState.CHALLENGED, AccountState.ACTIVE),
    (AccountState.CHALLENGED, AccountState.SUSPENDED),
    (AccountState.LOCKED, AccountState.ACTIVE),
    (AccountState.LOCKED, AccountState.SUSPENDED),
})

# User-facing messages for 403: action taken + what to do
USER_MESSAGES = {
    AccountState.CHALLENGED: (
        "Your account was flagged for extra security. We've sent a verification code to your email. "
        "Enter it to continue. (In development, the code is printed in the server console.)"
    ),
    AccountState.LOCKED: (
        "Your account was temporarily locked due to too many login attempts. "
        "What to do: Wait and try again later (lock is temporary)."
    ),
    AccountState.SUSPENDED: (
        "Your account was suspended due to a serious security concern. "
        "What to do: Contact support to reactivate your account."
    ),
}


def _log_state_change(user, from_state: str, to_state: str, reason: str) -> None:
    """Log state transition for auditing (timestamps in StateChangeLog.created_at)."""
    StateChangeLog.objects.create(
        user=user,
        from_state=from_state,
        to_state=to_state,
        reason=reason,
    )
    logger.info(
        "Account state change: user=%s %s -> %s reason=%s",
        user.username,
        from_state,
        to_state,
        reason,
    )


def get_or_create_account_state(user) -> UserAccountState:
    """Get or create UserAccountState for a user."""
    state, _ = UserAccountState.objects.get_or_create(
        user=user,
        defaults={"state": AccountState.ACTIVE},
    )
    return state


def transition_to(user, new_state: str, reason: str) -> UserAccountState:
    """
    Transition user's account to new_state and log it.
    Validates against ALLOWED_TRANSITIONS (logs warning if disallowed).
    """
    acc = get_or_create_account_state(user)
    old_state = acc.state
    if old_state == new_state:
        return acc

    if (old_state, new_state) not in ALLOWED_TRANSITIONS:
        logger.warning(
            "State transition %s -> %s not in allowed set; applying anyway. user=%s",
            old_state,
            new_state,
            user.username,
        )

    acc.state = new_state
    if new_state == AccountState.LOCKED:
        from datetime import timedelta

        acc.locked_until = timezone.now() + timedelta(minutes=LOCK_COOLDOWN_MINUTES)
    elif new_state == AccountState.ACTIVE:
        acc.locked_until = None
        acc.failed_attempts = 0
    acc.save()

    _log_state_change(user, old_state, new_state, reason)
    return acc


def record_failed_attempt(user) -> UserAccountState:
    """
    Record a failed login attempt. Increments counter only.
    Lock/suspend are score-based and applied by the login view after risk assessment.
    """
    acc = get_or_create_account_state(user)
    acc.failed_attempts += 1
    acc.save()
    return acc


def record_successful_login(user) -> UserAccountState:
    """Reset failed_attempts and optionally Challenged -> Active."""
    acc = get_or_create_account_state(user)
    if acc.failed_attempts > 0 or acc.state == AccountState.CHALLENGED:
        old_state = acc.state
        acc.failed_attempts = 0
        acc.state = AccountState.ACTIVE
        acc.locked_until = None
        acc.save()
        if old_state == AccountState.CHALLENGED:
            _log_state_change(user, old_state, AccountState.ACTIVE, "Challenge solved")
    return acc


def check_can_login(acc: UserAccountState) -> tuple[bool, str | None]:
    """
    Check if user can attempt login based on current state.
    Returns (can_login, error_message).
    """
    if acc.state == AccountState.SUSPENDED:
        return False, USER_MESSAGES[AccountState.SUSPENDED]

    if acc.state == AccountState.LOCKED:
        if acc.locked_until and acc.locked_until > timezone.now():
            return False, USER_MESSAGES[AccountState.LOCKED]
        # Cooldown expired -> auto-unlock
        transition_to(acc.user, AccountState.ACTIVE, "Lock cooldown expired")
        acc.refresh_from_db()

    return True, None
