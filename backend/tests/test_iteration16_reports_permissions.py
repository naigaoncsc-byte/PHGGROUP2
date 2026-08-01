"""
Iteration 16 tests:
- GET /api/reports/export-all (super_admin/admin)
- POST /api/leads/import (multipart CSV/XLSX)
- GET /api/leads/import/template.csv
- GET/PUT /api/users/{uid}/permissions (super_admin only)
- /api/auth/me includes permissions_override
"""
import io
import os
import csv
import time
import pytest
import requests
from openpyxl import load_workbook

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://hub-real-estate.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"

SUPER = {"email": "admin@propertyhubs.com", "password": "PhG@2026#Launch!7Q"}


def _login(email, password):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": password}, timeout=30)
    assert r.status_code == 200, f"login failed for {email}: {r.status_code} {r.text}"
    return s


@pytest.fixture(scope="module")
def super_client():
    return _login(SUPER["email"], SUPER["password"])


@pytest.fixture(scope="module")
def non_super_client(super_client):
    """Create/find a non-super_admin user (manager) and login as them."""
    users = super_client.get(f"{API}/users", timeout=30).json()
    manager = None
    for u in users:
        if u.get("role") == "manager" and u.get("email"):
            manager = u
            break
    if not manager:
        # create a manager
        payload = {
            "email": "TEST_mgr_iter16@propertyhubs.com",
            "password": "TestPass@2026#",
            "name": "TEST Manager Iter16",
            "role": "manager",
            "phone": "9000000016",
        }
        r = super_client.post(f"{API}/users", json=payload, timeout=30)
        assert r.status_code in (200, 201), f"create manager failed: {r.status_code} {r.text}"
        manager = r.json()
        # need password known - reset via update? Skip login; use a known seed manager if present.
    # Try login (only works if password known). Fall back to creating fresh one.
    login_email = "TEST_mgr_iter16@propertyhubs.com"
    login_pw = "TestPass@2026#"
    r = requests.post(f"{API}/auth/login", json={"email": login_email, "password": login_pw}, timeout=30)
    if r.status_code != 200:
        # Ensure user exists with known credentials
        super_client.post(f"{API}/users", json={
            "email": login_email, "password": login_pw, "name": "TEST Mgr16",
            "role": "manager", "phone": "9000000016"
        }, timeout=30)
        r = requests.post(f"{API}/auth/login", json={"email": login_email, "password": login_pw}, timeout=30)
    assert r.status_code == 200, f"Could not login as manager: {r.status_code} {r.text}"
    s = requests.Session()
    s.post(f"{API}/auth/login", json={"email": login_email, "password": login_pw}, timeout=30)
    return s


# ---------- 1. Export All ----------
class TestReportsExportAll:
    def test_export_all_super_admin(self, super_client):
        r = super_client.get(f"{API}/reports/export-all", timeout=60)
        assert r.status_code == 200, r.text
        ct = r.headers.get("content-type", "")
        assert "spreadsheetml" in ct, f"content-type={ct}"
        assert len(r.content) > 1000
        wb = load_workbook(io.BytesIO(r.content), read_only=True)
        names = wb.sheetnames
        # Expect these sheets to exist
        for expected in ["Leads", "Customers", "Properties", "Staff"]:
            assert expected in names, f"missing sheet {expected}, got {names}"

    def test_export_all_unauthenticated(self):
        r = requests.get(f"{API}/reports/export-all", timeout=30)
        assert r.status_code in (401, 403)

    def test_export_all_non_admin(self, non_super_client):
        r = non_super_client.get(f"{API}/reports/export-all", timeout=30)
        assert r.status_code == 403


# ---------- 2. Lead Import Template ----------
class TestLeadImportTemplate:
    def test_template_csv(self, super_client):
        r = super_client.get(f"{API}/leads/import/template.csv", timeout=30)
        assert r.status_code == 200
        assert "text/csv" in r.headers.get("content-type", "")
        first_line = r.text.splitlines()[0]
        assert first_line == "name,phone,email,source,interest,budget,city,stage,temperature,notes"


# ---------- 3. Lead Import ----------
class TestLeadImport:
    def test_import_csv_basic(self, super_client):
        csv_body = (
            "name,phone,email,source,interest,budget,city,stage,temperature,notes\n"
            "TEST Import One,9111100016,ti1@example.com,facebook,2BHK,50L,Vasai,new,warm,note1\n"
            "TEST Import Two,9111100017,ti2@example.com,website,3BHK,80L,Naigaon,contacted,hot,note2\n"
        )
        files = {"file": ("leads.csv", csv_body, "text/csv")}
        data = {"skip_duplicates": "true", "default_source": "test_import"}
        r = super_client.post(f"{API}/leads/import", files=files, data=data, timeout=60)
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["imported"] == 2, j
        assert j["skipped"] == 0, j

    def test_import_skip_duplicates(self, super_client):
        # Same phone as prev
        csv_body = (
            "name,phone,email\n"
            "TEST Dup,9111100016,dup@example.com\n"
        )
        files = {"file": ("leads.csv", csv_body, "text/csv")}
        data = {"skip_duplicates": "true", "default_source": "test_import"}
        r = super_client.post(f"{API}/leads/import", files=files, data=data, timeout=60)
        assert r.status_code == 200
        j = r.json()
        assert j["imported"] == 0
        assert j["skipped"] == 1

    def test_import_missing_required(self, super_client):
        csv_body = (
            "name,phone,email\n"
            ",9111100099,no_name@example.com\n"
            "No Phone,,np@example.com\n"
        )
        files = {"file": ("leads.csv", csv_body, "text/csv")}
        r = super_client.post(f"{API}/leads/import", files=files, data={"skip_duplicates": "true"}, timeout=60)
        assert r.status_code == 200
        j = r.json()
        assert j["imported"] == 0
        assert j["skipped"] == 2
        reasons = [e.get("reason", "") for e in j["errors"]]
        assert any("missing name or phone" in x for x in reasons)

    def test_import_forbidden_for_non_privileged(self):
        # sales_executive-like: try unauth first
        r = requests.post(f"{API}/leads/import", files={"file": ("x.csv", "a,b\n1,2\n", "text/csv")}, timeout=30)
        assert r.status_code in (401, 403)


# ---------- 4. User Permissions ----------
class TestUserPermissions:
    def _pick_target(self, super_client):
        users = super_client.get(f"{API}/users", timeout=30).json()
        for u in users:
            if u.get("role") != "super_admin":
                return u
        pytest.skip("No non-super_admin user")

    def test_get_permissions_super_admin(self, super_client):
        target = self._pick_target(super_client)
        r = super_client.get(f"{API}/users/{target['id']}/permissions", timeout=30)
        assert r.status_code == 200, r.text
        j = r.json()
        for k in ["user_id", "user_name", "user_email", "role", "modules", "actions", "role_default", "override"]:
            assert k in j, f"missing {k}"
        assert isinstance(j["modules"], list) and len(j["modules"]) > 0
        assert isinstance(j["actions"], list) and len(j["actions"]) > 0

    def test_get_permissions_bad_uid(self, super_client):
        r = super_client.get(f"{API}/users/deadbeef/permissions", timeout=30)
        assert r.status_code == 404

    def test_get_permissions_forbidden_non_super(self, non_super_client, super_client):
        target = self._pick_target(super_client)
        r = non_super_client.get(f"{API}/users/{target['id']}/permissions", timeout=30)
        assert r.status_code == 403

    def test_put_permissions_and_persist(self, super_client):
        target = self._pick_target(super_client)
        # Set override
        payload = {"permissions_override": {"leads": {"edit": True, "delete": True}}}
        r = super_client.put(f"{API}/users/{target['id']}/permissions", json=payload, timeout=30)
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["ok"] is True
        assert j["override"].get("leads", {}).get("edit") is True
        assert j["override"].get("leads", {}).get("delete") is True

        # GET verifies persisted
        r = super_client.get(f"{API}/users/{target['id']}/permissions", timeout=30)
        assert r.status_code == 200
        assert r.json()["override"].get("leads", {}).get("edit") is True

    def test_put_permissions_unknown_module_dropped(self, super_client):
        target = self._pick_target(super_client)
        payload = {"permissions_override": {"nonexistent_module": {"edit": True}, "leads": {"view": True}}}
        r = super_client.put(f"{API}/users/{target['id']}/permissions", json=payload, timeout=30)
        assert r.status_code == 200
        j = r.json()
        assert "nonexistent_module" not in j["override"]
        assert "leads" in j["override"]

    def test_put_permissions_clear_with_empty(self, super_client):
        target = self._pick_target(super_client)
        # First set
        super_client.put(f"{API}/users/{target['id']}/permissions",
                         json={"permissions_override": {"leads": {"edit": True}}}, timeout=30)
        # Clear
        r = super_client.put(f"{API}/users/{target['id']}/permissions",
                             json={"permissions_override": {}}, timeout=30)
        assert r.status_code == 200
        assert r.json()["override"] == {}
        # Verify
        r = super_client.get(f"{API}/users/{target['id']}/permissions", timeout=30)
        assert r.json()["override"] == {}

    def test_put_permissions_forbidden_non_super(self, non_super_client, super_client):
        target = self._pick_target(super_client)
        r = non_super_client.put(f"{API}/users/{target['id']}/permissions",
                                 json={"permissions_override": {"leads": {"edit": True}}}, timeout=30)
        assert r.status_code == 403


# ---------- 5. /api/auth/me includes permissions_override ----------
class TestAuthMeOverride:
    def test_me_returns_override(self, super_client, non_super_client):
        # Find the manager user id
        me = non_super_client.get(f"{API}/auth/me", timeout=30).json()
        uid = me.get("id") or me.get("_id")
        assert uid, me
        # Set override as super admin
        payload = {"permissions_override": {"reports": {"view": True}}}
        r = super_client.put(f"{API}/users/{uid}/permissions", json=payload, timeout=30)
        assert r.status_code == 200
        # /me should reflect it
        me2 = non_super_client.get(f"{API}/auth/me", timeout=30).json()
        assert "permissions_override" in me2, me2
        assert me2["permissions_override"].get("reports", {}).get("view") is True
        # cleanup
        super_client.put(f"{API}/users/{uid}/permissions", json={"permissions_override": {}}, timeout=30)


# ---------- Cleanup: remove test leads by phone prefix ----------
@pytest.fixture(scope="module", autouse=True)
def _cleanup(super_client):
    yield
    try:
        leads = super_client.get(f"{API}/leads", timeout=30).json()
        for l in leads:
            phone = str(l.get("phone", ""))
            if phone in ("9111100016", "9111100017"):
                lid = l.get("id") or l.get("_id")
                if lid:
                    super_client.delete(f"{API}/leads/{lid}", timeout=30)
    except Exception:
        pass
