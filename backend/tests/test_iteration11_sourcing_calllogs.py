"""
Iteration 11 tests — Sourcing/Ownership fields on Property and CallLog CRUD + permissions.
Covers:
- PropertyIn accepts owner_name/owner_mobile/sourcing_manager_name/sourcing_manager_mobile
- POST/GET /api/call-logs (create, list newest-first, 404 for missing entity)
- DELETE /api/call-logs/{id}: creator, super_admin allowed; different non-admin user -> 403
"""
import os
import time
import pytest
import requests

def _load_backend_url():
    v = os.environ.get("REACT_APP_BACKEND_URL")
    if v:
        return v.rstrip("/")
    try:
        with open("/app/frontend/.env") as f:
            for line in f:
                if line.startswith("REACT_APP_BACKEND_URL="):
                    return line.split("=", 1)[1].strip().rstrip("/")
    except Exception:
        pass
    raise RuntimeError("REACT_APP_BACKEND_URL not set")

BASE_URL = _load_backend_url()
API = f"{BASE_URL}/api"

ADMIN_EMAIL = "admin@propertyhubs.com"
ADMIN_PASSWORD = "password123"


# --------------------------- fixtures ---------------------------
@pytest.fixture(scope="module")
def admin_session():
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=15)
    assert r.status_code == 200, r.text
    return s


def _make_exec(admin_session, tag):
    """Create a sales_executive user via /api/users and return {'session','email','password','id'}."""
    email = f"TEST_it11_{tag}_{int(time.time()*1000)}@example.com"
    password = "Passw0rd!"
    body = {
        "name": f"TEST it11 {tag}",
        "email": email,
        "password": password,
        "phone": "9876543210",
        "role": "sales_executive",
    }
    r = admin_session.post(f"{API}/users", json=body, timeout=15)
    assert r.status_code in (200, 201), r.text
    uid = r.json().get("id")
    # login as the new user
    s = requests.Session()
    lr = s.post(f"{API}/auth/login", json={"email": email, "password": password}, timeout=15)
    assert lr.status_code == 200, lr.text
    return {"session": s, "email": email, "password": password, "id": uid}


@pytest.fixture(scope="module")
def exec_a(admin_session):
    return _make_exec(admin_session, "a")


@pytest.fixture(scope="module")
def exec_b(admin_session):
    return _make_exec(admin_session, "b")


# ---------- created ids for cleanup ----------
_created = {"properties": [], "leads": [], "customers": [], "users": []}


@pytest.fixture(scope="module", autouse=True)
def cleanup(admin_session, exec_a, exec_b):
    _created["users"].append(exec_a["id"])
    _created["users"].append(exec_b["id"])
    yield
    for pid in _created["properties"]:
        try: admin_session.delete(f"{API}/properties/{pid}", timeout=10)
        except Exception: pass
    for lid in _created["leads"]:
        try: admin_session.delete(f"{API}/leads/{lid}", timeout=10)
        except Exception: pass
    for cid in _created["customers"]:
        try: admin_session.delete(f"{API}/customers/{cid}", timeout=10)
        except Exception: pass
    for uid in _created["users"]:
        try: admin_session.delete(f"{API}/users/{uid}", timeout=10)
        except Exception: pass


# --------------------------- Property sourcing fields ---------------------------
class TestPropertySourcing:
    def test_create_with_sourcing_fields(self, admin_session):
        payload = {
            "title": "TEST_it11 Sourcing Property",
            "description": "Test",
            "property_type": "flat",
            "listing_type": "sale",
            "price": 5000000,
            "area_sqft": 1200,
            "bedrooms": 2,
            "bathrooms": 2,
            "address": "Addr", "city": "Pune", "state": "MH", "pincode": "411001",
            "amenities": [], "nearby": [], "images": [],
            "status": "available", "featured": False,
            "owner_name": "TEST Owner",
            "owner_mobile": "9998887771",
            "sourcing_manager_name": "TEST Sourcer",
            "sourcing_manager_mobile": "9998887772",
        }
        r = admin_session.post(f"{API}/properties", json=payload, timeout=15)
        assert r.status_code in (200, 201), r.text
        data = r.json()
        pid = data["id"]
        _created["properties"].append(pid)
        assert data["owner_name"] == "TEST Owner"
        assert data["owner_mobile"] == "9998887771"
        assert data["sourcing_manager_name"] == "TEST Sourcer"
        assert data["sourcing_manager_mobile"] == "9998887772"

        # GET returns same fields persisted
        g = admin_session.get(f"{API}/properties/{pid}", timeout=10)
        assert g.status_code == 200, g.text
        gd = g.json()
        for k in ("owner_name", "owner_mobile", "sourcing_manager_name", "sourcing_manager_mobile"):
            assert gd[k] == data[k], f"{k} not persisted"

    def test_create_without_sourcing_fields_defaults_empty(self, admin_session):
        payload = {
            "title": "TEST_it11 No Sourcing",
            "description": "x",
            "property_type": "flat", "listing_type": "sale",
            "price": 100, "area_sqft": 100, "bedrooms": 1, "bathrooms": 1,
            "address": "A", "city": "Pune",
            "amenities": [], "nearby": [], "images": [],
        }
        r = admin_session.post(f"{API}/properties", json=payload, timeout=15)
        assert r.status_code in (200, 201), r.text
        pid = r.json()["id"]
        _created["properties"].append(pid)
        g = admin_session.get(f"{API}/properties/{pid}", timeout=10)
        assert g.status_code == 200
        gd = g.json()
        for k in ("owner_name", "owner_mobile", "sourcing_manager_name", "sourcing_manager_mobile"):
            assert gd.get(k, "") == "", f"{k} should default to empty string, got {gd.get(k)!r}"


# --------------------------- Call Logs (CRUD) ---------------------------
class TestCallLogsCRUD:
    @pytest.fixture(scope="class")
    def lead_id(self, admin_session):
        r = admin_session.post(f"{API}/leads", json={
            "name": "TEST it11 Lead", "phone": "9998887773", "source": "manual", "stage": "new",
        }, timeout=15)
        assert r.status_code in (200, 201), r.text
        lid = r.json()["id"]
        _created["leads"].append(lid)
        return lid

    @pytest.fixture(scope="class")
    def customer_id(self, admin_session):
        r = admin_session.post(f"{API}/customers", json={
            "name": "TEST it11 Cust", "phone": "9998887774", "customer_type": "buyer", "city": "Pune",
        }, timeout=15)
        assert r.status_code in (200, 201), r.text
        cid = r.json()["id"]
        _created["customers"].append(cid)
        return cid

    def test_create_call_log_for_lead(self, admin_session, lead_id):
        r = admin_session.post(f"{API}/call-logs", json={
            "entity_type": "lead", "entity_id": lead_id,
            "call_date": "2026-01-15", "notes": "Interested in 2BHK",
            "duration_minutes": 5, "outcome": "interested",
        }, timeout=15)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["notes"] == "Interested in 2BHK"
        assert d["outcome"] == "interested"
        assert "id" in d
        assert "created_by" in d
        assert "created_by_name" in d
        assert "_id" not in d, "MongoDB _id should not be exposed"

    def test_list_call_logs_sorted_newest_first(self, admin_session, lead_id):
        # Create two more logs with different dates
        admin_session.post(f"{API}/call-logs", json={
            "entity_type": "lead", "entity_id": lead_id,
            "call_date": "2026-01-10", "notes": "older call", "outcome": "follow_up",
        }, timeout=15)
        admin_session.post(f"{API}/call-logs", json={
            "entity_type": "lead", "entity_id": lead_id,
            "call_date": "2026-01-20", "notes": "newest call", "outcome": "no_answer",
        }, timeout=15)
        r = admin_session.get(f"{API}/call-logs", params={"entity_type": "lead", "entity_id": lead_id}, timeout=10)
        assert r.status_code == 200
        arr = r.json()
        assert isinstance(arr, list) and len(arr) >= 3
        dates = [row["call_date"] for row in arr]
        assert dates == sorted(dates, reverse=True), f"Not sorted desc: {dates}"

    def test_call_log_nonexistent_entity_returns_404(self, admin_session):
        r = admin_session.post(f"{API}/call-logs", json={
            "entity_type": "lead", "entity_id": "507f1f77bcf86cd799439011",
            "call_date": "2026-01-15", "notes": "x", "outcome": "other",
        }, timeout=15)
        assert r.status_code == 404, r.text

    def test_call_log_for_customer(self, admin_session, customer_id):
        r = admin_session.post(f"{API}/call-logs", json={
            "entity_type": "customer", "entity_id": customer_id,
            "call_date": "2026-01-15", "notes": "Customer wants villa", "outcome": "converted",
        }, timeout=15)
        assert r.status_code == 200
        g = admin_session.get(f"{API}/call-logs", params={"entity_type": "customer", "entity_id": customer_id}, timeout=10)
        assert g.status_code == 200
        arr = g.json()
        assert any(x["notes"] == "Customer wants villa" for x in arr)


# --------------------------- Call Logs (delete permissions) ---------------------------
class TestCallLogDeletePermissions:
    @pytest.fixture(scope="class")
    def lead_id(self, admin_session):
        r = admin_session.post(f"{API}/leads", json={
            "name": "TEST it11 PermLead", "phone": "9998887775", "source": "manual", "stage": "new",
        }, timeout=15)
        assert r.status_code in (200, 201)
        lid = r.json()["id"]
        _created["leads"].append(lid)
        return lid

    def test_creator_can_delete_own_log(self, exec_a, lead_id):
        r = exec_a["session"].post(f"{API}/call-logs", json={
            "entity_type": "lead", "entity_id": lead_id,
            "call_date": "2026-01-15", "notes": "own log", "outcome": "other",
        }, timeout=15)
        assert r.status_code == 200, r.text
        log_id = r.json()["id"]
        d = exec_a["session"].delete(f"{API}/call-logs/{log_id}", timeout=10)
        assert d.status_code == 200, d.text

    def test_different_exec_cannot_delete_other_log_403(self, exec_a, exec_b, lead_id):
        # exec_a creates
        r = exec_a["session"].post(f"{API}/call-logs", json={
            "entity_type": "lead", "entity_id": lead_id,
            "call_date": "2026-01-16", "notes": "exec_a log", "outcome": "other",
        }, timeout=15)
        assert r.status_code == 200
        log_id = r.json()["id"]
        # exec_b tries to delete -> 403
        d = exec_b["session"].delete(f"{API}/call-logs/{log_id}", timeout=10)
        assert d.status_code == 403, f"expected 403, got {d.status_code}: {d.text}"
        # cleanup with admin later via delete-by-creator (exec_a)
        exec_a["session"].delete(f"{API}/call-logs/{log_id}", timeout=10)

    def test_super_admin_can_delete_any_log(self, admin_session, exec_a, lead_id):
        r = exec_a["session"].post(f"{API}/call-logs", json={
            "entity_type": "lead", "entity_id": lead_id,
            "call_date": "2026-01-17", "notes": "admin-deletable", "outcome": "other",
        }, timeout=15)
        assert r.status_code == 200
        log_id = r.json()["id"]
        d = admin_session.delete(f"{API}/call-logs/{log_id}", timeout=10)
        assert d.status_code == 200, d.text
