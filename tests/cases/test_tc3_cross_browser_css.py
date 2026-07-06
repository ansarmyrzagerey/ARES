"""
TC-3: Cross-Browser Consistency + Intentional CSS Breakage.

Per PROJECT-DETAILS §7: Run on Chrome + Firefox, inject broken CSS class names,
healing finds functional selectors (prefer structural/XPath vs class-only).

Evidence: Test report shows both browsers pass.
"""
import os

import pytest
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from tests.framework.base_test import BaseSeleniumTest
from tests.helpers import api_signup, unique_email

# Browsers for TC-3. Set ARES_TC3_BROWSERS=chrome to skip Firefox if not installed.
TC3_BROWSERS = os.environ.get("ARES_TC3_BROWSERS", "chrome,firefox").lower().split(",")


class TestTC3CrossBrowserCSS(BaseSeleniumTest):
    """TC-3: Cross-browser + CSS breakage, healing recovers."""

    @pytest.mark.skipif(
        not os.environ.get("OPENAI_API_KEY"),
        reason="Requires OPENAI_API_KEY for self-healing to recover from broken CSS selector",
    )
    @pytest.mark.parametrize("browser", TC3_BROWSERS, indirect=True)
    def test_css_breakage_healing_recovers_on_both_browsers(
        self, driver, base_url, backend_url, browser
    ):
        """
        Use class-based selector (.primary-btn); inject JS to break that class.
        Healing must find the submit button by ID or structural selector.
        Runs on Chrome and Firefox.
        """
        email = unique_email()
        password = "TestPass123!"
        api_signup(email, password)

        self.get("/login")
        driver.find_element("id", "login-identifier").send_keys(email)
        driver.find_element("id", "login-password").send_keys(password)

        # Break: remove/replace the CSS class used by our selector
        driver.execute_script(
            "var el = document.getElementById('login-submit-btn');"
            "if (el) { el.className = 'broken-css-injected'; }"
        )

        # Old selector .primary-btn fails; healing finds by #login-submit-btn or XPath
        driver.find_element(
            "css selector",
            ".primary-btn",
            action_intent="find the login submit button; its class was changed at runtime, use id=login-submit-btn or type=submit",
        ).click()

        WebDriverWait(driver, 10).until(EC.url_contains("dashboard"))
        assert "dashboard" in driver.current_url
