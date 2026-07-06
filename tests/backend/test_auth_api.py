"""
API integration tests for auth endpoints.

Tests login, signup, verify-challenge responses for each state and scenario.
Uses Django test client; mocks fraud analysis when needed.
"""
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.utils import timezone
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework import status

from accounts.models import UserAccountState
from accounts.risk import add_known_ip
from accounts.state_machine import get_or_create_account_state
from accounts.state_machine import AccountState

User = get_user_model()


@pytest.fixture
def api(db):
    return APIClient()


@pytest.fixture
def user(db):
    u = User.objects.create_user(
        username="apitester@example.com",
        email="apitester@example.com",
        password="SecurePass123!",
    )
    get_or_create_account_state(u)
    return u


class TestSignupAPI:
    def test_signup_creates_user_and_returns_201(self, api):
        r = api.post(
            "/auth/signup/",
            {"identifier": "newuser@example.com", "password": "Pass123!", "full_name": "New User"},
            format="json",
        )
        assert r.status_code == status.HTTP_201_CREATED
        assert r.data.get("status") == "ok"
        assert r.data.get("user", {}).get("name")
        assert User.objects.filter(username="newuser@example.com").exists()

    def test_signup_invalid_email_returns_400(self, api):
        r = api.post(
            "/auth/signup/",
            {"identifier": "notanemail", "password": "Pass123!"},
            format="json",
        )
        assert r.status_code == status.HTTP_400_BAD_REQUEST
        assert "error" in r.data

    def test_signup_duplicate_email_returns_400(self, api, user):
        r = api.post(
            "/auth/signup/",
            {"identifier": "apitester@example.com", "password": "Pass123!"},
            format="json",
        )
        assert r.status_code == status.HTTP_400_BAD_REQUEST
        assert "exists" in r.data.get("error", "").lower()


class TestLoginAPI:
    def test_login_success_returns_200(self, api, user):
        r = api.post(
            "/auth/login/",
            {"identifier": "apitester@example.com", "password": "SecurePass123!"},
            format="json",
        )
        assert r.status_code == status.HTTP_200_OK
        assert r.data.get("status") == "ok"
        assert r.data.get("user", {}).get("name")

    def test_login_invalid_password_returns_400(self, api, user):
        r = api.post(
            "/auth/login/",
            {"identifier": "apitester@example.com", "password": "WrongPassword"},
            format="json",
        )
        assert r.status_code == status.HTTP_400_BAD_REQUEST
        assert "error" in r.data

    def test_login_invalid_email_format_returns_400(self, api):
        r = api.post(
            "/auth/login/",
            {"identifier": "notanemail", "password": "Pass123!"},
            format="json",
        )
        assert r.status_code == status.HTTP_400_BAD_REQUEST

    def test_login_locked_returns_403_with_locked_until(self, api, user):
        acc = UserAccountState.objects.get(user=user)
        acc.state = AccountState.LOCKED
        from django.utils import timezone
        from datetime import timedelta
        acc.locked_until = timezone.now() + timedelta(minutes=15)
        acc.save()
        r = api.post(
            "/auth/login/",
            {"identifier": "apitester@example.com", "password": "SecurePass123!"},
            format="json",
        )
        assert r.status_code == status.HTTP_403_FORBIDDEN
        assert r.data.get("account_action") == AccountState.LOCKED
        assert "locked_until" in r.data

    def test_login_suspended_returns_403(self, api, user):
        acc = UserAccountState.objects.get(user=user)
        acc.state = AccountState.SUSPENDED
        acc.save()
        r = api.post(
            "/auth/login/",
            {"identifier": "apitester@example.com", "password": "SecurePass123!"},
            format="json",
        )
        assert r.status_code == status.HTTP_403_FORBIDDEN
        assert r.data.get("account_action") == AccountState.SUSPENDED

    @patch("accounts.views.analyze")
    def test_login_challenged_returns_403_with_identifier(self, mock_analyze, api, user):
        from accounts.fraud_analysis import FraudAnalysisResult
        mock_analyze.return_value = FraudAnalysisResult("CHALLENGE", "Test", [])
        # Risk score = 35 (new IP) + 20 (2 failed) = 55 >= 50; challenge only after correct password
        acc = UserAccountState.objects.get(user=user)
        acc.failed_attempts = 2
        acc.save()
        r = api.post(
            "/auth/login/",
            {"identifier": "apitester@example.com", "password": "SecurePass123!"},
            format="json",
        )
        assert r.status_code == status.HTTP_403_FORBIDDEN
        assert r.data.get("account_action") == AccountState.CHALLENGED
        assert "identifier" in r.data
        assert r.data["identifier"] == "apitester@example.com"

    @patch("accounts.views.analyze")
    def test_login_lock_from_llm_returns_403_with_locked_until(self, mock_analyze, api, user):
        from accounts.fraud_analysis import FraudAnalysisResult
        mock_analyze.return_value = FraudAnalysisResult("LOCK", "Test", [])
        # Risk 35 + 40 = 75 >= 50
        acc = UserAccountState.objects.get(user=user)
        acc.failed_attempts = 4
        acc.save()
        r = api.post(
            "/auth/login/",
            {"identifier": "apitester@example.com", "password": "SecurePass123!"},
            format="json",
        )
        assert r.status_code == status.HTTP_403_FORBIDDEN
        assert r.data.get("account_action") == AccountState.LOCKED
        assert "locked_until" in r.data


class TestVerifyChallengeAPI:
    @pytest.fixture
    def challenged_user(self, user):
        acc = UserAccountState.objects.get(user=user)
        acc.state = AccountState.CHALLENGED
        acc.save()
        return user

    def test_verify_success_returns_200_and_logs_in(self, api, challenged_user):
        from accounts.challenge_verification import ChallengeVerificationCode
        from django.utils import timezone
        from datetime import timedelta
        code = "123456"
        ChallengeVerificationCode.objects.create(
            user=challenged_user,
            code=code,
            expires_at=timezone.now() + timedelta(minutes=10),
        )
        r = api.post(
            "/auth/verify-challenge/",
            {"identifier": "apitester@example.com", "code": code},
            format="json",
        )
        assert r.status_code == status.HTTP_200_OK
        assert r.data.get("status") == "ok"
        assert r.data.get("logged_in") is True

    def test_verify_wrong_code_returns_400(self, api, challenged_user):
        from accounts.challenge_verification import ChallengeVerificationCode
        from django.utils import timezone
        from datetime import timedelta
        ChallengeVerificationCode.objects.create(
            user=challenged_user,
            code="123456",
            expires_at=timezone.now() + timedelta(minutes=10),
        )
        r = api.post(
            "/auth/verify-challenge/",
            {"identifier": "apitester@example.com", "code": "999999"},
            format="json",
        )
        assert r.status_code == status.HTTP_400_BAD_REQUEST
        assert "error" in r.data

    def test_verify_when_not_challenged_returns_400(self, api, user):
        # user is Active, not Challenged
        r = api.post(
            "/auth/verify-challenge/",
            {"identifier": "apitester@example.com", "code": "123456"},
            format="json",
        )
        assert r.status_code == status.HTTP_400_BAD_REQUEST
        assert "not awaiting" in r.data.get("error", "").lower()

    def test_verify_when_locked_returns_400(self, api, challenged_user):
        acc = UserAccountState.objects.get(user=challenged_user)
        acc.state = AccountState.LOCKED
        acc.save()
        r = api.post(
            "/auth/verify-challenge/",
            {"identifier": "apitester@example.com", "code": "123456"},
            format="json",
        )
        assert r.status_code == status.HTTP_400_BAD_REQUEST

    def test_verify_when_suspended_returns_400(self, api, challenged_user):
        acc = UserAccountState.objects.get(user=challenged_user)
        acc.state = AccountState.SUSPENDED
        acc.save()
        r = api.post(
            "/auth/verify-challenge/",
            {"identifier": "apitester@example.com", "code": "123456"},
            format="json",
        )
        assert r.status_code == status.HTTP_400_BAD_REQUEST

    def test_verify_invalid_email_returns_400(self, api, challenged_user):
        r = api.post(
            "/auth/verify-challenge/",
            {"identifier": "notanemail", "code": "123456"},
            format="json",
        )
        assert r.status_code == status.HTTP_400_BAD_REQUEST

    def test_verify_empty_code_returns_400(self, api, challenged_user):
        from accounts.challenge_verification import ChallengeVerificationCode
        from django.utils import timezone
        from datetime import timedelta
        ChallengeVerificationCode.objects.create(
            user=challenged_user,
            code="123456",
            expires_at=timezone.now() + timedelta(minutes=10),
        )
        r = api.post(
            "/auth/verify-challenge/",
            {"identifier": "apitester@example.com", "code": ""},
            format="json",
        )
        assert r.status_code == status.HTTP_400_BAD_REQUEST

    def test_verify_expired_code_returns_400(self, api, challenged_user):
        from accounts.challenge_verification import ChallengeVerificationCode
        from django.utils import timezone
        from datetime import timedelta
        code = "123456"
        ChallengeVerificationCode.objects.create(
            user=challenged_user,
            code=code,
            expires_at=timezone.now() - timedelta(seconds=1),
        )
        r = api.post(
            "/auth/verify-challenge/",
            {"identifier": "apitester@example.com", "code": code},
            format="json",
        )
        assert r.status_code == status.HTTP_400_BAD_REQUEST
        assert "expired" in r.data.get("error", "").lower()


class TestLogoutAPI:
    def test_logout_returns_200(self, api, user):
        api.force_authenticate(user=user)
        r = api.post("/auth/logout/", {}, format="json")
        assert r.status_code == status.HTTP_200_OK
        assert r.data.get("status") == "ok"


class TestLoginEdgeCases:
    def test_login_nonexistent_user_returns_400(self, api):
        """Non-existent user gets same error as wrong password (no user enumeration)."""
        r = api.post(
            "/auth/login/",
            {"identifier": "nosuchuser@example.com", "password": "Anything123!"},
            format="json",
        )
        assert r.status_code == status.HTTP_400_BAD_REQUEST
        assert "invalid" in r.data.get("error", "").lower() or "password" in r.data.get("error", "").lower()

    def test_login_empty_identifier_returns_400(self, api):
        r = api.post(
            "/auth/login/",
            {"identifier": "", "password": "Pass123!"},
            format="json",
        )
        assert r.status_code == status.HTTP_400_BAD_REQUEST

    def test_login_empty_password_returns_400(self, api, user):
        r = api.post(
            "/auth/login/",
            {"identifier": "apitester@example.com", "password": ""},
            format="json",
        )
        assert r.status_code == status.HTTP_400_BAD_REQUEST

    @patch("accounts.views.analyze")
    def test_login_suspended_from_risk_returns_403(self, mock_analyze, api, user):
        from accounts.fraud_analysis import FraudAnalysisResult
        mock_analyze.return_value = FraudAnalysisResult("SUSPEND", "Test", [])
        acc = UserAccountState.objects.get(user=user)
        acc.failed_attempts = 4
        acc.save()
        r = api.post(
            "/auth/login/",
            {"identifier": "apitester@example.com", "password": "SecurePass123!"},
            format="json",
        )
        assert r.status_code == status.HTTP_403_FORBIDDEN
        assert r.data.get("account_action") == AccountState.SUSPENDED

    def test_login_lock_expired_then_success(self, api, user):
        """Lock cooldown expired: check_can_login auto-unlocks, then auth succeeds."""
        acc = UserAccountState.objects.get(user=user)
        acc.state = AccountState.LOCKED
        acc.locked_until = timezone.now() - timedelta(seconds=1)
        acc.save()
        r = api.post(
            "/auth/login/",
            {"identifier": "apitester@example.com", "password": "SecurePass123!"},
            format="json",
        )
        assert r.status_code == status.HTTP_200_OK
        assert r.data.get("status") == "ok"
        acc.refresh_from_db()
        assert acc.state == AccountState.ACTIVE


class TestRuleBasedTriggers:
    """Test that the real rule-based fraud analysis triggers CHALLENGE/LOCK at the correct scores."""

    def test_rule_based_challenge_triggers_at_score_40(self, api, user):
        """Known IP + 4 failed attempts: score=40, rule-based returns CHALLENGE only after correct password."""
        add_known_ip(user, "127.0.0.1")
        acc = get_or_create_account_state(user)
        acc.failed_attempts = 4
        acc.save()

        with patch("accounts.fraud_analysis._llm_analyze", return_value=None):
            r = api.post(
                "/auth/login/",
                {"identifier": "apitester@example.com", "password": "SecurePass123!"},
                format="json",
            )

        assert r.status_code == status.HTTP_403_FORBIDDEN
        assert r.data.get("account_action") == AccountState.CHALLENGED
        assert "identifier" in r.data
        acc.refresh_from_db()
        assert acc.state == AccountState.CHALLENGED

    def test_rule_based_lock_triggers_at_score_75(self, api, user):
        """New IP + 4 failed attempts: score=75, rule-based returns LOCK (no mock)."""
        acc = get_or_create_account_state(user)
        acc.failed_attempts = 4
        acc.save()
        # Do NOT add known IP - so new_ip=True, score = 35 + 40 = 75

        with patch("accounts.fraud_analysis._llm_analyze", return_value=None):
            r = api.post(
                "/auth/login/",
                {"identifier": "apitester@example.com", "password": "wrong"},
                format="json",
            )

        assert r.status_code == status.HTTP_403_FORBIDDEN
        assert r.data.get("account_action") == AccountState.LOCKED
        assert "locked_until" in r.data
        acc.refresh_from_db()
        assert acc.state == AccountState.LOCKED

    def test_rule_based_allow_when_score_below_threshold(self, api, user):
        """Known IP + 2 failed attempts: score=20, no fraud analysis, auth fails with 400."""
        add_known_ip(user, "127.0.0.1")
        acc = get_or_create_account_state(user)
        acc.failed_attempts = 2
        acc.save()

        with patch("accounts.fraud_analysis._llm_analyze", return_value=None):
            r = api.post(
                "/auth/login/",
                {"identifier": "apitester@example.com", "password": "wrong"},
                format="json",
            )

        assert r.status_code == status.HTTP_400_BAD_REQUEST
        assert "invalid" in r.data.get("error", "").lower() or "password" in r.data.get("error", "").lower()
