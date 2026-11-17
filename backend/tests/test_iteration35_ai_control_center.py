# Iteration 35: AI Control Center (settings/guards/health/activity/retention), Lead AI summary + auto, duplicates scan, performance/MIS AI, voice logging
import json
import os
import random
import time
import uuid

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
ADMIN = ("admin@propertyhubs.com", "PhG@2026#Launch!7Q")
PW = "TestPass@2026#"
LOC = {"lat": 19.391, "lng": 72.8397, "accuracy": 20, "address": "Test"}
ST: dict = {"leads": [], "users": []}


def _login(email, pw=PW):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": pw, "location": LOC}, timeout=30)
    assert r.status_code == 200, f"{email}: {r.status_code} {r.text}"
    return s


def _phone():
    return "9" + "".join(random.choice("0123456789") for _ in range(9))


@pytest.fixture(scope="module")
def S():
    s = {"admin": _login(*ADMIN), "tc": _login("test_tc_a@propertyhubs.com"), "mgr": _login("test_mgr_a@propertyhubs.com")}
    yield s
    a = s["admin"]
    # restore settings
    a.put(f"{API}/ai/settings", json={"daily_request_limit": 500, "model": "gpt-6-sol", "lead_ai_auto": True,
                                       "agents": {k: True for k in ["chat", "voice", "lead", "followup", "site_visit", "property_search", "performance", "mis", "tasks_habits"]}}, timeout=30)
    for lid in ST["leads"]:
        a.delete(f"{API}/leads/{lid}", timeout=30)
    for uid in ST["users"]:
        a.delete(f"{API}/users/{uid}", timeout=30)


# ---- settings ----
def test_settings_get_super_admin(S):
    r = S["admin"].get(f"{API}/ai/settings", timeout=30)
    assert r.status_code == 200, r.text
    d = r.json()
    ST["orig_spend"] = d["monthly_spend_limit_usd"]
    assert d["model"] == "gpt-6-sol"
    assert len(d["agents_meta"]) == 12
    meta = {m["key"]: m for m in d["agents_meta"]}
    for k in ("calling", "whatsapp", "automation"):
        assert meta[k]["enabled"] is False and meta[k]["stage"]
    assert "requests_today" in d["usage"] and "cost_month_usd" in d["usage"]


def test_settings_bad_model(S):
    r = S["admin"].put(f"{API}/ai/settings", json={"model": "bogus"}, timeout=30)
    assert r.status_code == 400


def test_settings_telecaller_forbidden(S):
    assert S["tc"].get(f"{API}/ai/settings", timeout=30).status_code == 403
    assert S["tc"].put(f"{API}/ai/settings", json={"daily_request_limit": 1}, timeout=30).status_code == 403


def test_admin_role_agents_forbidden_but_limits_ok(S):
    email = f"test_admin_ai_{uuid.uuid4().hex[:6]}@propertyhubs.com"
    r = S["admin"].post(f"{API}/users", json={"email": email, "password": PW, "name": "TEST_AI Admin", "role": "admin", "phone": _phone()}, timeout=30)
    assert r.status_code in (200, 201), r.text
    ST["users"].append(r.json()["id"])
    ad = _login(email)
    r = ad.put(f"{API}/ai/settings", json={"agents": {"lead": False}}, timeout=30)
    assert r.status_code == 403, r.text
    r = ad.put(f"{API}/ai/settings", json={"monthly_spend_limit_usd": 60}, timeout=30)
    assert r.status_code == 200, r.text
    assert r.json()["monthly_spend_limit_usd"] == 60
    assert r.json()["agents"]["lead"] is True
    S["admin"].put(f"{API}/ai/settings", json={"monthly_spend_limit_usd": ST.get("orig_spend", 50)}, timeout=30)


# ---- lead AI ----
def test_lead_create_and_disabled_503(S):
    r = S["tc"].post(f"{API}/leads", json={"name": "TEST_AI Lead", "phone": _phone(), "source": "manual", "interest": "2BHK Virar", "notes": "Wants site visit this weekend", "temperature": "hot"}, timeout=30)
    assert r.status_code in (200, 201), r.text
    ST["lead"] = r.json()["id"]
    ST["leads"].append(ST["lead"])
    r = S["admin"].put(f"{API}/ai/settings", json={"agents": {"lead": False}}, timeout=30)
    assert r.status_code == 200 and r.json()["agents"]["lead"] is False
    r = S["admin"].post(f"{API}/leads/{ST['lead']}/ai-summary", timeout=60)
    assert r.status_code == 503, r.text
    r = S["admin"].put(f"{API}/ai/settings", json={"agents": {"lead": True}}, timeout=30)
    assert r.json()["agents"]["lead"] is True


def test_lead_ai_summary_ok(S):
    r = S["admin"].post(f"{API}/leads/{ST['lead']}/ai-summary", timeout=90)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["ai_priority"] in ("hot", "warm", "cold")
    assert d["ai_summary"].strip()
    r = S["admin"].get(f"{API}/leads/{ST['lead']}/detail", timeout=30)
    assert r.status_code == 200
    body = r.json()
    lead = body.get("lead", body)
    assert (lead.get("ai_summary") or "").strip(), list(body.keys())


def test_lead_ai_other_owner_forbidden(S):
    # manager B's telecaller can't summarise tc_a's lead
    tc_c = _login("test_tc_c@propertyhubs.com")
    r = tc_c.post(f"{API}/leads/{ST['lead']}/ai-summary", timeout=60)
    assert r.status_code in (403, 404), r.text


def test_daily_limit_429(S):
    S["admin"].put(f"{API}/ai/settings", json={"daily_request_limit": 1}, timeout=30)
    try:
        r = S["admin"].post(f"{API}/leads/{ST['lead']}/ai-summary", timeout=60)
        assert r.status_code == 429, r.text
    finally:
        r = S["admin"].put(f"{API}/ai/settings", json={"daily_request_limit": 500}, timeout=30)
        assert r.json()["daily_request_limit"] == 500


def test_auto_lead_ai(S):
    r = S["tc"].post(f"{API}/leads", json={"name": "TEST_AI AutoLead", "phone": _phone(), "source": "manual", "interest": "1BHK rent Nalasopara"}, timeout=30)
    assert r.status_code in (200, 201), r.text
    lid = r.json()["id"]
    ST["leads"].append(lid)
    got = None
    for _ in range(15):
        time.sleep(3)
        b = S["tc"].get(f"{API}/leads/{lid}/detail", timeout=30).json()
        lead = b.get("lead", b)
        if lead.get("ai_summary"):
            got = lead
            break
    assert got, "auto lead AI did not populate ai_summary within 45s"
    assert got["ai_priority"] in ("hot", "warm", "cold")


# ---- duplicates ----
def test_duplicates_scan(S):
    ph = _phone()
    ids = []
    for i in range(2):
        r = S["tc"].post(f"{API}/leads?force=1", json={"name": f"TEST_AI Dup {i}", "phone": ph, "source": "manual"}, timeout=30)
        assert r.status_code in (200, 201), r.text
        ids.append(r.json()["id"])
    ST["leads"].extend(ids)
    r = S["admin"].get(f"{API}/leads/duplicates/scan", timeout=30)
    assert r.status_code == 200, r.text
    groups = r.json()["groups"]
    g = [x for x in groups if x["phone"] == ph]
    assert g and g[0]["count"] >= 2 and all(x["count"] > 1 for x in groups)
    r = S["mgr"].get(f"{API}/leads/duplicates/scan", timeout=30)
    assert r.status_code == 200
    assert any(x["phone"] == ph for x in r.json()["groups"])  # tc_a reports to mgr_a
    mgr_b = _login("test_mgr_b@propertyhubs.com")
    assert not any(x["phone"] == ph for x in mgr_b.get(f"{API}/leads/duplicates/scan", timeout=30).json()["groups"])
    assert S["tc"].get(f"{API}/leads/duplicates/scan", timeout=30).status_code == 403


# ---- performance / MIS ----
def test_performance_summary_cache(S):
    r = S["admin"].post(f"{API}/ai/performance-summary", json={"period": "daily"}, timeout=120)
    assert r.status_code == 200, r.text
    d = r.json()
    res = d["result"]
    assert "headline" in res and "assessment" in res and "recommendations" in res, list(res.keys())
    r2 = S["admin"].post(f"{API}/ai/performance-summary", json={"period": "daily"}, timeout=60).json()
    assert r2["cached"] is True
    r3 = S["admin"].post(f"{API}/ai/performance-summary", json={"period": "daily", "refresh": True}, timeout=120)
    assert r3.status_code == 200 and r3.json()["cached"] is False


def test_mis_weekly(S):
    r = S["admin"].post(f"{API}/ai/mis-report", json={"period": "weekly", "refresh": True}, timeout=150)
    assert r.status_code == 200, r.text
    res = r.json()["result"]
    assert "title" in res and "executive_summary" in res, list(res.keys())


def test_mis_monthly(S):
    r = S["admin"].post(f"{API}/ai/mis-report", json={"period": "monthly", "refresh": True}, timeout=150)
    assert r.status_code == 200, r.text
    assert "executive_summary" in r.json()["result"]


def test_reports_list(S):
    r = S["admin"].get(f"{API}/ai/reports", timeout=30)
    assert r.status_code == 200
    kinds = {x["kind"] for x in r.json()["items"]}
    assert {"performance", "mis"} <= kinds


# ---- activity / health / retention ----
def test_activity(S):
    r = S["admin"].get(f"{API}/ai/activity", timeout=30)
    assert r.status_code == 200
    items = r.json()["items"]
    assert items
    for k in ("agent", "model", "tokens_est", "cost_usd", "ok"):
        assert k in items[0], k
    assert "_id" not in items[0]
    assert {"lead", "performance", "mis"} & {i["agent"] for i in items}


def test_health(S):
    r = S["admin"].get(f"{API}/ai/health", timeout=30)
    assert r.status_code == 200
    d = r.json()
    ints = {i["key"]: i for i in d["integrations"]}
    assert ints["openai"]["configured"] is True
    for k in ("whatsapp", "retell", "n8n"):
        assert ints[k]["status"] == "pending"
    assert isinstance(d["errors"], list)
    assert S["tc"].get(f"{API}/ai/health", timeout=30).status_code == 403


def test_retention_run(S):
    r = S["admin"].post(f"{API}/ai/retention/run", timeout=30)
    assert r.status_code == 200, r.text
    d = r.json()["deleted"]
    assert set(d) == {"ai_usage_log", "voice_command_log", "voice_sessions"}
    assert S["mgr"].post(f"{API}/ai/retention/run", timeout=30).status_code == 403


# ---- voice ----
def test_voice_logged(S):
    before = len([i for i in S["admin"].get(f"{API}/ai/activity?agent=voice&limit=500", timeout=30).json()["items"]])
    out = {"done": None, "errors": []}
    with S["tc"].post(f"{API}/voice/agent/chat", json={"session_id": f"TEST_ai_{uuid.uuid4().hex[:6]}", "text": "Hello, how many follow-ups do I have today?", "lang": "auto", "context": {"path": "/admin/dashboard"}}, stream=True, timeout=180) as r:
        assert r.status_code == 200
        for line in r.iter_lines(decode_unicode=True):
            if line and line.startswith("data: "):
                ev = json.loads(line[6:])
                if ev["t"] == "done":
                    out["done"] = ev
                elif ev["t"] == "error":
                    out["errors"].append(ev["message"])
    assert out["done"] and out["done"]["reply"], out
    items = S["admin"].get(f"{API}/ai/activity?agent=voice&limit=500", timeout=30).json()["items"]
    assert len(items) >= before + 1 or before == 500
    assert items[0]["model"] == "gpt-6-sol"


def test_voice_disabled_error_event(S):
    S["admin"].put(f"{API}/ai/settings", json={"agents": {"voice": False}}, timeout=30)
    try:
        errs = []
        with S["tc"].post(f"{API}/voice/agent/chat", json={"session_id": f"TEST_ai_{uuid.uuid4().hex[:6]}", "text": "hello", "lang": "auto"}, stream=True, timeout=60) as r:
            for line in r.iter_lines(decode_unicode=True):
                if line and line.startswith("data: "):
                    ev = json.loads(line[6:])
                    if ev["t"] == "error":
                        errs.append(ev["message"])
        assert errs and "switched off" in errs[0]
    finally:
        S["admin"].put(f"{API}/ai/settings", json={"agents": {"voice": True}}, timeout=30)


# ---- regression ----
def test_regression_manager_cannot_delete_lead(S):
    r = S["mgr"].delete(f"{API}/leads/{ST['lead']}", timeout=30)
    assert r.status_code == 403
