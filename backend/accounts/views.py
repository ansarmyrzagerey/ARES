import os
import secrets
import logging

import requests
from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated

logger = logging.getLogger(__name__)

class SessionAuthenticationNoCSRF(SessionAuthentication):
    """Session auth without CSRF enforcement so API POSTs work with session cookies (csrf_exempt-style)."""

    def enforce_csrf(self, request):
        pass  # Skip CSRF check for API use with session cookie
from rest_framework.response import Response
from rest_framework import status

from .fraud_analysis import analyze
from .challenge_verification import create_and_send_verification_code, verify_code
from .password_reset import create_and_send_password_reset_code, verify_password_reset_code
from .models import (
    UserAccountState,
    UserKnownIP,
    UserProfile,
    UserRole,
    RiskAssessmentLog,
    StateChangeLog,
    UserSocialAccount,
)
from .risk import (
    RISK_THRESHOLD,
    add_known_ip,
    assess_and_log,
    get_client_ip,
)
from .state_machine import (
    AccountState,
    check_can_login,
    get_or_create_account_state,
    record_failed_attempt,
    record_successful_login,
    transition_to,
    USER_MESSAGES,
)
import re

_PHONE_RE = re.compile(r'^\+?[0-9]{7,15}$')


def get_user_role(user):
    """Application-level role (user | admin). Creates profile with role=user if missing."""
    profile, _ = UserProfile.objects.get_or_create(user=user, defaults={"role": UserRole.USER})
    return profile.role


def _parse_identifier(value):
    """
    Parse a login identifier. Accepts:
      - Email: contains '@'  ->  normalized lowercase
      - Phone: 7-15 digits, optional leading '+'  ->  digits-only with leading '+'
    Returns the normalized identifier string, or None if invalid.
    """
    s = (value or "").strip()
    if not s:
        return None
    # Email
    if "@" in s:
        return s.lower()
    # Phone: strip spaces/dashes, keep + prefix
    cleaned = re.sub(r'[\s\-().]+', '', s)
    if _PHONE_RE.match(cleaned):
        # Normalize: ensure leading +
        if not cleaned.startswith('+'):
            cleaned = '+' + cleaned
        return cleaned
    return None


def _apply_risk_and_fraud_actions(
    request,
    user,
    acc,
    *,
    identifier: str | None = None,
    include_identifier: bool = False,
    is_oauth: bool = False,
):
    """
    Shared risk + fraud-analysis interceptor used by both password and OAuth logins.
    Returns a DRF Response when an action (CHALLENGE/LOCK/SUSPEND) should block login,
    otherwise returns None to indicate that login may proceed.
    """
    score, factors = assess_and_log(request, user, acc.failed_attempts, is_oauth=is_oauth)
    if score < RISK_THRESHOLD:
        return None

    result = analyze(user, score, factors)
    decision = (result.decision or "").strip().upper()
    if decision not in ("CHALLENGE", "LOCK", "SUSPEND"):
        return None

    action_state = {
        "CHALLENGE": AccountState.CHALLENGED,
        "LOCK": AccountState.LOCKED,
        "SUSPEND": AccountState.SUSPENDED,
    }[decision]

    transition_to(user, action_state, result.reason)
    if action_state == AccountState.CHALLENGED:
        create_and_send_verification_code(user)

    payload = {
        "error": USER_MESSAGES[action_state],
        "account_action": action_state,
    }
    if include_identifier and identifier:
        payload["identifier"] = identifier
    if action_state == AccountState.LOCKED:
        acc.refresh_from_db()
        if acc.locked_until:
            payload["locked_until"] = acc.locked_until.isoformat()

    return Response(payload, status=status.HTTP_403_FORBIDDEN)


@csrf_exempt
@api_view(["POST"])
def login_view(request):
    data = request.data
    identifier = (data.get("identifier") or "").strip()
    password = data.get("password") or ""

    username = _parse_identifier(identifier)
    if not username:
        return Response({"error": "Enter a valid email or phone number."}, status=status.HTTP_400_BAD_REQUEST)

    # Look up user (for state check, risk assessment, and failed-attempt recording)
    try:
        user_by_email = User.objects.get(username=username)
        acc = get_or_create_account_state(user_by_email)
    except User.DoesNotExist:
        user_by_email = None
        acc = None

    # Check account state before auth (locked, suspended)
    if acc:
        can_login, err_msg = check_can_login(acc)
        if not can_login:
            payload = {"error": err_msg, "account_action": acc.state}
            if acc.state == AccountState.LOCKED and acc.locked_until:
                payload["locked_until"] = acc.locked_until.isoformat()
            return Response(payload, status=status.HTTP_403_FORBIDDEN)

    user = authenticate(request, username=username, password=password)

    if user is None:
        if user_by_email:
            acc = record_failed_attempt(user_by_email)
            acc.refresh_from_db()

            # If brute-force lock triggered (5 failed attempts), return locked response immediately.
            # This ensures the client sees the locked page instead of a generic "invalid credentials".
            if acc.state == AccountState.LOCKED:
                payload = {
                    "error": USER_MESSAGES[AccountState.LOCKED],
                    "account_action": AccountState.LOCKED,
                }
                if acc.locked_until:
                    payload["locked_until"] = acc.locked_until.isoformat()
                return Response(payload, status=status.HTTP_403_FORBIDDEN)

            # Score-based lock/suspend: run risk assessment on failed login.
            # We only invoke fraud analysis when score is high enough that a LOCK/SUSPEND
            # decision is possible; CHALLENGE is ignored for invalid credentials.
            score, factors = assess_and_log(request, user_by_email, acc.failed_attempts)
            if score >= 75:
                result = analyze(user_by_email, score, factors)
                decision = (result.decision or "").strip().upper()
                if decision == "LOCK":
                    acc = transition_to(user_by_email, AccountState.LOCKED, result.reason)
                    acc.refresh_from_db()
                    payload = {
                        "error": USER_MESSAGES[AccountState.LOCKED],
                        "account_action": AccountState.LOCKED,
                    }
                    if acc.locked_until:
                        payload["locked_until"] = acc.locked_until.isoformat()
                    return Response(payload, status=status.HTTP_403_FORBIDDEN)
                if decision == "SUSPEND":
                    transition_to(user_by_email, AccountState.SUSPENDED, result.reason)
                    return Response(
                        {
                            "error": USER_MESSAGES[AccountState.SUSPENDED],
                            "account_action": AccountState.SUSPENDED,
                        },
                        status=status.HTTP_403_FORBIDDEN,
                    )
        return Response({"error": "Invalid email or password."}, status=status.HTTP_400_BAD_REQUEST)

    # Password correct.
    acc = get_or_create_account_state(user)

    # Already challenged: require verification before allowing login; ensure a code exists and return challenge response.
    if acc.state == AccountState.CHALLENGED:
        create_and_send_verification_code(user)
        return Response(
            {
                "error": USER_MESSAGES[AccountState.CHALLENGED],
                "account_action": AccountState.CHALLENGED,
                "identifier": username,
            },
            status=status.HTTP_403_FORBIDDEN,
        )

    # Run risk assessment only now; show verification code only after correct credentials.
    risk_response = _apply_risk_and_fraud_actions(
        request,
        user,
        acc,
        identifier=username,
        include_identifier=True,
    )
    if risk_response is not None:
        return risk_response

    # Success: record IP for future "new IP" detection, reset state
    add_known_ip(user, get_client_ip(request))
    record_successful_login(user)
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    return Response({
        "status": "ok",
        "user": {"name": user.get_full_name() or user.username},
        "role": get_user_role(user),
    }, status=status.HTTP_200_OK)


@csrf_exempt
@api_view(["POST"])
def signup_view(request):
    data = request.data
    full_name = (data.get("full_name") or "").strip() or "User"
    identifier = (data.get("identifier") or "").strip()
    password = data.get("password") or ""

    username = _parse_identifier(identifier)
    if not username:
        return Response({"error": "Enter a valid email or phone number."}, status=status.HTTP_400_BAD_REQUEST)

    if User.objects.filter(username=username).exists():
        return Response({"error": "An account with this identifier already exists."}, status=status.HTTP_400_BAD_REQUEST)

    try:
        email_field = username if "@" in username else ""
        user = User.objects.create_user(username=username, email=email_field, password=password, first_name=full_name)
        get_or_create_account_state(user)  # Creates with state=Active
        UserProfile.objects.get_or_create(user=user, defaults={"role": UserRole.USER})
    except Exception as e:
        return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    # Record IP so first login doesn't count as "new IP" on next attempt
    add_known_ip(user, get_client_ip(request))
    return Response({
        "status": "ok",
        "user": {"name": user.get_full_name() or user.username},
        "role": get_user_role(user),
    }, status=status.HTTP_201_CREATED)


@csrf_exempt
@api_view(["POST"])
def logout_view(request):
    logout(request)
    return Response({"status": "ok"}, status=status.HTTP_200_OK)


@api_view(["GET"])
@authentication_classes([SessionAuthentication])
@permission_classes([IsAuthenticated])
def dashboard_view(request):
    """
    Return dashboard data for the authenticated user: known IPs, account state,
    recent risk assessments, and state changes.
    """
    user = request.user
    payload = _build_user_dashboard_payload(user, risk_limit=10, state_limit=10)
    payload["role"] = get_user_role(user)
    # Ensure user dict has name only (dashboard frontend expects just name)
    payload["user"] = {"name": user.get_full_name() or user.username}
    return Response(payload, status=status.HTTP_200_OK)


@api_view(["GET"])
@authentication_classes([SessionAuthentication])
@permission_classes([IsAuthenticated])
def admin_users_list_view(request):
    """
    List all users. Admin only (application-level role, not Django staff/superuser).
    """
    if get_user_role(request.user) != UserRole.ADMIN:
        return Response({"error": "Admin access required."}, status=status.HTTP_403_FORBIDDEN)

    users = []
    for u in User.objects.all().order_by("id"):
        acc = get_or_create_account_state(u)
        providers = list(
            u.social_accounts.order_by("provider").values_list("provider", flat=True)
        )
        users.append({
            "id": u.id,
            "username": u.username,
            "email": u.email or "",
            "first_name": u.first_name or "",
            "date_joined": u.date_joined.isoformat() if u.date_joined else None,
            "account_state": acc.state,
            "providers": providers,
            "role": get_user_role(u),
            "is_current": u == request.user,
        })
    return Response({"users": users}, status=status.HTTP_200_OK)


def _build_user_dashboard_payload(user, risk_limit=10, state_limit=10):
    """Build dashboard-shaped payload for a user (used by dashboard_view and admin_user_detail_view)."""
    acc = get_or_create_account_state(user)
    known_ips = list(
        UserKnownIP.objects.filter(user=user)
        .order_by("-first_seen")
        .values("ip_address", "first_seen")[:20]
    )
    for ip in known_ips:
        ip["first_seen"] = ip["first_seen"].isoformat()
    risk_logs = list(
        RiskAssessmentLog.objects.filter(user=user)
        .exclude(decision="ASSESS")[:risk_limit]
        .values(
            "score", "factors_json", "decision", "reason", "llm_used", "created_at"
        )
    )
    for r in risk_logs:
        r["created_at"] = r["created_at"].isoformat()
    state_changes = list(
        StateChangeLog.objects.filter(user=user)[:state_limit].values(
            "from_state", "to_state", "reason", "created_at"
        )
    )
    for s in state_changes:
        s["created_at"] = s["created_at"].isoformat()
    return {
        "user": {"name": user.get_full_name() or user.username, "username": user.username},
        "account_state": {
            "state": acc.state,
            "failed_attempts": acc.failed_attempts,
            "locked_until": acc.locked_until.isoformat() if acc.locked_until else None,
        },
        "known_ips": known_ips,
        "risk_assessments": risk_logs,
        "state_changes": state_changes,
    }


@api_view(["GET"])
@authentication_classes([SessionAuthentication])
@permission_classes([IsAuthenticated])
def admin_user_detail_view(request, user_id):
    """
    Return full logs and status for a user. Admin only.
    Same shape as dashboard: account_state, known_ips, risk_assessments, state_changes.
    """
    if get_user_role(request.user) != UserRole.ADMIN:
        return Response({"error": "Admin access required."}, status=status.HTTP_403_FORBIDDEN)
    try:
        target = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return Response({"error": "User not found."}, status=status.HTTP_404_NOT_FOUND)
    payload = _build_user_dashboard_payload(target, risk_limit=50, state_limit=50)
    return Response(payload, status=status.HTTP_200_OK)


VALID_ACCOUNT_STATES = frozenset({AccountState.ACTIVE, AccountState.LOCKED, AccountState.CHALLENGED, AccountState.SUSPENDED})


@csrf_exempt
@api_view(["POST"])
@authentication_classes([SessionAuthenticationNoCSRF])
@permission_classes([IsAuthenticated])
def admin_change_user_state_view(request, user_id):
    """
    Change a user's account state. Admin only.
    Uses state machine so locked_until/failed_attempts are set correctly and transition is logged.
    Body: { "state": "active"|"locked"|"challenged"|"suspended", "reason": "optional" }
    """
    if get_user_role(request.user) != UserRole.ADMIN:
        return Response({"error": "Admin access required."}, status=status.HTTP_403_FORBIDDEN)
    try:
        target = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return Response({"error": "User not found."}, status=status.HTTP_404_NOT_FOUND)

    # Never allow an admin to change their own account state via this endpoint.
    if target == request.user:
        return Response(
            {"error": "You cannot change your own account state from the admin dashboard."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    data = request.data or {}
    new_state = (data.get("state") or "").strip().lower()
    reason = (data.get("reason") or "").strip() or "Admin change"

    if new_state not in VALID_ACCOUNT_STATES:
        return Response(
            {"error": "Invalid state. Use one of: active, locked, challenged, suspended."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    acc = transition_to(target, new_state, reason)
    payload = _build_user_dashboard_payload(target, risk_limit=50, state_limit=50)
    return Response({
        "status": "ok",
        "account_state": payload["account_state"],
        "state_changes": payload["state_changes"],
    }, status=status.HTTP_200_OK)


@csrf_exempt
@api_view(["POST"])
def verify_challenge_view(request):
    """
    Verify a challenge code for a CHALLENGED user. On success: transition to Active, log in, return user.
    """
    data = request.data
    identifier = (data.get("identifier") or "").strip()
    code = data.get("code") or ""

    username = _parse_identifier(identifier)
    if not username:
        return Response({"error": "Enter a valid email or phone number."}, status=status.HTTP_400_BAD_REQUEST)

    try:
        user = User.objects.get(username=username)
    except User.DoesNotExist:
        return Response({"error": "Invalid identifier or account not found."}, status=status.HTTP_400_BAD_REQUEST)

    acc = get_or_create_account_state(user)
    if acc.state != AccountState.CHALLENGED:
        return Response(
            {"error": "Your account is not awaiting verification. Try logging in instead."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    ok, err_msg = verify_code(user, code)
    if not ok:
        return Response({"error": err_msg}, status=status.HTTP_400_BAD_REQUEST)

    transition_to(user, AccountState.ACTIVE, "Verification code accepted")
    record_successful_login(user)
    add_known_ip(user, get_client_ip(request))
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    return Response({
        "status": "ok",
        "user": {"name": user.get_full_name() or user.username},
        "logged_in": True,  # Session established; user is fully authenticated
        "role": get_user_role(user),
    }, status=status.HTTP_200_OK)


@csrf_exempt
@api_view(["POST"])
def request_password_reset_view(request):
    """
    Start the forgot-password flow by sending a password reset code.
    Behavior by state:
    - Active / Locked / Challenged: allow request and send code.
    - Suspended: block and surface the suspended message; no code is sent.
    """
    data = request.data
    identifier = (data.get("identifier") or "").strip()

    username = _parse_identifier(identifier)
    if not username:
        return Response({"error": "Enter a valid email or phone number."}, status=status.HTTP_400_BAD_REQUEST)

    try:
        user = User.objects.get(username=username)
    except User.DoesNotExist:
        # Do not reveal whether the account exists; always return generic success.
        return Response(
            {
                "status": "ok",
                "message": "If an account exists for this identifier, a password reset code has been sent.",
            },
            status=status.HTTP_200_OK,
        )

    acc = get_or_create_account_state(user)
    if acc.state == AccountState.SUSPENDED:
        return Response(
            {
                "error": USER_MESSAGES[AccountState.SUSPENDED],
                "account_action": AccountState.SUSPENDED,
            },
            status=status.HTTP_403_FORBIDDEN,
        )

    create_and_send_password_reset_code(user)
    return Response(
        {
            "status": "ok",
            "message": "If an account exists for this identifier, a password reset code has been sent.",
        },
        status=status.HTTP_200_OK,
    )


@csrf_exempt
@api_view(["POST"])
def confirm_password_reset_view(request):
    """
    Complete the forgot-password flow by verifying a reset code and setting a new password.
    Behavior by state:
    - Locked: successful reset transitions the account back to Active.
    - Challenged: password is updated but the account remains Challenged; user must still verify on next login.
    - Suspended: blocked; user must contact support.
    """
    data = request.data
    identifier = (data.get("identifier") or "").strip()
    code = data.get("code") or ""
    new_password = data.get("new_password") or ""

    username = _parse_identifier(identifier)
    if not username:
        return Response({"error": "Enter a valid email or phone number."}, status=status.HTTP_400_BAD_REQUEST)

    if not new_password:
        return Response({"error": "Please enter a new password."}, status=status.HTTP_400_BAD_REQUEST)

    try:
        user = User.objects.get(username=username)
    except User.DoesNotExist:
        return Response({"error": "Invalid identifier or account not found."}, status=status.HTTP_400_BAD_REQUEST)

    acc = get_or_create_account_state(user)
    if acc.state == AccountState.SUSPENDED:
        return Response(
            {
                "error": USER_MESSAGES[AccountState.SUSPENDED],
                "account_action": AccountState.SUSPENDED,
            },
            status=status.HTTP_403_FORBIDDEN,
        )

    ok, err_msg = verify_password_reset_code(user, code)
    if not ok:
        return Response({"error": err_msg}, status=status.HTTP_400_BAD_REQUEST)

    user.set_password(new_password)
    user.save()

    if acc.state == AccountState.LOCKED:
        transition_to(user, AccountState.ACTIVE, "Password reset completed")

    return Response(
        {
            "status": "ok",
            "message": "Your password has been reset. You can now log in with your new password.",
        },
        status=status.HTTP_200_OK,
    )


VALID_OAUTH_PROVIDERS = {"google", "facebook"}

def _get_oauth_redirect_uri(provider: str) -> str:
    """
    Redirect URI registered with the OAuth provider.
    We send users back to the SPA's /oauth/callback route, which then POSTs code+state
    to our /auth/oauth/<provider>/callback/ API.
    """
    frontend_url = os.environ.get("ARES_FRONTEND_URL", "http://localhost:5173")
    return f"{frontend_url.rstrip('/')}/oauth/callback?provider={provider}"


@csrf_exempt
@api_view(["GET"])
def oauth_start_view(request, provider):
    """
    Start OAuth flow for the given provider (google | facebook).
    Generates a state token, stores it in session, and returns a redirect URL
    pointing to our own simulated OAuth consent/callback endpoint.

    Real OAuth would redirect to Google/Facebook. Since this is a university
    project we simulate the flow using our own endpoints while preserving
    the full redirect -> callback -> token exchange pattern.
    """
    provider = (provider or "").lower()
    if provider not in VALID_OAUTH_PROVIDERS:
        logger.warning("OAuth callback with unknown provider", extra={"provider": provider})
        return Response(
            {"error": f"Unknown provider: {provider}"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    state = secrets.token_urlsafe(32)
    request.session["oauth_state"] = state
    request.session["oauth_provider"] = provider
    request.session.save()

    redirect_uri = _get_oauth_redirect_uri(provider)

    if provider == "google":
        client_id = settings.SOCIALACCOUNT_PROVIDERS["google"]["APP"]["client_id"] or os.environ.get(
            "ARES_GOOGLE_CLIENT_ID",
            "",
        )
        auth_base = "https://accounts.google.com/o/oauth2/v2/auth"
        params = {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "access_type": "online",
            "include_granted_scopes": "true",
        }
    else:  # facebook
        client_id = settings.SOCIALACCOUNT_PROVIDERS["facebook"]["APP"]["client_id"] or os.environ.get(
            "ARES_FACEBOOK_CLIENT_ID",
            "",
        )
        auth_base = "https://www.facebook.com/v19.0/dialog/oauth"
        params = {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "email",
            "state": state,
        }

    from urllib.parse import urlencode

    redirect_url = f"{auth_base}?{urlencode(params)}"

    return Response(
        {
            "redirect_url": redirect_url,
            "provider": provider,
            "state": state,
        },
        status=status.HTTP_200_OK,
    )


@csrf_exempt
@api_view(["POST"])
def oauth_callback_view(request, provider):
    """
    OAuth callback - exchanges code + state for authenticated session.

    Includes the "Risk Assessment" interceptor so social logins also go
    through risk scoring and fraud analysis.

    On success: creates or retrieves the provider user, runs risk assessment,
    establishes session, returns user info.
    """
    provider = (provider or "").lower()
    if provider not in VALID_OAUTH_PROVIDERS:
        return Response(
            {"error": f"Unknown provider: {provider}"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    data = request.data
    code = data.get("code", "")
    state = data.get("state", "")

    # Validate state token (CSRF protection in real OAuth)
    expected_state = request.session.get("oauth_state", "")
    session_provider = request.session.get("oauth_provider", "")

    if not state or state != expected_state:
        logger.warning(
            "OAuth state mismatch",
            extra={
                "provider": provider,
                "state": state,
                "expected_state": expected_state,
            },
        )
        return Response(
            {"error": "Invalid or expired OAuth state. Please try again."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if not code:
        logger.warning(
            "OAuth callback missing authorization code",
            extra={"provider": provider},
        )
        return Response(
            {"error": "Missing authorization code."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if session_provider != provider:
        logger.warning(
            "OAuth provider mismatch in callback",
            extra={"provider": provider, "session_provider": session_provider},
        )
        return Response(
            {"error": "Provider mismatch."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # Clear used OAuth session data
    for key in ("oauth_state", "oauth_provider"):
        request.session.pop(key, None)

    redirect_uri = _get_oauth_redirect_uri(provider)

    try:
        if provider == "google":
            client_id = settings.SOCIALACCOUNT_PROVIDERS["google"]["APP"]["client_id"] or os.environ.get(
                "ARES_GOOGLE_CLIENT_ID",
                "",
            )
            client_secret = settings.SOCIALACCOUNT_PROVIDERS["google"]["APP"]["secret"] or os.environ.get(
                "ARES_GOOGLE_SECRET",
                "",
            )
            token_resp = requests.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "code": code,
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                },
                timeout=10,
            )
            if not token_resp.ok:
                logger.warning(
                    "Failed to exchange OAuth code with Google: provider=%s status_code=%s body_snippet=%s",
                    provider,
                    token_resp.status_code,
                    token_resp.text[:300],
                    extra={
                        "provider": provider,
                        "status_code": token_resp.status_code,
                        "body": token_resp.text[:300],
                    },
                )
                return Response(
                    {"error": "Failed to exchange code with Google."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            token_data = token_resp.json()
            access_token = token_data.get("access_token") or ""

            userinfo_resp = requests.get(
                "https://www.googleapis.com/oauth2/v3/userinfo",
                headers={"Authorization": f"Bearer {access_token}"},
                timeout=10,
            )
            if not userinfo_resp.ok:
                logger.warning(
                    "Failed to fetch Google user info",
                    extra={"provider": provider, "status_code": userinfo_resp.status_code, "body": userinfo_resp.text[:300]},
                )
                return Response(
                    {"error": "Failed to fetch Google user info."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            profile = userinfo_resp.json()
            email = (profile.get("email") or "").strip().lower()
            full_name = (profile.get("name") or "").strip() or (profile.get("given_name") or "").strip() or "Google User"
        else:
            client_id = settings.SOCIALACCOUNT_PROVIDERS["facebook"]["APP"]["client_id"] or os.environ.get(
                "ARES_FACEBOOK_CLIENT_ID",
                "",
            )
            client_secret = settings.SOCIALACCOUNT_PROVIDERS["facebook"]["APP"]["secret"] or os.environ.get(
                "ARES_FACEBOOK_SECRET",
                "",
            )
            token_resp = requests.get(
                "https://graph.facebook.com/v19.0/oauth/access_token",
                params={
                    "code": code,
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "redirect_uri": redirect_uri,
                },
                timeout=10,
            )
            if not token_resp.ok:
                logger.warning(
                    "Failed to exchange OAuth code with Facebook",
                    extra={"provider": provider, "status_code": token_resp.status_code, "body": token_resp.text[:300]},
                )
                return Response(
                    {"error": "Failed to exchange code with Facebook."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            token_data = token_resp.json()
            access_token = token_data.get("access_token") or ""

            userinfo_resp = requests.get(
                "https://graph.facebook.com/me",
                params={
                    "fields": "id,name,email",
                    "access_token": access_token,
                },
                timeout=10,
            )
            if not userinfo_resp.ok:
                logger.warning(
                    "Failed to fetch Facebook user info",
                    extra={"provider": provider, "status_code": userinfo_resp.status_code, "body": userinfo_resp.text[:300]},
                )
                return Response(
                    {"error": "Failed to fetch Facebook user info."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            profile = userinfo_resp.json()
            raw_email = (profile.get("email") or "").strip().lower()
            fb_id = str(profile.get("id") or "").strip()
            if raw_email:
                email = raw_email
            else:
                # Fallback synthetic email for Facebook accounts without email permission
                email = f"facebook_{fb_id or 'user'}@example.com"
            full_name = (profile.get("name") or "").strip() or "Facebook User"
    except requests.RequestException as exc:
        logger.warning(
            "Network error while talking to OAuth provider",
            extra={"provider": provider, "error": str(exc)},
        )
        return Response(
            {"error": "Network error while talking to OAuth provider."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if not email:
        logger.warning(
            "OAuth provider did not return an email",
            extra={"provider": provider},
        )
        return Response(
            {"error": "Provider did not return an email address."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    user, created = User.objects.get_or_create(
        username=email,
        defaults={"email": email, "first_name": full_name},
    )
    if created:
        # OAuth users don't have a local password; set unusable
        user.set_unusable_password()
        user.save()
    elif user.has_usable_password():
        # This account was created as a password-based account; do not allow
        # linking or logging in via OAuth to avoid silently merging identities.
        logger.warning(
            "Blocked OAuth login for password-origin account",
            extra={"provider": provider, "username": user.username},
        )
        return Response(
            {
                "error": "This account uses password-based login only. "
                         "Please sign in with your email and password.",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    # Record that this user has linked this social provider (OAuth-origin accounts only)
    UserSocialAccount.objects.get_or_create(user=user, provider=provider)

    acc = get_or_create_account_state(user)

    # ─── Risk Assessment interceptor (PROJECT-DETAILS §7 UML-3) ───
    can_login, err_msg = check_can_login(acc)
    if not can_login:
        payload = {"error": err_msg, "account_action": acc.state}
        if acc.state == AccountState.LOCKED and acc.locked_until:
            payload["locked_until"] = acc.locked_until.isoformat()
        return Response(payload, status=status.HTTP_403_FORBIDDEN)

    risk_response = _apply_risk_and_fraud_actions(
        request,
        user,
        acc,
        identifier=email,
        include_identifier=True,
        is_oauth=True,
    )
    if risk_response is not None:
        return risk_response
    # ─── End risk assessment ───

    # Success: establish session
    add_known_ip(user, get_client_ip(request))
    record_successful_login(user)
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")

    # Generate a masked token for reporting/testing (TC-4 evidence)
    sim_token = secrets.token_urlsafe(32)
    masked_token = sim_token[:8] + "..." + sim_token[-4:]

    return Response({
        "status": "ok",
        "user": {"name": user.get_full_name() or user.username},
        "role": get_user_role(user),
        "provider": provider,
        "token_masked": masked_token,
        "oauth_email": email,
    }, status=status.HTTP_200_OK)


@csrf_exempt
@api_view(["POST"])
def test_create_challenged_user(request):
    """
    Test-only: create user in CHALLENGED state with valid code.
    Returns {email, code} for E2E tests.
    """
    data = request.data
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or "TestPass123!"
    if not email or "@" not in email:
        return Response({"error": "Valid email required"}, status=status.HTTP_400_BAD_REQUEST)
    user, created = User.objects.get_or_create(
        username=email,
        defaults={"email": email, "first_name": "Test"},
    )
    if created:
        user.set_password(password)
        user.save()
    acc = get_or_create_account_state(user)
    transition_to(user, AccountState.CHALLENGED, "Test setup")
    code = create_and_send_verification_code(user)
    return Response({"email": email, "code": code}, status=status.HTTP_200_OK)


@csrf_exempt
@api_view(["POST"])
def test_create_user_ready_for_challenge(request):
    """
    Test-only: create Active user with new IP and 2 failed attempts.
    Next login attempt will trigger CHALLENGE (score 55).
    """
    data = request.data
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or "TestPass123!"
    if not email or "@" not in email:
        return Response({"error": "Valid email required"}, status=status.HTTP_400_BAD_REQUEST)
    user, created = User.objects.get_or_create(
        username=email,
        defaults={"email": email, "first_name": "Test"},
    )
    if created:
        user.set_password(password)
        user.save()
    acc = get_or_create_account_state(user)
    acc.failed_attempts = 2
    acc.save()
    # Do NOT add known IP - so next login has new IP, score = 35 + 20 = 55
    return Response({"email": email}, status=status.HTTP_200_OK)


@csrf_exempt
@api_view(["POST"])
def test_create_locked_user(request):
    """
    Test-only: create user in LOCKED state with locked_until set.
    For E2E locked-page tests.
    """
    from django.utils import timezone
    from datetime import timedelta
    data = request.data
    email = (data.get("email") or "").strip().lower()
    if not email or "@" not in email:
        return Response({"error": "Valid email required"}, status=status.HTTP_400_BAD_REQUEST)
    user, created = User.objects.get_or_create(
        username=email,
        defaults={"email": email, "first_name": "Test"},
    )
    if created:
        user.set_password(data.get("password") or "TestPass123!")
        user.save()
    acc = get_or_create_account_state(user)
    transition_to(user, AccountState.LOCKED, "Test setup")
    return Response({"email": email}, status=status.HTTP_200_OK)


@csrf_exempt
@api_view(["POST"])
def test_create_suspended_user(request):
    """
    Test-only: create user in SUSPENDED state.
    For E2E suspended flow tests.
    """
    data = request.data
    email = (data.get("email") or "").strip().lower()
    if not email or "@" not in email:
        return Response({"error": "Valid email required"}, status=status.HTTP_400_BAD_REQUEST)
    user, created = User.objects.get_or_create(
        username=email,
        defaults={"email": email, "first_name": "Test"},
    )
    if created:
        user.set_password(data.get("password") or "TestPass123!")
        user.save()
    acc = get_or_create_account_state(user)
    transition_to(user, AccountState.SUSPENDED, "Test setup")
    return Response({"email": email}, status=status.HTTP_200_OK)


@csrf_exempt
@api_view(["GET"])
def test_get_verification_code(request):
    """
    Test-only: return the current valid verification code for a user.
    For E2E tests.
    """
    from django.utils import timezone
    from .models import ChallengeVerificationCode
    email = (request.GET.get("email") or "").strip().lower()
    if not email or "@" not in email:
        return Response({"error": "Valid email required"}, status=status.HTTP_400_BAD_REQUEST)
    try:
        user = User.objects.get(username=email)
    except User.DoesNotExist:
        return Response({"error": "User not found"}, status=status.HTTP_404_NOT_FOUND)
    now = timezone.now()
    rec = (
        ChallengeVerificationCode.objects.filter(
            user=user, used_at__isnull=True, expires_at__gt=now
        )
        .order_by("-created_at")
        .first()
    )
    if not rec:
        return Response({"error": "No valid code"}, status=status.HTTP_404_NOT_FOUND)
    return Response({"code": rec.code}, status=status.HTTP_200_OK)


@csrf_exempt
@api_view(["POST"])
def test_cleanup_test_users(request):
    """
    Test-only: delete test users and their related data created during E2E runs.

    Users are selected by a username prefix (default "test_"), which matches the unique_email() helper.
    """
    from django.contrib.auth.models import User as DjangoUser

    data = request.data or {}
    prefix = (data.get("prefix") or "test_").strip()
    if not prefix:
        return Response({"error": "Prefix is required"}, status=status.HTTP_400_BAD_REQUEST)

    qs = DjangoUser.objects.filter(username__startswith=prefix)
    deleted_count = qs.count()
    qs.delete()

    return Response({"deleted_users": deleted_count, "prefix": prefix}, status=status.HTTP_200_OK)
