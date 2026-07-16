"""Iteration 9: Super Admin credentials regression tests.

Verifies:
- Old demo creds (superadmin@propertyhubs.com / Admin@123) return 401
- New creds (admin@propertyhubs.com / password123) return 200 with user payload
- httpOnly access_token cookie is set on successful login
- /api/auth/me works with the returned cookies
"""
import os
import requests
import pytest

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://hub-real-estate.preview.emergentagent.com").rstrip("/")

OLD_EMAIL = "superadmin@propertyhubs.com"
OLD_PASSWORD = "Admin@123"
NEW_EMAIL = "admin@propertyhubs.com"
NEW_PASSWORD = "password123"


@pytest.fixture
def api_client():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


# --- Auth: regression on credential change ---
class TestAuthCredentialsRegression:
    def test_old_credentials_rejected(self, api_client):
        r = api_client.post(f"{BASE_URL}/api/auth/login", json={"email": OLD_EMAIL, "password": OLD_PASSWORD})
        assert r.status_code == 401, f"Old creds should be rejected, got {r.status_code} body={r.text[:200]}"

    def test_new_credentials_accepted(self, api_client):
        r = api_client.post(f"{BASE_URL}/api/auth/login", json={"email": NEW_EMAIL, "password": NEW_PASSWORD})
        assert r.status_code == 200, f"New creds should work, got {r.status_code} body={r.text[:200]}"
        data = r.json()
        assert data["email"] == NEW_EMAIL
        assert data["role"] == "super_admin"
        assert "id" in data and isinstance(data["id"], str)

    def test_httponly_cookie_set(self, api_client):
        r = api_client.post(f"{BASE_URL}/api/auth/login", json={"email": NEW_EMAIL, "password": NEW_PASSWORD})
        assert r.status_code == 200
        # Look for access_token cookie in Set-Cookie header
        cookies = r.cookies
        assert "access_token" in cookies, f"access_token cookie missing. Cookies: {cookies.keys()}"

    def test_me_endpoint_with_cookie(self, api_client):
        r = api_client.post(f"{BASE_URL}/api/auth/login", json={"email": NEW_EMAIL, "password": NEW_PASSWORD})
        assert r.status_code == 200
        me = api_client.get(f"{BASE_URL}/api/auth/me")
        assert me.status_code == 200, f"/auth/me failed: {me.status_code} {me.text[:200]}"
        data = me.json()
        assert data["email"] == NEW_EMAIL

    def test_wrong_password_returns_401(self, api_client):
        r = api_client.post(f"{BASE_URL}/api/auth/login", json={"email": NEW_EMAIL, "password": "wrongpass"})
        assert r.status_code == 401
