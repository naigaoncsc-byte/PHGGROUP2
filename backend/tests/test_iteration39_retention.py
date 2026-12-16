# Iteration 39: WhatsApp Client Retention & Automation module (/api/retention/*, cron, RBAC)
# Shares module state across classes -> run serially: pytest tests/test_iteration39_retention.py -n 0
import os
import random
from datetime import datetime, timedelta, timezone, date

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
LOC = {"lat": 19.391, "lng": 72.8397, "accuracy": 20}
ADMIN = ("admin@propertyhubs.com", "PhG@2026#Launch!7Q")
SALES = ("TEST_sales_tasks@propertyhubs.com", "TestPass@2026#")
MGR = ("test_mgr_a@propertyhubs.com", "TestPass@2026#")


def _env(key):
    for line in open("/app/backend/.env"):
        if line.startswith(key + "="):
            return line.split("=", 1)[1].strip().strip('"')
    return ""


def ist_today():
    return (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)).date()


def _mob():
    return "9" + "".join(str(random.randint(0, 9)) for _ in range(9))


def _login(email, pw):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": pw, "location": LOC}, timeout=30)
    if r.status_code != 200:
        pytest.skip(f"login failed {email}: {r.status_code} {r.text[:200]}")
    tok = s.cookies.get("access_token") or (r.json() or {}).get("access_token")
    if tok:
        s.headers["Authorization"] = f"Bearer {tok}"
    s.me = r.json().get("user") or s.get(f"{API}/auth/me").json()
    return s


STATE = {"customers": [], "festivals": [], "leads": [], "referrals": []}


@pytest.fixture(scope="module")
def admin():
    s = _login(*ADMIN)
    yield s
    # cleanup only what we created
    s = _login(*ADMIN)
    for cid in STATE["customers"]:
        s.delete(f"{API}/retention/customers/{cid}")
    for fid in STATE["festivals"]:
        s.delete(f"{API}/retention/festivals/{fid}")
    for lid in STATE["leads"]:
        s.delete(f"{API}/leads/{lid}")
        s.delete(f"{API}/leads/trash/{lid}/purge")


def _cust_payload(**over):
    t = ist_today()
    p = {"name": f"TEST_ret_{random.randint(1000, 9999)}", "whatsapp_mobile": _mob(), "property_name": "TEST Tower", "flat_number": "A-101",
         "booking_date": (t - timedelta(days=200)).isoformat(), "registration_date": (t - timedelta(days=30)).isoformat(),
         "possession_date": (t + timedelta(days=20)).isoformat(), "date_of_birth": "1990-" + (t + timedelta(days=5)).strftime("%m-%d"),
         "consent": "granted", "preferred_language": "hindi"}
    p.update(over)
    return p


def _create(s, **over):
    r = s.post(f"{API}/retention/customers", json=_cust_payload(**over))
    assert r.status_code == 200, r.text
    d = r.json()
    STATE["customers"].append(d["id"])
    return d


# ---------- settings / auth ----------
class TestSettings:
    def test_unauth_401(self):
        assert requests.get(f"{API}/retention/settings").status_code == 401

    def test_settings_admin(self, admin):
        r = admin.get(f"{API}/retention/settings")
        assert r.status_code == 200
        d = r.json()
        for k in ("automation_enabled", "send_start", "send_end", "min_gap_days"):
            assert k in d
        assert d["api_status"]["configured"] is False


# ---------- customers + schedule ----------
class TestCustomerSchedule:
    def test_create_schedules(self, admin):
        c = _create(admin)
        assert c["scheduled"] > 0
        STATE["c1"] = c
        r = admin.get(f"{API}/retention/messages", params={"status": "scheduled,needs_review", "limit": 1000})
        msgs = [m for m in r.json()["items"] if m["customer_id"] == c["id"]]
        assert msgs
        today = ist_today().isoformat()
        keys = [(m["event"], m["date"]) for m in msgs]
        assert len(keys) == len(set(keys)), f"duplicates {keys}"
        assert all(m["date"] >= today for m in msgs), keys
        poss = date.fromisoformat(c["possession_date"])
        ha = [m for m in msgs if m["event"] == "home_anniversary"]
        assert ha and date.fromisoformat(ha[0]["date"]) >= poss + timedelta(days=365)
        events = {m["event"] for m in msgs}
        assert "registration" not in events  # past
        assert {"possession", "post7", "birthday"} <= events

    def test_duplicate_mobile_409(self, admin):
        c = STATE["c1"]
        r = admin.post(f"{API}/retention/customers", json=_cust_payload(whatsapp_mobile=c["whatsapp_mobile"]))
        assert r.status_code == 409

    def test_invalid_mobile_422(self, admin):
        r = admin.post(f"{API}/retention/customers", json=_cust_payload(whatsapp_mobile="12345"))
        assert r.status_code in (400, 422)


# ---------- messages ----------
class TestMessages:
    def test_send_now_pending_manual(self, admin):
        c = STATE["c1"]
        r = admin.post(f"{API}/retention/messages", json={"customer_id": c["id"], "body": "Hi {{customer_name}} from {{company_name}}"})
        assert r.status_code == 200, r.text
        m = r.json()
        assert m["status"] == "pending_manual"
        assert c["name"] in m["body"] and "{{" not in m["body"]
        assert m["wa_link"].startswith(f"https://wa.me/91{c['whatsapp_mobile']}?text=")
        STATE["m_now"] = m

    def test_mark_sent_and_409(self, admin):
        m = STATE["m_now"]
        r = admin.post(f"{API}/retention/messages/{m['id']}/action", json={"action": "mark_sent"})
        assert r.status_code == 200 and r.json()["status"] == "sent_manual"
        r2 = admin.post(f"{API}/retention/messages/{m['id']}/action", json={"action": "mark_sent"})
        assert r2.status_code == 409

    def test_schedule_edit_reschedule_preview_cancel(self, admin):
        c = STATE["c1"]
        fut = (ist_today() + timedelta(days=10)).isoformat()
        r = admin.post(f"{API}/retention/messages", json={"customer_id": c["id"], "body": "Sched {{customer_name}}", "date": fut, "time": "11:00"})
        m = r.json()
        assert m["status"] == "scheduled" and m["date"] == fut
        a = lambda **p: admin.post(f"{API}/retention/messages/{m['id']}/action", json=p)
        e = a(action="edit", body="Edited body")
        assert e.status_code == 200 and e.json()["body"] == "Edited body"
        fut2 = (ist_today() + timedelta(days=12)).isoformat()
        rs = a(action="reschedule", date=fut2, time="12:30")
        assert rs.json()["date"] == fut2 and rs.json()["time"] == "12:30" and rs.json()["status"] == "scheduled"
        pv = a(action="preview")
        assert pv.status_code == 200 and pv.json()["body"] == "Edited body" and "wa.me" in pv.json()["wa_link"]
        assert a(action="reschedule").status_code == 400
        cx = a(action="cancel")
        assert cx.json()["status"] == "cancelled"

    def test_request_referral(self, admin):
        c = STATE["c1"]
        r = admin.post(f"{API}/retention/customers/{c['id']}/request-referral")
        assert r.status_code == 200, r.text
        assert r.json()["event"] == "referral" and r.json()["status"] == "pending_manual"


# ---------- opt-out ----------
class TestOptOut:
    def test_opt_out_cancels(self, admin):
        c = _create(admin)
        assert c["scheduled"] > 0
        p = _cust_payload(**{k: c[k] for k in ("name", "whatsapp_mobile", "possession_date", "registration_date", "date_of_birth", "booking_date")})
        p["consent"] = "opted_out"
        r = admin.put(f"{API}/retention/customers/{c['id']}", json=p)
        assert r.status_code == 200 and r.json()["can_message"] is False
        msgs = [m for m in admin.get(f"{API}/retention/messages", params={"limit": 1000}).json()["items"] if m["customer_id"] == c["id"]]
        assert msgs and all(m["status"] == "cancelled" for m in msgs)
        r2 = admin.post(f"{API}/retention/messages", json={"customer_id": c["id"], "body": "x"})
        assert r2.status_code == 409
        r3 = admin.post(f"{API}/retention/customers/{c['id']}/request-referral")
        assert r3.status_code == 409
        STATE["c_opt"] = c

    def test_dnc_cancels(self, admin):
        c = _create(admin)
        p = _cust_payload(**{k: c[k] for k in ("name", "whatsapp_mobile", "possession_date", "registration_date", "date_of_birth", "booking_date")})
        p["do_not_contact"] = True
        admin.put(f"{API}/retention/customers/{c['id']}", json=p)
        msgs = [m for m in admin.get(f"{API}/retention/messages", params={"limit": 1000}).json()["items"] if m["customer_id"] == c["id"]]
        assert msgs and all(m["status"] == "cancelled" for m in msgs)


# ---------- import ----------
class TestImport:
    def test_import_idempotent(self, admin):
        r1 = admin.post(f"{API}/retention/customers/import-leads")
        assert r1.status_code == 200, r1.text
        r2 = admin.post(f"{API}/retention/customers/import-leads")
        assert r2.json()["created"] == 0
        items = admin.get(f"{API}/retention/customers", params={"limit": 1000}).json()["items"]
        mobs = [i["whatsapp_mobile"] for i in items if not i.get("deleted_at")]
        assert len(mobs) == len(set(mobs))
        STATE["import1"] = r1.json()


# ---------- templates / festivals ----------
class TestTemplatesFestivals:
    def test_templates_get_put(self, admin):
        d = admin.get(f"{API}/retention/templates").json()
        assert len(d["items"]) >= 10 and "customer_name" in d["variables"]
        t = next(x for x in d["items"] if x["key"] == "post90")
        STATE["tpl_orig"] = t
        r = admin.put(f"{API}/retention/templates/post90", json={"name": t["name"], "body": t["body"] + " ", "enabled": True})
        assert r.status_code == 200
        admin.put(f"{API}/retention/templates/post90", json={"name": t["name"], "body": t["body"], "enabled": t.get("enabled", True), "api_template_name": t.get("api_template_name", "")})
        assert admin.put(f"{API}/retention/templates/nope", json={"body": "x"}).status_code == 404

    def test_festival_crud(self, admin):
        fut = (ist_today() + timedelta(days=15)).isoformat()
        r = admin.post(f"{API}/retention/festivals", json={"name": "TEST_Fest", "date": fut, "message": "TEST custom", "enabled": True})
        assert r.status_code == 200
        f = r.json()
        STATE["festivals"].append(f["id"])
        assert any(x["id"] == f["id"] for x in admin.get(f"{API}/retention/festivals").json()["items"])
        u = admin.put(f"{API}/retention/festivals/{f['id']}", json={"name": "TEST_Fest2", "date": fut, "enabled": True})
        assert u.json()["name"] == "TEST_Fest2"
        # new customer created after festival → should get festival message
        c = _create(admin)
        msgs = [m for m in admin.get(f"{API}/retention/messages", params={"event": "festival", "limit": 1000}).json()["items"] if m["customer_id"] == c["id"]]
        assert any(m["date"] == fut for m in msgs)
        STATE["fest_msg_body"] = next(m["body"] for m in msgs if m["date"] == fut)
        STATE["fest_existing_cust_msgs"] = [m for m in admin.get(f"{API}/retention/messages", params={"event": "festival", "limit": 1000}).json()["items"] if m["customer_id"] == STATE["c1"]["id"] and m["date"] == fut]
        d = admin.delete(f"{API}/retention/festivals/{f['id']}")
        assert d.status_code == 200
        STATE["festivals"].remove(f["id"])
        assert admin.delete(f"{API}/retention/festivals/{f['id']}").status_code == 404

    def test_festival_custom_message_used(self, admin):
        # informational: custom festival message should be used in scheduled greeting
        assert "TEST custom" in STATE.get("fest_msg_body", ""), f"custom festival message ignored: {STATE.get('fest_msg_body', '')[:80]}"

    def test_festival_added_schedules_existing_customers(self, admin):
        assert STATE.get("fest_existing_cust_msgs"), "festival added later is not scheduled for existing customers"


# ---------- referrals ----------
class TestReferrals:
    def test_referral_convert(self, admin):
        c = STATE["c1"]
        mob = _mob()
        r = admin.post(f"{API}/retention/referrals", json={"customer_id": c["id"], "referred_name": "TEST_Ref", "referred_mobile": mob, "requirement": "2BHK"})
        assert r.status_code == 200, r.text
        ref = r.json()
        u = admin.put(f"{API}/retention/referrals/{ref['id']}", json={**{k: ref[k] for k in ("customer_id", "referred_name", "referred_mobile")}, "status": "follow_up"})
        assert u.json()["status"] == "follow_up"
        cv = admin.post(f"{API}/retention/referrals/{ref['id']}/convert")
        assert cv.status_code == 200, cv.text
        lid = cv.json()["lead_id"]
        STATE["leads"].append(lid)
        assert cv.json()["existing"] is False
        lead = admin.get(f"{API}/leads/{lid}/detail")
        assert lead.status_code == 200, lead.text
        lj = lead.json()
        assert mob in str(lj)
        cv2 = admin.post(f"{API}/retention/referrals/{ref['id']}/convert")
        assert cv2.json()["lead_id"] == lid and cv2.json()["existing"] is True
        # second referral same mobile → links existing lead
        r2 = admin.post(f"{API}/retention/referrals", json={"customer_id": c["id"], "referred_name": "TEST_Ref2", "referred_mobile": mob})
        cv3 = admin.post(f"{API}/retention/referrals/{r2.json()['id']}/convert")
        assert cv3.json()["lead_id"] == lid and cv3.json()["existing"] is True
        assert any(x["id"] == ref["id"] for x in admin.get(f"{API}/retention/referrals").json()["items"])


# ---------- dashboard ----------
class TestDashboard:
    def test_dashboard(self, admin):
        d = admin.get(f"{API}/retention/dashboard").json()
        for k in ("total_customers", "today_scheduled", "tomorrow_scheduled", "upcoming_birthdays", "pending", "sent"):
            assert k in d["cards"]
        assert isinstance(d["today"], list) and isinstance(d["tomorrow"], list) and "birthday" in d["events"]
        t = ist_today()
        f = admin.get(f"{API}/retention/dashboard", params={"date_from": t.isoformat(), "date_to": (t + timedelta(days=7)).isoformat(), "event": "birthday"})
        assert f.status_code == 200 and f.json()["range"]["from"] == t.isoformat()

    def test_deleted_customer_hidden_from_list(self, admin):
        c = _create(admin)
        assert admin.delete(f"{API}/retention/customers/{c['id']}").status_code == 200
        items = admin.get(f"{API}/retention/customers", params={"limit": 1000}).json()["items"]
        assert not any(i["id"] == c["id"] for i in items), "deleted customer still returned by GET /retention/customers"


# ---------- cron ----------
class TestCron:
    def test_cron_unauth(self):
        assert requests.post(f"{API}/cron/retention-dispatch").status_code == 401

    def test_cron_ok(self):
        sec = _env("WEBHOOK_CRON_SECRET")
        r = requests.post(f"{API}/cron/retention-dispatch", headers={"Authorization": f"Bearer {sec}", "X-Webhook-Id": f"TEST_{random.randint(1, 10**9)}"}, timeout=10)
        assert r.status_code == 200 and r.json() == {"ok": True, "queued": True}
        assert r.elapsed.total_seconds() < 5


# ---------- RBAC ----------
class TestRBAC:
    def test_sales_scope(self, admin):
        sales = _login(*SALES)
        sid = sales.me["id"]
        a = _login(*ADMIN)
        mine = _create(a, assigned_staff_id=sid)
        other = _create(a)
        STATE["rbac"] = (mine, other)
        sales = _login(*SALES)
        items = sales.get(f"{API}/retention/customers").json()["items"]
        ids = {i["id"] for i in items}
        assert mine["id"] in ids and other["id"] not in ids
        assert sales.delete(f"{API}/retention/customers/{mine['id']}").status_code == 403
        assert sales.put(f"{API}/retention/settings", json={"paused": False}).status_code == 403
        assert sales.put(f"{API}/retention/templates/post90", json={"body": "x"}).status_code == 403
        assert sales.post(f"{API}/retention/festivals", json={"name": "TEST_x", "date": "2027-01-01"}).status_code == 403
        assert sales.post(f"{API}/retention/messages", json={"customer_id": other["id"], "body": "x"}).status_code == 404
        msgs = sales.get(f"{API}/retention/messages", params={"limit": 1000}).json()["items"]
        assert all(m["customer_id"] != other["id"] for m in msgs)
        STATE["sales_other_msg"] = None
        # message actions on unassigned customer's messages should be forbidden
        oth_msgs = [m for m in a.get(f"{API}/retention/messages", params={"limit": 1000}).json()["items"]] if False else []
        STATE["sales"] = sales

    def test_sales_cannot_act_on_unassigned_customer_message(self, admin):
        a = _login(*ADMIN)
        mine, other = STATE["rbac"]
        om = next(m for m in a.get(f"{API}/retention/messages", params={"status": "scheduled", "limit": 1000}).json()["items"] if m["customer_id"] == other["id"])
        sales = _login(*SALES)
        r = sales.post(f"{API}/retention/messages/{om['id']}/action", json={"action": "preview"})
        assert r.status_code in (403, 404), f"sales can act on unassigned customer's message: {r.status_code}"

    def test_sales_cannot_create_referral_for_other_customer(self, admin):
        mine, other = STATE["rbac"]
        sales = _login(*SALES)
        r = sales.post(f"{API}/retention/referrals", json={"customer_id": other["id"], "referred_name": "TEST_x", "referred_mobile": _mob()})
        assert r.status_code in (403, 404), f"sales can add referral for out-of-scope customer: {r.status_code}"

    def test_manager_scope(self, admin):
        mgr = _login(*MGR)
        r = mgr.get(f"{API}/retention/customers")
        assert r.status_code == 200
        mine, other = STATE["rbac"]
        ids = {i["id"] for i in r.json()["items"]}
        assert other["id"] not in ids
        assert mgr.delete(f"{API}/retention/customers/{other['id']}").status_code == 403
        assert mgr.put(f"{API}/retention/settings", json={"paused": False}).status_code == 403


# ---------- regression ----------
class TestRegression:
    def test_agenda(self, admin):
        s = _login(*ADMIN)
        assert s.get(f"{API}/daily-agenda").status_code == 200
        assert s.get(f"{API}/leads").status_code == 200
