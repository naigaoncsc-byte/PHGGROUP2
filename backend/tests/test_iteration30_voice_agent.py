# Iteration 30: AI Voice WORK AGENT (SSE /voice/agent/chat), module-based permissions, confirmation flow, RBAC
import json
import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
ADMIN = ("admin@propertyhubs.com", "PhG@2026#Launch!7Q")
PW = "TestPass@2026#"
LOC = {"lat": 19.391, "lng": 72.8397, "accuracy": 20, "address": "Test"}
MODULES = ["leads", "customers", "followups", "communications", "properties", "site_visits", "deals", "payments", "attendance",
           "employees", "tasks", "goals", "reports", "documents", "notifications", "admin_settings"]
PHONE = "9876511223"
IST = timezone(timedelta(hours=5, minutes=30))
STATE: dict = {}


def _login(email, pw=PW):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": pw, "location": LOC}, timeout=30)
    assert r.status_code == 200, f"{email}: {r.status_code} {r.text}"
    return s


def chat(s, sid, text, path="/admin/dashboard"):
    """Stream the SSE endpoint, return dict(tools=[(name,status)], reply, done, errors)."""
    out = {"tools": [], "reply": "", "done": None, "errors": [], "deltas": 0}
    with s.post(f"{API}/voice/agent/chat", json={"session_id": sid, "text": text, "lang": "auto", "context": {"path": path}}, stream=True, timeout=180) as r:
        assert r.status_code == 200, r.text
        assert "text/event-stream" in r.headers.get("content-type", "")
        for line in r.iter_lines(decode_unicode=True):
            if not line or not line.startswith("data: "):
                continue
            ev = json.loads(line[6:])
            if ev["t"] == "delta":
                out["deltas"] += 1
            elif ev["t"] == "tool":
                out["tools"].append((ev["name"], ev["status"]))
            elif ev["t"] == "done":
                out["done"] = ev
                out["reply"] = ev.get("reply", "")
            elif ev["t"] == "error":
                out["errors"].append(ev.get("message"))
    print(f"\n[{text}] tools={out['tools']} pending={bool(out['done'] and out['done'].get('pending'))} effects={out['done'] and out['done'].get('effects')} reply={out['reply'][:200]} err={out['errors']}")
    return out


def done_tools(o):
    return [n for n, st in o["tools"] if st == "done"]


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


class TestVoiceAgent:
    # --- metadata / permissions ---
    def test_meta(self, S, ids):
        r = S["admin"].put(f"{API}/voice/permissions/{ids['super']}", json={"voice_access": True, "voice_permissions": {m: True for m in MODULES}}, timeout=30)
        assert r.status_code == 200 and all(r.json()["voice_permissions"].values())
        me = S["admin"].get(f"{API}/voice/me", timeout=30).json()
        assert sorted(me["voice_permissions"]) == sorted(MODULES) and sorted(me["labels"]) == sorted(MODULES)
        assert me["labels"]["payments"] == "Payments, bills & commission"
        lst = S["admin"].get(f"{API}/voice/permissions", timeout=30).json()
        assert len(lst["commands"]) == 16
        for u in lst["items"]:
            assert set(u["voice_permissions"]) == set(MODULES)
        assert S["admin"].post(f"{API}/voice/command", json={"command": "leads"}, timeout=30).status_code in (404, 405)

    def test_list_followups(self, S):
        o = chat(S["admin"], STATE.setdefault("sid", f"TEST_{uuid.uuid4().hex[:8]}"), "Aaj ke saare pending follow-ups dikhao")
        assert "list_followups" in done_tools(o) or "daily_agenda" in done_tools(o)
        assert o["done"] and o["reply"] and not o["errors"]

    def test_create_lead_pending_then_confirm(self, S):
        adm, sid = S["admin"], f"TEST_{uuid.uuid4().hex[:8]}"
        STATE["sid"] = sid
        pre = adm.get(f"{API}/leads", params={"search": PHONE}, timeout=30).json()
        if pre:
            STATE["lead_id"] = pre[0]["id"]
            pytest.skip("TEST lead with this phone already exists (previous run)")
        o = chat(adm, sid, f"TEST_Voice Lead naam ka naya lead add karo mobile {PHONE} 2 BHK Virar budget 25 lakh")
        assert "create_lead" in [n for n, _ in o["tools"]]
        assert o["done"]["pending"] is not None and o["done"]["pending"]["tool"] == "create_lead"
        assert adm.get(f"{API}/leads", params={"search": PHONE}, timeout=30).json() == []
        o2 = chat(adm, sid, "haan")
        assert "confirm_pending_action" in done_tools(o2)
        assert o2["done"]["pending"] is None
        rows = adm.get(f"{API}/leads", params={"search": PHONE}, timeout=30).json()
        assert len(rows) == 1 and rows[0]["phone"].endswith(PHONE)
        STATE["lead_id"] = rows[0]["id"]
        assert {"navigate": f"/admin/leads/{rows[0]['id']}"} in o2["done"]["effects"]

    def test_assign_cancel(self, S):
        adm, sid = S["admin"], f"TEST_{uuid.uuid4().hex[:8]}"
        lid = STATE["lead_id"]
        before = adm.get(f"{API}/leads/{lid}/detail", timeout=30).json().get("assigned_to")
        o = chat(adm, sid, "TEST_Voice Lead ko Manager One ko assign karo")
        STATE["assign_first"] = o
        if not o["done"]["pending"]:
            pytest.fail(f"assign did not create pending (maybe ambiguous/no match): {o['reply']}")
        o2 = chat(adm, sid, "no")
        assert "cancel_pending_action" in done_tools(o2) and o2["done"]["pending"] is None
        assert adm.get(f"{API}/leads/{lid}/detail", timeout=30).json().get("assigned_to") == before

    def test_create_followup(self, S):
        adm = S["admin"]
        o = chat(adm, f"TEST_{uuid.uuid4().hex[:8]}", "Kal 11 baje TEST_Voice Lead ka follow-up set karo")
        assert "create_followup" in done_tools(o)
        tomorrow = (datetime.now(IST) + timedelta(days=1)).date().isoformat()
        r = adm.get(f"{API}/follow-ups", params={"scope": "all", "lead_id": STATE["lead_id"]}, timeout=30).json()
        items = r.get("items", r) if isinstance(r, dict) else r
        assert any(f.get("follow_up_date") == tomorrow and (f.get("follow_up_time") or "").startswith("11:00") for f in items), items

    def test_search_properties(self, S):
        o = chat(S["admin"], f"TEST_{uuid.uuid4().hex[:8]}", "Show all 2 BHK flats under 30 lakh")
        assert "search_properties" in done_tools(o)

    def test_report(self, S):
        o = chat(S["admin"], f"TEST_{uuid.uuid4().hex[:8]}", "Meri monthly performance report batao")
        # LLM may pick goals_progress (my performance vs targets) or get_report — both are valid read actions
        assert any(t in done_tools(o) for t in ("get_report", "goals_progress", "team_performance")), o["tools"]
        o2 = chat(S["admin"], f"TEST_{uuid.uuid4().hex[:8]}", "Is mahine ka MIS monthly sales report dikhao")
        assert "get_report" in done_tools(o2), o2["tools"]

    def test_whatsapp_confirm(self, S):
        adm, sid = S["admin"], f"TEST_{uuid.uuid4().hex[:8]}"
        o = chat(adm, sid, "TEST_Voice Lead ko WhatsApp bhejo: Namaste, site visit kal 11 baje")
        assert o["done"]["pending"] and o["done"]["pending"]["tool"] == "send_message"
        o2 = chat(adm, sid, "yes")
        assert "confirm_pending_action" in done_tools(o2)
        launches = [e.get("launch") for e in o2["done"]["effects"] if e.get("launch")]
        assert launches and launches[0].startswith("https://wa.me/")
        r = adm.get(f"{API}/comms", params={"lead_id": STATE["lead_id"]}, timeout=30).json()
        items = r.get("items", r) if isinstance(r, dict) else r
        assert any(c.get("channel") == "wa_msg" for c in items), items

    def test_ambiguous_staff(self, S):
        adm, sid = S["admin"], f"TEST_{uuid.uuid4().hex[:8]}"
        lid = STATE["lead_id"]
        before = adm.get(f"{API}/leads/{lid}/detail", timeout=30).json().get("assigned_to")
        o = chat(adm, sid, "Manager ko lead assign karo TEST_Voice Lead")
        assert o["done"]["pending"] is None, o["done"]["pending"]
        assert adm.get(f"{API}/leads/{lid}/detail", timeout=30).json().get("assigned_to") == before
        assert "confirm_pending_action" not in done_tools(o)

    def test_logs(self, S):
        r = S["admin"].get(f"{API}/voice/logs", params={"limit": 20}, timeout=30)
        assert r.status_code == 200
        it = r.json()["items"]
        assert it and all(k in it[0] for k in ("text", "tools", "reply", "user_name"))
        assert isinstance(it[0]["tools"], list) and "_id" not in it[0]
        assert S["tc_b"].get(f"{API}/voice/logs", timeout=30).status_code == 403

    def test_reset(self, S):
        adm, sid = S["admin"], f"TEST_{uuid.uuid4().hex[:8]}"
        o = chat(adm, sid, "TEST_Voice Lead ko delete kar do")
        assert o["done"]["pending"] is not None
        assert adm.post(f"{API}/voice/agent/reset", json={"session_id": sid}, timeout=30).status_code == 200
        o2 = chat(adm, sid, "haan")
        assert "confirm_pending_action" not in done_tools(o2)
        assert adm.get(f"{API}/leads/{STATE['lead_id']}/detail", timeout=30).status_code == 200
        assert (adm.get(f"{API}/leads/{STATE['lead_id']}/detail", timeout=30).json().get("deleted") in (None, False))

    # --- Telecaller A enforcement ---
    def test_tc_a_module_denied(self, S, ids):
        S["admin"].put(f"{API}/voice/permissions/{ids['tc_a']}", json={"voice_access": True, "voice_permissions": {"followups": True}}, timeout=30)
        o = chat(S["tc_a"], f"TEST_{uuid.uuid4().hex[:8]}", "Rahul naam ka naya lead add karo mobile 9000000001")
        assert "create_lead" not in done_tools(o) and not o["done"]["pending"]
        assert S["admin"].get(f"{API}/leads", params={"search": "9000000001"}, timeout=30).json() == []

    def test_tc_a_crm_rbac(self, S, ids):
        S["admin"].put(f"{API}/voice/permissions/{ids['tc_a']}", json={"voice_access": True, "voice_permissions": {"followups": True, "attendance": True}}, timeout=30)
        sid = f"TEST_{uuid.uuid4().hex[:8]}"
        o = chat(S["tc_a"], sid, "Manager One ki aaj ki attendance present mark karo")
        STATE["att"] = o
        if o["done"]["pending"]:
            o2 = chat(S["tc_a"], sid, "haan")
            assert ("confirm_pending_action", "error") in o2["tools"], o2["tools"]
        else:
            # resolved/rejected before confirmation (e.g. staff lookup 403) — must still be an error, never done
            assert ("mark_attendance", "done") not in o["tools"]

    def test_tc_a_access_off(self, S, ids):
        S["admin"].put(f"{API}/voice/permissions/{ids['tc_a']}", json={"voice_access": False}, timeout=30)
        o = chat(S["tc_a"], f"TEST_{uuid.uuid4().hex[:8]}", "leads dikhao")
        assert o["errors"] and "disabled" in o["errors"][0]

    def test_zz_final_state(self, S, ids):
        S["admin"].put(f"{API}/voice/permissions/{ids['tc_a']}", json={"voice_access": True, "voice_permissions": {"followups": True}}, timeout=30)
        me = S["tc_a"].get(f"{API}/voice/me", timeout=30).json()
        assert me["voice_access"] is True and [k for k, v in me["voice_permissions"].items() if v] == ["followups"]
