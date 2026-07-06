"""
Base class for ARES Selenium tests.

Provides driver and base_url.
"""
import pytest


class BaseSeleniumTest:
    """Base for Selenium E2E tests. Use with pytest fixtures."""

    @pytest.fixture(autouse=True)
    def setup(self, driver, base_url):
        """Inject driver and base_url into test instance."""
        self.driver = driver
        self.base_url = base_url
        yield
        # teardown (driver.quit handled by fixture)

    def get(self, path: str = "") -> None:
        """Navigate to base_url + path."""
        url = f"{self.base_url}{path}" if path.startswith("/") else f"{self.base_url}/{path}"
        self.driver.get(url)
