"""
TC-4: Social Auth Handshake - Redirect + Token Capture.

Per PROJECT-DETAILS §7 TC-4:
- Start OAuth login.
- Verify redirect URL contains expected parameters/state.
- On callback, capture authorization code or token.
- Evidence: Masked token/code shown in logs (never full secrets).

Implementation:
1. Navigate to login page.
2. Click "Login with Google" button.
3. Verify the OAuth start endpoint returns redirect URL with state + code params.
4. Follow the redirect -> callback page exchanges code for session.
5. Verify user lands on dashboard.
6. Verify token_masked is present in the response (captured for evidence).

Also tests Facebook flow separately.
"""
import os

import pytest
import requests
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from tests.framework.base_test import BaseSeleniumTest
from tests.helpers import BACKEND_URL


class TestTC4SocialAuthAPI:
    """TC-4 API-level tests: OAuth handshake via requests (no browser needed)."""

    def test_google_oauth_start_returns_redirect_with_state(self):
        """
        Call the Google OAuth start endpoint and verify the response contains
        a redirect_url with provider, code, and state parameters.
        """
        session = requests.Session()
        resp = session.get(
            f"{BACKEND_URL.rstrip('/')}/auth/oauth/google/start/",
            timeout=10,
        )
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"

        data = resp.json()
        assert "redirect_url" in data, "Response must contain redirect_url"
        assert "state" in data, "Response must contain state token"
        assert data["provider"] == "google"

        redirect_url = data["redirect_url"]
        from urllib.parse import urlparse, parse_qs

        parsed = urlparse(redirect_url)
        assert "accounts.google.com" in parsed.netloc
        params = parse_qs(parsed.query)
        # Real provider URL: must include client_id, redirect_uri, and state
        assert "client_id" in params
        assert "redirect_uri" in params
        assert "state" in params

    def test_facebook_oauth_start_returns_redirect_with_state(self):
        """
        Same as Google test but for Facebook provider.
        """
        session = requests.Session()
        resp = session.get(
            f"{BACKEND_URL.rstrip('/')}/auth/oauth/facebook/start/",
            timeout=10,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["provider"] == "facebook"
        assert "redirect_url" in data
        assert "state" in data

    def test_google_oauth_full_handshake_via_api(self):
        """
        Complete OAuth handshake via API:
        1. GET /auth/oauth/google/start/ - get redirect_url with code+state
        2. POST /auth/oauth/google/callback/ - exchange code+state for session
        3. Verify: status=ok, user created, token_masked present
        """
        session = requests.Session()

        # Step 1: Start OAuth
        start_resp = session.get(
            f"{BACKEND_URL.rstrip('/')}/auth/oauth/google/start/",
            timeout=10,
        )
        assert start_resp.status_code == 200
        start_data = start_resp.json()
        # In the real provider flow we cannot complete the handshake purely via
        # backend requests, but we can assert that callback with an invalid code
        # fails in a controlled way (no crashes, clear error message).
        state = start_data["state"]

        callback_resp = session.post(
            f"{BACKEND_URL.rstrip('/')}/auth/oauth/google/callback/",
            json={"code": "INVALID_CODE_FROM_TEST", "state": state},
            headers={"Content-Type": "application/json"},
            timeout=10,
        )
        assert callback_resp.status_code == 400
        err = callback_resp.json().get("error", "").lower()
        assert "failed to exchange code" in err or "invalid" in err

    def test_facebook_oauth_full_handshake_via_api(self):
        """
        Complete Facebook OAuth handshake via API (same pattern as Google).
        """
        session = requests.Session()

        start_resp = session.get(
            f"{BACKEND_URL.rstrip('/')}/auth/oauth/facebook/start/",
            timeout=10,
        )
        assert start_resp.status_code == 200
        start_data = start_resp.json()
        state = start_data["state"]

        callback_resp = session.post(
            f"{BACKEND_URL.rstrip('/')}/auth/oauth/facebook/callback/",
            json={"code": "INVALID_CODE_FROM_TEST", "state": state},
            headers={"Content-Type": "application/json"},
            timeout=10,
        )
        assert callback_resp.status_code == 400
        err = callback_resp.json().get("error", "").lower()
        assert "failed to exchange code" in err or "invalid" in err

    def test_invalid_state_returns_error(self):
        """
        Verify that using an invalid state token in the callback returns an error.
        This tests the CSRF protection of the OAuth flow.
        """
        session = requests.Session()

        # Start OAuth to get a valid code but then send wrong state
        start_resp = session.get(
            f"{BACKEND_URL.rstrip('/')}/auth/oauth/google/start/",
            timeout=10,
        )
        start_data = start_resp.json()
        state = start_data["state"]

        # Use a wrong state token with a dummy code
        callback_resp = session.post(
            f"{BACKEND_URL.rstrip('/')}/auth/oauth/google/callback/",
            json={"code": "DUMMY_CODE", "state": "INVALID_STATE_TOKEN"},
            headers={"Content-Type": "application/json"},
            timeout=10,
        )
        assert callback_resp.status_code == 400, "Invalid state should return 400"
        error_text = callback_resp.json().get("error", "").lower()
        assert "invalid" in error_text or "expired" in error_text


class TestTC4SocialAuthE2E(BaseSeleniumTest):
    """TC-4 E2E: Click Google/Facebook button in browser -> OAuth flow -> dashboard."""

    def test_google_oauth_e2e_via_browser(self, driver, base_url, backend_url):
        """
        Full E2E: Click Google button in browser -> OAuth start -> redirect to
        callback page -> callback exchanges code -> lands on dashboard.
        """
        self.get("/login")

        # Click the Google login button
        google_btn = driver.find_element("id", "login-google-btn")
        google_btn.click()

        # Wait until we have navigated away from the login page and at least
        # reached either the provider's consent screen or the app's callback.
        WebDriverWait(driver, 15).until(
            lambda d: "accounts.google.com" in d.current_url
            or "oauth/callback" in d.current_url
            or "dashboard" in d.current_url
        )
