"""
Skeleton test: verifies the test runner and Selenium setup work.

Navigates to the login page and checks that the main elements exist.
Run with: pytest tests/cases/test_login_skeleton.py -v

Requires: frontend on http://localhost:5173, backend on http://localhost:8000
"""
import pytest

from tests.framework.base_test import BaseSeleniumTest


class TestLoginSkeleton(BaseSeleniumTest):
    """Minimal smoke test for login page."""

    def test_login_page_loads(self, driver, base_url):
        """Login page loads and contains expected elements."""
        driver.get(f"{base_url}/login")
        assert "login" in driver.current_url.lower() or "5173" in driver.current_url

    def test_login_form_elements_present(self, driver, base_url):
        """Login form has identifier input, password input, and submit button."""
        driver.get(f"{base_url}/login")

        # Use IDs from LoginPage.tsx
        identifier = driver.find_element("id", "login-identifier")
        password_input = driver.find_element("id", "login-password")
        submit_btn = driver.find_element("id", "login-submit-btn")

        assert identifier.is_displayed()
        assert password_input.is_displayed()
        assert submit_btn.is_displayed()
        assert submit_btn.get_attribute("type") == "submit"
