"""Retired: iteration 29 asserted the legacy 10-command model and POST /voice/command, replaced in iteration 30 by 16 module permissions and /voice/agent/chat (see test_iteration30_voice_agent.py)."""
import pytest
pytestmark = pytest.mark.skip(reason="superseded by test_iteration30_voice_agent.py")

# Iteration 29: AI Voice Agent permissions (admin controlled) + iteration_28 fixes (template placeholders, purge comm_logs)
import os
import random

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
ADMIN = ("admin@propertyhubs.com", "PhG@2026#Launch!7Q")
PW = "TestPass@2026#"
LOC = {"lat": 19.391, "lng": 72.8397, "accuracy": 20, "address": "Test"}


def _login(email, pw=PW):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": pw, "location": LOC}, timeout=30)
    assert r.status_code == 200, f"{email}: {r.status_code} {r.text}"
    return s


@pytest.fixture(scope="module")
def S():
    return {"admin": _login(*ADMIN), "tc_a": _login("test_tc_a@propertyhubs.com"), "tc_b": _login("test_tc_b@propertyhubs.com")}


@pytest.fixture(scope="module")
def ids(S):
    r = S["admin"].get(f"{API}/voice/permissions", timeout=30)
    m = {u["email"].lower(): u for u in r.json()["items"]}
    out = {k: m[f"test_{k}@propertyhubs.com"]["id"] for k in ("tc_a", "tc_b", "mgr_a")}
    out["super"] = m["admin@propertyhubs.com"]["id"]
    return out


def cmd(s, c):
    return s.post(f"{API}/voice/command", json={"command": c}, timeout=30)


# --- Voice: employee restrictions ---
class TestVoiceEmployeeDenied:
    def test_reset_tc_a_off(self, S, ids):
        r = S["admin"].put(f"{API}/voice/permissions/{ids['tc_a']}", json={"voice_access": False, "voice_permissions": {}}, timeout=30)
        assert r.status_code == 200 and r.json()["voice_access"] is False

    def test_me_off_and_command_403(self, S):
        r = S["tc_a"].get(f"{API}/voice/me", timeout=30)
        assert r.status_code == 200 and r.json()["voice_access"] is False
        assert len(r.json()["voice_permissions"]) == 10
        assert cmd(S["tc_a"], "search_leads").status_code == 403

    def test_employee_cannot_manage(self, S, ids):
        assert S["tc_a"].put(f"{API}/voice/permissions/{ids['tc_a']}", json={"voice_access": True}, timeout=30).status_code == 403
        assert S["tc_a"].get(f"{API}/voice/permissions", timeout=30).status_code == 403
        assert S["tc_a"].post(f"{API}/voice/permissions/bulk", json={"all": True, "voice_access": True}, timeout=30).status_code == 403
        assert S["tc_a"].get(f"{API}/voice/permissions/history", timeout=30).status_code == 403


# --- Voice: admin grants + enforcement ---
class TestVoiceAdmin:
    def test_list(self, S):
        d = S["admin"].get(f"{API}/voice/permissions", timeout=30).json()
        assert len(d["commands"]) == 10 and isinstance(d["items"], list) and len(d["items"]) > 0
        assert all(u["role"] != "customer" for u in d["items"])
        assert "_id" not in d["items"][0]

    def test_grant_search_only(self, S, ids):
        r = S["admin"].put(f"{API}/voice/permissions/{ids['tc_a']}", json={"voice_access": True, "voice_permissions": {"search_leads": True}}, timeout=30)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["voice_access"] is True and d["voice_permissions"]["search_leads"] is True and d["voice_permissions"]["assign_leads"] is False
        me = S["tc_a"].get(f"{API}/voice/me", timeout=30).json()
        assert me["voice_access"] is True and me["voice_permissions"]["search_leads"] is True

    def test_command_enforcement(self, S):
        r = cmd(S["tc_a"], "search_leads")
        assert r.status_code == 200 and r.json()["ok"] is True and "Permission verified" in r.json()["message"]
        assert cmd(S["tc_a"], "assign_leads").status_code == 403
        assert cmd(S["tc_a"], "rm_rf_everything").status_code == 400
        assert S["tc_a"].get(f"{API}/leads", timeout=30).status_code == 200

    def test_empty_body_400(self, S, ids):
        assert S["admin"].put(f"{API}/voice/permissions/{ids['tc_a']}", json={}, timeout=30).status_code == 400

    def test_bad_uid_404(self, S):
        assert S["admin"].put(f"{API}/voice/permissions/notanid", json={"voice_access": True}, timeout=30).status_code == 404

    def test_bulk_two(self, S, ids):
        r = S["admin"].post(f"{API}/voice/permissions/bulk", json={"user_ids": [ids["tc_a"], ids["tc_b"]], "voice_access": True, "voice_permissions": {"make_calls": True}}, timeout=30)
        assert r.status_code == 200 and r.json()["updated"] == 2
        assert cmd(S["tc_b"], "make_calls").status_code == 200
        assert cmd(S["tc_b"], "search_leads").status_code == 403

    def test_bulk_all_off(self, S):
        r = S["admin"].post(f"{API}/voice/permissions/bulk", json={"all": True, "voice_access": False}, timeout=30)
        assert r.status_code == 200 and r.json()["updated"] > 2
        assert cmd(S["tc_a"], "make_calls").status_code == 403
        assert S["tc_a"].get(f"{API}/leads", timeout=30).status_code == 200
        d = S["admin"].get(f"{API}/voice/permissions", timeout=30).json()
        assert not any(u["voice_access"] for u in d["items"])

    def test_history(self, S, ids):
        r = S["admin"].get(f"{API}/voice/permissions/history", params={"user_id": ids["tc_a"]}, timeout=30)
        items = r.json()["items"]
        assert r.status_code == 200 and len(items) >= 3
        h = items[0]
        for k in ("admin_name", "employee_name", "action", "changes", "at"):
            assert k in h
        assert all(i["employee_id"] == ids["tc_a"] for i in items)
        assert h["action"] == "bulk_all"


# --- Voice: admin (non-super) cannot touch super_admin ---
class TestVoiceAdminRole:
    def test_admin_cannot_change_super(self, S, ids):
        email = f"test_voice_admin_{random.randint(1000, 9999)}@propertyhubs.com"
        r = S["admin"].post(f"{API}/users", json={"email": email, "password": PW, "name": "TEST_Voice Admin", "role": "admin", "phone": "98" + str(random.randint(10000000, 99999999))}, timeout=30)
        assert r.status_code in (200, 201), r.text
        uid = r.json().get("id")
        try:
            a = _login(email)
            assert a.get(f"{API}/voice/permissions", timeout=30).status_code == 200
            assert a.put(f"{API}/voice/permissions/{ids['super']}", json={"voice_access": True}, timeout=30).status_code == 403
            # bulk by admin must skip super admin
            r2 = a.post(f"{API}/voice/permissions/bulk", json={"user_ids": [ids["super"]], "voice_access": True}, timeout=30)
            assert r2.status_code == 200 and r2.json()["updated"] == 0
            assert a.put(f"{API}/voice/permissions/{ids['tc_b']}", json={"voice_access": False}, timeout=30).status_code == 200
        finally:
            S["admin"].delete(f"{API}/users/{uid}", timeout=30)


# --- Iter28 fixes: template placeholders + purge comm_logs ---
class TestCommFixes:
    def test_template_fill_and_purge(self, S, ids):
        adm = S["admin"]
        t = adm.post(f"{API}/whatsapp/templates", json={"name": "TEST_Voice Tpl", "message": "Hi {name}, this is {agent_name}. {{name}} ok", "category": "custom"}, timeout=30)
        assert t.status_code in (200, 201), t.text
        tid = t.json()["id"]
        phone = "97" + "".join(random.choice("0123456789") for _ in range(8))
        ld = adm.post(f"{API}/leads?force=1", json={"name": "TEST_Voice Lead", "phone": phone, "source": "manual", "assigned_to": ids["tc_a"], "assigned_to_name": "Telecaller A"}, timeout=30).json()
        lid = ld["id"]
        try:
            r = S["tc_a"].post(f"{API}/comms/start", json={"lead_id": lid, "channel": "wa_msg", "template_id": tid, "message": ""}, timeout=30)
            assert r.status_code == 200, r.text
            from urllib.parse import unquote
            assert "TEST_Voice" in unquote(r.json()["launch_url"]).replace("+", " ")
            msg = next(i for i in adm.get(f"{API}/comms", params={"lead_id": lid}, timeout=30).json()["items"] if i["id"] == r.json()["id"])["message"]
            assert "{" not in msg and "TEST_Voice Lead" in msg and "Telecaller A" in msg, msg
            assert len(adm.get(f"{API}/comms", params={"lead_id": lid}, timeout=30).json().get("items", [])) >= 1
            assert adm.delete(f"{API}/leads/{lid}", timeout=30).status_code == 200
            assert adm.delete(f"{API}/leads/trash/{lid}/purge", timeout=30).status_code == 200
            c = adm.get(f"{API}/comms", params={"lead_id": lid}, timeout=30)
            assert c.status_code in (403, 404) or len(c.json().get("items", [])) == 0, c.text
        finally:
            adm.delete(f"{API}/whatsapp/templates/{tid}", timeout=30)
            adm.delete(f"{API}/leads/{lid}", timeout=30)
            adm.delete(f"{API}/leads/trash/{lid}/purge", timeout=30)


# --- Final state: all OFF except TA with search_leads ---
class TestZFinalState:
    def test_final(self, S, ids):
        S["admin"].post(f"{API}/voice/permissions/bulk", json={"all": True, "voice_access": False}, timeout=30)
        r = S["admin"].put(f"{API}/voice/permissions/{ids['tc_a']}", json={"voice_access": True, "voice_permissions": {"search_leads": True}}, timeout=30)
        assert r.status_code == 200
