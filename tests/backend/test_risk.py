"""
Unit tests for risk scoring.
"""
import pytest
from django.contrib.auth import get_user_model

from accounts.models import UserKnownIP
from accounts.risk import (
    RISK_THRESHOLD,
    NEW_IP_SCORE,
    FAILED_ATTEMPT_WEIGHT,
    compute_risk_score,
    is_new_ip,
    add_known_ip,
)

User = get_user_model()


@pytest.fixture
def user(db):
    return User.objects.create_user(
        username="riskuser@example.com",
        email="riskuser@example.com",
        password="pass",
    )


class TestRiskScoring:
    def test_new_ip_no_failures_scores_35(self, user):
        score, factors = compute_risk_score(user, "192.168.1.1", 0)
        assert factors["new_ip"] is True
        assert factors["failed_attempts"] == 0
        assert score == NEW_IP_SCORE

    def test_known_ip_no_failures_scores_0(self, user):
        add_known_ip(user, "192.168.1.1")
        score, factors = compute_risk_score(user, "192.168.1.1", 0)
        assert factors["new_ip"] is False
        assert score == 0

    def test_new_ip_with_failures(self, user):
        score, _ = compute_risk_score(user, "192.168.1.1", 2)
        assert score == NEW_IP_SCORE + 2 * FAILED_ATTEMPT_WEIGHT

    def test_score_capped_at_100(self, user):
        score, _ = compute_risk_score(user, "192.168.1.1", 10)
        assert score <= 100


class TestKnownIP:
    def test_is_new_ip_before_login(self, user):
        assert is_new_ip(user, "10.0.0.1") is True

    def test_add_known_ip_then_not_new(self, user):
        add_known_ip(user, "10.0.0.1")
        assert is_new_ip(user, "10.0.0.1") is False

    def test_different_ip_still_new(self, user):
        add_known_ip(user, "10.0.0.1")
        assert is_new_ip(user, "10.0.0.2") is True
