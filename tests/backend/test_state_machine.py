"""
Unit tests for account state machine.

Covers transitions, check_can_login, record_failed_attempt, record_successful_login.
"""
import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from datetime import timedelta

from accounts.models import StateChangeLog, UserAccountState
from accounts.state_machine import (
    AccountState,
    ALLOWED_TRANSITIONS,
    LOCK_COOLDOWN_MINUTES,
    check_can_login,
    get_or_create_account_state,
    record_failed_attempt,
    record_successful_login,
    transition_to,
)

User = get_user_model()


@pytest.fixture
def user(db):
    """Create a test user."""
    return User.objects.create_user(
        username="testuser@example.com",
        email="testuser@example.com",
        password="testpass123",
    )


class TestGetOrCreateAccountState:
    def test_creates_active_by_default(self, user):
        acc = get_or_create_account_state(user)
        assert acc.state == AccountState.ACTIVE
        assert acc.failed_attempts == 0
        assert acc.locked_until is None

    def test_returns_existing(self, user):
        acc1 = get_or_create_account_state(user)
        acc2 = get_or_create_account_state(user)
        assert acc1.id == acc2.id


class TestTransitionTo:
    def test_locked_sets_locked_until(self, user):
        acc = get_or_create_account_state(user)
        transition_to(user, AccountState.LOCKED, "Test lock")
        acc.refresh_from_db()
        assert acc.state == AccountState.LOCKED
        assert acc.locked_until is not None
        assert acc.locked_until > timezone.now()

    def test_active_clears_locked_until(self, user):
        acc = get_or_create_account_state(user)
        acc.state = AccountState.LOCKED
        acc.locked_until = timezone.now() + timedelta(minutes=15)
        acc.failed_attempts = 5
        acc.save()
        transition_to(user, AccountState.ACTIVE, "Unlocked")
        acc.refresh_from_db()
        assert acc.state == AccountState.ACTIVE
        assert acc.locked_until is None
        assert acc.failed_attempts == 0

    def test_same_state_noop(self, user):
        acc = get_or_create_account_state(user)
        acc.failed_attempts = 2
        acc.save()
        transition_to(user, AccountState.ACTIVE, "No-op")
        acc.refresh_from_db()
        assert acc.failed_attempts == 2  # unchanged


class TestRecordFailedAttempt:
    def test_increments_count(self, user):
        acc = get_or_create_account_state(user)
        record_failed_attempt(user)
        acc.refresh_from_db()
        assert acc.failed_attempts == 1
        record_failed_attempt(user)
        acc.refresh_from_db()
        assert acc.failed_attempts == 2

    def test_does_not_auto_lock_by_count(self, user):
        """Lock is score-based in the login view; record_failed_attempt only increments count."""
        acc = get_or_create_account_state(user)
        for _ in range(10):
            record_failed_attempt(user)
        acc.refresh_from_db()
        assert acc.failed_attempts == 10
        assert acc.state == AccountState.ACTIVE
        assert acc.locked_until is None


class TestCheckCanLogin:
    def test_active_can_login(self, user):
        acc = get_or_create_account_state(user)
        can, msg = check_can_login(acc)
        assert can is True
        assert msg is None

    def test_suspended_cannot_login(self, user):
        acc = get_or_create_account_state(user)
        acc.state = AccountState.SUSPENDED
        acc.save()
        can, msg = check_can_login(acc)
        assert can is False
        assert "suspended" in msg.lower()

    def test_locked_before_expiry_cannot_login(self, user):
        acc = get_or_create_account_state(user)
        acc.state = AccountState.LOCKED
        acc.locked_until = timezone.now() + timedelta(minutes=10)
        acc.save()
        can, msg = check_can_login(acc)
        assert can is False
        assert "locked" in msg.lower() or "wait" in msg.lower()

    def test_locked_after_expiry_auto_unlocks(self, user):
        acc = get_or_create_account_state(user)
        acc.state = AccountState.LOCKED
        acc.locked_until = timezone.now() - timedelta(seconds=1)
        acc.save()
        can, msg = check_can_login(acc)
        assert can is True
        assert msg is None
        acc.refresh_from_db()
        assert acc.state == AccountState.ACTIVE


class TestRecordSuccessfulLogin:
    def test_resets_failed_attempts(self, user):
        acc = get_or_create_account_state(user)
        acc.failed_attempts = 3
        acc.save()
        record_successful_login(user)
        acc.refresh_from_db()
        assert acc.failed_attempts == 0
        assert acc.state == AccountState.ACTIVE

    def test_challenged_to_active(self, user):
        acc = get_or_create_account_state(user)
        acc.state = AccountState.CHALLENGED
        acc.save()
        record_successful_login(user)
        acc.refresh_from_db()
        assert acc.state == AccountState.ACTIVE
        assert acc.failed_attempts == 0


class TestStateChangeLogging:
    """Audit trail: state transitions are logged."""

    def test_transition_creates_log_entry(self, user):
        get_or_create_account_state(user)
        transition_to(user, AccountState.LOCKED, "Test lock")
        logs = StateChangeLog.objects.filter(user=user).order_by("-created_at")
        assert logs.count() >= 1
        latest = logs.first()
        assert latest.from_state == AccountState.ACTIVE
        assert latest.to_state == AccountState.LOCKED
        assert "lock" in latest.reason.lower() or "test" in latest.reason.lower()
