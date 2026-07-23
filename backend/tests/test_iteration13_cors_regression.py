"""
Iteration 13 — CORS deployment fix verification + full backend regression.

Focus:
 (1) Preflight OPTIONS on /api/auth/login with arbitrary Origin returns 200/204
     with proper Access-Control-Allow-* headers and credentials support.
 (2) Auth regression: valid login sets httpOnly access_token cookie w/
     SameSite=none Secure. Wrong / old password → 401.
 (3) Sanity regression on core endpoints touched in iterations 6-12.
"""
import os
import io
import requests
import pytest

# Load REACT_APP_BACKEND_URL from frontend/.env if not set in env
def _load_backend_url():
    if os.environ.get("REACT_APP_BACKEND_URL"):
        return os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
    fp = "/app/frontend/.env"
    if os.path.exists(fp):
        for line in open(fp):
            if line.startswith("REACT_APP_BACKEND_URL"):
                return line.split("=", 1)[1].strip().strip('"').rstrip("/")
    raise RuntimeError("REACT_APP_BACKEND_URL not set")

BASE_URL = _load_backend_url()
ADMIN_EMAIL = "admin@propertyhubs.com"
ADMIN_PASSWORD = "PhG@2026#Launch!7Q"
ARBITRARY_ORIGIN = "https://propertyhubsgroup.com"


# ---------------- Fixtures ----------------
@pytest.fixture(scope="session")
def api():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


@pytest.fixture(scope="session")
def auth_session(api):
    r = api.post(f"{BASE_URL}/api/auth/login",
                 json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    if r.status_code != 200:
        pytest.skip(f"Login failed with new admin creds: {r.status_code} {r.text}")
    assert "access_token" in r.cookies
    return api


# ---------------- CORS ----------------
class TestCORSFix:
    def test_preflight_options_login_arbitrary_origin(self, api):
        r = requests.options(
            f"{BASE_URL}/api/auth/login",
            headers={
                "Origin": ARBITRARY_ORIGIN,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        assert r.status_code in (200, 204), f"preflight got {r.status_code}: {r.text}"
        allow_origin = r.headers.get("access-control-allow-origin", "")
        allow_methods = r.headers.get("access-control-allow-methods", "")
        allow_headers = r.headers.get("access-control-allow-headers", "")
        allow_creds = r.headers.get("access-control-allow-credentials", "")
        # Must reflect origin (needed for credentialed requests) OR be wildcard
        assert allow_origin in (ARBITRARY_ORIGIN, "*"), f"allow-origin={allow_origin!r}"
        assert "POST" in allow_methods.upper() or "*" in allow_methods
        assert "content-type" in allow_headers.lower() or "*" in allow_headers
        # When wildcard-regex is used, credentials must be true so cookies work
        if allow_origin == ARBITRARY_ORIGIN:
            assert allow_creds.lower() == "true", \
                "must set allow-credentials:true when reflecting origin"

    def test_preflight_options_frontend_origin(self, api):
        origin = "https://hub-real-estate.preview.emergentagent.com"
        r = requests.options(
            f"{BASE_URL}/api/dashboard/stats",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "content-type,authorization",
            },
        )
        assert r.status_code in (200, 204)
        assert r.headers.get("access-control-allow-origin") in (origin, "*")

    def test_credentialed_post_login_with_arbitrary_origin(self):
        # Simulate cross-origin POST from arbitrary origin — should succeed and
        # not be blocked at CORS layer (the browser blocks, but server should
        # send correct headers).
        r = requests.post(
            f"{BASE_URL}/api/auth/login",
            json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
            headers={"Origin": ARBITRARY_ORIGIN, "Content-Type": "application/json"},
        )
        assert r.status_code == 200
        assert r.headers.get("access-control-allow-origin") in (ARBITRARY_ORIGIN, "*")


# ---------------- Auth regression ----------------
class TestAuthRegression:
    def test_login_success_sets_httponly_cookie(self, api):
        r = api.post(f"{BASE_URL}/api/auth/login",
                     json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
        assert r.status_code == 200
        data = r.json()
        # Login returns the UserOut directly
        assert data["email"] == ADMIN_EMAIL
        assert data["role"] == "super_admin"
        # cookie assertions
        cookies_hdr = r.headers.get("set-cookie", "").lower()
        assert "access_token=" in cookies_hdr
        assert "httponly" in cookies_hdr
        assert "samesite=none" in cookies_hdr
        assert "secure" in cookies_hdr

    def test_login_wrong_password_401(self, api):
        r = requests.post(f"{BASE_URL}/api/auth/login",
                          json={"email": ADMIN_EMAIL, "password": "WrongPass!123"})
        assert r.status_code == 401

    @pytest.mark.parametrize("old_pw", ["password123", "Admin@123", "superadmin"])
    def test_old_passwords_rejected(self, old_pw):
        r = requests.post(f"{BASE_URL}/api/auth/login",
                          json={"email": ADMIN_EMAIL, "password": old_pw})
        assert r.status_code == 401, f"old pw {old_pw!r} should not work"

    def test_auth_me_returns_super_admin(self, auth_session):
        r = auth_session.get(f"{BASE_URL}/api/auth/me")
        assert r.status_code == 200
        assert r.json()["role"] == "super_admin"


# ---------------- Endpoint regression ----------------
class TestDashboard:
    def test_dashboard_stats(self, auth_session):
        r = auth_session.get(f"{BASE_URL}/api/dashboard/stats")
        assert r.status_code == 200
        d = r.json()
        # spot-check known keys
        for k in ("total_leads", "total_properties", "total_customers"):
            assert k in d, f"missing key {k} in dashboard stats: {list(d.keys())}"


class TestLeads:
    def test_list_leads(self, auth_session):
        r = auth_session.get(f"{BASE_URL}/api/leads")
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_create_lead(self, auth_session):
        payload = {
            "name": "TEST_CORS Lead",
            "phone": "9876543210",
            "email": "test_cors_lead@example.com",
            "source": "website",
            "requirement": "2BHK rent",
        }
        r = auth_session.post(f"{BASE_URL}/api/leads", json=payload)
        assert r.status_code in (200, 201), r.text
        lead = r.json()
        assert lead["name"] == payload["name"]
        # GET-verify
        lid = lead.get("id") or lead.get("_id")
        r2 = auth_session.get(f"{BASE_URL}/api/leads")
        ids = [l.get("id") or l.get("_id") for l in r2.json()]
        assert lid in ids


class TestProperties:
    def test_list_properties(self, auth_session):
        r = auth_session.get(f"{BASE_URL}/api/properties")
        assert r.status_code == 200

    def test_create_property_with_sourcing(self, auth_session):
        payload = {
            "title": "TEST_CORS Villa",
            "description": "regression",
            "property_type": "villa",
            "listing_type": "sale",
            "price": 15000000,
            "bedrooms": 3,
            "bathrooms": 3,
            "area_sqft": 2000,
            "address": "Powai, Mumbai",
            "city": "Mumbai",
            "state": "MH",
            "owner_name": "TEST Owner",
            "owner_mobile": "9123456780",
            "sourcing_manager_name": "TEST Manager",
            "sourcing_manager_mobile": "9123456781",
        }
        r = auth_session.post(f"{BASE_URL}/api/properties", json=payload)
        assert r.status_code in (200, 201), r.text
        p = r.json()
        assert p["owner_name"] == "TEST Owner"
        assert p["sourcing_manager_mobile"] == "9123456781"


class TestCustomers:
    def test_list_customers(self, auth_session):
        r = auth_session.get(f"{BASE_URL}/api/customers")
        assert r.status_code == 200


class TestCallLogs:
    def test_call_log_crud(self, auth_session):
        # need a lead id first
        leads = auth_session.get(f"{BASE_URL}/api/leads").json()
        if not leads:
            pytest.skip("no leads")
        lead_id = leads[0].get("id") or leads[0].get("_id")
        payload = {
            "entity_type": "lead",
            "entity_id": lead_id,
            "call_date": "2026-01-15",
            "duration_minutes": 2,
            "outcome": "follow_up",
            "notes": "TEST_CORS call log",
        }
        r = auth_session.post(f"{BASE_URL}/api/call-logs", json=payload)
        assert r.status_code in (200, 201), r.text
        cid = r.json().get("id") or r.json().get("_id")

        r2 = auth_session.get(f"{BASE_URL}/api/call-logs",
                              params={"entity_type": "lead", "entity_id": lead_id})
        assert r2.status_code == 200
        ids = [c.get("id") or c.get("_id") for c in r2.json()]
        assert cid in ids

        r3 = auth_session.delete(f"{BASE_URL}/api/call-logs/{cid}")
        assert r3.status_code in (200, 204)


class TestReports:
    def test_staff_report(self, auth_session):
        r = auth_session.get(f"{BASE_URL}/api/reports/staff")
        assert r.status_code == 200

    def test_staff_report_filters(self, auth_session):
        r = auth_session.get(f"{BASE_URL}/api/reports/staff",
                             params={"role": "sales_executive"})
        assert r.status_code == 200

    def test_staff_report_export_xlsx(self, auth_session):
        r = auth_session.get(f"{BASE_URL}/api/reports/staff/export")
        assert r.status_code == 200
        ct = r.headers.get("content-type", "")
        assert "spreadsheet" in ct or "excel" in ct or "octet-stream" in ct, \
            f"unexpected content-type: {ct}"
        assert len(r.content) > 100


class TestCalendar:
    def test_followups(self, auth_session):
        r = auth_session.get(f"{BASE_URL}/api/calendar/followups")
        assert r.status_code == 200


class TestLegal:
    def test_upcoming_renewals(self, auth_session):
        r = auth_session.get(f"{BASE_URL}/api/legal/agreements/upcoming-renewals")
        assert r.status_code == 200
        data = r.json()
        # returns {count, days_horizon, items:[...]}
        assert "items" in data and isinstance(data["items"], list)

    def test_create_rent_agreement_with_renewal_date(self, auth_session):
        payload = {
            "agreement_type": "rent",
            "party_first_name": "TEST_CORS Owner",
            "party_first_address": "Mumbai",
            "party_first_pan": "ABCDE1234F",
            "party_first_mobile": "9111122223",
            "party_second_name": "TEST_CORS Tenant",
            "party_second_address": "Mumbai",
            "party_second_pan": "FGHIJ5678K",
            "party_second_mobile": "9333344445",
            "property_address": "Test Property, Mumbai",
            "property_type": "flat",
            "property_area_sqft": 850,
            "consideration": 25000,
            "security_deposit": 50000,
            "duration_months": 11,
            "renewal_date": "2027-01-01",
            "place": "Vasai",
            "agreement_date": "2026-01-15",
        }
        r = auth_session.post(f"{BASE_URL}/api/legal/agreements", json=payload)
        assert r.status_code in (200, 201), r.text
        agr = r.json()
        assert agr.get("renewal_date") == "2027-01-01"
