"""Property Hubs Group — Backend API Tests.
Covers: Auth (login/me/logout/refresh/lockout), Properties CRUD, Leads,
Public Inquiry, Customers, Staff, Dashboard stats.
"""
import os
import time
import uuid
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://hub-real-estate.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"

ADMIN_EMAIL = "superadmin@propertyhubs.com"
ADMIN_PASSWORD = "Admin@123"


# ---------- Fixtures ----------
@pytest.fixture(scope="session")
def anon_client():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


@pytest.fixture(scope="session")
def admin_client():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=15)
    if r.status_code != 200:
        pytest.skip(f"Admin login failed: {r.status_code} {r.text}")
    return s


# ---------- Health / Root ----------
def test_api_root(anon_client):
    r = anon_client.get(f"{API}/", timeout=10)
    assert r.status_code == 200
    data = r.json()
    assert data.get("status") == "ok"


# ---------- Auth ----------
class TestAuth:
    def test_login_success_sets_cookies(self, anon_client):
        s = requests.Session()
        r = s.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=15)
        assert r.status_code == 200
        data = r.json()
        assert data["email"] == ADMIN_EMAIL
        assert data["role"] == "super_admin"
        assert "id" in data and isinstance(data["id"], str)
        # httpOnly cookies
        cookie_names = {c.name for c in s.cookies}
        assert "access_token" in cookie_names, f"got {cookie_names}"
        assert "refresh_token" in cookie_names

    def test_me_with_cookie(self, admin_client):
        r = admin_client.get(f"{API}/auth/me", timeout=10)
        assert r.status_code == 200
        data = r.json()
        assert data["email"] == ADMIN_EMAIL
        assert data["role"] == "super_admin"
        # password_hash must NOT leak
        assert "password_hash" not in data
        assert "_id" not in data

    def test_me_without_cookie_401(self, anon_client):
        r = requests.get(f"{API}/auth/me", timeout=10)
        assert r.status_code == 401

    def test_login_wrong_password_401(self):
        r = requests.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": "wrongPW!!!"}, timeout=10)
        assert r.status_code == 401

    def test_refresh_endpoint(self):
        s = requests.Session()
        r = s.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=10)
        assert r.status_code == 200
        r2 = s.post(f"{API}/auth/refresh", timeout=10)
        assert r2.status_code == 200
        assert r2.json().get("ok") is True

    def test_logout_clears_session(self):
        s = requests.Session()
        s.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=10)
        r = s.post(f"{API}/auth/logout", timeout=10)
        assert r.status_code == 200
        # After logout, /me should return 401
        r2 = s.get(f"{API}/auth/me", timeout=10)
        assert r2.status_code == 401

    def test_brute_force_lockout(self):
        # Use unique email so we don't lock out real admin
        bad_email = f"lockout_{uuid.uuid4().hex[:8]}@example.com"
        s = requests.Session()
        codes = []
        # Fire enough attempts to overcome LB spread across proxy IPs (each
        # identifier is keyed on request.client.host:email, so we need >5 per
        # proxy pod).
        for _ in range(20):
            r = s.post(f"{API}/auth/login", json={"email": bad_email, "password": "wrongpass"}, timeout=10)
            codes.append(r.status_code)
        # First few are 401, after 5 fails per proxy IP should be 429
        assert 429 in codes, f"Expected 429 lockout within 20 attempts; got {codes}"


# ---------- Properties ----------
class TestProperties:
    def test_list_public(self, anon_client):
        r = anon_client.get(f"{API}/properties?limit=60", timeout=10)
        assert r.status_code == 200
        data = r.json()
        assert "items" in data and "total" in data
        assert data["total"] >= 6, f"expected seeded 6+ properties, got {data['total']}"
        # sanity check fields
        p = data["items"][0]
        assert "id" in p and "_id" not in p
        assert "title" in p and "price" in p

    def test_filter_by_city_bandra(self, anon_client):
        r = anon_client.get(f"{API}/properties?search=Bandra", timeout=10)
        assert r.status_code == 200
        items = r.json()["items"]
        assert len(items) >= 1
        # Bandra should appear in title/address/city
        assert any("bandra" in (p.get("title", "") + p.get("address", "") + p.get("city", "")).lower() for p in items)

    def test_filter_listing_type_rent(self, anon_client):
        r = anon_client.get(f"{API}/properties?listing_type=rent", timeout=10)
        assert r.status_code == 200
        for p in r.json()["items"]:
            assert p["listing_type"] == "rent"

    def test_get_property_detail(self, anon_client):
        lst = anon_client.get(f"{API}/properties?limit=1", timeout=10).json()["items"]
        pid = lst[0]["id"]
        r = anon_client.get(f"{API}/properties/{pid}", timeout=10)
        assert r.status_code == 200
        assert r.json()["id"] == pid

    def test_get_property_invalid_id(self, anon_client):
        r = anon_client.get(f"{API}/properties/nonexistent123", timeout=10)
        assert r.status_code == 404

    def test_create_requires_auth(self):
        r = requests.post(f"{API}/properties", json={"title": "x", "property_type": "flat", "price": 1, "address": "a", "city": "c"}, timeout=10)
        assert r.status_code == 401

    def test_property_crud_full_flow(self, admin_client):
        payload = {
            "title": "TEST_Property_" + uuid.uuid4().hex[:8],
            "description": "TEST description",
            "property_type": "flat",
            "listing_type": "sale",
            "price": 5000000,
            "address": "TEST Address",
            "city": "TestCity",
            "state": "TS",
            "bedrooms": 2,
            "bathrooms": 2,
            "area_sqft": 900,
        }
        # CREATE
        r = admin_client.post(f"{API}/properties", json=payload, timeout=10)
        assert r.status_code == 200, r.text
        created = r.json()
        assert created["title"] == payload["title"]
        assert "id" in created
        pid = created["id"]

        # GET
        rg = admin_client.get(f"{API}/properties/{pid}", timeout=10)
        assert rg.status_code == 200
        assert rg.json()["title"] == payload["title"]

        # UPDATE
        upd = dict(payload)
        upd["title"] = payload["title"] + "_UPDATED"
        upd["price"] = 6000000
        ru = admin_client.put(f"{API}/properties/{pid}", json=upd, timeout=10)
        assert ru.status_code == 200
        assert ru.json()["title"] == upd["title"]
        assert ru.json()["price"] == 6000000

        # DELETE
        rd = admin_client.delete(f"{API}/properties/{pid}", timeout=10)
        assert rd.status_code == 200
        # verify gone
        rgone = admin_client.get(f"{API}/properties/{pid}", timeout=10)
        assert rgone.status_code == 404


# ---------- Leads / Inquiry ----------
class TestLeadsAndInquiry:
    def test_public_inquiry_creates_lead(self, admin_client):
        # Count before
        before = admin_client.get(f"{API}/leads", timeout=10).json()
        n_before = len(before) if isinstance(before, list) else 0
        # Public inquiry (no auth)
        payload = {
            "name": "TEST_Inquiry_" + uuid.uuid4().hex[:6],
            "email": "test_inq@example.com",
            "phone": "9998887771",
            "property_title": "TEST Property",
            "message": "Please contact me",
        }
        r = requests.post(f"{API}/inquiries", json=payload, timeout=10)
        assert r.status_code == 200
        assert r.json().get("ok") is True
        # Verify lead appears
        after = admin_client.get(f"{API}/leads", timeout=10).json()
        assert len(after) >= n_before + 1
        assert any(lead.get("name") == payload["name"] for lead in after)

    def test_list_leads_requires_auth(self):
        r = requests.get(f"{API}/leads", timeout=10)
        assert r.status_code == 401

    def test_lead_crud(self, admin_client):
        payload = {
            "name": "TEST_Lead_" + uuid.uuid4().hex[:6],
            "phone": "9876543210",
            "email": "lead@example.com",
            "source": "manual",
            "stage": "new",
            "notes": "test",
        }
        r = admin_client.post(f"{API}/leads", json=payload, timeout=10)
        assert r.status_code == 200, r.text
        lid = r.json()["id"]

        # Update stage
        upd = dict(payload)
        upd["stage"] = "qualified"
        ru = admin_client.put(f"{API}/leads/{lid}", json=upd, timeout=10)
        assert ru.status_code == 200
        assert ru.json()["stage"] == "qualified"

        # Filter by stage
        rf = admin_client.get(f"{API}/leads?stage=qualified", timeout=10)
        assert rf.status_code == 200
        assert any(lead["id"] == lid for lead in rf.json())

        # Delete
        rd = admin_client.delete(f"{API}/leads/{lid}", timeout=10)
        assert rd.status_code == 200


# ---------- Customers ----------
class TestCustomers:
    def test_customer_crud(self, admin_client):
        payload = {
            "name": "TEST_Customer_" + uuid.uuid4().hex[:6],
            "phone": "9000000001",
            "email": "cust@example.com",
            "customer_type": "buyer",
            "city": "Mumbai",
        }
        r = admin_client.post(f"{API}/customers", json=payload, timeout=10)
        assert r.status_code == 200, r.text
        cid = r.json()["id"]

        # List
        rl = admin_client.get(f"{API}/customers", timeout=10)
        assert rl.status_code == 200
        assert any(c["id"] == cid for c in rl.json())

        # Update
        upd = dict(payload)
        upd["notes"] = "VIP"
        ru = admin_client.put(f"{API}/customers/{cid}", json=upd, timeout=10)
        assert ru.status_code == 200
        assert ru.json()["notes"] == "VIP"

        # Delete
        rd = admin_client.delete(f"{API}/customers/{cid}", timeout=10)
        assert rd.status_code == 200


# ---------- Staff ----------
class TestStaff:
    def test_staff_list_requires_role(self):
        r = requests.get(f"{API}/staff", timeout=10)
        assert r.status_code == 401

    def test_staff_crud(self, admin_client):
        payload = {
            "name": "TEST_Staff_" + uuid.uuid4().hex[:6],
            "email": f"staff_{uuid.uuid4().hex[:6]}@example.com",
            "phone": "9000000002",
            "role": "sales_executive",
            "designation": "SE",
            "department": "Sales",
        }
        r = admin_client.post(f"{API}/staff", json=payload, timeout=10)
        assert r.status_code == 200, r.text
        sid = r.json()["id"]

        rl = admin_client.get(f"{API}/staff", timeout=10)
        assert rl.status_code == 200
        assert any(s["id"] == sid for s in rl.json())

        rd = admin_client.delete(f"{API}/staff/{sid}", timeout=10)
        assert rd.status_code == 200


# ---------- Dashboard ----------
class TestDashboard:
    def test_dashboard_stats(self, admin_client):
        r = admin_client.get(f"{API}/dashboard/stats", timeout=15)
        assert r.status_code == 200
        data = r.json()
        for k in ["total_properties", "active_listings", "total_leads",
                  "today_leads", "total_customers", "total_staff",
                  "converted_leads", "monthly_revenue", "pipeline",
                  "property_types", "recent_leads"]:
            assert k in data, f"missing key: {k}"
        assert isinstance(data["pipeline"], dict)
        assert isinstance(data["recent_leads"], list)
        assert data["total_properties"] >= 6

    def test_dashboard_requires_auth(self):
        r = requests.get(f"{API}/dashboard/stats", timeout=10)
        assert r.status_code == 401



# ---------- Reports (iteration 2) ----------
class TestReports:
    def test_reports_summary_requires_auth(self):
        r = requests.get(f"{API}/reports/summary", timeout=10)
        assert r.status_code == 401

    def test_reports_summary_super_admin(self, admin_client):
        r = admin_client.get(f"{API}/reports/summary", timeout=15)
        assert r.status_code == 200, r.text
        data = r.json()
        for k in ["labels", "leads_series", "revenue_series", "sources",
                  "sales", "branches", "attendance", "totals", "generated_at"]:
            assert k in data, f"missing key: {k}"
        # 6 months of buckets
        assert isinstance(data["labels"], list) and len(data["labels"]) == 6
        assert len(data["leads_series"]) == 6
        assert len(data["revenue_series"]) == 6
        # sources / sales structure
        assert set(data["sources"].keys()) >= {"website", "manual", "facebook", "whatsapp"}
        for lt in ["sale", "rent", "lease"]:
            assert lt in data["sales"]
            for st in ["available", "sold", "pending", "rented"]:
                assert st in data["sales"][lt]
        # attendance keys
        for st in ["active", "onboarding", "on_leave", "terminated"]:
            assert st in data["attendance"]
        # totals
        totals = data["totals"]
        for k in ["total_leads", "converted", "conversion_rate",
                  "revenue_6mo", "total_properties", "total_customers", "total_staff"]:
            assert k in totals
        assert isinstance(totals["total_properties"], int)
        assert totals["total_properties"] >= 6

    def test_reports_summary_forbidden_for_customer(self, anon_client):
        # Register a customer role (unique email) and try to access reports
        s = requests.Session()
        s.headers.update({"Content-Type": "application/json"})
        email = f"cust_{uuid.uuid4().hex[:8]}@example.com"
        reg = s.post(f"{API}/auth/register", json={
            "email": email, "password": "Passw0rd!", "name": "TEST Customer",
            "role": "customer"
        }, timeout=10)
        assert reg.status_code == 200, reg.text
        # Cookies should be set on the session
        r = s.get(f"{API}/reports/summary", timeout=10)
        assert r.status_code == 403, f"expected 403 for customer, got {r.status_code} {r.text}"


# ---------- Public Enquiry payload shape (iteration 2) ----------
class TestPublicEnquiry:
    def test_enquiry_form_shape_creates_lead(self, admin_client):
        # EnquiryForm posts: {name, phone, email, message, property_title}
        unique = "TEST_Enq_" + uuid.uuid4().hex[:6]
        payload = {
            "name": unique,
            "phone": "9998887772",
            "email": "enq@example.com",
            "message": "Please share options in Vasai",
            "property_title": "Looking to buy · City: Vasai · Budget: 45L – 60L",
        }
        r = requests.post(f"{API}/inquiries", json=payload, timeout=10)
        assert r.status_code == 200, r.text
        assert r.json().get("ok") is True
        # verify lead created with source=website and interest=property_title
        leads = admin_client.get(f"{API}/leads", timeout=10).json()
        found = [ld for ld in leads if ld.get("name") == unique]
        assert found, f"lead {unique} not created"
        lead = found[0]
        assert lead.get("source") == "website"
        assert lead.get("interest") == payload["property_title"]
        assert lead.get("stage") == "new"

    def test_enquiry_minimal_no_email(self):
        # email is optional
        payload = {
            "name": "TEST_Enq_min_" + uuid.uuid4().hex[:6],
            "phone": "9998887773",
            "property_title": "General enquiry",
            "message": "",
        }
        r = requests.post(f"{API}/inquiries", json=payload, timeout=10)
        assert r.status_code == 200, r.text
