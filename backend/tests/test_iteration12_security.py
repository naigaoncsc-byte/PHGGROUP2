"""
Iteration 12 — Security tests for admin login credential hiding + regression.
Covers:
- New strong password login (200)
- Old credentials rejected (401)
- httpOnly auth cookie set on login
- /api/auth/me returns super_admin
- Public login page HTML does not leak demo credentials
"""
import os
import re
import requests
import pytest

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://hub-real-estate.preview.emergentagent.com").rstrip("/")

NEW_EMAIL = "admin@propertyhubs.com"
NEW_PW = "PhG@2026#Launch!7Q"


@pytest.fixture
def api():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


# ---------- Auth: positive ----------
class TestAuthNewCredentials:
    def test_login_success_and_cookie(self, api):
        r = api.post(f"{BASE_URL}/api/auth/login",
                     json={"email": NEW_EMAIL, "password": NEW_PW})
        assert r.status_code == 200, f"expected 200, got {r.status_code}: {r.text}"
        body = r.json()
        assert body["email"] == NEW_EMAIL
        assert body["role"] == "super_admin"
        # httpOnly cookie must be set
        set_cookie = r.headers.get("set-cookie", "")
        assert "access_token" in set_cookie.lower() or "token" in set_cookie.lower(), \
            f"no auth cookie in Set-Cookie: {set_cookie}"
        assert "httponly" in set_cookie.lower(), f"cookie not httpOnly: {set_cookie}"

    def test_me_returns_super_admin(self, api):
        r = api.post(f"{BASE_URL}/api/auth/login",
                     json={"email": NEW_EMAIL, "password": NEW_PW})
        assert r.status_code == 200
        me = api.get(f"{BASE_URL}/api/auth/me")
        assert me.status_code == 200, f"/me failed: {me.status_code} {me.text}"
        data = me.json()
        assert data["email"] == NEW_EMAIL
        assert data["role"] == "super_admin"


# ---------- Auth: regression (OLD creds must be rejected) ----------
class TestAuthOldCredentialsRejected:
    def test_old_password123_rejected(self, api):
        r = api.post(f"{BASE_URL}/api/auth/login",
                     json={"email": NEW_EMAIL, "password": "password123"})
        assert r.status_code == 401, f"OLD pw 'password123' should be 401, got {r.status_code}: {r.text}"

    def test_old_superadmin_rejected(self, api):
        r = api.post(f"{BASE_URL}/api/auth/login",
                     json={"email": "superadmin@propertyhubs.com", "password": "Admin@123"})
        assert r.status_code == 401, f"OLD superadmin should be 401, got {r.status_code}: {r.text}"

    def test_wrong_password_rejected(self, api):
        r = api.post(f"{BASE_URL}/api/auth/login",
                     json={"email": NEW_EMAIL, "password": "totally-wrong-pw"})
        assert r.status_code == 401


# ---------- Public login page (HTML) must NOT leak credentials ----------
class TestLoginPageNoLeak:
    FORBIDDEN = [
        "password123",
        "PhG@2026#Launch!7Q",
        "Admin@123",
        "superadmin@propertyhubs.com",
        "admin@propertyhubs.com",
    ]

    def test_admin_login_html_no_secrets(self, api):
        r = api.get(f"{BASE_URL}/admin/login")
        assert r.status_code == 200
        html = r.text
        for s in self.FORBIDDEN:
            assert s not in html, f"LEAK: {s!r} present in /admin/login HTML"

    def test_admin_login_js_bundle_no_secrets(self, api):
        # find main JS bundles from shell
        r = api.get(f"{BASE_URL}/admin/login")
        assert r.status_code == 200
        srcs = re.findall(r'src="(/static/js/[^"]+\.js)"', r.text)
        assert srcs, "no JS bundles referenced from /admin/login shell"
        for src in srcs:
            js = api.get(f"{BASE_URL}{src}")
            if js.status_code != 200:
                continue
            body = js.text
            for s in ["password123", "PhG@2026#Launch!7Q", "Admin@123"]:
                assert s not in body, f"LEAK: {s!r} present in JS bundle {src}"
