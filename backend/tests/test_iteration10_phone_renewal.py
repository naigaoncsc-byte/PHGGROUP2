"""
Iteration 10 backend tests: Phone-related agreement mobile fields, renewal_date,
upcoming-renewals endpoint, and dashboard.stats.upcoming_renewals.
"""
import os
import pytest
import requests
from datetime import date, timedelta

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "admin@propertyhubs.com")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "password123")


@pytest.fixture(scope="module")
def api():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200, f"Login failed: {r.status_code} {r.text}"
    return s


@pytest.fixture(scope="module")
def created_ids():
    return {"agreements": []}


def _agreement_payload(agreement_type, renewal_date=None, p1_mobile="9876543210", p2_mobile="9123456780"):
    payload = {
        "agreement_type": agreement_type,
        "party_first_name": f"TEST_P1_{agreement_type}",
        "party_first_address": "Test Addr 1",
        "party_first_pan": "ABCDE1234F",
        "party_first_mobile": p1_mobile,
        "party_second_name": f"TEST_P2_{agreement_type}",
        "party_second_address": "Test Addr 2",
        "party_second_pan": "ZYXWV5678K",
        "party_second_mobile": p2_mobile,
        "property_address": "Test Property",
        "property_type": "flat",
        "property_area_sqft": 500,
        "consideration": 100000,
        "security_deposit": 10000,
        "duration_months": 11,
        "possession_date": date.today().isoformat(),
        "place": "Vasai",
        "agreement_date": date.today().isoformat(),
    }
    if renewal_date is not None:
        payload["renewal_date"] = renewal_date
    return payload


# ---- Auth sanity ----
class TestAuth:
    def test_login(self, api):
        r = api.get(f"{BASE_URL}/api/auth/me")
        assert r.status_code == 200
        assert r.json()["email"] == ADMIN_EMAIL


# ---- Agreement create with new fields ----
class TestAgreementCreate:
    def test_create_rent_with_mobiles_and_renewal(self, api, created_ids):
        rd = (date.today() + timedelta(days=20)).isoformat()
        r = api.post(f"{BASE_URL}/api/legal/agreements",
                     json=_agreement_payload("rent", renewal_date=rd))
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["agreement_no"].startswith("PHG/RA/")
        assert d["party_first_mobile"] == "9876543210"
        assert d["party_second_mobile"] == "9123456780"
        assert d["renewal_date"] == rd
        assert d["agreement_type"] == "rent"
        created_ids["agreements"].append(d["id"])

    def test_create_leave_license_within_horizon(self, api, created_ids):
        rd = (date.today() + timedelta(days=7)).isoformat()
        r = api.post(f"{BASE_URL}/api/legal/agreements",
                     json=_agreement_payload("leave_license", renewal_date=rd,
                                             p1_mobile="9000000001", p2_mobile="9000000002"))
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["renewal_date"] == rd
        assert d["party_first_mobile"] == "9000000001"
        created_ids["agreements"].append(d["id"])

    def test_create_overdue_rent(self, api, created_ids):
        rd = (date.today() - timedelta(days=5)).isoformat()
        r = api.post(f"{BASE_URL}/api/legal/agreements",
                     json=_agreement_payload("rent", renewal_date=rd,
                                             p1_mobile="9111111111", p2_mobile="9222222222"))
        assert r.status_code == 200, r.text
        created_ids["agreements"].append(r.json()["id"])

    def test_create_sale_should_not_appear_in_renewals(self, api, created_ids):
        rd = (date.today() + timedelta(days=5)).isoformat()
        # Sale with renewal_date to prove endpoint filters by type not by date only
        r = api.post(f"{BASE_URL}/api/legal/agreements",
                     json=_agreement_payload("sale", renewal_date=rd))
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["agreement_type"] == "sale"
        created_ids["agreements"].append(d["id"])

    def test_create_rent_beyond_horizon(self, api, created_ids):
        rd = (date.today() + timedelta(days=60)).isoformat()
        r = api.post(f"{BASE_URL}/api/legal/agreements",
                     json=_agreement_payload("rent", renewal_date=rd,
                                             p1_mobile="9333333333", p2_mobile="9444444444"))
        assert r.status_code == 200, r.text
        created_ids["agreements"].append(r.json()["id"])


# ---- Upcoming renewals ----
class TestUpcomingRenewals:
    def test_endpoint_shape(self, api):
        r = api.get(f"{BASE_URL}/api/legal/agreements/upcoming-renewals?days=30")
        assert r.status_code == 200, r.text
        body = r.json()
        assert set(["count", "days_horizon", "items"]).issubset(body.keys())
        assert body["days_horizon"] == 30
        assert isinstance(body["items"], list)
        assert body["count"] == len(body["items"])

    def test_items_contain_required_fields(self, api):
        r = api.get(f"{BASE_URL}/api/legal/agreements/upcoming-renewals?days=30")
        body = r.json()
        assert body["count"] >= 1, "Expected at least one renewal from seeded rent agreement"
        for item in body["items"]:
            for f in ["agreement_no", "party_first_name", "party_second_name",
                      "party_first_mobile", "party_second_mobile",
                      "renewal_date", "days_left", "is_overdue", "agreement_type"]:
                assert f in item, f"Missing field {f} in item {item}"
            assert item["agreement_type"] in ("rent", "leave_license"), \
                f"Sale should not appear: {item}"

    def test_overdue_flag(self, api):
        r = api.get(f"{BASE_URL}/api/legal/agreements/upcoming-renewals?days=30")
        body = r.json()
        overdue = [i for i in body["items"] if i["is_overdue"]]
        assert len(overdue) >= 1, "Expected the overdue rent seeded above"
        for i in overdue:
            assert i["days_left"] < 0, f"Overdue should have negative days_left: {i}"

    def test_horizon_excludes_far_future(self, api):
        r = api.get(f"{BASE_URL}/api/legal/agreements/upcoming-renewals?days=30")
        body = r.json()
        for item in body["items"]:
            assert item["days_left"] is None or item["days_left"] <= 30, \
                f"Item beyond 30-day horizon: {item}"

    def test_sale_never_appears(self, api):
        r = api.get(f"{BASE_URL}/api/legal/agreements/upcoming-renewals?days=365")
        body = r.json()
        for item in body["items"]:
            assert item["agreement_type"] != "sale", "Sale must never appear in renewals"


# ---- Dashboard stats ----
class TestDashboardStats:
    def test_upcoming_renewals_in_stats(self, api):
        r = api.get(f"{BASE_URL}/api/dashboard/stats")
        assert r.status_code == 200, r.text
        data = r.json()
        assert "upcoming_renewals" in data, f"Missing upcoming_renewals key: {list(data.keys())}"
        assert isinstance(data["upcoming_renewals"], int)
        assert data["upcoming_renewals"] >= 1


# ---- Public enquiry with phone ----
class TestPublicEnquiry:
    def test_public_enquiry_accepts_10_digit_phone(self):
        r = requests.post(f"{BASE_URL}/api/inquiries", json={
            "name": "TEST_Enq_User",
            "phone": "9876500001",
            "email": "test_enq@example.com",
            "message": "Test enquiry",
        })
        assert r.status_code in (200, 201), f"{r.status_code} {r.text}"


# ---- Cleanup ----
def test_zz_cleanup(api, created_ids):
    for aid in created_ids["agreements"]:
        api.delete(f"{BASE_URL}/api/legal/agreements/{aid}")
