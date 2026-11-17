# Iteration 33: Habit Tracker RBAC, Follow-up stages + site visits + lead activity, Auto-transfer timer + cron
import os
import random
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests
from pymongo import MongoClient

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
ADMIN = ("admin@propertyhubs.com", "PhG@2026#Launch!7Q")
PW = "TestPass@2026#"
LOC = {"lat": 19.391, "lng": 72.8397, "accuracy": 20, "address": "Test"}
DEL_MSG = "Delete permission is restricted to Admin and Super Admin."
TODAY = (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)).date().isoformat()
CRON_SECRET = [l.split("=", 1)[1].strip().strip('"') for l in open("/app/backend/.env") if l.startswith("WEBHOOK_CRON_SECRET")][0]
mdb = MongoClient("mongodb://localhost:27017")["test_database"]
ST: dict = {"habits": [], "leads": []}


def _login(email, pw=PW):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": pw, "location": LOC}, timeout=30)
    assert r.status_code == 200, f"{email}: {r.status_code} {r.text}"
    s.me = r.json().get("user") or s.get(f"{API}/auth/me").json()
    return s


@pytest.fixture(scope="module")
def S():
    s = {"admin": _login(*ADMIN), "mgr": _login("test_mgr_a@propertyhubs.com"), "tc": _login("test_tc_a@propertyhubs.com"), "tcb": _login("test_tc_b@propertyhubs.com")}
    for k in s:
        s[k].uid = s[k].me.get("id")
    yield s
    for hid in ST["habits"]:
        s["admin"].delete(f"{API}/habits/{hid}", timeout=30)
    s["admin"].put(f"{API}/habits/permissions/user/{s['tc'].uid}", json={"override": {}}, timeout=30)
    for lid in ST["leads"]:
        s["admin"].delete(f"{API}/leads/{lid}", timeout=30)
        s["admin"].delete(f"{API}/leads/trash/{lid}/purge", timeout=30)
    s["admin"].put(f"{API}/settings/lead-auto-transfer", json={"enabled": False, "minutes": 30, "target": "manager"}, timeout=30)


def _lead(sess, name):
    r = sess.post(f"{API}/leads", json={"name": f"TEST_{name}", "phone": f"+9198{random.randint(10000000, 99999999)}", "source": "walk_in", "stage": "new"}, timeout=30)
    assert r.status_code in (200, 201), r.text
    lid = r.json().get("id")
    ST["leads"].append(lid)
    return r.json()


def _fu(lid, **kw):
    return {"lead_id": lid, "follow_up_date": TODAY, "follow_up_time": "11:00", "conversation": "TEST_ conv", **kw}


# ---------------- HABITS ----------------
class TestHabits:
    def test_tc_personal_habit_and_log(self, S):
        tc = S["tc"]
        r = tc.post(f"{API}/habits", json={"title": "TEST_Calls", "target": 3, "unit": "calls"}, timeout=30)
        assert r.status_code == 200, r.text
        hid = r.json()["id"]
        ST["habits"].append(hid)
        ST["hid"] = hid
        r = tc.post(f"{API}/habits/{hid}/log", json={"value": 2}, timeout=30)
        assert r.status_code == 200 and r.json()["completed"] is False, r.text
        r = tc.post(f"{API}/habits/{hid}/log", json={"value": 3}, timeout=30)
        assert r.json()["completed"] is True and r.json()["streak"] >= 1, r.text
        items = tc.get(f"{API}/habits", timeout=30).json()["items"]
        h = next(i for i in items if i["id"] == hid)
        assert h["completed"] is True and h["today"]["value"] == 3

    def test_tc_denied(self, S):
        tc = S["tc"]
        assert tc.post(f"{API}/habits", json={"title": "TEST_co", "type": "company"}, timeout=30).status_code == 403
        assert tc.get(f"{API}/habits/history", timeout=30).status_code == 200
        assert tc.get(f"{API}/habits/report", params={"period": "weekly"}, timeout=30).status_code == 403
        assert tc.get(f"{API}/habits/report/export.xlsx", timeout=30).status_code == 403
        r = tc.delete(f"{API}/habits/{ST['hid']}", timeout=30)
        assert r.status_code == 403 and DEL_MSG in r.text, r.text
        mp = tc.get(f"{API}/habits/me-permissions", timeout=30).json()["permissions"]
        assert len(mp) == 15

    def test_manager_company_habit(self, S):
        mgr, tc = S["mgr"], S["tc"]
        r = mgr.post(f"{API}/habits", json={"title": "TEST_Company habit", "type": "company", "assigned_to": [tc.uid]}, timeout=30)
        assert r.status_code == 200, r.text
        ST["habits"].append(r.json()["id"])
        ST["chid"] = r.json()["id"]
        r = mgr.get(f"{API}/habits", params={"staff_id": tc.uid}, timeout=30)
        assert r.status_code == 200 and any(i["id"] == ST["chid"] for i in r.json()["items"]), r.text
        assert tc.get(f"{API}/habits", params={"staff_id": mgr.uid}, timeout=30).status_code == 403
        rep = mgr.get(f"{API}/habits/report", params={"period": "daily"}, timeout=30)
        assert rep.status_code == 200 and any(x["staff_id"] == tc.uid for x in rep.json()["rows"]), rep.text[:300]
        ex = mgr.get(f"{API}/habits/report/export.xlsx", timeout=30)
        assert ex.status_code == 200 and "spreadsheet" in ex.headers.get("content-type", "")
        assert mgr.delete(f"{API}/habits/{ST['chid']}", timeout=30).status_code == 403
        # tc sees company habit
        assert any(i["id"] == ST["chid"] for i in tc.get(f"{API}/habits", timeout=30).json()["items"])
        # tc_b must NOT see it (not assigned)
        assert not any(i["id"] == ST["chid"] for i in S["tcb"].get(f"{API}/habits", timeout=30).json()["items"])

    def test_admin_permissions(self, S):
        a = S["admin"]
        d = a.get(f"{API}/habits/permissions", timeout=30).json()
        assert len(d["actions"]) == 15
        tcm = d["matrix"]["telecaller"]
        assert {k for k, v in tcm.items() if v} == {"view", "create", "edit", "complete", "own_history"}, tcm
        m = d["matrix"]
        bad = {**m, "telecaller": {**m["telecaller"], "delete": True}}
        assert a.put(f"{API}/habits/permissions", json={"matrix": bad}, timeout=30).status_code == 400
        uid = S["tc"].uid
        r = a.put(f"{API}/habits/permissions/user/{uid}", json={"override": {"report_weekly": True}}, timeout=30)
        assert r.status_code == 200 and r.json()["effective"]["report_weekly"] is True
        assert S["tc"].get(f"{API}/habits/report", params={"period": "weekly"}, timeout=30).status_code == 200
        a.put(f"{API}/habits/permissions/user/{uid}", json={"override": {}}, timeout=30)
        assert S["tc"].get(f"{API}/habits/report", params={"period": "weekly"}, timeout=30).status_code == 403

    def test_admin_delete_logged(self, S):
        a = S["admin"]
        r = a.post(f"{API}/habits", json={"title": "TEST_del habit"}, timeout=30)
        hid = r.json()["id"]
        assert a.delete(f"{API}/habits/{hid}", timeout=30).status_code == 200
        items = a.get(f"{API}/permissions/deletion-log", params={"module": "habits", "limit": 20}, timeout=30).json()["items"]
        assert any(i.get("record_id") == hid and i.get("status") == "deleted" for i in items), items[:2]


# ---------------- FOLLOW-UP STAGES ----------------
class TestFollowupStages:
    def test_options(self, S):
        d = S["tc"].get(f"{API}/followup-options", timeout=30).json()
        assert len(d["stages"]) == 11 and sum(s["value"] == "lost" for s in d["stages"]) == 1  # iteration34: single Lost stage
        assert len(d["contact_methods"]) == 4 and d["outcomes"] and "field_executives" in d and "can_create_property" in d
        ST["fe"] = d["field_executives"][0]["id"] if d["field_executives"] else ""

    def test_property_search(self, S):
        tc = S["tc"]
        items = tc.get(f"{API}/property-search", params={"q": ""}, timeout=30).json()["items"]
        assert len(items) >= 2
        for k in ("id", "title", "location", "config", "price", "purpose", "thumbnail"):
            assert k in items[0]
        ST["pids"] = [items[0]["id"], items[1]["id"]]
        sk = tc.get(f"{API}/property-search", params={"q": "Skyline"}, timeout=30).json()["items"]
        assert all("skyline" in (i["title"] + i["location"] + i.get("code", "")).lower() for i in sk)
        print("skyline hits", len(sk))
        rent = tc.get(f"{API}/property-search", params={"purpose": "rent"}, timeout=30).json()["items"]
        assert all(i["purpose"] == "rent" for i in rent)
        bhk = tc.get(f"{API}/property-search", params={"config": "2 BHK"}, timeout=30).json()["items"]
        assert all("2" in (i["config"] or "") for i in bhk), [i["config"] for i in bhk]

    def test_contacted_no_ownership_change(self, S):
        tc = S["tc"]
        lead = _lead(tc, "Stage Lead")
        ST["lid"] = lid = lead["id"]
        owner = lead.get("assigned_to")
        r = tc.post(f"{API}/follow-ups", json=_fu(lid, stage="contacted", contact_method="Normal Call", outcome="not_answered"), timeout=30)
        assert r.status_code == 200, r.text
        l = mdb.leads.find_one({"lead_code": lead.get("lead_code")}) if lead.get("lead_code") else None
        from bson import ObjectId
        l = mdb.leads.find_one({"_id": ObjectId(lid)})
        assert l["stage"] == "contacted" and not l.get("last_qualifying_contact_at") and l.get("assigned_to") == owner
        jh = l["journey_history"][-1]
        assert jh["from"] == "new" and jh["to"] == "contacted" and jh["by_name"] and jh["at"]

    def test_site_visit_validation_and_create(self, S):
        tc, lid = S["tc"], ST["lid"]
        r = tc.post(f"{API}/follow-ups", json=_fu(lid, stage="site_visit"), timeout=30)
        assert r.status_code == 400 and "Site Visit details are required" in r.text
        r = tc.post(f"{API}/follow-ups", json=_fu(lid, stage="site_visit", site_visit={"visit_date": TODAY, "property_ids": []}), timeout=30)
        assert r.status_code == 400 and "Select at least one property" in r.text
        sv = {"visit_date": TODAY, "visit_time": "16:00", "property_ids": ST["pids"], "meeting_location": "TEST_ Office", "field_executive_id": ST["fe"]}
        r = tc.post(f"{API}/follow-ups", json=_fu(lid, stage="site_visit", outcome="answered", contact_method="WhatsApp Call", site_visit=sv), timeout=30)
        assert r.status_code == 200, r.text
        sid = ST["sid"] = r.json()["site_visit_id"]
        from bson import ObjectId
        d = mdb.site_visits.find_one({"_id": ObjectId(sid)})
        assert len(d["properties"]) == 2 and all(p["title"] for p in d["properties"]) and "price" in d["properties"][0] and "config" in d["properties"][0]
        assert d["history"][0]["action"] == "scheduled" and d["follow_up_id"] == r.json()["id"]
        if ST["fe"]:
            assert d["field_executive_name"]
        l = mdb.leads.find_one({"_id": ObjectId(lid)})
        assert l["stage"] == "site_visit" and l.get("last_qualifying_contact_at")
        # second site_visit follow-up without payload links existing
        r2 = tc.post(f"{API}/follow-ups", json=_fu(lid, stage="site_visit"), timeout=30)
        assert r2.status_code == 200 and r2.json().get("site_visit_id") == sid, r2.text
        assert mdb.site_visits.count_documents({"lead_id": lid}) == 1

    def test_site_visit_update_feedback_book(self, S):
        tc, sid, lid = S["tc"], ST["sid"], ST["lid"]
        from bson import ObjectId
        r = tc.put(f"{API}/site-visits/{sid}", json={"visit_date": TODAY, "visit_time": "17:30", "status": "completed"}, timeout=30)
        assert r.status_code == 200 and r.json()["status"] == "completed" and len(r.json()["history"]) >= 2, r.text
        assert mdb.leads.find_one({"_id": ObjectId(lid)})["stage"] == "site_visit"  # completion does not change stage
        r = tc.post(f"{API}/site-visits/{sid}/feedback", json={"property_id": ST["pids"][0], "customer_feedback": "TEST_ liked", "rating": 4}, timeout=30)
        assert r.status_code == 200 and r.json()["feedback"][0]["rating"] == 4
        r = tc.post(f"{API}/site-visits/{sid}/book", json={"property_id": ST["pids"][0]}, timeout=30)
        assert r.status_code == 200, r.text
        l = mdb.leads.find_one({"_id": ObjectId(lid)})
        assert l["stage"] == "booking" and l["booked_property"]["property_id"] == ST["pids"][0]

    def test_stage_lost(self, S):
        tc = S["tc"]
        lead = _lead(tc, "Lost Lead")
        r = tc.post(f"{API}/follow-ups", json=_fu(lead["id"], stage="lost", contact_method="Normal Call", outcome="not_interested"), timeout=30)
        assert r.status_code == 200, f"stage lost: {r.status_code} {r.text[:200]}"
        from bson import ObjectId
        assert mdb.leads.find_one({"_id": ObjectId(lead["id"])})["stage"] == "lost"

    def test_activity_and_rbac(self, S):
        tc, lid = S["tc"], ST["lid"]
        d = tc.get(f"{API}/leads/{lid}/activity", timeout=30).json()
        kinds = {i["kind"] for i in d["items"]}
        assert {"followup", "stage", "site_visit"} <= kinds, kinds
        ats = [i["at"] for i in d["items"]]
        assert ats == sorted(ats, reverse=True)
        assert d["counts"]["site_visit"] == 1
        f = tc.get(f"{API}/leads/{lid}/activity", params={"kind": "site_visit"}, timeout=30).json()["items"]
        assert f and all(i["kind"] == "site_visit" for i in f)
        tcb = S["tcb"]
        assert tcb.post(f"{API}/follow-ups", json=_fu(lid, stage="contacted"), timeout=30).status_code == 403
        assert tcb.get(f"{API}/leads/{lid}/activity", timeout=30).status_code == 403


# ---------------- AUTO TRANSFER ----------------
class TestAutoTransfer:
    def test_flow(self, S):
        a, tc = S["admin"], S["tc"]
        from bson import ObjectId
        old = _lead(tc, "AT old lead")  # assigned before enabling
        a.put(f"{API}/settings/lead-auto-transfer", json={"enabled": False, "minutes": 30, "target": "manager"}, timeout=30)
        r = a.put(f"{API}/settings/lead-auto-transfer", json={"enabled": True, "minutes": 15, "target": "manager"}, timeout=30)
        assert r.status_code == 200 and r.json()["enabled"] is True and r.json()["minutes"] == 15
        g = a.get(f"{API}/settings/lead-auto-transfer", timeout=30).json()
        assert "last_run_at" in g and "transfers_today" in g
        # sweep requires assigned_at >= enabled_at, so back-date enabled_at to 60 min ago (simulates time passing)
        en_at = (datetime.now(timezone.utc) - timedelta(minutes=60)).isoformat()
        mdb.settings.update_one({"_id": "lead_auto_transfer"}, {"$set": {"enabled_at": en_at}})
        old_at = (datetime.now(timezone.utc) - timedelta(minutes=70)).isoformat()
        mdb.leads.update_one({"_id": ObjectId(old["id"])}, {"$set": {"assigned_at": old_at}})
        new = _lead(tc, "AT new lead")
        qual = _lead(tc, "AT qual lead")
        assert tc.post(f"{API}/follow-ups", json=_fu(qual["id"], stage="contacted", outcome="answered"), timeout=30).status_code == 200
        past = (datetime.now(timezone.utc) - timedelta(minutes=20)).isoformat()
        for l in (new, qual):
            mdb.leads.update_one({"_id": ObjectId(l["id"])}, {"$set": {"assigned_at": past}})
        # qualifying contact must be >= assigned_at: already now > past
        r = a.post(f"{API}/leads/auto-transfer/run", timeout=60)
        assert r.status_code == 200 and r.json()["transferred"] >= 1, r.text
        nl = mdb.leads.find_one({"_id": ObjectId(new["id"])})
        tcu = mdb.users.find_one({"_id": ObjectId(tc.uid)})
        exp = tcu.get("reports_to") or None  # users store hierarchy in reports_to
        assert nl["assigned_to"] == exp, f"expected reporting manager {exp}, got {nl['assigned_to']} ({nl.get('assigned_to_name')})"
        assert nl["assignment_type"] == "auto_transfer"
        assert nl["reassignment_history"][-1]["type"] == "auto_transfer" and nl["reassignment_history"][-1]["reason"]
        assert tc.get(f"{API}/leads/{new['id']}/detail", timeout=30).status_code == 403
        assert mdb.leads.find_one({"_id": ObjectId(qual["id"])})["assigned_to"] == tc.uid
        assert mdb.leads.find_one({"_id": ObjectId(old["id"])})["assigned_to"] == tc.uid
        log = a.get(f"{API}/leads/auto-transfer/log", timeout=30).json()["items"]
        assert any(i["lead_id"] == new["id"] for i in log)
        act = a.get(f"{API}/leads/{new['id']}/activity", params={"kind": "transfer"}, timeout=30).json()["items"]
        assert act and act[0]["auto"] is True

    def test_cron(self, S):
        assert requests.post(f"{API}/cron/lead-auto-transfer", timeout=30).status_code == 401
        h = {"Authorization": f"Bearer {CRON_SECRET}", "X-Webhook-Id": f"TEST_{uuid.uuid4().hex}"}
        r = requests.post(f"{API}/cron/lead-auto-transfer", headers=h, timeout=30)
        assert r.status_code == 200 and r.json() == {"ok": True, "queued": True}, r.text
        r = requests.post(f"{API}/cron/lead-auto-transfer", headers=h, timeout=30)
        assert r.json().get("duplicate") is True

    def test_disable(self, S):
        r = S["admin"].put(f"{API}/settings/lead-auto-transfer", json={"enabled": False, "minutes": 30, "target": "manager"}, timeout=30)
        assert r.status_code == 200 and r.json()["enabled"] is False and r.json()["minutes"] == 30


# ---------------- REGRESSION ----------------
class TestRegression:
    def test_followup_list_complete_lead_edit_trash(self, S):
        tc, a = S["tc"], S["admin"]
        lead = _lead(tc, "Regression Lead")
        r = tc.post(f"{API}/follow-ups", json=_fu(lead["id"], stage="follow_up"), timeout=30)
        assert r.status_code == 200
        fid = r.json()["id"]
        lst = tc.get(f"{API}/follow-ups", timeout=30).json()
        items = lst if isinstance(lst, list) else lst.get("items", [])
        assert any(i["id"] == fid for i in items)
        r = tc.patch(f"{API}/follow-ups/{fid}/status", json={"status": "completed"}, timeout=30)
        assert r.status_code == 200 and r.json()["status"] == "completed"
        r = tc.put(f"{API}/leads/{lead['id']}", json={"name": "TEST_Regression Lead edited", "phone": lead["phone"], "source": "walk_in"}, timeout=30)
        assert r.status_code == 200 and r.json()["name"] == "TEST_Regression Lead edited", r.text[:200]
        assert S["mgr"].delete(f"{API}/leads/{lead['id']}", timeout=30).status_code == 403
        assert a.delete(f"{API}/leads/{lead['id']}", timeout=30).status_code == 200
        ST["leads"].remove(lead["id"])
        tr = a.get(f"{API}/leads/trash/list", timeout=30).json()
        tr = tr if isinstance(tr, list) else tr.get("items", [])
        assert any(i["id"] == lead["id"] for i in tr)
        assert a.delete(f"{API}/leads/trash/{lead['id']}/purge", timeout=30).status_code == 200
