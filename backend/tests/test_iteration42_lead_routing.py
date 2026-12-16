# Iteration 42: Lead routing (round robin to on-duty staff), lead alerts for website/Meta leads, lead response report
import os
import random
import time
import uuid

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
LOC = {"lat": 19.391, "lng": 72.8397, "accuracy": 20, "address": "Test"}
PW = "TestPass@2026#"
ST: dict = {"leads": [], "alerts": {}}
RESTORE = {"round_robin_enabled": True, "pool_roles": ["sales_executive", "telecaller", "team_leader"], "sources": ["meta", "website"], "fallback_assignee_id": "", "miss_minutes": 30}


def _login(email, pw):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": pw, "location": LOC}, timeout=30)
    assert r.status_code == 200, f"{email}: {r.status_code} {r.text}"
    s.me = r.json().get("user") or r.json()
    me = s.get(f"{API}/auth/me", timeout=30).json()
    s.uid = me.get("id")
    s.name = me.get("name")
    return s


def _phone():
    return "98" + "".join(random.choice("0123456789") for _ in range(8))


@pytest.fixture(scope="module")
def admin():
    s = _login("admin@propertyhubs.com", "PhG@2026#Launch!7Q")
    yield s
    s.put(f"{API}/settings/lead-routing", json=RESTORE, timeout=30)
    for lid in set(ST["leads"]):
        s.delete(f"{API}/leads/{lid}", timeout=30)
        s.delete(f"{API}/leads/trash/{lid}/purge", timeout=30)


@pytest.fixture(scope="module")
def sales():
    return _login("TEST_sales_tasks@propertyhubs.com", PW)


@pytest.fixture(scope="module")
def tc():
    return _login("test_tc_a@propertyhubs.com", PW)


@pytest.fixture(scope="module")
def mgr():
    return _login("TEST_mgr_iter16@propertyhubs.com", PW)


def _inquiry(name, phone):
    r = requests.post(f"{API}/inquiries", json={"name": name, "phone": phone, "property_title": "TEST Tower", "message": "rr test"}, timeout=30)
    assert r.status_code == 200, r.text
    return r.json()


def _find_alert(s, name):
    items = s.get(f"{API}/lead-alerts", timeout=30).json()["items"]
    return next((a for a in items if a["name"] == name), None)


# ---------- settings ----------
def test_routing_settings_get(admin, sales, tc):
    assert admin.put(f"{API}/settings/lead-routing", json=RESTORE, timeout=30).status_code == 200
    r = admin.get(f"{API}/settings/lead-routing", timeout=30)
    assert r.status_code == 200, r.text
    d = r.json()
    for k in ("round_robin_enabled", "pool_roles", "fallback_assignee_id", "fallback_assignee_name", "miss_minutes", "sources", "on_duty", "routed_today"):
        assert k in d, k
    assert "rr_last" not in d
    ids = [u["id"] for u in d["on_duty"]]
    print("ON DUTY:", [(u["name"], u["role"]) for u in d["on_duty"]])
    assert sales.uid in ids and tc.uid in ids


def test_routing_settings_rbac(sales, mgr):
    assert sales.get(f"{API}/settings/lead-routing", timeout=30).status_code == 403
    assert sales.put(f"{API}/settings/lead-routing", json={"miss_minutes": 5}, timeout=30).status_code == 403
    assert mgr.get(f"{API}/settings/lead-routing", timeout=30).status_code == 403


def test_routing_settings_put_validation(admin):
    assert admin.put(f"{API}/settings/lead-routing", json={"fallback_assignee_id": "64b000000000000000000000"}, timeout=30).status_code == 400
    assert admin.put(f"{API}/settings/lead-routing", json={"miss_minutes": 0}, timeout=30).status_code == 422
    assert admin.put(f"{API}/settings/lead-routing", json={"miss_minutes": 1441}, timeout=30).status_code == 422
    assert admin.put(f"{API}/settings/lead-routing", json={"sources": ["email"]}, timeout=30).status_code == 422
    r = admin.put(f"{API}/settings/lead-routing", json={"miss_minutes": 45}, timeout=30)
    assert r.status_code == 200 and r.json()["miss_minutes"] == 45 and r.json()["round_robin_enabled"] is True
    r = admin.put(f"{API}/settings/lead-routing", json={"miss_minutes": 30}, timeout=30)
    assert r.json()["miss_minutes"] == 30


# ---------- round robin (website) ----------
def test_round_robin_website(admin, sales, tc):
    pool = admin.get(f"{API}/settings/lead-routing", timeout=30).json()["on_duty"]
    pool_ids = {u["id"] for u in pool}
    picks = []
    for i in range(2):
        name = f"TEST_RR {uuid.uuid4().hex[:5]}"
        _inquiry(name, _phone())
        a = _find_alert(admin, name)
        assert a, "alert not visible to super admin"
        ST["leads"].append(a["lead_id"])
        ST["alerts"][name] = a
        assert a["platform"] == "website" and a["kind"] == "website_lead"
        assert a["assignment_type"] == "round_robin"
        assert a["assigned_to"] in pool_ids
        assert a["assigned_to_name"]
        assert "wa.me" in a["wa_link"]
        lead = admin.get(f"{API}/leads/{a['lead_id']}/detail", timeout=30).json()
        assert lead["assigned_to"] == a["assigned_to"] and lead.get("assignment_type") == "round_robin" and lead.get("lead_code")
        tl = admin.get(f"{API}/leads/{a['lead_id']}/timeline", timeout=30).json()
        assert any("Auto-assigned to" in (t.get("title") or "") for t in tl), tl
        picks.append(a["assigned_to"])
    print("PICKS:", picks, "pool size", len(pool))
    if len(pool) > 1:
        assert picks[0] != picks[1], "rotation did not move to a different on-duty member"


def test_alert_visibility_by_assignee(admin, sales, tc):
    s_items = {a["id"] for a in sales.get(f"{API}/lead-alerts", timeout=30).json()["items"]}
    t_items = {a["id"] for a in tc.get(f"{API}/lead-alerts", timeout=30).json()["items"]}
    for name, a in ST["alerts"].items():
        if a["assigned_to"] == sales.uid:
            assert a["id"] in s_items and a["id"] not in t_items
        elif a["assigned_to"] == tc.uid:
            assert a["id"] in t_items and a["id"] not in s_items
        else:
            assert a["id"] not in s_items and a["id"] not in t_items


def test_repeat_inquiry_no_duplicate(admin):
    name = f"TEST_RR rep {uuid.uuid4().hex[:5]}"
    ph = _phone()
    _inquiry(name, ph)
    a1 = _find_alert(admin, name)
    ST["leads"].append(a1["lead_id"])
    _inquiry(name + " again", ph)
    items = admin.get(f"{API}/lead-alerts", timeout=30).json()["items"]
    rep = [a for a in items if a["lead_id"] == a1["lead_id"] and a["kind"] == "website_lead_repeat"]
    assert rep, "no repeat alert"
    leads = admin.get(f"{API}/leads", params={"search": ph}, timeout=30).json()
    lst = leads.get("items", leads) if isinstance(leads, dict) else leads
    same = [l for l in lst if l.get("phone") == ph]
    assert len(same) == 1, f"duplicate leads: {len(same)}"


# ---------- Meta webhook-test ----------
def test_meta_webhook_round_robin(admin):
    lg = f"TEST_lg_{uuid.uuid4().hex[:10]}"
    name = f"TEST_RR Meta {uuid.uuid4().hex[:4]}"
    r = admin.post(f"{API}/ads/webhook-test", json={"leadgen_id": lg, "field_data": {"full_name": name, "phone_number": _phone(), "city": "Vasai"}, "consent_checked": True}, timeout=30)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d.get("created"), d
    ST["leads"].append(d["lead_id"])
    lead = admin.get(f"{API}/leads/{d['lead_id']}/detail", timeout=30).json()
    assert lead.get("assignment_type") == "round_robin" and lead.get("assigned_to"), lead.get("assignment_type")
    a = _find_alert(admin, name)
    assert a and a["platform"] == "facebook" and a["kind"] == "meta_lead"
    ST["alerts"][name] = a


# ---------- fallback / disabled ----------
def test_source_excluded_unassigned(admin):
    assert admin.put(f"{API}/settings/lead-routing", json={"sources": ["meta"]}, timeout=30).status_code == 200
    try:
        name = f"TEST_RR noweb {uuid.uuid4().hex[:4]}"
        _inquiry(name, _phone())
        a = _find_alert(admin, name)
        ST["leads"].append(a["lead_id"])
        assert not a["assigned_to"], a
        lead = admin.get(f"{API}/leads/{a['lead_id']}/detail", timeout=30).json()
        assert not lead.get("assigned_to")
    finally:
        admin.put(f"{API}/settings/lead-routing", json={"sources": ["meta", "website"]}, timeout=30)


def test_disabled_meta_unassigned(admin):
    conn = admin.get(f"{API}/ads/connection", timeout=30).json()
    dflt = ((conn.get("connection") or conn).get("lead_rules") or {}).get("default_assignee_id")
    assert admin.put(f"{API}/settings/lead-routing", json={"round_robin_enabled": False}, timeout=30).status_code == 200
    try:
        lg = f"TEST_lg_{uuid.uuid4().hex[:10]}"
        r = admin.post(f"{API}/ads/webhook-test", json={"leadgen_id": lg, "field_data": {"full_name": "TEST_RR Off", "phone_number": _phone()}}, timeout=30)
        d = r.json()
        ST["leads"].append(d["lead_id"])
        lead = admin.get(f"{API}/leads/{d['lead_id']}/detail", timeout=30).json()
        if dflt:
            assert lead.get("assignment_type") == "fallback"
        else:
            assert not lead.get("assigned_to"), lead.get("assigned_to_name")
    finally:
        admin.put(f"{API}/settings/lead-routing", json={"round_robin_enabled": True}, timeout=30)


# ---------- ack + report ----------
def test_ack_and_report(admin, sales, tc, mgr):
    name = f"TEST_RR ack {uuid.uuid4().hex[:4]}"
    _inquiry(name, _phone())
    a = _find_alert(admin, name)
    ST["leads"].append(a["lead_id"])
    owner = sales if a["assigned_to"] == sales.uid else tc if a["assigned_to"] == tc.uid else admin
    assert _find_alert(owner, name)
    r = owner.post(f"{API}/lead-alerts/{a['id']}/ack", json={"action": "called"}, timeout=30)
    assert r.status_code == 200
    assert _find_alert(owner, name) is None
    if owner is not admin:
        assert _find_alert(admin, name) is not None, "ack by one user hid it for admin"
    tl = admin.get(f"{API}/leads/{a['lead_id']}/timeline", timeout=30).json()
    assert any("Instant response" in (t.get("title") or "") for t in tl)
    assert owner.post(f"{API}/lead-alerts/000000000000000000000000/ack", json={"action": "ack"}, timeout=30).status_code == 404
    assert owner.post(f"{API}/lead-alerts/{a['id']}/ack", json={"action": "bogus"}, timeout=30).status_code == 422
    # pending alert
    pname = f"TEST_RR pend {uuid.uuid4().hex[:4]}"
    _inquiry(pname, _phone())
    p = _find_alert(admin, pname)
    ST["leads"].append(p["lead_id"])
    rep = admin.get(f"{API}/lead-response-report", params={"date_from": "2026-12-17", "date_to": "2026-12-31"}, timeout=30)
    assert rep.status_code == 200, rep.text
    d = rep.json()
    for k in ("range", "miss_minutes", "totals", "by_staff", "by_day", "leads"):
        assert k in d
    for k in ("leads", "answered", "late", "missed", "pending", "avg_seconds"):
        assert k in d["totals"]
    row = next(x for x in d["leads"] if x["id"] == a["id"])
    assert row["status"] == "answered" and row["response_seconds"] is not None and row["response_seconds"] < 60
    prow = next(x for x in d["leads"] if x["id"] == p["id"])
    assert prow["status"] == "pending" and prow["response_seconds"] is None
    print("DATE_IST", row["date_ist"])
    st = d["by_staff"][0]
    for k in ("assigned_to_name", "leads", "answered", "late", "missed", "pending", "avg_seconds", "answer_rate"):
        assert k in st
    # staff filter
    f = admin.get(f"{API}/lead-response-report", params={"date_from": "2026-12-17", "date_to": "2026-12-31", "staff": a["assigned_to"]}, timeout=30).json()
    assert all(x["assigned_to"] == a["assigned_to"] for x in f["leads"])
    # RBAC
    assert sales.get(f"{API}/lead-response-report", timeout=30).status_code == 403
    assert tc.get(f"{API}/lead-response-report", timeout=30).status_code == 403
    assert mgr.get(f"{API}/lead-response-report", timeout=30).status_code == 200


def test_regression_leads(admin):
    assert admin.get(f"{API}/leads", timeout=30).status_code == 200
