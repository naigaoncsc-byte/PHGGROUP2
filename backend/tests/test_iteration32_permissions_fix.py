# Iteration 32: retest of _effective_matrix layering, PUT /permissions validation, _policy_user session validation + delete regression
import json
import os
import uuid

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
ADMIN = ("admin@propertyhubs.com", "PhG@2026#Launch!7Q")
PW = "TestPass@2026#"
LOC = {"lat": 19.391, "lng": 72.8397, "accuracy": 20, "address": "Test"}
MSG = "Delete permission is restricted to Admin and Super Admin."
DUMMY = "0123456789abcdef01234567"
STATE: dict = {}


def _login(email, pw=PW):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": pw, "location": LOC}, timeout=30)
    assert r.status_code == 200, f"{email}: {r.status_code} {r.text}"
    return s


@pytest.fixture(scope="module")
def S():
    s = {"admin": _login(*ADMIN), "mgr": _login("test_mgr_a@propertyhubs.com"), "tc": _login("test_tc_a@propertyhubs.com")}
    STATE["orig"] = s["admin"].get(f"{API}/permissions", timeout=30).json()["matrix"]
    email = f"test_admin_{uuid.uuid4().hex[:6]}@propertyhubs.com"
    r = s["admin"].post(f"{API}/users", json={"email": email, "password": PW, "name": "TEST_Admin Iter32", "role": "admin"}, timeout=30)
    assert r.status_code in (200, 201), r.text
    STATE["admin_uid"] = r.json().get("id")
    s["adm2"] = _login(email)
    yield s
    # restore original matrix + cleanup
    rr = s["admin"].put(f"{API}/permissions", json={"matrix": STATE["orig"]}, timeout=30)
    print("restore matrix", rr.status_code, rr.text[:120])
    if STATE.get("admin_uid"):
        s["admin"].delete(f"{API}/users/{STATE['admin_uid']}", timeout=30)


def _cp(m):
    return json.loads(json.dumps(m))


# FIXED-1: effective matrix (export/assign defaults layered)
class TestEffectiveMatrix:
    def test_matrix_shape(self, S):
        d = S["admin"].get(f"{API}/permissions", timeout=30).json()
        m = d["matrix"]
        bad = []
        for role in ("super_admin", "admin"):
            for mod in d["modules"]:
                for a in d["actions"]:
                    if m[role][mod].get(a) is not True:
                        bad.append((role, mod, a))
        assert not bad, bad
        assert m["hr"]["staff"]["delete"] is False
        assert m["accountant"]["finance"]["delete"] is False
        assert m["legal"]["legal"]["delete"] is False
        assert m["manager"]["leads"]["export"] is True
        nonadmin_del = [(r, mod) for r in m if r not in ("super_admin", "admin") for mod in m[r] if m[r][mod].get("delete")]
        assert not nonadmin_del, nonadmin_del

    @pytest.mark.parametrize("path", ["follow-ups/export.xlsx", "reports/staff/export", "tasks/export.xlsx"])
    def test_admin_role_export(self, S, path):
        r = S["adm2"].get(f"{API}/{path}", timeout=60)
        # follow-ups export has its own super_admin-only endpoint guard ("Forbidden"); only the policy message is a failure
        assert "Export permission is not enabled" not in r.text, r.text
        if path != "follow-ups/export.xlsx":
            assert r.status_code == 200, (path, r.status_code, r.text[:200])

    @pytest.mark.parametrize("path", ["follow-ups/export.xlsx", "data/export.xlsx?module=leads", "reports/staff/export"])
    def test_super_admin_export(self, S, path):
        r = S["admin"].get(f"{API}/{path}", timeout=90)
        assert r.status_code == 200, (path, r.status_code, r.text[:200])

    @pytest.mark.parametrize("who", ["adm2", "mgr", "admin"])
    def test_bulk_assign_not_blocked(self, S, who):
        r = S[who].post(f"{API}/leads/bulk-assign", json={"lead_ids": [DUMMY], "assigned_to": STATE["admin_uid"]}, timeout=30)
        print(who, r.status_code, r.text[:200])
        assert "Assign permission" not in r.text

    def test_tc_export_blocked(self, S):
        r = S["tc"].get(f"{API}/follow-ups/export.xlsx", timeout=30)
        assert r.status_code == 403 and "Export permission is not enabled" in r.json()["detail"], r.text


# FIXED-2: PUT /permissions validation
class TestPutPermissions:
    def test_unchanged_save(self, S):
        m = S["admin"].get(f"{API}/permissions", timeout=30).json()["matrix"]
        r = S["admin"].put(f"{API}/permissions", json={"matrix": m}, timeout=30)
        assert r.status_code == 200, r.text

    def test_toggle_tc_export_persists(self, S):
        m = _cp(STATE["orig"])
        new = not m["telecaller"]["leads"]["export"]
        m["telecaller"]["leads"]["export"] = new
        r = S["admin"].put(f"{API}/permissions", json={"matrix": m}, timeout=30)
        assert r.status_code == 200, r.text
        g = S["admin"].get(f"{API}/permissions", timeout=30).json()["matrix"]
        assert g["telecaller"]["leads"]["export"] is new
        if new:  # enforcement now flips for telecaller
            e = S["tc"].get(f"{API}/follow-ups/export.xlsx", timeout=30)
            print("tc export after enable", e.status_code, e.text[:120])
            assert "Export permission is not enabled" not in e.text
        assert S["admin"].put(f"{API}/permissions", json={"matrix": STATE["orig"]}, timeout=30).status_code == 200

    def test_grant_delete_400(self, S):
        m = _cp(STATE["orig"])
        m["manager"]["leads"]["delete"] = True
        r = S["admin"].put(f"{API}/permissions", json={"matrix": m}, timeout=30)
        assert r.status_code == 400, r.text

    @pytest.mark.parametrize("role", ["admin", "super_admin"])
    def test_admin_cannot_change_locked(self, S, role):
        m = _cp(STATE["orig"])
        m[role]["leads"]["export"] = False
        r = S["adm2"].put(f"{API}/permissions", json={"matrix": m}, timeout=30)
        assert r.status_code == 403, r.text

    def test_admin_can_change_tc(self, S):
        m = _cp(STATE["orig"])
        m["telecaller"]["reports"]["view"] = not m["telecaller"]["reports"]["view"]
        r = S["adm2"].put(f"{API}/permissions", json={"matrix": m}, timeout=30)
        assert r.status_code == 200, r.text
        assert S["admin"].put(f"{API}/permissions", json={"matrix": STATE["orig"]}, timeout=30).status_code == 200


# FIXED-3: stale session token returns 401 from the policy path
class TestPolicySession:
    def test_stale_session_401(self, S):
        a = _login("test_tc_b@propertyhubs.com")
        b = _login("test_tc_b@propertyhubs.com")
        before = len(S["admin"].get(f"{API}/permissions/deletion-log", params={"status": "blocked", "limit": 1000}, timeout=30).json()["items"])
        ra = a.delete(f"{API}/tasks/{DUMMY}", timeout=30)
        assert ra.status_code == 401, (ra.status_code, ra.text)
        rb = b.delete(f"{API}/tasks/{DUMMY}", timeout=30)
        assert rb.status_code == 403 and rb.json()["detail"] == MSG, rb.text
        items = S["admin"].get(f"{API}/permissions/deletion-log", params={"status": "blocked", "limit": 5}, timeout=30).json()["items"]
        tcb = [i for i in items if i.get("path") == f"/api/tasks/{DUMMY}" and i["role"] == "telecaller"]
        assert tcb, "blocked log missing for session B"
        print("blocked count before", before)


# Quick regression of iteration_31
class TestRegression:
    @pytest.mark.parametrize("who", ["mgr", "tc"])
    @pytest.mark.parametrize("p", ["tasks", "leads", "follow-ups"])
    def test_non_admin_delete_403(self, S, who, p):
        r = S[who].delete(f"{API}/{p}/{DUMMY}", timeout=30)
        assert r.status_code == 403 and r.json().get("detail") == MSG, r.text

    def test_super_admin_task_delete_logged(self, S):
        t = S["admin"].post(f"{API}/tasks", json={"title": "TEST_Del Task Iter32", "priority": "low"}, timeout=30)
        assert t.status_code in (200, 201), t.text
        tid = t.json()["id"]
        assert S["admin"].delete(f"{API}/tasks/{tid}", timeout=30).status_code == 200
        assert S["admin"].get(f"{API}/tasks/{tid}", timeout=30).status_code == 404
        e = [i for i in S["admin"].get(f"{API}/permissions/deletion-log", params={"status": "deleted", "limit": 50}, timeout=30).json()["items"] if i.get("record_id") == tid]
        assert e and e[0]["record_summary"] == "TEST_Del Task Iter32"
