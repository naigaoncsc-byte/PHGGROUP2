# Iteration 31: Global delete restriction middleware, export/assign policy, permissions API, deletion log, voice delete guard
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
VMODS = ["leads", "customers", "followups", "communications", "properties", "site_visits", "deals", "payments", "attendance",
         "employees", "tasks", "goals", "reports", "documents", "notifications", "admin_settings"]
STATE: dict = {}
DEL_PATHS = ["tasks", "follow-ups", "leads", "customers", "site-visits", "notes", "meetings", "goals", "comms", "call-logs",
             "listings", "properties", "bills", "whatsapp/templates", "leaves"]


def _login(email, pw=PW):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": pw, "location": LOC}, timeout=30)
    assert r.status_code == 200, f"{email}: {r.status_code} {r.text}"
    return s


def chat(s, sid, text):
    out = {"tools": [], "reply": "", "done": None, "errors": []}
    with s.post(f"{API}/voice/agent/chat", json={"session_id": sid, "text": text, "lang": "auto", "context": {"path": "/admin/leads"}}, stream=True, timeout=180) as r:
        assert r.status_code == 200, r.text
        for line in r.iter_lines(decode_unicode=True):
            if not line or not line.startswith("data: "):
                continue
            ev = json.loads(line[6:])
            if ev["t"] == "tool":
                out["tools"].append((ev["name"], ev["status"], ev.get("result", "")[:300] if isinstance(ev.get("result"), str) else ev.get("result")))
            elif ev["t"] == "done":
                out["done"] = ev
                out["reply"] = ev.get("reply", "")
            elif ev["t"] == "error":
                out["errors"].append(ev.get("message"))
    print(f"\n[{text}] tools={out['tools']} pending={bool(out['done'] and out['done'].get('pending'))} reply={out['reply'][:250]} err={out['errors']}")
    return out


@pytest.fixture(scope="module")
def S():
    s = {"admin": _login(*ADMIN), "mgr": _login("test_mgr_a@propertyhubs.com"), "tc": _login("test_tc_a@propertyhubs.com")}
    # create TEST admin
    email = f"test_admin_{uuid.uuid4().hex[:6]}@propertyhubs.com"
    r = s["admin"].post(f"{API}/users", json={"email": email, "password": PW, "name": "TEST_Admin Iter31", "role": "admin"}, timeout=30)
    assert r.status_code in (200, 201), r.text
    STATE["admin_uid"] = r.json().get("id")
    s["adm2"] = _login(email)
    yield s
    if STATE.get("admin_uid"):
        s["admin"].delete(f"{API}/users/{STATE['admin_uid']}", timeout=30)


def _log(S, **params):
    r = S["admin"].get(f"{API}/permissions/deletion-log", params={"limit": 300, **params}, timeout=30)
    assert r.status_code == 200
    return r.json()["items"]


class TestDeleteMiddleware:
    @pytest.mark.parametrize("who", ["mgr", "tc"])
    def test_non_admin_delete_blocked(self, S, who):
        bad = []
        for p in DEL_PATHS:
            r = S[who].delete(f"{API}/{p}/{DUMMY}", timeout=30)
            if r.status_code != 403 or r.json().get("detail") != MSG:
                bad.append((p, r.status_code, r.text[:120]))
        r = S[who].post(f"{API}/leads/trash/empty", timeout=30)
        if r.status_code != 403 or r.json().get("detail") != MSG:
            bad.append(("trash/empty", r.status_code, r.text[:120]))
        assert not bad, bad

    def test_blocked_logged(self, S):
        items = _log(S, status="blocked")
        mine = [i for i in items if i.get("path", "").endswith(DUMMY) and i["role"] in ("manager", "telecaller")]
        assert len(mine) >= 2 * len(DEL_PATHS) - 2, len(mine)
        i = mine[0]
        for k in ("user_name", "role", "module", "path", "date_ist", "time_ist"):
            assert i.get(k), k
        assert i["via"] == "app"
        assert any(i["path"].endswith("/trash/empty") for i in items)

    def test_super_admin_delete_task_logged(self, S):
        t = S["admin"].post(f"{API}/tasks", json={"title": "TEST_Del Task Iter31", "priority": "low"}, timeout=30)
        assert t.status_code in (200, 201), t.text
        tid = t.json()["id"]
        r = S["admin"].delete(f"{API}/tasks/{tid}", timeout=30)
        assert r.status_code == 200, r.text
        e = [i for i in _log(S, status="deleted") if i.get("record_id") == tid]
        assert e and e[0]["record_summary"] == "TEST_Del Task Iter31" and e[0]["module"] == "tasks"
        d = S["admin"].get(f"{API}/permissions/deletion-log/{e[0]['id']}", timeout=30)
        assert d.status_code == 200 and d.json()["snapshot"]["title"] == "TEST_Del Task Iter31"

    def test_admin_lead_delete_soft(self, S):
        r = S["admin"].post(f"{API}/leads", json={"name": "TEST_SoftDel Lead", "phone": "9876500311", "source": "manual"}, timeout=30)
        assert r.status_code in (200, 201), r.text
        lid = r.json()["id"]
        d = S["admin"].delete(f"{API}/leads/{lid}", timeout=30)
        assert d.status_code == 200, d.text
        e = [i for i in _log(S, status="deleted") if i.get("record_id") == lid]
        assert e and e[0]["soft_delete"] is True
        STATE["soft_lid"] = lid

    def test_chat_leave_not_blocked(self, S):
        me = S["tc"].get(f"{API}/auth/me", timeout=30).json()
        r = S["mgr"].post(f"{API}/chat/rooms", json={"type": "group", "name": "TEST_Room31", "member_ids": [me["id"]]}, timeout=30)
        assert r.status_code in (200, 201), r.text
        d = S["mgr"].delete(f"{API}/chat/rooms/{r.json()['id']}", timeout=30)
        assert d.status_code == 200, d.text


class TestExportAssign:
    def test_tc_export_blocked(self, S):
        r = S["tc"].get(f"{API}/tasks/export.xlsx", timeout=30)
        assert r.status_code == 403 and "Export permission is not enabled" in r.json()["detail"]

    def test_mgr_export_ok(self, S):
        assert S["mgr"].get(f"{API}/tasks/export.xlsx", timeout=30).status_code == 200

    def test_tc_assign_blocked(self, S):
        r = S["tc"].post(f"{API}/leads/bulk-assign", json={"lead_ids": [DUMMY], "assigned_to": DUMMY}, timeout=30)
        assert r.status_code == 403 and "Assign permission" in r.json()["detail"]

    def test_mgr_assign_not_policy_blocked(self, S):
        r = S["mgr"].post(f"{API}/leads/bulk-assign", json={"lead_ids": [DUMMY], "assigned_to": DUMMY}, timeout=30)
        print(r.status_code, r.text[:200])
        assert "Assign permission" not in r.text

    def test_template_exempt(self, S):
        r = S["mgr"].get(f"{API}/leads/import/template.csv", timeout=30)
        assert r.status_code == 200


class TestPermissionsApi:
    def test_actions(self, S):
        for k in ("admin", "adm2"):
            r = S[k].get(f"{API}/permissions", timeout=30)
            assert r.status_code == 200 and r.json()["actions"] == ["view", "create", "edit", "delete", "assign", "export"]
        STATE["matrix"] = S["admin"].get(f"{API}/permissions", timeout=30).json()["matrix"]

    def test_grant_delete_rejected(self, S):
        m = json.loads(json.dumps(STATE["matrix"]))
        m["manager"]["leads"]["delete"] = True
        assert S["admin"].put(f"{API}/permissions", json={"matrix": m}, timeout=30).status_code == 400

    def test_admin_cannot_change_locked_rows(self, S):
        for role in ("admin", "super_admin"):
            m = json.loads(json.dumps(STATE["matrix"]))
            m[role]["leads"]["export"] = not m[role]["leads"].get("export", True)
            r = S["adm2"].put(f"{API}/permissions", json={"matrix": m}, timeout=30)
            assert r.status_code == 403, (role, r.text)

    def test_admin_can_change_telecaller(self, S):
        m = json.loads(json.dumps(STATE["matrix"]))
        m["telecaller"]["reports"]["view"] = not m["telecaller"]["reports"].get("view", False)
        r = S["adm2"].put(f"{API}/permissions", json={"matrix": m}, timeout=30)
        assert r.status_code == 200, r.text
        # restore
        assert S["admin"].put(f"{API}/permissions", json={"matrix": STATE["matrix"]}, timeout=30).status_code == 200

    def test_me(self, S):
        assert S["tc"].get(f"{API}/permissions/me", timeout=30).json()["can_delete"] is False
        assert S["adm2"].get(f"{API}/permissions/me", timeout=30).json()["can_delete"] is True

    def test_mgr_forbidden(self, S):
        assert S["mgr"].get(f"{API}/permissions", timeout=30).status_code == 403


class TestVoiceDelete:
    def test_super_admin_voice_delete(self, S):
        adm = S["admin"]
        sa = adm.get(f"{API}/auth/me", timeout=30).json()
        adm.put(f"{API}/voice/permissions/{sa['id']}", json={"voice_access": True, "voice_permissions": {m: True for m in VMODS}}, timeout=30)
        r = adm.post(f"{API}/leads", json={"name": STATE.setdefault("vname", f"TEST_VoiceDel {uuid.uuid4().hex[:5]}"), "phone": "9876500312", "source": "manual"}, timeout=30)
        assert r.status_code in (200, 201), r.text
        lid = r.json()["id"]
        STATE["vlid"] = lid
        sid = f"TEST_{uuid.uuid4().hex[:8]}"
        o = chat(adm, sid, f"{STATE['vname']} wali lead ko delete karo")
        assert o["done"]["pending"], o
        o2 = chat(adm, sid, "haan")
        assert any(n == "confirm_pending_action" and st == "done" for n, st, _ in o2["tools"]), o2["tools"]
        tr = adm.get(f"{API}/leads/{lid}", timeout=30)
        print("lead after voice delete", tr.status_code, tr.text[:200])
        e = [i for i in _log(S, status="deleted") if i.get("record_id") == lid]
        assert e and e[0]["via"] == "voice_agent", e
        rr = adm.post(f"{API}/leads/trash/{lid}/restore", json={"reason": "test"}, timeout=30)
        assert rr.status_code == 200, rr.text

    def test_manager_voice_delete_blocked(self, S):
        adm = S["admin"]
        lst = adm.get(f"{API}/voice/permissions", timeout=30).json()["items"]
        mid = next(u["id"] for u in lst if u["email"].lower() == "test_mgr_a@propertyhubs.com")
        STATE["mid"] = mid
        adm.put(f"{API}/voice/permissions/{mid}", json={"voice_access": True, "voice_permissions": {"leads": True}}, timeout=30)
        try:
            o = chat(S["mgr"], f"TEST_{uuid.uuid4().hex[:8]}", f"{STATE['vname']} wali lead ko delete karo")
            assert not o["done"]["pending"], o["done"]["pending"]
            assert any(n == "delete_lead" and st == "error" for n, st, _ in o["tools"]), o["tools"]
            ld = adm.get(f"{API}/leads", params={"search": STATE["vname"]}, timeout=30).json()
            ld = ld if isinstance(ld, list) else ld.get("items", [])
            assert any(x["id"] == STATE["vlid"] for x in ld), "lead missing after blocked voice delete"
            b = [i for i in _log(S, status="blocked") if i.get("via") == "voice_agent" and i["role"] == "manager"]
            assert b, "no voice blocked log"
        finally:
            adm.put(f"{API}/voice/permissions/{mid}", json={"voice_access": False}, timeout=30)

    def test_cleanup(self, S):
        adm = S["admin"]
        for k in ("vlid", "soft_lid"):
            if STATE.get(k):
                adm.delete(f"{API}/leads/{STATE[k]}", timeout=30)


class TestRegression:
    # Legacy stored matrix (4 actions) must not silently remove assign/export from roles that have them by default
    def test_admin_export_assign_allowed(self, S):
        r = S["adm2"].get(f"{API}/follow-ups/export.xlsx", timeout=30)
        assert "Export permission is not enabled" not in r.text, r.text[:150]  # endpoint itself is super_admin-only
        r = S["adm2"].post(f"{API}/leads/bulk-assign", json={"lead_ids": [], "assigned_to": STATE["admin_uid"]}, timeout=30)
        assert "Assign permission" not in r.text, r.text

    def test_mgr_followup_export_allowed(self, S):
        r = S["mgr"].get(f"{API}/follow-ups/export.xlsx", timeout=30)
        assert "Export permission is not enabled" not in r.text, r.text[:150]  # endpoint itself is super_admin-only

    def test_unchanged_matrix_save_ok(self, S):
        m = S["admin"].get(f"{API}/permissions", timeout=30).json()["matrix"]
        r = S["admin"].put(f"{API}/permissions", json={"matrix": m}, timeout=30)
        assert r.status_code == 200, r.text

    def test_mgr_lead_followup_crud(self, S):
        r = S["mgr"].post(f"{API}/leads", json={"name": "TEST_Mgr Lead31", "phone": "9876500313", "source": "manual"}, timeout=30)
        assert r.status_code in (200, 201), r.text
        lead = r.json()
        STATE["mgr_lid"] = lead["id"]
        u = S["mgr"].put(f"{API}/leads/{lead['id']}", json={**{k: lead.get(k) for k in ("name", "phone", "source", "deal_type", "temperature", "stage")}, "notes": "TEST_edit"}, timeout=30)
        assert u.status_code == 200 and u.json()["notes"] == "TEST_edit", u.text
        f = S["mgr"].post(f"{API}/follow-ups", json={"lead_id": lead["id"], "follow_up_date": "2026-12-01"}, timeout=30)
        assert f.status_code in (200, 201), f.text
        c = S["mgr"].patch(f"{API}/follow-ups/{f.json()['id']}/complete", json={"outcome": "TEST done", "conversation": "TEST"}, timeout=30)
        assert c.status_code == 200, c.text

    def test_task_complete_and_misc(self, S):
        t = S["admin"].post(f"{API}/tasks", json={"title": "TEST_Complete31"}, timeout=30).json()
        assert S["admin"].patch(f"{API}/tasks/{t['id']}/complete", timeout=30).status_code == 200
        S["admin"].delete(f"{API}/tasks/{t['id']}", timeout=30)
        assert S["admin"].get(f"{API}/chat/rooms", timeout=30).status_code == 200
        assert S["admin"].get(f"{API}/location/tracking", timeout=30).status_code == 200
        assert S["admin"].get(f"{API}/voice/me", timeout=30).status_code == 200
        if STATE.get("mgr_lid"):
            S["admin"].delete(f"{API}/leads/{STATE['mgr_lid']}", timeout=30)
