# Iteration 40: retest of retention fixes (deleted customers, message-action RBAC, referral scope, festival custom msg + resync)
# Run serially: pytest tests/test_iteration40_retention_fixes.py -n 0
import os
import random
from datetime import datetime, timedelta, timezone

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


STATE = {"customers": [], "festivals": [], "leads": []}


@pytest.fixture
def admin(_cleanup):
    # fresh admin session per test (single-session policy: other logins kill old cookies)
    return _login(*ADMIN)


@pytest.fixture(scope="module")
def _cleanup():
    yield
    s = _login(*ADMIN)
    for fid in STATE["festivals"]:
        s.put(f"{API}/retention/festivals/{fid}", json={"name": "TEST_cleanup", "date": "", "enabled": False})
        s.delete(f"{API}/retention/festivals/{fid}")
    for cid in STATE["customers"]:
        s.delete(f"{API}/retention/customers/{cid}")
    for lid in STATE["leads"]:
        s.delete(f"{API}/leads/{lid}")
        s.delete(f"{API}/leads/trash/{lid}/purge")


def _payload(**over):
    t = ist_today()
    p = {"name": f"TEST_ret40_{random.randint(1000, 9999)}", "whatsapp_mobile": _mob(), "property_name": "TEST Tower", "flat_number": "B-202",
         "booking_date": (t - timedelta(days=200)).isoformat(), "possession_date": (t + timedelta(days=20)).isoformat(),
         "date_of_birth": "1990-" + (t + timedelta(days=5)).strftime("%m-%d"), "consent": "granted"}
    p.update(over)
    return p


def _create(s, **over):
    r = s.post(f"{API}/retention/customers", json=_payload(**over))
    assert r.status_code == 200, r.text
    d = r.json()
    STATE["customers"].append(d["id"])
    return d


def _msgs(s, cid, **params):
    params.setdefault("limit", 1000)
    return [m for m in s.get(f"{API}/retention/messages", params=params).json()["items"] if m["customer_id"] == cid]


# ---------- FIX 1: delete hides customer + cancels messages ----------
class TestDeleteCustomer:
    def test_deleted_hidden_and_msgs_cancelled(self, admin):
        c = _create(admin)
        assert c["scheduled"] > 0
        assert admin.delete(f"{API}/retention/customers/{c['id']}").status_code == 200
        items = admin.get(f"{API}/retention/customers", params={"limit": 1000}).json()["items"]
        assert not any(i["id"] == c["id"] for i in items)
        q = admin.get(f"{API}/retention/customers", params={"q": c["whatsapp_mobile"]}).json()["items"]
        assert q == []
        # messages of deleted customer: open ones must be cancelled (if still listed)
        import pymongo  # direct DB read (read-only) because list endpoint may hide them
        from dotenv import load_dotenv
        load_dotenv("/app/backend/.env")
        db = pymongo.MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
        ms = list(db.retention_messages.find({"customer_id": c["id"]}))
        assert ms and all(m["status"] == "cancelled" for m in ms), [m["status"] for m in ms]
        # editing deleted customer -> 404
        assert admin.put(f"{API}/retention/customers/{c['id']}", json=_payload()).status_code == 404
        STATE["deleted"] = c

    def test_deleted_hidden_for_admin_role_scope_dashboard(self, admin):
        c = STATE["deleted"]
        assert admin.post(f"{API}/retention/messages", json={"customer_id": c["id"], "body": "x"}).status_code == 404

    def test_readd_deleted_mobile(self, admin):
        # informational: duplicate-mobile check still counts deleted customers (minor from iter39)
        c = STATE["deleted"]
        r = admin.post(f"{API}/retention/customers", json=_payload(whatsapp_mobile=c["whatsapp_mobile"]))
        if r.status_code == 200:
            STATE["customers"].append(r.json()["id"])
        assert r.status_code == 200, f"deleted customer's number cannot be re-added: {r.status_code} {r.text[:120]}"


# ---------- FIX 2/3: RBAC on message actions + referrals ----------
class TestRBAC:
    def test_setup(self, admin):
        sales = _login(*SALES)
        mgr = _login(*MGR)
        STATE["sid"], STATE["mid"] = sales.me["id"], mgr.me["id"]
        a = _login(*ADMIN)
        STATE["mine"] = _create(a, assigned_staff_id=STATE["sid"])
        STATE["mgr_own"] = _create(a, assigned_staff_id=STATE["mid"])
        STATE["other"] = _create(a)  # unassigned, created by admin
        STATE["other_msgs"] = _msgs(a, STATE["other"]["id"], status="scheduled")
        STATE["mine_msgs"] = _msgs(a, STATE["mine"]["id"], status="scheduled")
        STATE["mgr_msgs"] = _msgs(a, STATE["mgr_own"]["id"], status="scheduled")
        assert len(STATE["other_msgs"]) >= 3 and len(STATE["mine_msgs"]) >= 2 and len(STATE["mgr_msgs"]) >= 2
        # admin referral on 'other' for update/convert scope checks
        r = a.post(f"{API}/retention/referrals", json={"customer_id": STATE["other"]["id"], "referred_name": "TEST_ref40", "referred_mobile": _mob()})
        assert r.status_code == 200
        STATE["other_ref"] = r.json()

    @pytest.mark.parametrize("who", ["sales", "mgr"])
    def test_cannot_act_on_unassigned(self, admin, who):
        s = _login(*(SALES if who == "sales" else MGR))
        om = STATE["other_msgs"]
        for i, (act, extra) in enumerate([("mark_sent", {}), ("cancel", {}), ("edit", {"body": "hack"}), ("preview", {})]):
            r = s.post(f"{API}/retention/messages/{om[i % len(om)]['id']}/action", json={"action": act, **extra})
            assert r.status_code == 403, f"{who} {act}: {r.status_code} {r.text[:100]}"
        a = _login(*ADMIN)
        assert all(m["status"] == "scheduled" and m["body"] != "hack" for m in _msgs(a, STATE["other"]["id"], status="scheduled") if m["id"] in {x["id"] for x in om})

    def test_sales_can_act_on_own(self, admin):
        s = _login(*SALES)
        mm = STATE["mine_msgs"]
        e = s.post(f"{API}/retention/messages/{mm[0]['id']}/action", json={"action": "edit", "body": "TEST edited by sales"})
        assert e.status_code == 200 and e.json()["body"] == "TEST edited by sales"
        ms = s.post(f"{API}/retention/messages/{mm[0]['id']}/action", json={"action": "mark_sent"})
        assert ms.status_code == 200 and ms.json()["status"] == "sent_manual"
        cx = s.post(f"{API}/retention/messages/{mm[1]['id']}/action", json={"action": "cancel"})
        assert cx.status_code == 200 and cx.json()["status"] == "cancelled"

    def test_mgr_can_act_on_own(self, admin):
        s = _login(*MGR)
        mm = STATE["mgr_msgs"]
        r = s.post(f"{API}/retention/messages/{mm[0]['id']}/action", json={"action": "mark_sent"})
        assert r.status_code == 200 and r.json()["status"] == "sent_manual"
        r2 = s.post(f"{API}/retention/messages/{mm[1]['id']}/action", json={"action": "edit", "body": "TEST mgr edit"})
        assert r2.status_code == 200

    def test_referral_scope_sales(self, admin):
        s = _login(*SALES)
        oth, mine = STATE["other"]["id"], STATE["mine"]["id"]
        assert s.post(f"{API}/retention/referrals", json={"customer_id": oth, "referred_name": "TEST_x", "referred_mobile": _mob()}).status_code == 404
        assert s.post(f"{API}/retention/customers/{oth}/request-referral").status_code == 404
        ref = STATE["other_ref"]
        body = {k: ref[k] for k in ("customer_id", "referred_name", "referred_mobile")}
        assert s.put(f"{API}/retention/referrals/{ref['id']}", json={**body, "status": "follow_up"}).status_code == 404
        assert s.post(f"{API}/retention/referrals/{ref['id']}/convert").status_code == 404
        # own customer works
        r = s.post(f"{API}/retention/referrals", json={"customer_id": mine, "referred_name": "TEST_own", "referred_mobile": _mob()})
        assert r.status_code == 200, r.text
        own = r.json()
        # cannot move own referral onto an out-of-scope customer
        assert s.put(f"{API}/retention/referrals/{own['id']}", json={"customer_id": oth, "referred_name": "TEST_own", "referred_mobile": own["referred_mobile"]}).status_code == 404
        u = s.put(f"{API}/retention/referrals/{own['id']}", json={"customer_id": mine, "referred_name": "TEST_own", "referred_mobile": own["referred_mobile"], "status": "follow_up"})
        assert u.status_code == 200 and u.json()["status"] == "follow_up"
        cv = s.post(f"{API}/retention/referrals/{own['id']}/convert")
        assert cv.status_code == 200, cv.text
        STATE["leads"].append(cv.json()["lead_id"])
        rr = s.post(f"{API}/retention/customers/{mine}/request-referral")
        assert rr.status_code == 200 and rr.json()["event"] == "referral"

    def test_referral_scope_mgr(self, admin):
        s = _login(*MGR)
        oth = STATE["other"]["id"]
        assert s.post(f"{API}/retention/referrals", json={"customer_id": oth, "referred_name": "TEST_x", "referred_mobile": _mob()}).status_code == 404
        assert s.post(f"{API}/retention/referrals/{STATE['other_ref']['id']}/convert").status_code == 404
        assert s.post(f"{API}/retention/customers/{oth}/request-referral").status_code == 404
        r = s.post(f"{API}/retention/referrals", json={"customer_id": STATE["mgr_own"]["id"], "referred_name": "TEST_mgr", "referred_mobile": _mob()})
        assert r.status_code == 200


# ---------- FIX 4/5: festivals ----------
class TestFestivals:
    def test_create_schedules_existing_with_custom_msg(self, admin):
        c = _create(admin)
        STATE["fc"] = c
        fut = (ist_today() + timedelta(days=18)).isoformat()
        STATE["fdate"] = fut
        r = admin.post(f"{API}/retention/festivals", json={"name": "TEST_Fest40", "date": fut, "enabled": True,
                                                         "message": "Happy {{festival_name}} {{customer_name}} from {{company_name}}"})
        assert r.status_code == 200, r.text
        STATE["fid"] = r.json()["id"]
        STATE["festivals"].append(STATE["fid"])
        ms = [m for m in _msgs(admin, c["id"], event="festival") if m["date"] == fut and m["status"] == "scheduled"]
        assert len(ms) == 1, ms
        assert ms[0]["body"] == f"Happy TEST_Fest40 {c['name']} from Property Hub Group", ms[0]["body"]

    def test_repeat_put_no_duplicates(self, admin):
        body = {"name": "TEST_Fest40", "date": STATE["fdate"], "enabled": True, "message": "Happy {{festival_name}} {{customer_name}} from {{company_name}}"}
        for _ in range(3):
            assert admin.put(f"{API}/retention/festivals/{STATE['fid']}", json=body).status_code == 200
        ms = [m for m in _msgs(admin, STATE["fc"]["id"], event="festival") if m["date"] == STATE["fdate"] and m["status"] != "cancelled"]
        assert len(ms) == 1

    def test_disable_cancels(self, admin):
        r = admin.put(f"{API}/retention/festivals/{STATE['fid']}", json={"name": "TEST_Fest40", "date": STATE["fdate"], "enabled": False})
        assert r.status_code == 200
        ms = [m for m in _msgs(admin, STATE["fc"]["id"], event="festival") if m["date"] == STATE["fdate"]]
        assert ms and all(m["status"] == "cancelled" for m in ms), [m["status"] for m in ms]

    def test_enable_reschedules(self, admin):
        r = admin.put(f"{API}/retention/festivals/{STATE['fid']}", json={"name": "TEST_Fest40", "date": STATE["fdate"], "enabled": True, "message": "Custom {{festival_name}} for {{customer_name}}"})
        assert r.status_code == 200
        ms = [m for m in _msgs(admin, STATE["fc"]["id"], event="festival") if m["date"] == STATE["fdate"] and m["status"] == "scheduled"]
        assert len(ms) == 1 and ms[0]["body"] == f"Custom TEST_Fest40 for {STATE['fc']['name']}", ms

    def test_date_change_moves_greeting(self, admin):
        nd = (ist_today() + timedelta(days=25)).isoformat()
        admin.put(f"{API}/retention/festivals/{STATE['fid']}", json={"name": "TEST_Fest40", "date": nd, "enabled": True, "message": "Custom {{festival_name}}"})
        ms = _msgs(admin, STATE["fc"]["id"], event="festival")
        assert [m for m in ms if m["date"] == nd and m["status"] == "scheduled"]
        assert all(m["status"] == "cancelled" for m in ms if m["date"] == STATE["fdate"])
        STATE["fdate"] = nd

    def test_delete_cancels(self, admin):
        assert admin.delete(f"{API}/retention/festivals/{STATE['fid']}").status_code == 200
        STATE["festivals"].remove(STATE["fid"])
        ms = [m for m in _msgs(admin, STATE["fc"]["id"], event="festival") if m["date"] == STATE["fdate"]]
        assert ms and all(m["status"] == "cancelled" for m in ms), f"deleting festival left greetings open: {[m['status'] for m in ms]}"


# ---------- quick regression ----------
class TestRegression:
    def test_optout_compose_dashboard(self, admin):
        c = _create(admin)
        assert c["scheduled"] > 0
        m = admin.post(f"{API}/retention/messages", json={"customer_id": c["id"], "body": "Hi {{customer_name}}"})
        assert m.status_code == 200 and m.json()["wa_link"].startswith(f"https://wa.me/91{c['whatsapp_mobile']}?text=")
        p = _payload(name=c["name"], whatsapp_mobile=c["whatsapp_mobile"], consent="opted_out")
        assert admin.put(f"{API}/retention/customers/{c['id']}", json=p).json()["can_message"] is False
        assert all(x["status"] == "cancelled" for x in _msgs(admin, c["id"]) if x["status"] not in ("sent_manual",))
        assert admin.get(f"{API}/retention/dashboard").status_code == 200

    def test_cron(self):
        assert requests.post(f"{API}/cron/retention-dispatch").status_code == 401
        r = requests.post(f"{API}/cron/retention-dispatch", headers={"Authorization": f"Bearer {_env('WEBHOOK_CRON_SECRET')}", "X-Webhook-Id": f"TEST_{random.randint(1, 10**9)}"}, timeout=10)
        assert r.status_code == 200 and r.json().get("ok") is True
