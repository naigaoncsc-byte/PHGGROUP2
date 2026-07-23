"""
Iteration 14 — Backend tests for POST /api/auth/change-password
Covers:
  1) Requires auth (401 without cookie)
  2) wrong current_password → 401
  3) new_password < 8 chars → 400
  4) new_password == current_password → 400
  5) valid change → 200; login with NEW password → 200; login with OLD password → 401
  6) A non-super_admin user (sales_executive) can change own password
  7) Changing user A password does NOT affect user B
Also asserts the super_admin password is restored to the original at end.
"""
import os
import time
import uuid
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/") or None
assert BASE_URL, "REACT_APP_BACKEND_URL not set"

ADMIN_EMAIL = "admin@propertyhubs.com"
ADMIN_PASSWORD = "PhG@2026#Launch!7Q"

# ---------- helpers ----------
def _session_login(email: str, password: str) -> requests.Session:
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": password}, timeout=15)
    assert r.status_code == 200, f"login failed for {email}: {r.status_code} {r.text}"
    return s


def _try_login(email: str, password: str):
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": password}, timeout=15)
    return r


# ---------- fixtures ----------
@pytest.fixture(scope="module")
def admin_session():
    return _session_login(ADMIN_EMAIL, ADMIN_PASSWORD)


@pytest.fixture(scope="module")
def sales_user(admin_session):
    """Create a fresh sales_executive user for testing password change on non-admin roles."""
    unique = uuid.uuid4().hex[:8]
    email = f"TEST_sales_{unique}@propertyhubs.com"
    password = "SalesPass@123"
    # register endpoint requires no auth but sets cookies for the new user; use requests directly
    r = requests.post(
        f"{BASE_URL}/api/auth/register",
        json={"email": email, "password": password, "name": "TEST Sales Exec",
              "role": "sales_executive", "phone": "9999999999", "branch": "Vasai"},
        timeout=15,
    )
    assert r.status_code == 200, f"register failed: {r.status_code} {r.text}"
    return {"email": email, "password": password}


# ---------- tests ----------
class TestChangePasswordAuth:
    def test_change_password_requires_auth(self):
        r = requests.post(
            f"{BASE_URL}/api/auth/change-password",
            json={"current_password": "x", "new_password": "yyyyyyyy"},
            timeout=15,
        )
        assert r.status_code == 401, f"expected 401, got {r.status_code} {r.text}"


class TestChangePasswordValidation:
    def test_wrong_current_password(self, admin_session):
        r = admin_session.post(
            f"{BASE_URL}/api/auth/change-password",
            json={"current_password": "WrongPassword!123", "new_password": "SomeNewPass@2026"},
            timeout=15,
        )
        assert r.status_code == 401
        assert "current password is incorrect" in r.json().get("detail", "").lower()

    def test_short_new_password(self, admin_session):
        r = admin_session.post(
            f"{BASE_URL}/api/auth/change-password",
            json={"current_password": ADMIN_PASSWORD, "new_password": "short"},
            timeout=15,
        )
        assert r.status_code == 400
        assert "at least 8" in r.json().get("detail", "").lower()

    def test_same_as_current(self, admin_session):
        r = admin_session.post(
            f"{BASE_URL}/api/auth/change-password",
            json={"current_password": ADMIN_PASSWORD, "new_password": ADMIN_PASSWORD},
            timeout=15,
        )
        assert r.status_code == 400
        assert "different" in r.json().get("detail", "").lower()


class TestChangePasswordHappyPath:
    """Rotate super_admin password, verify old fails / new works, then rotate back."""

    def test_full_rotate_and_restore(self):
        temp_password = "TempRotate@2026Test!"

        # Fresh session to avoid coupling with other fixtures
        s = _session_login(ADMIN_EMAIL, ADMIN_PASSWORD)
        r = s.post(
            f"{BASE_URL}/api/auth/change-password",
            json={"current_password": ADMIN_PASSWORD, "new_password": temp_password},
            timeout=15,
        )
        assert r.status_code == 200
        body = r.json()
        assert body.get("ok") is True
        assert "password changed" in body.get("message", "").lower()

        # OLD password should now fail
        # NOTE: login has brute-force lockout after 5 fails. Just one attempt here.
        r_old = _try_login(ADMIN_EMAIL, ADMIN_PASSWORD)
        assert r_old.status_code == 401, f"OLD pw should fail, got {r_old.status_code}"

        # NEW password should succeed
        r_new = _try_login(ADMIN_EMAIL, temp_password)
        assert r_new.status_code == 200, f"NEW pw should work, got {r_new.status_code} {r_new.text}"

        # RESTORE: rotate back to the canonical admin password
        s2 = _session_login(ADMIN_EMAIL, temp_password)
        r_restore = s2.post(
            f"{BASE_URL}/api/auth/change-password",
            json={"current_password": temp_password, "new_password": ADMIN_PASSWORD},
            timeout=15,
        )
        assert r_restore.status_code == 200, f"restore failed: {r_restore.status_code} {r_restore.text}"

        # Sanity — canonical password logs in again
        r_final = _try_login(ADMIN_EMAIL, ADMIN_PASSWORD)
        assert r_final.status_code == 200, "canonical admin password not restored!"


class TestChangePasswordNonAdmin:
    def test_sales_executive_can_change_own_password(self, sales_user):
        s = _session_login(sales_user["email"], sales_user["password"])
        new_pw = "SalesNewPass@456"
        r = s.post(
            f"{BASE_URL}/api/auth/change-password",
            json={"current_password": sales_user["password"], "new_password": new_pw},
            timeout=15,
        )
        assert r.status_code == 200, f"{r.status_code} {r.text}"
        # Verify new password works, old fails
        assert _try_login(sales_user["email"], new_pw).status_code == 200
        assert _try_login(sales_user["email"], sales_user["password"]).status_code == 401
        # keep new_pw on the fixture for the isolation test
        sales_user["password"] = new_pw


class TestChangePasswordIsolation:
    def test_admin_change_does_not_affect_sales_user(self, sales_user):
        """Rotate admin password, ensure sales_user login still works, then restore."""
        temp_password = "IsolationTemp@2026!"

        s_admin = _session_login(ADMIN_EMAIL, ADMIN_PASSWORD)
        r = s_admin.post(
            f"{BASE_URL}/api/auth/change-password",
            json={"current_password": ADMIN_PASSWORD, "new_password": temp_password},
            timeout=15,
        )
        assert r.status_code == 200

        # sales_user login should still work with its CURRENT password (last set in prev test)
        r_sales = _try_login(sales_user["email"], sales_user["password"])
        assert r_sales.status_code == 200, "Other user's password was affected by admin change!"

        # Restore admin
        s2 = _session_login(ADMIN_EMAIL, temp_password)
        r_restore = s2.post(
            f"{BASE_URL}/api/auth/change-password",
            json={"current_password": temp_password, "new_password": ADMIN_PASSWORD},
            timeout=15,
        )
        assert r_restore.status_code == 200
        assert _try_login(ADMIN_EMAIL, ADMIN_PASSWORD).status_code == 200


# ---------- Final safety net: ensures admin pw is restored no matter what ----------
def test_zzz_final_admin_password_intact():
    """Run last (alphabetical) to double-check the canonical admin password still works."""
    r = _try_login(ADMIN_EMAIL, ADMIN_PASSWORD)
    assert r.status_code == 200, "CRITICAL: super_admin password not restored to canonical value!"
