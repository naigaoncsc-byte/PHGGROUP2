# Iteration 28: Call & WhatsApp follow-up module (comm_logs) + register/location fixes re-verify
import os
import random
from datetime import datetime, timedelta, timezone

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
ADMIN = ("admin@propertyhubs.com", "PhG@2026#Launch!7Q")
PW = "TestPass@2026#"
LOC = {"lat": 19.391, "lng": 72.8397, "accuracy": 20, "address": "Test"}
IST = timezone(timedelta(hours=5, minutes=30))
TODAY = datetime.now(IST).date()


def _login(email, pw=PW):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": pw, "location": LOC}, timeout=30)
    assert r.status_code == 200, f"{email}: {r.status_code} {r.text}"
    return s


@pytest.fixture(scope="module")
def S():
    return {
        "admin": _login(*ADMIN),
        "mgr_a": _login("test_mgr_a@propertyhubs.com"),
        "mgr_b": _login("test_mgr_b@propertyhubs.com"),
        "tc_a": _login("test_tc_a@propertyhubs.com"),
        "tc_c": _login("test_tc_c@propertyhubs.com"),
    }


@pytest.fixture(scope="module")
def ids(S):
    r = S["admin"].get(f"{API}/users", timeout=30)
    data = r.json()
    items = data if isinstance(data, list) else data.get("items", data.get("users", []))
    m = {u["email"].lower(): u for u in items}
    return {k: m[f"test_{k}@propertyhubs.com"]["id"] for k in ("tc_a", "tc_b", "tc_c", "mgr_a", "mgr_b")}


@pytest.fixture(scope="module")
def lead(S, ids):
    phone = "98" + "".join(random.choice("0123456789") for _ in range(8))
    r = S["admin"].post(f"{API}/leads?force=1", json={"name": "TEST_Comm Iter28", "phone": phone, "source": "manual",
                                                       "assigned_to": ids["tc_a"], "assigned_to_name": "Telecaller A"}, timeout=30)
    assert r.status_code in (200, 201), r.text
    ld = r.json()
    yield ld
    S["admin"].delete(f"{API}/leads/{ld['id']}", timeout=30)
    S["admin"].delete(f"{API}/leads/trash/{ld['id']}/purge", timeout=30)


@pytest.fixture(scope="module")
def created_comms():
    return []


@pytest.fixture(scope="module", autouse=True)
def cleanup(S, created_comms):
    yield
    for cid in created_comms:
        S["admin"].delete(f"{API}/comms/{cid}", timeout=30)


def start(s, lead_id, channel, **kw):
    return s.post(f"{API}/comms/start", json={"lead_id": lead_id, "channel": channel, **kw}, timeout=30)


# --- comms start ---
class TestCommStart:
    def test_call(self, S, lead, created_comms):
        r = start(S["tc_a"], lead["id"], "call")
        assert r.status_code == 200, r.text
        d = r.json(); created_comms.append(d["id"])
        assert d["launch_url"] == f"tel:{lead['phone']}"

    def test_wa_call(self, S, lead, created_comms):
        r = start(S["tc_a"], lead["id"], "wa_call")
        assert r.status_code == 200, r.text
        d = r.json(); created_comms.append(d["id"])
        assert d["launch_url"] == f"https://wa.me/91{lead['phone']}"

    def test_wa_msg(self, S, lead, created_comms):
        r = start(S["tc_a"], lead["id"], "wa_msg", message="TEST_ hello there")
        assert r.status_code == 200, r.text
        d = r.json(); created_comms.append(d["id"])
        assert d["launch_url"].startswith(f"https://wa.me/91{lead['phone']}?text=")
        items = S["tc_a"].get(f"{API}/comms", params={"lead_id": lead["id"]}).json()["items"]
        rec = next(i for i in items if i["id"] == d["id"])
        assert rec["status"] == "sent" and rec["delivery_status"] == "not_available" and rec["message"] == "TEST_ hello there"

    def test_sms_without_message_400(self, S, lead):
        r = start(S["tc_a"], lead["id"], "sms")
        assert r.status_code == 400

    def test_sms_with_message(self, S, lead, created_comms):
        r = start(S["tc_a"], lead["id"], "sms", message="TEST_ sms body")
        assert r.status_code == 200
        created_comms.append(r.json()["id"])
        assert r.json()["launch_url"].startswith(f"sms:{lead['phone']}?body=")

    def test_wa_msg_template_fills_message(self, S, lead, created_comms):
        tpls = S["tc_a"].get(f"{API}/whatsapp/templates").json()
        assert tpls, "no templates"
        t = tpls[0]
        r = start(S["tc_a"], lead["id"], "wa_msg", template_id=t["id"], message="")
        assert r.status_code == 200, f"template fill failed: {r.status_code} {r.text}"
        created_comms.append(r.json()["id"])
        assert "?text=" in r.json()["launch_url"]

    def test_no_access_403(self, S, lead):
        assert start(S["mgr_b"], lead["id"], "call").status_code == 403
        assert start(S["tc_c"], lead["id"], "call").status_code == 403


# --- outcome ---
class TestCommOutcome:
    def test_answered_flow(self, S, lead, created_comms):
        cid = start(S["tc_a"], lead["id"], "call").json()["id"]; created_comms.append(cid)
        nd = (TODAY + timedelta(days=7)).isoformat()
        r = S["tc_a"].post(f"{API}/comms/{cid}/outcome", json={"result": "answered", "duration_seconds": 125, "remarks": "TEST_ talked",
                                                               "next_follow_up_date": nd, "next_follow_up_time": "11:00"})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["status"] == "completed" and d["duration_source"] == "manual" and d["verified"] is False and d["locked"] is True
        assert d["duration_seconds"] == 125
        fus = S["tc_a"].get(f"{API}/follow-ups", params={"lead_id": lead["id"], "scope": "all"}).json()
        items = fus["items"] if isinstance(fus, dict) else fus
        auto = [f for f in items if f.get("source") == "comm_outcome" and f["follow_up_date"] == nd]
        assert auto
        # must be v2 shaped, else _migrate_followups_v2 wipes follow_up_date on next restart
        assert auto[0].get("schema_v") == 2
        ld = S["tc_a"].get(f"{API}/leads/{lead['id']}/detail").json()
        assert ld["follow_up_date"] == nd
        tl = S["tc_a"].get(f"{API}/leads/{lead['id']}/timeline").json()
        assert any(e.get("event_type") == "call" and "(manual)" in str(e) for e in tl), tl[:3]
        # locked for employee, admin may amend
        r2 = S["tc_a"].post(f"{API}/comms/{cid}/outcome", json={"result": "busy"})
        assert r2.status_code == 403
        r3 = S["admin"].post(f"{API}/comms/{cid}/outcome", json={"result": "answered", "duration_seconds": 130})
        assert r3.status_code == 200 and r3.json()["duration_seconds"] == 130

    def test_busy_duration_null(self, S, lead, created_comms):
        cid = start(S["tc_a"], lead["id"], "wa_call").json()["id"]; created_comms.append(cid)
        r = S["tc_a"].post(f"{API}/comms/{cid}/outcome", json={"result": "busy", "duration_seconds": 50})
        assert r.status_code == 200 and r.json()["duration_seconds"] is None

    def test_outcome_on_wa_msg_400(self, S, lead, created_comms):
        cid = start(S["tc_a"], lead["id"], "wa_msg", message="TEST_ x").json()["id"]; created_comms.append(cid)
        assert S["tc_a"].post(f"{API}/comms/{cid}/outcome", json={"result": "answered"}).status_code == 400

    def test_invalid_date_and_no_access(self, S, lead, created_comms):
        cid = start(S["tc_a"], lead["id"], "call").json()["id"]; created_comms.append(cid)
        assert S["tc_a"].post(f"{API}/comms/{cid}/outcome", json={"result": "answered", "next_follow_up_date": "2026-99-99"}).status_code == 400
        assert S["tc_c"].post(f"{API}/comms/{cid}/outcome", json={"result": "answered"}).status_code == 403
        assert S["mgr_b"].post(f"{API}/comms/{cid}/outcome", json={"result": "answered"}).status_code == 403


# --- list / delete / report ---
class TestCommListReport:
    def test_list_scoping(self, S, lead, ids, created_comms):
        cid = start(S["tc_a"], lead["id"], "call").json()["id"]; created_comms.append(cid)
        r = S["mgr_a"].get(f"{API}/comms", params={"lead_id": lead["id"]})
        assert r.status_code == 200 and len(r.json()["items"]) >= 1
        assert S["mgr_b"].get(f"{API}/comms", params={"lead_id": lead["id"]}).status_code == 403
        pend = S["tc_a"].get(f"{API}/comms", params={"pending": "true"}).json()["items"]
        assert any(p["id"] == cid for p in pend)
        assert all(p["status"] == "initiated" and p["employee_id_ref"] == ids["tc_a"] for p in pend)
        # manager B global list must not include Team A records
        allb = S["mgr_b"].get(f"{API}/comms").json()["items"]
        assert not any(i["lead_id"] == lead["id"] for i in allb)

    def test_delete_perms(self, S, lead):
        cid = start(S["tc_a"], lead["id"], "sms", message="TEST_ del").json()["id"]
        assert S["tc_a"].delete(f"{API}/comms/{cid}").status_code == 403
        assert S["admin"].delete(f"{API}/comms/{cid}").status_code == 200
        items = S["admin"].get(f"{API}/comms", params={"lead_id": lead["id"]}).json()["items"]
        assert not any(i["id"] == cid for i in items)

    def test_report_daily_manager_a(self, S, ids):
        r = S["mgr_a"].get(f"{API}/comms/report", params={"period": "daily"})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["is_admin"] is False and d["start"] == d["end"] == TODAY.isoformat()
        emp = {row["employee_id"] for row in d["rows"]}
        assert ids["tc_c"] not in emp and ids["mgr_b"] not in emp
        row = next((x for x in d["rows"] if x["employee_id"] == ids["tc_a"]), None)
        assert row is not None
        # independent recompute from raw list
        raw = [i for i in S["admin"].get(f"{API}/comms", params={"staff_id": ids["tc_a"], "date_from": TODAY.isoformat(), "date_to": TODAY.isoformat(), "limit": 2000}).json()["items"]]
        calls = [i for i in raw if i["channel"] in ("call", "wa_call")]
        assert row["total_calls"] == len(calls)
        assert row["wa_calls"] == sum(1 for i in calls if i["channel"] == "wa_call")
        assert row["pending_outcome"] == sum(1 for i in calls if i["status"] == "initiated")
        assert row["answered"] == sum(1 for i in calls if i["status"] != "initiated" and i["result"] == "answered")
        assert row["unanswered"] == row["total_calls"] - row["answered"] - row["pending_outcome"]
        assert row["wa_messages"] == sum(1 for i in raw if i["channel"] == "wa_msg")
        assert row["sms"] == sum(1 for i in raw if i["channel"] == "sms")
        assert row["duration_seconds"] == sum(int(i["duration_seconds"] or 0) for i in calls if i["status"] != "initiated" and i["result"] == "answered")

    def test_report_periods(self, S):
        w = S["mgr_a"].get(f"{API}/comms/report", params={"period": "weekly", "date": "2026-11-13"}).json()
        assert w["start"] == "2026-11-09" and w["end"] == "2026-11-15"
        m = S["mgr_a"].get(f"{API}/comms/report", params={"period": "monthly", "date": "2026-11-13"}).json()
        assert m["start"] == "2026-11-01" and m["end"] == "2026-11-30"

    def test_report_perms(self, S):
        assert S["tc_a"].get(f"{API}/comms/report").status_code == 403
        assert S["admin"].get(f"{API}/comms/report").json()["is_admin"] is True
        assert S["mgr_a"].get(f"{API}/comms/report", params={"date": "bad"}).status_code == 400


# --- re-verify iteration 27 fixes ---
class TestFixes:
    def test_register_staff_role_403(self):
        r = requests.post(f"{API}/auth/register", json={"email": f"TEST_reg_{random.randint(1, 10**8)}@example.com", "password": "TestPass@2026#",
                                                        "name": "TEST reg", "role": "telecaller"}, timeout=30)
        assert r.status_code == 403
        sc = r.headers.get("set-cookie", "")
        assert "access_token" not in sc and "refresh_token" not in sc and not r.cookies.get("access_token")

    def test_register_customer_no_cookie(self, S):
        r = requests.post(f"{API}/auth/register", json={"email": f"TEST_reg_{random.randint(1, 10**8)}@example.com", "password": "TestPass@2026#",
                                                        "name": "TEST reg cust", "role": "customer"}, timeout=30)
        assert r.status_code == 200, r.text
        sc = r.headers.get("set-cookie", "")
        assert "access_token" not in sc and "refresh_token" not in sc and not r.cookies.get("access_token")
        assert r.json()["role"] == "customer"
        S["admin"].delete(f"{API}/users/{r.json()['id']}", timeout=30)

    def test_tracking_validation(self, S, ids):
        assert S["admin"].get(f"{API}/location/tracking", params={"staff_id": "notanid"}).status_code == 400
        assert S["mgr_a"].get(f"{API}/location/tracking", params={"staff_id": ids["tc_c"]}).status_code == 403
        assert S["mgr_a"].get(f"{API}/location/tracking", params={"staff_id": ids["tc_a"]}).status_code == 200
        assert S["tc_a"].get(f"{API}/location/my-history", params={"date": "2026-13-45"}).status_code == 400
