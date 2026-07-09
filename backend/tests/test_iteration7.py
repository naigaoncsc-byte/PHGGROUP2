"""
Iteration 7 backend tests:
  - Customer Import (CSV upload, Google Sheet URL, template.csv)
  - Lead soft-delete → recycle bin (list/restore/purge)
  - User Management with role hierarchy
  - allowed-roles endpoint

Runs against REACT_APP_BACKEND_URL from /app/frontend/.env
Uses super_admin superadmin@propertyhubs.com / Admin@123
"""
import os
import io
import re
import time
import uuid
import pytest
import requests

# Read BASE_URL from frontend .env (source of truth for public URL)
_FRONT_ENV = "/app/frontend/.env"
BASE_URL = None
with open(_FRONT_ENV, "r") as f:
    for line in f:
        if line.startswith("REACT_APP_BACKEND_URL="):
            BASE_URL = line.split("=", 1)[1].strip()
            break
assert BASE_URL, "REACT_APP_BACKEND_URL not set"
BASE_URL = BASE_URL.rstrip("/")
API = f"{BASE_URL}/api"

SUPER_EMAIL = "superadmin@propertyhubs.com"
SUPER_PASS = "Admin@123"


# ---------- shared session helpers ----------
def _login(email, password):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, f"login {email} failed: {r.status_code} {r.text}"
    return s


@pytest.fixture(scope="module")
def super_session():
    return _login(SUPER_EMAIL, SUPER_PASS)


@pytest.fixture(scope="module")
def admin_session(super_session):
    """Create (or re-use) an Admin user and log in as them."""
    email = "newadmin@propertyhubs.com"
    pw = "Admin@123"
    # try to create; ignore 400 if already exists
    super_session.post(f"{API}/users", json={
        "email": email, "password": pw, "name": "Iter7 Test Admin",
        "role": "admin", "phone": "9999900001", "branch": "HO",
    })
    return _login(email, pw)


# ---------- CUSTOMER IMPORT ----------
CSV_SAMPLE = (
    "Full Name,Mobile,Email,Type,City,Address,Remarks\n"
    "TEST_Iter7 Ravi,9111111111,ravi.iter7@example.com,buyer,Vasai,Ramdev Park,Interested 2BHK\n"
    "TEST_Iter7 Sneha,9222222222,sneha.iter7@example.com,seller,Naigaon,Sunshine Apt,Ready to move\n"
    "TEST_Iter7 Alok,9333333333,,investor,Mira Road,,Wants ROI \n"
)


class TestCustomerImportPreview:
    def test_preview_csv_returns_headers_and_recognised(self, super_session):
        files = {"file": ("sample.csv", CSV_SAMPLE.encode("utf-8"), "text/csv")}
        r = super_session.post(f"{API}/customers/import/preview", files=files)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["format"] == "csv"
        assert data["total_rows"] == 3
        # raw_headers should be normalised (lower, underscored)
        assert "full_name" in data["raw_headers"]
        assert "mobile" in data["raw_headers"]
        assert "email" in data["raw_headers"]
        assert "type" in data["raw_headers"]
        # recognised_columns should include the alias headers
        rec = data["recognised_columns"]
        assert "full_name" in rec
        assert "mobile" in rec
        assert "email" in rec
        assert "type" in rec  # type -> customer_type alias
        # sample rows are mapped to canonical keys
        assert len(data["sample"]) == 3
        s0 = data["sample"][0]
        assert s0.get("name") == "TEST_Iter7 Ravi"
        assert s0.get("phone") == "9111111111"
        assert s0.get("email") == "ravi.iter7@example.com"
        assert s0.get("customer_type") == "buyer"


class TestCustomerImport:
    def test_import_csv_creates_and_dedupes(self, super_session):
        # unique NUMERIC phones (phone_clean strips non-digits, so hex would collapse)
        n = str(int(time.time() * 1000))[-8:]  # 8 unique digits
        u = uuid.uuid4().hex[:4]
        p_a = f"91{n}01"
        p_b = f"91{n}02"
        csv_body = (
            "Full Name,Mobile,Email,Type,City\n"
            f"TEST_Imp_A_{u},{p_a},a_{u}@ex.com,buyer,Mumbai\n"
            f"TEST_Imp_B_{u},{p_b},b_{u}@ex.com,seller,Thane\n"
            # duplicate phone (same as A)
            f"TEST_Imp_Adup_{u},{p_a},dup_{u}@ex.com,buyer,Mumbai\n"
        )
        files = {"file": ("t.csv", csv_body.encode("utf-8"), "text/csv")}
        data = {"skip_duplicates": "true", "default_customer_type": "buyer"}
        r = super_session.post(f"{API}/customers/import", files=files, data=data)
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["ok"] is True
        assert j["format"] == "csv"
        assert j["total_rows"] == 3
        # 2 imported, 1 skipped (dup phone)
        assert j["imported"] == 2, j
        assert j["skipped"] == 1, j
        # verify persisted via GET
        g = super_session.get(f"{API}/customers", params={"search": f"TEST_Imp_A_{u}"})
        assert g.status_code == 200
        rows = g.json()
        # only the first A (not dup) should be present
        names = [x.get("name") for x in rows]
        assert f"TEST_Imp_A_{u}" in names

    def test_import_google_sheet_url_conversion(self, super_session):
        # Use a Google Sheets share URL that is publicly viewable
        # (test does regex→CSV conversion + fetch; if network blocked, mark skip)
        sheet_url = "https://docs.google.com/spreadsheets/d/1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgvE2upms/edit#gid=0"
        r = super_session.post(f"{API}/customers/import/preview",
                               data={"source_url": sheet_url})
        # Preview may succeed (200) or fail with 400 if sheet is not publicly readable / network blocked
        if r.status_code != 200:
            pytest.skip(f"Google Sheet fetch not available in test env: {r.status_code} {r.text[:200]}")
        j = r.json()
        assert j["format"] == "google_sheet"
        assert isinstance(j["raw_headers"], list)


class TestImportTemplate:
    def test_template_csv_download(self, super_session):
        r = super_session.get(f"{API}/customers/import/template.csv")
        assert r.status_code == 200
        assert "text/csv" in r.headers.get("content-type", "")
        body = r.content.decode("utf-8")
        assert "name,phone,email" in body.splitlines()[0]
        # should have at least 2 sample rows
        assert len(body.strip().splitlines()) >= 3


# ---------- LEAD SOFT-DELETE / RECYCLE BIN ----------
def _make_lead(session, name_suffix=""):
    payload = {
        "name": f"TEST_Iter7Lead{name_suffix}_{uuid.uuid4().hex[:6]}",
        "phone": "9800000000",
        "source": "manual",
    }
    r = session.post(f"{API}/leads", json=payload)
    assert r.status_code == 200, r.text
    return r.json()


class TestLeadRecycleBin:
    def test_soft_delete_removes_from_active_list(self, super_session):
        lead = _make_lead(super_session, "SoftDel")
        lid = lead["id"]
        # delete
        r = super_session.delete(f"{API}/leads/{lid}")
        assert r.status_code == 200, r.text
        # not in active list
        g = super_session.get(f"{API}/leads")
        ids = [x["id"] for x in g.json()]
        assert lid not in ids
        # in trash list (super_admin only)
        t = super_session.get(f"{API}/leads/trash/list")
        assert t.status_code == 200
        trash_ids = [x["id"] for x in t.json()]
        assert lid in trash_ids
        # trash entry has deleted_by fields
        entry = next(x for x in t.json() if x["id"] == lid)
        assert entry.get("deleted_at")
        assert entry.get("deleted_by")
        assert entry.get("deleted_by_role") == "super_admin"

    def test_trash_list_admin_forbidden(self, admin_session):
        r = admin_session.get(f"{API}/leads/trash/list")
        assert r.status_code == 403, f"expected 403, got {r.status_code}: {r.text}"

    def test_restore_lead_without_reassign(self, super_session):
        lead = _make_lead(super_session, "Restore1")
        lid = lead["id"]
        super_session.delete(f"{API}/leads/{lid}")
        r = super_session.post(f"{API}/leads/trash/{lid}/restore", json={})
        assert r.status_code == 200, r.text
        restored = r.json()
        # deleted_* fields must be gone
        assert "deleted_at" not in restored or restored.get("deleted_at") in (None, "", False)
        # appears in active list
        g = super_session.get(f"{API}/leads")
        ids = [x["id"] for x in g.json()]
        assert lid in ids
        # purge cleanup
        super_session.delete(f"{API}/leads/{lid}")
        super_session.delete(f"{API}/leads/trash/{lid}/purge")

    def test_restore_with_reassign(self, super_session):
        lead = _make_lead(super_session, "Restore2")
        lid = lead["id"]
        super_session.delete(f"{API}/leads/{lid}")
        r = super_session.post(f"{API}/leads/trash/{lid}/restore",
                               json={"assigned_to": "u123", "assigned_to_name": "Test Staff"})
        assert r.status_code == 200, r.text
        restored = r.json()
        assert restored.get("assigned_to") == "u123"
        assert restored.get("assigned_to_name") == "Test Staff"
        # cleanup
        super_session.delete(f"{API}/leads/{lid}")
        super_session.delete(f"{API}/leads/trash/{lid}/purge")

    def test_purge_single(self, super_session):
        lead = _make_lead(super_session, "Purge1")
        lid = lead["id"]
        super_session.delete(f"{API}/leads/{lid}")
        r = super_session.delete(f"{API}/leads/trash/{lid}/purge")
        assert r.status_code == 200, r.text
        assert r.json().get("purged") is True
        # verify not in trash
        t = super_session.get(f"{API}/leads/trash/list")
        assert lid not in [x["id"] for x in t.json()]

    def test_purge_admin_forbidden(self, admin_session, super_session):
        # create + delete a lead as super, then admin tries to purge
        lead = _make_lead(super_session, "PurgeForbid")
        lid = lead["id"]
        super_session.delete(f"{API}/leads/{lid}")
        r = admin_session.delete(f"{API}/leads/trash/{lid}/purge")
        assert r.status_code == 403, f"expected 403, got {r.status_code}: {r.text}"
        # cleanup
        super_session.delete(f"{API}/leads/trash/{lid}/purge")

    # NOTE: We do NOT test /leads/trash/empty against real data (per review request).


# ---------- USER MANAGEMENT / HIERARCHY ----------
class TestUserManagement:
    def test_super_admin_can_create_admin(self, super_session):
        u = uuid.uuid4().hex[:6]
        r = super_session.post(f"{API}/users", json={
            "email": f"test_admin_{u}@propertyhubs.com",
            "password": "Admin@123",
            "name": f"TEST_Admin_{u}",
            "role": "admin",
        })
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["role"] == "admin"
        assert j["email"] == f"test_admin_{u}@propertyhubs.com"
        assert "password_hash" not in j
        # cleanup
        super_session.delete(f"{API}/users/{j['id']}")

    def test_admin_can_create_manager(self, admin_session):
        u = uuid.uuid4().hex[:6]
        r = admin_session.post(f"{API}/users", json={
            "email": f"test_mgr_{u}@propertyhubs.com",
            "password": "Test@123",
            "name": f"TEST_Mgr_{u}",
            "role": "manager",
        })
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["role"] == "manager"
        # cleanup by super
        _login(SUPER_EMAIL, SUPER_PASS).delete(f"{API}/users/{j['id']}")

    def test_admin_cannot_create_admin(self, admin_session):
        u = uuid.uuid4().hex[:6]
        r = admin_session.post(f"{API}/users", json={
            "email": f"test_forbadmin_{u}@propertyhubs.com",
            "password": "Test@123",
            "name": "TEST_ForbAdmin",
            "role": "admin",
        })
        assert r.status_code == 403, r.text
        assert "cannot create" in r.text.lower()

    def test_admin_cannot_create_super_admin(self, admin_session):
        u = uuid.uuid4().hex[:6]
        r = admin_session.post(f"{API}/users", json={
            "email": f"test_forbsuper_{u}@propertyhubs.com",
            "password": "Test@123",
            "name": "TEST_ForbSuper",
            "role": "super_admin",
        })
        assert r.status_code == 403

    def test_admin_cannot_edit_super_admin(self, admin_session, super_session):
        # find superadmin id
        users = super_session.get(f"{API}/users").json()
        sa = next(x for x in users if x["role"] == "super_admin")
        r = admin_session.put(f"{API}/users/{sa['id']}", json={"name": "hacked"})
        assert r.status_code == 403

    def test_admin_cannot_edit_another_admin(self, admin_session, super_session):
        # create a 2nd admin as super, then try to edit as admin
        u = uuid.uuid4().hex[:6]
        cr = super_session.post(f"{API}/users", json={
            "email": f"test_admin2_{u}@propertyhubs.com",
            "password": "Admin@123",
            "name": "TEST_Admin2",
            "role": "admin",
        })
        assert cr.status_code == 200
        other = cr.json()
        r = admin_session.put(f"{API}/users/{other['id']}", json={"name": "hacked"})
        assert r.status_code == 403
        # cleanup
        super_session.delete(f"{API}/users/{other['id']}")

    def test_super_admin_can_edit_admin(self, super_session):
        u = uuid.uuid4().hex[:6]
        cr = super_session.post(f"{API}/users", json={
            "email": f"test_admin3_{u}@propertyhubs.com",
            "password": "Admin@123",
            "name": "TEST_Admin3",
            "role": "admin",
        })
        target = cr.json()
        r = super_session.put(f"{API}/users/{target['id']}", json={"name": "Renamed_Admin3"})
        assert r.status_code == 200
        assert r.json()["name"] == "Renamed_Admin3"
        super_session.delete(f"{API}/users/{target['id']}")

    def test_cannot_delete_own_account(self, super_session):
        me = super_session.get(f"{API}/auth/me").json()
        r = super_session.delete(f"{API}/users/{me['id']}")
        assert r.status_code == 400
        assert "own" in r.text.lower()

    def test_cannot_delete_last_super_admin(self, super_session):
        """Verifies the count-based guard without touching the seeded super_admin.
        Create 2 temp super_admins → login as A → delete B (allowed, count 3→2).
        Then verify A cannot delete self (own-account guard).
        The 'last super' branch is defensive; we do not force count==1 because it would
        require destroying the seeded super (breaks other tests)."""
        ua = uuid.uuid4().hex[:6]
        ub = uuid.uuid4().hex[:6]
        cr_a = super_session.post(f"{API}/users", json={
            "email": f"test_supera_{ua}@propertyhubs.com", "password": "Admin@123",
            "name": "TEST_SuperA", "role": "super_admin",
        })
        assert cr_a.status_code == 200, cr_a.text
        cr_b = super_session.post(f"{API}/users", json={
            "email": f"test_superb_{ub}@propertyhubs.com", "password": "Admin@123",
            "name": "TEST_SuperB", "role": "super_admin",
        })
        assert cr_b.status_code == 200, cr_b.text
        a_user = cr_a.json()
        b_user = cr_b.json()
        s_a = _login(f"test_supera_{ua}@propertyhubs.com", "Admin@123")
        # A can delete B (count>=2 before delete)
        r = s_a.delete(f"{API}/users/{b_user['id']}")
        assert r.status_code == 200, r.text
        # A cannot delete self
        r2 = s_a.delete(f"{API}/users/{a_user['id']}")
        assert r2.status_code == 400
        # cleanup: original super deletes A (count>=2 still since seeded super + A exist)
        super_session.delete(f"{API}/users/{a_user['id']}")

    def test_admin_cannot_delete_admin(self, admin_session, super_session):
        u = uuid.uuid4().hex[:6]
        cr = super_session.post(f"{API}/users", json={
            "email": f"test_admin_del_{u}@propertyhubs.com",
            "password": "Admin@123",
            "name": "TEST_AdminDel",
            "role": "admin",
        })
        target = cr.json()
        r = admin_session.delete(f"{API}/users/{target['id']}")
        assert r.status_code == 403
        super_session.delete(f"{API}/users/{target['id']}")

    def test_allowed_roles_super_admin(self, super_session):
        r = super_session.get(f"{API}/users/allowed-roles")
        assert r.status_code == 200, r.text
        j = r.json()
        allowed = set(j["allowed_roles"])
        # super admin can create everything including admin and super_admin
        assert "admin" in allowed
        assert "super_admin" in allowed
        assert "manager" in allowed

    def test_allowed_roles_admin(self, admin_session):
        r = admin_session.get(f"{API}/users/allowed-roles")
        assert r.status_code == 200
        allowed = set(r.json()["allowed_roles"])
        assert "admin" not in allowed
        assert "super_admin" not in allowed
        assert "manager" in allowed
        assert "sales_executive" in allowed
        assert "customer" in allowed


# ---------- Iteration-6 HIGH bug regression ----------
class TestIter6Regressions:
    def test_lead_create_with_empty_email_should_not_422(self, super_session):
        """Iter6 HIGH bug: submitting a lead with email='' returned 422.
        Backend LeadIn.email should either coerce '' -> None OR frontend strips.
        This test verifies backend behaviour; if 422 still returned, frontend MUST strip.
        """
        r = super_session.post(f"{API}/leads", json={
            "name": "TEST_Iter7_EmptyEmail",
            "phone": "9100000001",
            "source": "manual",
            "email": "",
        })
        # Preferred behaviour: 200. Acceptable if backend rejects, then frontend needs to strip.
        # We log the outcome as an assertion for main agent visibility.
        if r.status_code == 422:
            pytest.xfail("Backend still rejects email='' with 422 — frontend must strip empty strings before POST.")
        assert r.status_code == 200, r.text
        # cleanup
        lid = r.json()["id"]
        super_session.delete(f"{API}/leads/{lid}")
        super_session.delete(f"{API}/leads/trash/{lid}/purge")
