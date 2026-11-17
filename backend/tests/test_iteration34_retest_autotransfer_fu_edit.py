# Iteration 34: retest of iteration-33 fixes (auto-transfer reports_to/no-cascade, single Lost stage, empty SV rating, follow-up edit sync + site-visit rule)
import os
import random
from datetime import datetime, timedelta, timezone

import pytest
import requests
from bson import ObjectId
from pymongo import MongoClient

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
ADMIN = ("admin@propertyhubs.com", "PhG@2026#Launch!7Q")
PW = "TestPass@2026#"
LOC = {"lat": 19.391, "lng": 72.8397, "accuracy": 20, "address": "Test"}
TODAY = (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)).date().isoformat()
mdb = MongoClient("mongodb://localhost:27017")["test_database"]
ST: dict = {"leads": []}


def _login(email, pw=PW):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": pw, "location": LOC}, timeout=30)
    assert r.status_code == 200, f"{email}: {r.status_code} {r.text}"
    s.me = r.json().get("user") or s.get(f"{API}/auth/me").json()
    s.uid = s.me.get("id")
    return s


@pytest.fixture(scope="module")
def S():
    s = {"admin": _login(*ADMIN), "mgr": _login("test_mgr_a@propertyhubs.com"), "tc": _login("test_tc_a@propertyhubs.com")}
    yield s
    for lid in ST["leads"]:
        s["admin"].delete(f"{API}/leads/{lid}", timeout=30)
        s["admin"].delete(f"{API}/leads/trash/{lid}/purge", timeout=30)
    s["admin"].put(f"{API}/settings/lead-auto-transfer", json={"enabled": False, "minutes": 30, "target": "manager"}, timeout=30)


def _lead(sess, name):
    r = sess.post(f"{API}/leads", json={"name": f"TEST_{name}", "phone": f"+9198{random.randint(10000000, 99999999)}", "source": "walk_in", "stage": "new"}, timeout=30)
    assert r.status_code in (200, 201), r.text
    ST["leads"].append(r.json()["id"])
    return r.json()


def _fu(lid, **kw):
    return {"lead_id": lid, "follow_up_date": TODAY, "follow_up_time": "11:00", "conversation": "TEST_ conv", **kw}


# Auto-transfer to users.reports_to, no cascade
class TestAutoTransfer:
    def test_transfer_to_reports_to_and_no_cascade(self, S):
        a, tc = S["admin"], S["tc"]
        a.put(f"{API}/settings/lead-auto-transfer", json={"enabled": False, "minutes": 30, "target": "manager"}, timeout=30)
        r = a.put(f"{API}/settings/lead-auto-transfer", json={"enabled": True, "minutes": 15, "target": "manager"}, timeout=30)
        assert r.status_code == 200 and r.json()["enabled"] is True
        mdb.settings.update_one({"_id": "lead_auto_transfer"}, {"$set": {"enabled_at": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()}})
        lead = _lead(tc, "AT34 lead")
        lid = lead["id"]
        mdb.leads.update_one({"_id": ObjectId(lid)}, {"$set": {"assigned_at": (datetime.now(timezone.utc) - timedelta(minutes=20)).isoformat()}})
        r = a.post(f"{API}/leads/auto-transfer/run", timeout=60)
        assert r.status_code == 200, r.text
        print("run1", r.json())
        assert r.json()["transferred"] >= 1
        nl = mdb.leads.find_one({"_id": ObjectId(lid)})
        rt = mdb.users.find_one({"_id": ObjectId(tc.uid)}).get("reports_to")
        assert rt and nl["assigned_to"] == rt, (nl["assigned_to"], nl.get("assigned_to_name"))
        assert nl["assigned_to_name"] == "TEST Manager A", nl.get("assigned_to_name")
        assert nl["assignment_type"] == "auto_transfer"
        # back-date to 40 min -> no cascade
        mdb.leads.update_one({"_id": ObjectId(lid)}, {"$set": {"assigned_at": (datetime.now(timezone.utc) - timedelta(minutes=40)).isoformat()}})
        r2 = a.post(f"{API}/leads/auto-transfer/run", timeout=60)
        print("run2", r2.json())
        assert r2.status_code == 200
        nl2 = mdb.leads.find_one({"_id": ObjectId(lid)})
        assert nl2["assigned_to"] == rt, "cascaded!"
        assert len([h for h in nl2.get("reassignment_history", []) if h.get("type") == "auto_transfer"]) == 1
        assert r2.json()["transferred"] == 0, r2.json()

    def test_disable(self, S):
        r = S["admin"].put(f"{API}/settings/lead-auto-transfer", json={"enabled": False, "minutes": 30, "target": "manager"}, timeout=30)
        assert r.status_code == 200 and r.json()["enabled"] is False and r.json()["minutes"] == 30


# followup-options single 'lost'
class TestOptions:
    def test_single_lost(self, S):
        d = S["tc"].get(f"{API}/followup-options", timeout=30).json()
        st = d["stages"]
        lost = [s for s in st if s["value"] == "lost"]
        assert len(lost) == 1 and lost[0]["label"] == "Lost / Not Interested"
        assert len(st) == 11, [s["value"] for s in st]
        assert len({s["value"] for s in st}) == len(st)


# Site visit + feedback empty rating, follow-up edit
class TestFollowupEdit:
    def test_create_contacted_and_edit_outcome(self, S):
        tc = S["tc"]
        lead = _lead(tc, "FU34 lead")
        ST["lid"] = lid = lead["id"]
        r = tc.post(f"{API}/follow-ups", json=_fu(lid, stage="contacted", contact_method="Normal Call", outcome="not_answered"), timeout=30)
        assert r.status_code == 200, r.text
        ST["fid"] = fid = r.json()["id"]
        l = mdb.leads.find_one({"_id": ObjectId(lid)})
        assert l["stage"] == "contacted" and not l.get("last_qualifying_contact_at")
        r = tc.put(f"{API}/follow-ups/{fid}", json=_fu(lid, stage="contacted", contact_method="Normal Call", outcome="answered"), timeout=30)
        assert r.status_code == 200, r.text
        assert r.json().get("outcome") == "answered"
        l = mdb.leads.find_one({"_id": ObjectId(lid)})
        assert l.get("last_qualifying_contact_at"), "qualifying outcome on edit did not set last_qualifying_contact_at"

    def test_edit_to_site_visit_requires_payload(self, S):
        tc, lid, fid = S["tc"], ST["lid"], ST["fid"]
        assert mdb.site_visits.count_documents({"lead_id": lid}) == 0
        r = tc.put(f"{API}/follow-ups/{fid}", json=_fu(lid, stage="site_visit", outcome="answered"), timeout=30)
        assert r.status_code == 400 and "Site Visit details are required" in r.text, r.text
        assert mdb.leads.find_one({"_id": ObjectId(lid)})["stage"] == "contacted"
        assert mdb.follow_ups.find_one({"_id": ObjectId(fid)})["stage"] == "contacted"

    def test_edit_to_site_visit_with_payload(self, S):
        tc, lid, fid = S["tc"], ST["lid"], ST["fid"]
        items = tc.get(f"{API}/property-search", params={"q": ""}, timeout=30).json()["items"]
        ST["pids"] = pids = [items[0]["id"]]
        sv = {"visit_date": TODAY, "visit_time": "16:00", "property_ids": pids, "meeting_location": "TEST_ Office"}
        r = tc.put(f"{API}/follow-ups/{fid}", json=_fu(lid, stage="site_visit", outcome="answered", site_visit=sv), timeout=30)
        assert r.status_code == 200, r.text
        docs = list(mdb.site_visits.find({"lead_id": lid}))
        assert len(docs) == 1 and docs[0]["follow_up_id"] == fid
        ST["sid"] = str(docs[0]["_id"])
        fu = mdb.follow_ups.find_one({"_id": ObjectId(fid)})
        assert fu["stage"] == "site_visit" and fu.get("site_visit_id") == ST["sid"], fu.get("site_visit_id")
        assert mdb.leads.find_one({"_id": ObjectId(lid)})["stage"] == "site_visit"

    def test_edit_links_existing_visit(self, S):
        # second follow-up (contacted) edited to site_visit without payload -> links existing scheduled visit
        tc, lid = S["tc"], ST["lid"]
        r = tc.post(f"{API}/follow-ups", json=_fu(lid, stage="contacted"), timeout=30)
        assert r.status_code == 200, r.text
        fid2 = r.json()["id"]
        r = tc.put(f"{API}/follow-ups/{fid2}", json=_fu(lid, stage="site_visit"), timeout=30)
        assert r.status_code == 200, r.text
        assert mdb.follow_ups.find_one({"_id": ObjectId(fid2)}).get("site_visit_id") == ST["sid"]
        assert mdb.site_visits.count_documents({"lead_id": lid}) == 1

    def test_feedback_empty_rating(self, S):
        tc, sid = S["tc"], ST["sid"]
        r = tc.post(f"{API}/site-visits/{sid}/feedback", json={"property_id": ST["pids"][0], "customer_feedback": "TEST_ no rating", "rating": ""}, timeout=30)
        assert r.status_code == 200, r.text
        r = tc.post(f"{API}/site-visits/{sid}/feedback", json={"property_id": ST["pids"][0], "customer_feedback": "TEST_ null rating", "rating": None}, timeout=30)
        assert r.status_code == 200, r.text
        r = tc.post(f"{API}/site-visits/{sid}/feedback", json={"property_id": ST["pids"][0], "customer_feedback": "TEST_ r5", "rating": 5}, timeout=30)
        assert r.status_code == 200
        r = tc.post(f"{API}/site-visits/{sid}/feedback", json={"property_id": ST["pids"][0], "rating": "abc"}, timeout=30)
        assert r.status_code == 422, r.status_code

    def test_activity_and_manager_delete(self, S):
        tc, lid = S["tc"], ST["lid"]
        d = tc.get(f"{API}/leads/{lid}/activity", timeout=30)
        assert d.status_code == 200 and d.json()["items"]
        kinds = {i["kind"] for i in d.json()["items"]}
        assert {"followup", "site_visit"} <= kinds, kinds
        r = S["mgr"].delete(f"{API}/leads/{lid}", timeout=30)
        assert r.status_code == 403, r.text
