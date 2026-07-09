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


# ---------- Legal Agreements (iteration 3) ----------
def _sample_agreement(a_type="sale"):
    return {
        "agreement_type": a_type,
        "party_first_name": "TEST_Party1 " + uuid.uuid4().hex[:5],
        "party_first_address": "Flat 1, Test Bldg, Vasai",
        "party_first_pan": "ABCDE1234F",
        "party_second_name": "TEST_Party2 " + uuid.uuid4().hex[:5],
        "party_second_address": "Flat 2, Test Bldg, Vasai",
        "party_second_pan": "XYZDE9876Q",
        "property_address": "Shop 06, Ramdev Park, Naigaon East",
        "property_type": "flat",
        "property_area_sqft": 900,
        "property_description": "2 BHK east facing",
        "consideration": 5500000 if a_type == "sale" else 25000,
        "security_deposit": 0 if a_type == "sale" else 150000,
        "duration_months": 11,
        "possession_date": "01-Mar-2026",
        "place": "Vasai",
        "agreement_date": "2026-01-15",
        "witness_1": "TEST_Witness1",
        "witness_2": "TEST_Witness2",
        "custom_terms": "Parking bay P-12 included.\nSociety transfer charges by seller.",
    }


class TestLegalAgreements:
    def test_create_requires_auth(self):
        r = requests.post(f"{API}/legal/agreements", json=_sample_agreement(), timeout=10)
        assert r.status_code == 401

    def test_create_sale_agreement(self, admin_client):
        r = admin_client.post(f"{API}/legal/agreements", json=_sample_agreement("sale"), timeout=15)
        assert r.status_code == 200, r.text
        data = r.json()
        assert "id" in data and "_id" not in data
        assert data["agreement_type"] == "sale"
        # agreement_no format PHG/SA/YYYY/NNNN
        an = data["agreement_no"]
        assert an.startswith("PHG/SA/"), f"got {an}"
        parts = an.split("/")
        assert len(parts) == 4
        assert parts[2].isdigit() and len(parts[2]) == 4  # year
        assert parts[3].isdigit() and len(parts[3]) == 4  # counter
        # persist ID for later tests
        pytest.saved_sale_id = data["id"]
        pytest.saved_sale_no = an

    def test_agreement_no_auto_increments_sale(self, admin_client):
        # Get current highest sale count via list
        r1 = admin_client.post(f"{API}/legal/agreements", json=_sample_agreement("sale"), timeout=15)
        assert r1.status_code == 200
        r2 = admin_client.post(f"{API}/legal/agreements", json=_sample_agreement("sale"), timeout=15)
        assert r2.status_code == 200
        n1 = int(r1.json()["agreement_no"].split("/")[-1])
        n2 = int(r2.json()["agreement_no"].split("/")[-1])
        assert n2 == n1 + 1, f"expected consecutive, got {n1} and {n2}"

    def test_create_rent_and_ll_have_correct_prefix(self, admin_client):
        r_rent = admin_client.post(f"{API}/legal/agreements", json=_sample_agreement("rent"), timeout=15)
        assert r_rent.status_code == 200
        assert r_rent.json()["agreement_no"].startswith("PHG/RA/")
        r_ll = admin_client.post(f"{API}/legal/agreements", json=_sample_agreement("leave_license"), timeout=15)
        assert r_ll.status_code == 200
        assert r_ll.json()["agreement_no"].startswith("PHG/LL/")

    def test_customer_forbidden_from_create(self):
        s = requests.Session()
        s.headers.update({"Content-Type": "application/json"})
        email = f"cust_leg_{uuid.uuid4().hex[:6]}@example.com"
        reg = s.post(f"{API}/auth/register", json={
            "email": email, "password": "Passw0rd!", "name": "TEST Legal Customer",
            "role": "customer"
        }, timeout=10)
        assert reg.status_code == 200
        r = s.post(f"{API}/legal/agreements", json=_sample_agreement(), timeout=10)
        assert r.status_code == 403

    def test_list_agreements(self, admin_client):
        r = admin_client.get(f"{API}/legal/agreements", timeout=10)
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list) and len(data) >= 1
        assert all("_id" not in d and "id" in d for d in data)

    def test_list_agreements_filter_by_type(self, admin_client):
        r = admin_client.get(f"{API}/legal/agreements?agreement_type=sale", timeout=10)
        assert r.status_code == 200
        data = r.json()
        for d in data:
            assert d["agreement_type"] == "sale"

    def test_list_agreements_search(self, admin_client):
        # search by PHG/SA prefix returns >=1
        r = admin_client.get(f"{API}/legal/agreements?search=PHG", timeout=10)
        assert r.status_code == 200
        assert len(r.json()) >= 1

    def _extract_pdf_text(self, pdf_bytes: bytes) -> str:
        from io import BytesIO
        from pypdf import PdfReader
        reader = PdfReader(BytesIO(pdf_bytes))
        return "\n".join(page.extract_text() or "" for page in reader.pages)

    def test_pdf_endpoint_returns_valid_pdf(self, admin_client):
        aid = getattr(pytest, "saved_sale_id", None)
        if not aid:
            c = admin_client.post(f"{API}/legal/agreements", json=_sample_agreement("sale"), timeout=15).json()
            aid = c["id"]
        r = admin_client.get(f"{API}/legal/agreements/{aid}/pdf", timeout=30)
        assert r.status_code == 200, r.text[:200]
        # headers
        assert r.headers.get("content-type", "").startswith("application/pdf")
        cd = r.headers.get("content-disposition", "")
        assert "attachment" in cd and ".pdf" in cd, f"got {cd}"
        # magic bytes
        assert r.content[:4] == b"%PDF", r.content[:20]
        # Decode PDF and verify text content
        text = self._extract_pdf_text(r.content)
        assert "A031242502842" in text or "MahaRERA A031242502842" in text, \
            f"RERA number not found in extracted PDF text; sample: {text[:400]}"
        assert "AGREEMENT FOR SALE" in text.upper(), \
            f"Sale title not found; sample: {text[:400]}"

    def test_preview_pdf(self, admin_client):
        r = admin_client.post(f"{API}/legal/preview", json=_sample_agreement("rent"), timeout=30)
        assert r.status_code == 200, r.text[:200]
        assert r.headers.get("content-type", "").startswith("application/pdf")
        assert r.content[:4] == b"%PDF"
        text = self._extract_pdf_text(r.content)
        assert "A031242502842" in text
        assert "PREVIEW" in text.upper()
        assert "RENTAL AGREEMENT" in text.upper()

    def test_delete_requires_admin(self, admin_client):
        # First create an agreement
        c = admin_client.post(f"{API}/legal/agreements", json=_sample_agreement("rent"), timeout=15).json()
        aid = c["id"]

        # Non-admin (manager) cannot delete — simulate via legal role login attempt
        # Since we don't have manager creds pre-seeded, test with customer role => 403
        s = requests.Session()
        s.headers.update({"Content-Type": "application/json"})
        email = f"cust_del_{uuid.uuid4().hex[:6]}@example.com"
        s.post(f"{API}/auth/register", json={
            "email": email, "password": "Passw0rd!", "name": "TEST Del", "role": "customer"
        }, timeout=10)
        rf = s.delete(f"{API}/legal/agreements/{aid}", timeout=10)
        assert rf.status_code == 403

        # Super admin can delete
        rd = admin_client.delete(f"{API}/legal/agreements/{aid}", timeout=10)
        assert rd.status_code == 200
        # verify gone
        rget = admin_client.get(f"{API}/legal/agreements/{aid}", timeout=10)
        assert rget.status_code == 404

    def test_get_agreement_detail(self, admin_client):
        c = admin_client.post(f"{API}/legal/agreements", json=_sample_agreement("sale"), timeout=15).json()
        aid = c["id"]
        r = admin_client.get(f"{API}/legal/agreements/{aid}", timeout=10)
        assert r.status_code == 200
        d = r.json()
        assert d["id"] == aid
        assert d["agreement_no"].startswith("PHG/SA/")
        assert "_id" not in d


# ---------- Iteration 4: Lead Follow-up Reminders ----------
from datetime import date, timedelta as _td


def _tomorrow_iso():
    return (date.today() + _td(days=1)).isoformat()


def _today_iso():
    return date.today().isoformat()


class TestLeadFollowUp:
    """Iteration 4 — follow_up_date field on Lead + /leads/reminders/upcoming."""

    def test_create_lead_with_follow_up_date(self, admin_client):
        payload = {
            "name": "TEST_Followup_" + uuid.uuid4().hex[:6],
            "phone": "9111000001",
            "source": "manual",
            "stage": "new",
            "follow_up_date": _tomorrow_iso(),
        }
        r = admin_client.post(f"{API}/leads", json=payload, timeout=10)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["follow_up_date"] == payload["follow_up_date"]
        lid = data["id"]

        # GET via list — verify persisted
        leads = admin_client.get(f"{API}/leads", timeout=10).json()
        found = [ld for ld in leads if ld["id"] == lid][0]
        assert found["follow_up_date"] == payload["follow_up_date"]
        pytest.saved_followup_lead_id = lid

    def test_update_lead_with_follow_up_date(self, admin_client):
        # create baseline
        create = admin_client.post(f"{API}/leads", json={
            "name": "TEST_Followup_upd_" + uuid.uuid4().hex[:6],
            "phone": "9111000002",
            "source": "manual",
            "stage": "new",
        }, timeout=10).json()
        lid = create["id"]
        # update with follow_up_date
        upd = {**create, "follow_up_date": _tomorrow_iso(), "stage": "contacted"}
        # remove id/created_at fields not part of LeadIn
        for k in ("id", "created_at", "updated_at"):
            upd.pop(k, None)
        r = admin_client.put(f"{API}/leads/{lid}", json=upd, timeout=10)
        assert r.status_code == 200, r.text
        assert r.json()["follow_up_date"] == _tomorrow_iso()
        assert r.json()["stage"] == "contacted"

    def test_reminders_upcoming_returns_tomorrow_leads(self, admin_client):
        # ensure at least 1 tomorrow lead exists
        admin_client.post(f"{API}/leads", json={
            "name": "TEST_Reminder_" + uuid.uuid4().hex[:6],
            "phone": "9111000003",
            "source": "manual",
            "stage": "new",
            "follow_up_date": _tomorrow_iso(),
        }, timeout=10)
        r = admin_client.get(f"{API}/leads/reminders/upcoming?days=1", timeout=10)
        assert r.status_code == 200, r.text
        data = r.json()
        assert isinstance(data, list)
        assert len(data) >= 1
        # all should have follow_up_date within today..tomorrow window & not converted/lost
        today = _today_iso()
        tomorrow = _tomorrow_iso()
        for ld in data:
            assert ld["follow_up_date"] >= today and ld["follow_up_date"] <= tomorrow
            assert ld["stage"] not in ("converted", "lost")
            assert "_id" not in ld

    def test_reminders_excludes_converted_and_lost(self, admin_client):
        # create a converted lead with tomorrow date
        conv = admin_client.post(f"{API}/leads", json={
            "name": "TEST_Reminder_conv_" + uuid.uuid4().hex[:6],
            "phone": "9111000004",
            "source": "manual",
            "stage": "converted",
            "follow_up_date": _tomorrow_iso(),
        }, timeout=10).json()
        r = admin_client.get(f"{API}/leads/reminders/upcoming?days=1", timeout=10)
        assert r.status_code == 200
        assert all(ld["id"] != conv["id"] for ld in r.json()), "Converted lead should not appear in reminders"

    def test_reminders_requires_auth(self):
        r = requests.get(f"{API}/leads/reminders/upcoming?days=1", timeout=10)
        assert r.status_code == 401

    def test_dashboard_stats_includes_followups_upcoming(self, admin_client):
        r = admin_client.get(f"{API}/dashboard/stats", timeout=15)
        assert r.status_code == 200
        data = r.json()
        assert "followups_upcoming" in data, f"followups_upcoming missing from dashboard stats: {list(data.keys())}"
        assert isinstance(data["followups_upcoming"], int)
        assert data["followups_upcoming"] >= 1  # We created at least one above


# ---------- Iteration 4: Permissions Matrix ----------
class TestPermissions:
    """Iteration 4 — Permissions matrix (Super Admin only)."""

    def test_get_permissions_super_admin(self, admin_client):
        r = admin_client.get(f"{API}/permissions", timeout=10)
        assert r.status_code == 200, r.text
        data = r.json()
        # Required fields
        for k in ("modules", "actions", "roles", "matrix", "updated_at"):
            assert k in data, f"missing key: {k}"
        # Shape
        assert set(data["modules"]) == {
            "properties", "leads", "customers", "staff", "reports",
            "legal", "finance", "settings", "website"
        }, f"unexpected modules: {data['modules']}"
        assert set(data["actions"]) == {"view", "create", "edit", "delete"}
        assert len(data["roles"]) == 12
        # 12 roles × 9 modules × 4 actions
        for role in data["roles"]:
            assert role in data["matrix"], f"role {role} missing in matrix"
            role_row = data["matrix"][role]
            for m in data["modules"]:
                assert m in role_row, f"module {m} missing for role {role}"
                for a in data["actions"]:
                    assert a in role_row[m], f"action {a} missing for role {role}/{m}"
                    assert isinstance(role_row[m][a], bool)

    def test_get_permissions_forbidden_for_customer(self):
        s = requests.Session()
        s.headers.update({"Content-Type": "application/json"})
        email = f"cust_perm_{uuid.uuid4().hex[:6]}@example.com"
        reg = s.post(f"{API}/auth/register", json={
            "email": email, "password": "Passw0rd!", "name": "TEST PermCust", "role": "customer"
        }, timeout=10)
        assert reg.status_code == 200
        r = s.get(f"{API}/permissions", timeout=10)
        assert r.status_code == 403, f"expected 403, got {r.status_code} {r.text}"

    def test_get_permissions_forbidden_for_manager_via_admin(self):
        # A manager should also 403 — register a manager role user
        s = requests.Session()
        s.headers.update({"Content-Type": "application/json"})
        email = f"mgr_perm_{uuid.uuid4().hex[:6]}@example.com"
        reg = s.post(f"{API}/auth/register", json={
            "email": email, "password": "Passw0rd!", "name": "TEST Mgr", "role": "manager"
        }, timeout=10)
        assert reg.status_code == 200
        r = s.get(f"{API}/permissions", timeout=10)
        assert r.status_code == 403

    def test_get_permissions_requires_auth(self):
        r = requests.get(f"{API}/permissions", timeout=10)
        assert r.status_code == 401

    def test_update_permissions_persists(self, admin_client):
        # Get current
        r = admin_client.get(f"{API}/permissions", timeout=10)
        data = r.json()
        matrix = data["matrix"]
        # Toggle customer→properties→view to True (should default to False)
        original = matrix["customer"]["properties"]["view"]
        matrix["customer"]["properties"]["view"] = not original
        rp = admin_client.put(f"{API}/permissions", json={"matrix": matrix}, timeout=10)
        assert rp.status_code == 200, rp.text
        assert rp.json().get("ok") is True

        # GET back — verify persisted
        r2 = admin_client.get(f"{API}/permissions", timeout=10)
        assert r2.status_code == 200
        assert r2.json()["matrix"]["customer"]["properties"]["view"] == (not original), \
            "permission update did not persist"

    def test_reset_permissions_restores_defaults(self, admin_client):
        # First flip a value
        r = admin_client.get(f"{API}/permissions", timeout=10)
        matrix = r.json()["matrix"]
        matrix["telecaller"]["properties"]["delete"] = True  # deviate from default (False)
        admin_client.put(f"{API}/permissions", json={"matrix": matrix}, timeout=10)
        # Reset
        rr = admin_client.post(f"{API}/permissions/reset", timeout=10)
        assert rr.status_code == 200, rr.text
        assert rr.json().get("ok") is True
        assert "matrix" in rr.json()
        # Confirm defaults restored
        r2 = admin_client.get(f"{API}/permissions", timeout=10)
        m2 = r2.json()["matrix"]
        # telecaller should NOT be able to delete properties by default
        assert m2["telecaller"]["properties"]["delete"] is False
        # super_admin full access
        for m in r2.json()["modules"]:
            for a in r2.json()["actions"]:
                assert m2["super_admin"][m][a] is True, f"super_admin default wrong at {m}.{a}"

    def test_reset_permissions_forbidden_for_customer(self):
        s = requests.Session()
        s.headers.update({"Content-Type": "application/json"})
        email = f"cust_perm_rst_{uuid.uuid4().hex[:6]}@example.com"
        s.post(f"{API}/auth/register", json={
            "email": email, "password": "Passw0rd!", "name": "TEST", "role": "customer"
        }, timeout=10)
        r = s.post(f"{API}/permissions/reset", timeout=10)
        assert r.status_code == 403



# ---------- Iteration 5: WhatsApp Templates ----------
class TestWhatsAppTemplates:
    """Iteration 5 — WhatsApp templates CRUD + seed + role gating."""

    DEFAULT_NAMES = {
        "Follow-up call reminder",
        "Welcome — new enquiry",
        "Site visit confirmation",
        "New matching listing",
        "Post-visit feedback",
    }

    def test_list_seeded_defaults(self, admin_client):
        r = admin_client.get(f"{API}/whatsapp/templates", timeout=10)
        assert r.status_code == 200, r.text
        data = r.json()
        assert isinstance(data, list)
        # verify 5 seeded defaults present
        names = {d["name"] for d in data}
        missing = self.DEFAULT_NAMES - names
        assert not missing, f"seeded templates missing: {missing}. Got: {names}"
        # verify shape - each has id, name, category, message
        for d in data:
            assert "id" in d and isinstance(d["id"], str)
            assert "name" in d and isinstance(d["name"], str)
            assert "category" in d
            assert "message" in d
            assert "_id" not in d
        # verify placeholders present in seeded messages
        followup = next(d for d in data if d["name"] == "Follow-up call reminder")
        assert "{name}" in followup["message"]
        assert "{agent_name}" in followup["message"]
        assert "{interest}" in followup["message"]
        # verify categories
        cats = {d["category"] for d in data if d["name"] in self.DEFAULT_NAMES}
        assert cats == {"follow_up", "welcome", "site_visit", "offer", "feedback"}, f"got {cats}"

    def test_list_requires_auth(self):
        r = requests.get(f"{API}/whatsapp/templates", timeout=10)
        assert r.status_code == 401

    def test_create_template(self, admin_client):
        payload = {
            "name": "TEST_WA_" + uuid.uuid4().hex[:6],
            "category": "custom",
            "message": "Hi {name}, this is a test WhatsApp template for {interest}.",
        }
        r = admin_client.post(f"{API}/whatsapp/templates", json=payload, timeout=10)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["name"] == payload["name"]
        assert data["category"] == "custom"
        assert data["message"] == payload["message"]
        assert "id" in data and isinstance(data["id"], str)
        assert "_id" not in data
        pytest.saved_wa_tid = data["id"]

        # verify GET after create
        rl = admin_client.get(f"{API}/whatsapp/templates", timeout=10)
        assert rl.status_code == 200
        assert any(t["id"] == data["id"] and t["name"] == payload["name"] for t in rl.json())

    def test_update_template(self, admin_client):
        # create baseline
        c = admin_client.post(f"{API}/whatsapp/templates", json={
            "name": "TEST_WA_upd_" + uuid.uuid4().hex[:6],
            "category": "custom",
            "message": "Original message {name}",
        }, timeout=10).json()
        tid = c["id"]
        upd = {
            "name": c["name"] + "_UPDATED",
            "category": "follow_up",
            "message": "Updated message for {name} about {interest}",
        }
        r = admin_client.put(f"{API}/whatsapp/templates/{tid}", json=upd, timeout=10)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["name"] == upd["name"]
        assert data["category"] == "follow_up"
        assert data["message"] == upd["message"]

        # verify persistence via GET
        rl = admin_client.get(f"{API}/whatsapp/templates", timeout=10).json()
        found = [t for t in rl if t["id"] == tid][0]
        assert found["name"] == upd["name"]
        assert found["category"] == "follow_up"

    def test_update_nonexistent_returns_404(self, admin_client):
        # Use a fake but syntactically valid ObjectId
        fake_id = "0" * 24
        r = admin_client.put(f"{API}/whatsapp/templates/{fake_id}", json={
            "name": "X", "category": "custom", "message": "y",
        }, timeout=10)
        assert r.status_code == 404

    def test_delete_template_super_admin(self, admin_client):
        c = admin_client.post(f"{API}/whatsapp/templates", json={
            "name": "TEST_WA_del_" + uuid.uuid4().hex[:6],
            "category": "custom",
            "message": "delete me",
        }, timeout=10).json()
        tid = c["id"]
        r = admin_client.delete(f"{API}/whatsapp/templates/{tid}", timeout=10)
        assert r.status_code == 200
        assert r.json().get("ok") is True
        # verify gone
        rl = admin_client.get(f"{API}/whatsapp/templates", timeout=10).json()
        assert all(t["id"] != tid for t in rl)

    def test_delete_nonexistent_returns_404(self, admin_client):
        fake_id = "0" * 24
        r = admin_client.delete(f"{API}/whatsapp/templates/{fake_id}", timeout=10)
        assert r.status_code == 404

    def test_customer_forbidden_from_create(self):
        s = requests.Session()
        s.headers.update({"Content-Type": "application/json"})
        email = f"cust_wa_{uuid.uuid4().hex[:6]}@example.com"
        reg = s.post(f"{API}/auth/register", json={
            "email": email, "password": "Passw0rd!", "name": "TEST WA Cust", "role": "customer"
        }, timeout=10)
        assert reg.status_code == 200
        r = s.post(f"{API}/whatsapp/templates", json={
            "name": "TEST_WA_cust_" + uuid.uuid4().hex[:6],
            "category": "custom",
            "message": "should fail",
        }, timeout=10)
        assert r.status_code == 403, f"expected 403 for customer create, got {r.status_code} {r.text}"

    def test_customer_forbidden_from_delete(self, admin_client):
        # create a template as admin
        c = admin_client.post(f"{API}/whatsapp/templates", json={
            "name": "TEST_WA_delperm_" + uuid.uuid4().hex[:6],
            "category": "custom",
            "message": "x",
        }, timeout=10).json()
        tid = c["id"]
        # try delete as customer
        s = requests.Session()
        s.headers.update({"Content-Type": "application/json"})
        email = f"cust_wa_del_{uuid.uuid4().hex[:6]}@example.com"
        s.post(f"{API}/auth/register", json={
            "email": email, "password": "Passw0rd!", "name": "TEST", "role": "customer"
        }, timeout=10)
        r = s.delete(f"{API}/whatsapp/templates/{tid}", timeout=10)
        assert r.status_code == 403
        # cleanup
        admin_client.delete(f"{API}/whatsapp/templates/{tid}", timeout=10)

    def test_telecaller_can_create_but_not_delete(self, admin_client):
        # Register a telecaller
        s = requests.Session()
        s.headers.update({"Content-Type": "application/json"})
        email = f"tele_wa_{uuid.uuid4().hex[:6]}@example.com"
        reg = s.post(f"{API}/auth/register", json={
            "email": email, "password": "Passw0rd!", "name": "TEST Tele",
            "role": "telecaller"
        }, timeout=10)
        assert reg.status_code == 200
        # CREATE - allowed
        r = s.post(f"{API}/whatsapp/templates", json={
            "name": "TEST_WA_tele_" + uuid.uuid4().hex[:6],
            "category": "custom",
            "message": "telecaller can create {name}",
        }, timeout=10)
        assert r.status_code == 200, f"telecaller create failed: {r.status_code} {r.text}"
        tid = r.json()["id"]
        # UPDATE - allowed
        ru = s.put(f"{API}/whatsapp/templates/{tid}", json={
            "name": r.json()["name"] + "_upd",
            "category": "custom",
            "message": "updated by telecaller",
        }, timeout=10)
        assert ru.status_code == 200
        # DELETE - forbidden
        rd = s.delete(f"{API}/whatsapp/templates/{tid}", timeout=10)
        assert rd.status_code == 403, f"telecaller delete should be 403, got {rd.status_code}"
        # cleanup as admin
        admin_client.delete(f"{API}/whatsapp/templates/{tid}", timeout=10)
