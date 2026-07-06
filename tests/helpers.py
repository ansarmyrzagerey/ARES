"""
Helpers for ARES E2E tests.

Provides API helpers for test setup (e.g. create user via signup).
"""
import os
import time
import uuid

import requests

BACKEND_URL = os.environ.get("ARES_BACKEND_URL", "http://localhost:8000")


def api_login_session(email: str, password: str) -> requests.Session:
    """Log in via public endpoint and return an authenticated session (cookies included)."""
    s = requests.Session()
    r = s.post(
        f"{BACKEND_URL.rstrip('/')}/auth/login/",
        json={"identifier": email, "password": password},
        headers={"Content-Type": "application/json"},
        timeout=10,
    )
    r.raise_for_status()
    return s


def api_admin_list_users(admin_session: requests.Session) -> list[dict]:
    """List users via public admin API. Requires the session user to have role=admin."""
    r = admin_session.get(
        f"{BACKEND_URL.rstrip('/')}/auth/admin/users/",
        timeout=10,
    )
    r.raise_for_status()
    return r.json()["users"]


def api_admin_change_user_state(admin_session: requests.Session, user_id: int, state: str, reason: str) -> dict:
    """Change a user's state via public admin API. Requires admin session."""
    r = admin_session.post(
        f"{BACKEND_URL.rstrip('/')}/auth/admin/users/{user_id}/change-state/",
        json={"state": state, "reason": reason},
        headers={"Content-Type": "application/json"},
        timeout=10,
    )
    r.raise_for_status()
    return r.json()


def api_cleanup_test_users(prefix: str = "test_") -> dict:
    """
    Call backend test-only endpoint to delete test users and related data.

    """
    r = requests.post(
        f"{BACKEND_URL.rstrip('/')}/auth/test/cleanup-test-users/",
        json={"prefix": prefix},
        headers={"Content-Type": "application/json"},
        timeout=10,
    )
    r.raise_for_status()
    return r.json()


def api_signup(email: str, password: str, full_name: str = "Test User") -> dict:
    """
    Create a user via the signup API. Returns the JSON response.
    Raises on non-2xx.
    """
    r = requests.post(
        f"{BACKEND_URL.rstrip('/')}/auth/signup/",
        json={
            "identifier": email,
            "password": password,
            "full_name": full_name,
        },
        headers={"Content-Type": "application/json"},
        timeout=10,
    )
    r.raise_for_status()
    return r.json()


def unique_email() -> str:
    """Return a unique email for test user creation."""
    return f"test_{uuid.uuid4().hex[:12]}@example.com"


def wait_for_element(driver, by: str, value: str, timeout_sec: float = 5):
    """
    Poll for element to be present. Returns the element or raises.
    Simple implementation; consider explicit WebDriverWait for production.
    """
    deadline = time.time() + timeout_sec
    last = None
    while time.time() < deadline:
        try:
            el = driver.find_element(by, value)
            return el
        except Exception as e:
            last = e
        time.sleep(0.2)
    raise last  # type: ignore
