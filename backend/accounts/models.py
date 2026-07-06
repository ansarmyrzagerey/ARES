from django.conf import settings
from django.db import models
from django.utils import timezone


class UserRole(models.TextChoices):
    USER = "user", "User"
    ADMIN = "admin", "Admin"


class UserProfile(models.Model):
    """
    Application-level account type (not Django's is_staff/is_superuser).
    Used for role-based dashboards (e.g. admin sees list of all users).
    """
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    role = models.CharField(
        max_length=20,
        choices=UserRole.choices,
        default=UserRole.USER,
        db_index=True,
    )

    class Meta:
        db_table = "accounts_userprofile"
        verbose_name = "User profile"
        verbose_name_plural = "User profiles"

    def __str__(self):
        return f"{self.user.username} ({self.role})"


class AccountState(models.TextChoices):
    ACTIVE = "active", "Active"
    LOCKED = "locked", "Locked"
    CHALLENGED = "challenged", "Challenged"
    SUSPENDED = "suspended", "Suspended"


class UserAccountState(models.Model):
    """
    Tracks account state for auth state machine.
    States: Active, Locked, Challenged, Suspended.
    """
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="account_state",
    )
    state = models.CharField(
        max_length=20,
        choices=AccountState.choices,
        default=AccountState.ACTIVE,
        db_index=True,
    )
    failed_attempts = models.PositiveIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "accounts_useraccountstate"
        verbose_name = "User account state"
        verbose_name_plural = "User account states"

    def __str__(self):
        return f"{self.user.username} ({self.state})"


class UserKnownIP(models.Model):
    """IP addresses from which the user has successfully logged in. Used for 'new IP' risk factor."""
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="known_ips",
    )
    ip_address = models.GenericIPAddressField()
    first_seen = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "accounts_userknownip"
        verbose_name = "User known IP"
        verbose_name_plural = "User known IPs"
        unique_together = [("user", "ip_address")]

    def __str__(self):
        return f"{self.user.username} @ {self.ip_address}"


class ChallengeVerificationCode(models.Model):
    """Stored verification codes for CHALLENGED users. Mock send = log only; codes stored here for verification."""
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="challenge_codes",
    )
    code = models.CharField(max_length=10)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "accounts_challengeverificationcode"
        verbose_name = "Challenge verification code"
        verbose_name_plural = "Challenge verification codes"
        ordering = ["-created_at"]


class PasswordResetCode(models.Model):
    """Stored password reset codes for self-service forgot-password flow."""
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="password_reset_codes",
    )
    code = models.CharField(max_length=10)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "accounts_passwordresetcode"
        verbose_name = "Password reset code"
        verbose_name_plural = "Password reset codes"
        ordering = ["-created_at"]


class RiskAssessmentLog(models.Model):
    """Audit log for risk assessments (score, factors, decision). LLM request/response when used."""
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="risk_assessments",
    )
    score = models.PositiveIntegerField()
    factors_json = models.JSONField(default=dict)  # e.g. {"new_ip": true, "failed_attempts": 3}
    decision = models.CharField(max_length=20)  # ALLOW, CHALLENGE, LOCK, SUSPEND
    reason = models.CharField(max_length=255, blank=True)
    llm_used = models.BooleanField(default=False)
    llm_request_json = models.JSONField(null=True, blank=True)  # prompt/context sent to LLM
    llm_response_json = models.JSONField(null=True, blank=True)  # raw LLM response
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "accounts_riskassessmentlog"
        verbose_name = "Risk assessment log"
        verbose_name_plural = "Risk assessment logs"
        ordering = ["-created_at"]


class StateChangeLog(models.Model):
    """Audit log for account state transitions."""
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="state_changes",
    )
    from_state = models.CharField(max_length=20, choices=AccountState.choices, blank=True)
    to_state = models.CharField(max_length=20, choices=AccountState.choices)
    reason = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "accounts_statechangelog"
        verbose_name = "State change log"
        verbose_name_plural = "State change logs"
        ordering = ["-created_at"]


class SocialProvider(models.TextChoices):
    GOOGLE = "google", "Google"
    FACEBOOK = "facebook", "Facebook"


class UserSocialAccount(models.Model):
    """
    Records which social providers are linked to a user account.
    A single user can be linked with multiple providers (e.g. Google + Facebook).
    """
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="social_accounts",
    )
    provider = models.CharField(
        max_length=20,
        choices=SocialProvider.choices,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "accounts_usersocialaccount"
        verbose_name = "User social account"
        verbose_name_plural = "User social accounts"
        unique_together = [("user", "provider")]

    def __str__(self) -> str:
        return f"{self.user.username} via {self.provider}"
