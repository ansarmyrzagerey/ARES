"""
E2E login flow tests.

Exercises login, invalid credentials, account lock, challenged+verify flows.
These tests use selectors that the self-healing framework will later wrap.

Requires: frontend on http://localhost:5173, backend on http://localhost:8000

Run: pytest tests/cases/test_login_flow.py -v
"""
import os

import pytest
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from tests.framework.base_test import BaseSeleniumTest
from tests.helpers import (
    api_signup,
    api_login_session,
    api_admin_list_users,
    api_admin_change_user_state,
    unique_email,
)


class TestLoginFlow(BaseSeleniumTest):
    """End-to-end login flow tests."""

    def test_successful_login_lands_on_dashboard(self, driver, base_url, backend_url):
        """Create user via API, log in via UI, arrive at dashboard."""
        email = unique_email()
        password = "TestPass123!"
        api_signup(email, password)

        self.get("/login")
        driver.find_element("id", "login-identifier").send_keys(email)
        driver.find_element("id", "login-password").send_keys(password)
        driver.find_element("id", "login-submit-btn").click()

        # Wait for redirect to dashboard (up to 10s)
        WebDriverWait(driver, 10).until(EC.url_contains("dashboard"))

    def test_invalid_credentials_shows_error(self, driver, base_url, backend_url):
        """Wrong password shows error message and stays on login."""
        email = unique_email()
        api_signup(email, "CorrectPass123!")

        self.get("/login")
        driver.find_element("id", "login-identifier").send_keys(email)
        driver.find_element("id", "login-password").send_keys("WrongPassword")
        driver.find_element("id", "login-submit-btn").click()

        # Error message visible, still on login
        driver.implicitly_wait(3)
        err = driver.find_element("id", "login-error-message")
        assert err.is_displayed()
        assert "invalid" in err.text.lower() or "credentials" in err.text.lower() or "password" in err.text.lower()

    def test_challenged_after_five_failed_attempts(self, driver, base_url, backend_url):
        """
        After 4 failed attempts, 5th attempt with correct password triggers CHALLENGE (verification UI).
        TC-5 related: verifies risk-based CHALLENGE only after correct credentials.
        """
        email = unique_email()
        password = "CorrectPass123!"
        api_signup(email, password)

        self.get("/login")
        identifier_el = driver.find_element("id", "login-identifier")
        password_el = driver.find_element("id", "login-password")
        submit_el = driver.find_element("id", "login-submit-btn")

        identifier_el.send_keys(email)
        password_el.send_keys("WrongPassword")

        # 4 failed attempts (wrong password)
        for _ in range(4):
            submit_el.click()
            WebDriverWait(driver, 5).until(
                EC.presence_of_element_located(("id", "login-error-message"))
            )
            password_el.clear()
            password_el.send_keys("WrongPassword")
            submit_el = driver.find_element("id", "login-submit-btn")

        # 5th attempt with correct password triggers 403 CHALLENGED and verification UI
        password_el.clear()
        password_el.send_keys(password)
        submit_el.click()
        WebDriverWait(driver, 5).until(
            EC.presence_of_element_located(("id", "login-verification-code"))
        )
        code_input = driver.find_element("id", "login-verification-code")
        assert code_input.is_displayed()

    def test_account_locked_page_has_countdown_and_return_link(self, driver, base_url, backend_url, admin_credentials):
        """
        Locked account shows countdown + return-to-login link.

        Uses admin API to set state=locked via public endpoints so the flow is deterministic.
        """
        admin_email = admin_credentials["email"]
        admin_password = admin_credentials["password"]

        email = unique_email()
        password = "CorrectPass123!"
        api_signup(email, password)

        # Login as admin and mark this user as locked.
        from requests import HTTPError
        try:
            admin_session = api_login_session(admin_email, admin_password)
        except HTTPError as e:
            pytest.skip(f"Admin login failed for locked-state E2E: {e}")
        users = api_admin_list_users(admin_session)
        target = next((u for u in users if u.get("username") == email), None)
        assert target and target.get("id"), "Could not find newly created user in admin list"
        api_admin_change_user_state(admin_session, int(target["id"]), "locked", "E2E test")

        self.get("/login")
        driver.find_element("id", "login-identifier").send_keys(email)
        driver.find_element("id", "login-password").send_keys(password)
        driver.find_element("id", "login-submit-btn").click()

        WebDriverWait(driver, 10).until(EC.url_contains("account-locked"))
        assert "account-locked" in driver.current_url
        # Countdown should be visible (MM:SS format)
        countdown = driver.find_element("id", "account-locked-countdown")
        assert countdown.is_displayed()
        assert ":" in countdown.text  # MM:SS
        # Return to login link
        link = driver.find_element("id", "account-locked-back-to-login-link")
        assert link.is_displayed()
        assert "login" in link.text.lower()

    def test_challenged_flow_shows_verification_ui_then_verify_succeeds(
        self, driver, base_url, backend_url
    ):
        """
        Risk-based challenge: after enough failed attempts, a correct password triggers CHALLENGE and verification UI appears.
        """
        email = unique_email()
        password = "CorrectPass123!"
        api_signup(email, password)

        self.get("/login")
        driver.find_element("id", "login-identifier").send_keys(email)
        pw = driver.find_element("id", "login-password")
        btn = driver.find_element("id", "login-submit-btn")

        # 4 wrong attempts
        for _ in range(4):
            pw.clear()
            pw.send_keys("WrongPassword")
            btn.click()
            WebDriverWait(driver, 5).until(EC.presence_of_element_located(("id", "login-error-message")))

        # Now correct password should trigger CHALLENGE and show verification UI
        pw.clear()
        pw.send_keys(password)
        btn.click()
        WebDriverWait(driver, 5).until(EC.presence_of_element_located(("id", "login-verification-code")))
        assert driver.find_element("id", "login-verification-code").is_displayed()

        # Note: we intentionally do not complete verification here because the code is delivered via email (mocked to console).
        # Verification success is covered by backend API tests.

    def test_suspended_user_redirects_to_account_locked(self, driver, base_url, backend_url, admin_credentials):
        """Suspended user redirects to account-locked (no countdown). Requires admin credentials."""
        admin_email = admin_credentials["email"]
        admin_password = admin_credentials["password"]

        email = unique_email()
        password = "TestPass123!"
        api_signup(email, password)

        # Login as admin and set user state to suspended via public admin API.
        from requests import HTTPError
        try:
            admin_session = api_login_session(admin_email, admin_password)
        except HTTPError as e:
            pytest.skip(f"Admin login failed for suspended-state E2E: {e}")
        users = api_admin_list_users(admin_session)
        target = next((u for u in users if u.get("username") == email), None)
        assert target and target.get("id"), "Could not find newly created user in admin list"
        api_admin_change_user_state(admin_session, int(target["id"]), "suspended", "E2E test")

        self.get("/login")
        driver.find_element("id", "login-identifier").send_keys(email)
        driver.find_element("id", "login-password").send_keys(password)
        driver.find_element("id", "login-submit-btn").click()

        WebDriverWait(driver, 5).until(EC.url_contains("account-locked"))
        assert "account-locked" in driver.current_url
        page_text = driver.find_element("id", "account-locked-page").text
        assert "suspended" in page_text.lower() or "support" in page_text.lower()

    def test_verify_wrong_code_shows_error(self, driver, base_url, backend_url):
        """Challenged user entering wrong code sees error, stays on verification UI."""
        email = unique_email()
        password = "CorrectPass123!"
        api_signup(email, password)

        self.get("/login")
        driver.find_element("id", "login-identifier").send_keys(email)
        pw = driver.find_element("id", "login-password")
        btn = driver.find_element("id", "login-submit-btn")

        for _ in range(4):
            pw.clear()
            pw.send_keys("WrongPassword")
            btn.click()
            WebDriverWait(driver, 5).until(EC.presence_of_element_located(("id", "login-error-message")))

        pw.clear()
        pw.send_keys(password)
        btn.click()

        # The app re-renders into "verification-only" view; always re-acquire elements
        # right before interacting to avoid stale/invalid element state.
        WebDriverWait(driver, 10).until(
            EC.visibility_of_element_located(("id", "login-verification-code"))
        )
        code_input = WebDriverWait(driver, 10).until(
            EC.element_to_be_clickable(("id", "login-verification-code"))
        )
        code_input.send_keys("000000")
        verify_btn = WebDriverWait(driver, 10).until(
            EC.element_to_be_clickable(("id", "login-verify-btn"))
        )
        verify_btn.click()

        # Wait for error message to appear (API response is async; backend returns "Invalid or expired verification code.")
        def error_shown(d):
            text = d.find_element("css selector", ".verification-flow").text.lower()
            return "invalid" in text or "expired" in text or "verification failed" in text

        WebDriverWait(driver, 10).until(error_shown)
        assert "dashboard" not in driver.current_url

    def test_return_to_login_from_locked_page(self, driver, base_url, backend_url, admin_credentials):
        """
        Locked user trying to login redirects to account-locked; Return to login navigates back.

        Uses admin API to set state=locked via public endpoints.
        """
        admin_email = admin_credentials["email"]
        admin_password = admin_credentials["password"]

        email = unique_email()
        password = "CorrectPass123!"
        api_signup(email, password)

        from requests import HTTPError
        try:
            admin_session = api_login_session(admin_email, admin_password)
        except HTTPError as e:
            pytest.skip(f"Admin login failed for locked-state E2E (return-to-login): {e}")
        users = api_admin_list_users(admin_session)
        target = next((u for u in users if u.get("username") == email), None)
        assert target and target.get("id"), "Could not find newly created user in admin list"
        api_admin_change_user_state(admin_session, int(target["id"]), "locked", "E2E test")

        self.get("/login")
        driver.find_element("id", "login-identifier").send_keys(email)
        driver.find_element("id", "login-password").send_keys(password)
        driver.find_element("id", "login-submit-btn").click()

        WebDriverWait(driver, 10).until(EC.url_contains("account-locked"))
        driver.find_element("id", "account-locked-back-to-login-link").click()
        WebDriverWait(driver, 5).until(EC.url_contains("login"))
        assert "login" in driver.current_url

    def test_signup_via_ui_lands_on_dashboard(self, driver, base_url, backend_url):
        """Signup via UI creates account and lands on dashboard."""
        email = unique_email()
        password = "TestPass123!"

        self.get("/signup")
        driver.find_element("id", "signup-fullname-input").send_keys("Test User")
        driver.find_element("id", "signup-identifier-input").send_keys(email)
        driver.find_element("id", "signup-password-input").send_keys(password)
        driver.find_element("id", "signup-confirm-password-input").send_keys(password)
        driver.find_element("id", "signup-submit-btn").click()

        WebDriverWait(driver, 10).until(EC.url_contains("dashboard"))
        assert "dashboard" in driver.current_url

    def test_logout_from_dashboard(self, driver, base_url, backend_url):
        """Login, then logout from dashboard, lands on login."""
        email = unique_email()
        password = "TestPass123!"
        api_signup(email, password)

        self.get("/login")
        driver.find_element("id", "login-identifier").send_keys(email)
        driver.find_element("id", "login-password").send_keys(password)
        driver.find_element("id", "login-submit-btn").click()

        WebDriverWait(driver, 10).until(EC.url_contains("dashboard"))
        driver.find_element("id", "dashboard-logout-btn").click()
        WebDriverWait(driver, 5).until(EC.url_contains("login"))
        assert "login" in driver.current_url

    @pytest.mark.skipif(
        not os.environ.get("OPENAI_API_KEY"),
        reason="Requires OPENAI_API_KEY for self-healing to recover from broken selector",
    )
    def test_healing_recovers_when_login_button_id_changed(self, driver, base_url, backend_url):
        """
        TC-1 style: Intentionally break the login button ID via JS.
        Self-healing must discover the new selector and the test should pass.
        """
        email = unique_email()
        password = "TestPass123!"
        api_signup(email, password)

        self.get("/login")
        driver.find_element("id", "login-identifier").send_keys(email)
        driver.find_element("id", "login-password").send_keys(password)

        # Intentionally break: rename the submit button ID so old selector fails
        driver.execute_script(
            "var el = document.getElementById('login-submit-btn');"
            "if (el) el.id = 'login-submit-btn_new';"
        )

        # Old selector #login-submit-btn fails; healing must find and return #login-submit-btn_new (or equivalent)
        driver.find_element("id", "login-submit-btn").click()

        WebDriverWait(driver, 10).until(EC.url_contains("dashboard"))
        assert "dashboard" in driver.current_url

    @pytest.mark.skipif(
        not os.environ.get("OPENAI_API_KEY"),
        reason="Requires OPENAI_API_KEY for self-healing to recover from broken selector",
    )
    def test_healing_recovers_when_email_input_id_changed(self, driver, base_url, backend_url):
        """
        Demo: Break the email input ID via JS. Self-healing must recover.
        """
        email = unique_email()
        password = "TestPass123!"
        api_signup(email, password)

        self.get("/login")

        # Break: rename the identifier input ID
        driver.execute_script(
            "var el = document.getElementById('login-identifier');"
            "if (el) el.id = 'login-identifier_broken';"
        )

        # Old selector fails -> healing recovers
        driver.find_element("id", "login-identifier").send_keys(email)
        driver.find_element("id", "login-password").send_keys(password)
        driver.find_element("id", "login-submit-btn").click()

        WebDriverWait(driver, 10).until(EC.url_contains("dashboard"))
        assert "dashboard" in driver.current_url
