"""
Pytest configuration and fixtures for ARES Selenium tests.

E2E tests require backend + frontend running:
  cd backend && python manage.py runserver &
  cd frontend && npm run dev &

Then: pytest tests/cases/ -v

Backend-only tests (no servers needed): pytest tests/backend/ -v

Self-healing: when OPENAI_API_KEY is set,
the driver is wrapped with HealingWebDriver. Heal logs go to tests/artifacts/heal_log.jsonl.

Cross-browser: Use ARES_BROWSER=firefox or parametrize tests to run on Chrome + Firefox.
"""
import os
import urllib.request
import urllib.error
from pathlib import Path

import pytest

from tests.helpers import api_cleanup_test_users

# Load .env from project root so OPENAI_API_KEY is available for selector repair
try:
    from dotenv import load_dotenv
    env_path = Path(__file__).resolve().parent.parent / ".env"
    load_dotenv(env_path, override=True)
except ImportError:
    pass

# Default base URL for the login UI (React dev server)
FRONTEND_URL = os.environ.get("ARES_FRONTEND_URL", "http://localhost:5173")


def _server_reachable(url: str, timeout: float = 2.0) -> bool:
    """Check if an HTTP server is reachable."""
    try:
        req = urllib.request.Request(url, method="HEAD")
        urllib.request.urlopen(req, timeout=timeout)
        return True
    except (urllib.error.URLError, OSError):
        try:
            # Some servers don't support HEAD; try GET
            urllib.request.urlopen(url, timeout=timeout)
            return True
        except (urllib.error.URLError, OSError):
            return False


@pytest.fixture(scope="session")
def e2e_servers_available():
    """
    Skip E2E tests if frontend/backend are not running.
    Prevents confusing ERR_CONNECTION_REFUSED from Selenium.
    """
    frontend_url = os.environ.get("ARES_FRONTEND_URL", "http://localhost:5173")
    backend_url = os.environ.get("ARES_BACKEND_URL", "http://localhost:8000")
    if not _server_reachable(frontend_url):
        pytest.skip(
            f"Frontend not reachable at {frontend_url}. "
            "Start with: cd frontend && npm run dev"
        )
    if not _server_reachable(f"{backend_url.rstrip('/')}/admin/"):
        pytest.skip(
            f"Backend not reachable at {backend_url}. "
            "Start with: cd backend && python manage.py runserver"
        )


@pytest.fixture(scope="session")
def base_url():
    """Base URL for the app under test."""
    return FRONTEND_URL.rstrip("/")


@pytest.fixture(scope="session")
def backend_url():
    """Backend API base URL."""
    return os.environ.get("ARES_BACKEND_URL", "http://localhost:8000").rstrip("/")


@pytest.fixture
def browser(request):
    """
    Browser to use. Default chrome. For TC-3, parametrize with indirect=True:
        @pytest.mark.parametrize("browser", ["chrome", "firefox"], indirect=True)
    Or set ARES_BROWSER=firefox to run all E2E in Firefox.
    """
    if hasattr(request, "param"):
        return request.param
    return os.environ.get("ARES_BROWSER", "chrome").lower()


def _create_driver(browser_name: str):
    """Create Chrome or Firefox WebDriver."""
    try:
        from selenium import webdriver
        from selenium.webdriver.chrome.service import Service as ChromeService
        from selenium.webdriver.firefox.service import Service as FirefoxService
        from webdriver_manager.chrome import ChromeDriverManager
        from webdriver_manager.firefox import GeckoDriverManager
    except ModuleNotFoundError as e:
        pytest.skip(f"Selenium not installed: {e}. Install tests/requirements.txt to run E2E.")

    headless = os.environ.get("ARES_HEADLESS", "0") == "1"

    if browser_name == "firefox":
        opts = webdriver.FirefoxOptions()
        if headless:
            opts.add_argument("-headless")  # Firefox uses -headless (single dash)
        opts.set_preference("intl.accept_languages", "en")
        opts.set_preference("dom.disable_beforeunload", True)
        try:
            raw = webdriver.Firefox(
                service=FirefoxService(GeckoDriverManager().install()),
                options=opts,
            )
        except Exception as e:
            pytest.skip(
                f"Firefox not available: {e}. "
                "Install Firefox or use ARES_TC3_BROWSERS=chrome"
            )
    else:
        opts = webdriver.ChromeOptions()
        if headless:
            opts.add_argument("--headless=new")
        opts.add_argument("--no-sandbox")
        opts.add_argument("--disable-dev-shm-usage")
        opts.add_argument("--window-size=1280,720")
        raw = webdriver.Chrome(
            service=ChromeService(ChromeDriverManager().install()),
            options=opts,
        )

    raw.implicitly_wait(3)
    return raw


@pytest.fixture
def driver(e2e_servers_available, request, browser):
    """Create WebDriver (Chrome or Firefox). Wrapped with HealingWebDriver when enabled."""
    raw = _create_driver(browser)

    from tests.framework.healing import HealingWebDriver
    wrapped = HealingWebDriver(raw, enabled=True)
    wrapped.current_test = request.node.name
    d = wrapped

    yield d
    raw.quit()


@pytest.fixture(scope="session")
def admin_credentials():
    """
    Return credentials for the application-level admin user used in E2E tests.
    """
    email = os.environ.get("ARES_TEST_ADMIN_EMAIL", "admin@example.com")
    password = os.environ.get("ARES_ADMIN_DEFAULT_PASSWORD", "AdminPass123!")
    return {"email": email, "password": password}


@pytest.fixture(scope="session", autouse=True)
def cleanup_test_users(request):
    """
    After the full test suite runs, delete test users and related data created via E2E tests.

    Uses the backend test-only cleanup endpoint.
    """

    def _finalizer():
        # Best-effort cleanup; ignore failures (e.g. backend not running, endpoint disabled).
        try:
            api_cleanup_test_users(prefix="test_")
        except Exception:
            pass

    request.addfinalizer(_finalizer)


def wait_for(driver, timeout_sec: float = 5):
    """Return a WebDriverWait instance."""
    try:
        from selenium.webdriver.support.ui import WebDriverWait
    except ModuleNotFoundError as e:
        pytest.skip(f"Selenium not installed: {e}. Install tests/requirements.txt to run E2E.")
    return WebDriverWait(driver, timeout_sec)
