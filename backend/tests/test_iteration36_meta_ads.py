# Iteration 36: MODULE 16 Meta (Instagram/Facebook) AI Advertising Agent — connection, permissions, drafts, workflow, dry-run publish, webhooks, assets, AI image, audit
import base64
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
MGR = ("test_mgr_a@propertyhubs.com", "TestPass@2026#")
TC = ("test_tc_a@propertyhubs.com", "TestPass@2026#")
LOC = {"lat": 19.391, "lng": 72.8397, "accuracy": 20, "address": "Test"}
LISTING_ID = "6a4fe05f84a9b34c58af7dd7"
ST: dict = {"drafts": [], "leads": []}
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")


def _login(email, pw):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": pw, "location": LOC}, timeout=30)
    assert r.status_code == 200, f"{email}: {r.status_code} {r.text}"
    return s


@pytest.fixture(scope="module")
def admin():
    s = _login(*ADMIN)
    yield s
    for d in ST["drafts"]:
        s.delete(f"{API}/ads/drafts/{d}", timeout=30)
    for lid in ST["leads"]:
        s.delete(f"{API}/leads/{lid}", timeout=30)


@pytest.fixture(scope="module")
def mgr():
    return _login(*MGR)


@pytest.fixture(scope="module")
def tc():
    return _login(*TC)


def _new_draft(admin, pid=LISTING_ID):
    r = admin.post(f"{API}/ads/drafts", json={"property_source": "property", "property_id": pid, "kind": "paid_campaign", "name": f"TEST_ad_{uuid.uuid4().hex[:6]}"}, timeout=30)
    assert r.status_code == 200, r.text
    d = r.json()
    ST["drafts"].append(d["id"])
    return d


# ---------- connection ----------
def test_connection_get(admin):
    r = admin.get(f"{API}/ads/connection", timeout=30)
    assert r.status_code == 200, r.text
    d = r.json()
    print("config:", d["config"], "webhook_url:", d.get("webhook_url"))
    assert d["config"]["app_id"] is False and d["config"]["app_secret"] is False and d["config"]["system_user_token"] is False
    assert d["live"] is False
    assert all(c["supported"] is False and c["reason"] for c in d["capabilities"])
    assert all(p["granted"] is False for p in d["permissions"])
    assert d["review_requirements"] and d["my_permissions"]["manage_connection"] is True


def test_connection_verify_token_flag_false(admin):
    d = admin.get(f"{API}/ads/connection", timeout=30).json()
    assert d["config"]["verify_token"] is False


def test_connection_webhook_url_points_to_signed_endpoint(admin):
    d = admin.get(f"{API}/ads/connection", timeout=30).json()
    assert d["webhook_url"] == "/api/webhooks/meta-leads", f"got {d['webhook_url']}"


def test_connection_check_503(admin):
    r = admin.post(f"{API}/ads/connection/check", timeout=30)
    assert r.status_code == 503


def test_connection_put(admin, mgr):
    before = admin.get(f"{API}/ads/connection", timeout=30).json()
    r = admin.put(f"{API}/ads/connection", json={"page_id": "123456", "ad_account_id": "987654"}, timeout=30)
    assert r.status_code == 200 and r.json()["page_id"] == "123456" and r.json()["ad_account_id"] == "987654"
    r = admin.put(f"{API}/ads/connection", json={"live_publishing_enabled": True}, timeout=30)
    assert r.status_code == 400, r.text
    for body in ({"test_mode": False}, {"live_publishing_enabled": True}):
        r = mgr.put(f"{API}/ads/connection", json=body, timeout=30)
        assert r.status_code == 403
    admin.put(f"{API}/ads/connection", json={"page_id": before.get("page_id") or "", "ad_account_id": before.get("ad_account_id") or ""}, timeout=30)
    after = admin.get(f"{API}/ads/connection", timeout=30).json()
    assert after["test_mode"] is True and after["live_publishing_enabled"] is False


# ---------- permissions ----------
def test_permissions_matrix(admin):
    d = admin.get(f"{API}/ads/permissions", timeout=30).json()
    m = d["matrix"]
    assert len(d["actions"]) == 7
    assert all(m["super_admin"].values()) and all(m["admin"].values())
    for r in ("manager", "senior_manager"):
        assert {k for k, v in m[r].items() if v} == {"draft", "review", "view_performance"}
    assert {k for k, v in m["team_leader"].items() if v} == {"draft", "view_performance"}
    assert not any(m["telecaller"].values())


def test_telecaller_denied_and_override(admin, tc):
    assert tc.get(f"{API}/ads/drafts", timeout=30).status_code == 403
    assert tc.post(f"{API}/ads/drafts", json={"property_source": "property", "property_id": LISTING_ID}, timeout=30).status_code == 403
    assert tc.get(f"{API}/ads/me-permissions", timeout=30).status_code == 200
    uid = tc.get(f"{API}/auth/me", timeout=30).json().get("id")
    assert uid
    ST["tc_id"] = uid
    try:
        r = admin.put(f"{API}/ads/permissions/user/{uid}", json={"override": {"draft": True}}, timeout=30)
        assert r.status_code == 200 and r.json()["effective"]["draft"] is True
        r = tc.post(f"{API}/ads/drafts", json={"property_source": "property", "property_id": LISTING_ID, "name": "TEST_tc_draft"}, timeout=30)
        assert r.status_code == 200, r.text
        ST["drafts"].append(r.json()["id"])
        # telecaller cannot delete
        assert tc.delete(f"{API}/ads/drafts/{r.json()['id']}", timeout=30).status_code == 403
    finally:
        admin.put(f"{API}/ads/permissions/user/{uid}", json={"override": {}}, timeout=30)
    assert tc.post(f"{API}/ads/drafts", json={"property_source": "property", "property_id": LISTING_ID}, timeout=30).status_code == 403
    assert tc.get(f"{API}/ads/leads", timeout=30).status_code == 403


# ---------- properties & drafts ----------
def test_properties_search(admin):
    r = admin.get(f"{API}/ads/properties", params={"q": "Sea View"}, timeout=30)
    assert r.status_code == 200
    items = r.json()["items"]
    assert items, "no properties"
    it = items[0]
    for k in ("price", "availability", "photos", "rera_number"):
        assert k in it


def test_draft_create_and_validations(admin):
    d = _new_draft(admin)
    ST["main"] = d["id"]
    assert d["version"] == 1 and d["status"] == "draft" and d["property_snapshot"]["id"] == LISTING_ID
    assert d["budget"]["currency"] == "INR"
    a = d["audience"]
    assert a["age_min"] == 18 and a["age_max"] == 65 and a["genders"] == [] and a["special_ad_categories"] == ["HOUSING"]
    g = admin.get(f"{API}/ads/drafts/{d['id']}", timeout=30)
    assert g.status_code == 200 and g.json()["id"] == d["id"]
    u = f"{API}/ads/drafts/{d['id']}"
    assert admin.put(u, json={"budget": {"type": "daily", "amount": 50}}, timeout=30).status_code == 400
    r = admin.put(u, json={"budget": {"type": "lifetime", "amount": 5000}}, timeout=30)
    assert r.status_code == 200 and "Lifetime budget requires an end date." in r.json()["compliance_warnings"]
    r = admin.put(u, json={"audience": {"age_min": 25, "age_max": 40, "genders": [1], "pincodes": ["401202"], "cities": ["Vasai"]}}, timeout=30)
    a = r.json()["audience"]
    assert a["age_min"] == 18 and a["age_max"] == 65 and a["genders"] == [] and a["pincodes"] == [] and a["cities"] == ["Vasai"]
    assert admin.put(u, json={"destination": {"type": "website", "url": "ftp://x.com"}}, timeout=30).status_code == 400
    r = admin.put(u, json={"destination": {"type": "whatsapp", "whatsapp_number": "+91 98765 43210"}}, timeout=30)
    assert r.status_code == 200 and r.json()["destination"]["whatsapp_number"] == "9876543210", r.text
    assert admin.put(u, json={"objective": "BOGUS"}, timeout=30).status_code == 400
    assert admin.put(u, json={"placements": []}, timeout=30).status_code == 400
    assert admin.put(u, json={"schedule": {"start": "2026-03-10T10:00", "end": "2026-03-01T10:00"}}, timeout=30).status_code == 400


def test_website_http_rejected(admin):
    r = admin.put(f"{API}/ads/drafts/{ST['main']}", json={"destination": {"type": "website", "url": "http://insecure.example.com"}}, timeout=30)
    assert r.status_code == 400, f"http:// accepted: {r.status_code}"


def test_submit_review_validation_and_full_flow(admin):
    aid = ST["main"]
    u = f"{API}/ads/drafts/{aid}"
    admin.put(u, json={"budget": {"type": "daily", "amount": 0}, "destination": {"type": "lead_form"}}, timeout=30)
    r = admin.post(f"{u}/submit-review", json={}, timeout=30)
    assert r.status_code == 400 and r.json()["detail"]["issues"], r.text
    assert admin.put(u, json={"budget": {"type": "daily", "amount": 500}}, timeout=30).status_code == 200
    r = admin.post(f"{u}/assets/from-property", timeout=30)
    assert r.status_code == 200, r.text
    photo = next(a for a in r.json()["assets"] if a["type"] == "photo")
    r = admin.put(u, json={"selected_asset_ids": [photo["id"]]}, timeout=30)
    assert r.json()["selected_asset_ids"] == [photo["id"]]
    t = time.time()
    r = admin.post(f"{u}/generate-copy", json={"languages": ["en", "hi", "mr"]}, timeout=200)
    print("generate-copy secs", round(time.time() - t))
    assert r.status_code == 200, r.text[:500]
    cp = r.json()["copy"]
    for lg in ("en", "hi", "mr"):
        assert cp["languages"].get(lg, {}).get("primary_text"), lg
    assert any("\u0900" <= ch <= "\u097F" for ch in cp["languages"]["hi"]["primary_text"])
    assert any("\u0900" <= ch <= "\u097F" for ch in cp["languages"]["mr"]["primary_text"])
    assert cp["storyboard"] and cp["lead_form_questions"] and cp["whatsapp_draft"]
    r = admin.post(f"{u}/submit-review", json={"comment": "qa"}, timeout=30)
    assert r.status_code == 200 and r.json()["status"] == "internal_review", r.text


def test_approval_binding_and_dry_run(admin, mgr):
    aid = ST["main"]
    u = f"{API}/ads/drafts/{aid}"
    r = admin.post(f"{u}/approve", json={"comment": "ok"}, timeout=30).json()
    assert r["status"] == "approved" and r["approval"]["version"] == r["version"] and r["approval_valid"] is True
    v = r["version"]
    r = admin.put(u, json={"budget": {"type": "daily", "amount": 800}}, timeout=30).json()
    assert r["version"] == v + 1 and r["approval"] is None and r["approval_valid"] is False and r["status"] == "draft"
    r = admin.post(f"{u}/publish", json={"confirm": True, "idempotency_key": f"x_{uuid.uuid4().hex}"}, timeout=30)
    assert r.status_code == 409 and "No valid approval" in r.text
    assert admin.post(f"{u}/submit-review", json={}, timeout=30).status_code == 200
    assert admin.post(f"{u}/approve", json={}, timeout=30).status_code == 200
    assert admin.post(f"{u}/publish", json={"confirm": False, "idempotency_key": "k"}, timeout=30).status_code == 400
    assert mgr.post(f"{u}/publish", json={"confirm": True, "idempotency_key": f"m_{uuid.uuid4().hex}"}, timeout=30).status_code == 403
    key = f"QA_{uuid.uuid4().hex}"
    r = admin.post(f"{u}/publish", json={"confirm": True, "idempotency_key": key}, timeout=30)
    assert r.status_code == 200, r.text
    d = r.json()
    res = d["result"]
    assert res["mode"] == "test" and res["published"] is False
    ws = res["would_send"]
    assert set(ws) >= {"campaign", "adset", "creative", "ad"}
    cats = ws["campaign"]["data"]["special_ad_categories"]
    cats = json.loads(cats) if isinstance(cats, str) else cats
    assert cats == ["HOUSING"] and ws["campaign"]["data"]["status"] == "PAUSED"
    tg = ws["adset"]["data"]["targeting"]
    assert tg["age_min"] == 18 and tg["age_max"] == 65
    assert d["status"] == "approved"
    r = admin.post(f"{u}/publish", json={"confirm": True, "idempotency_key": key}, timeout=30)
    assert r.status_code == 200 and r.json().get("idempotent_replay") is True
    assert admin.post(f"{u}/sync", timeout=30).status_code == 409


def test_reject(admin):
    d = _new_draft(admin)
    u = f"{API}/ads/drafts/{d['id']}"
    admin.put(u, json={"budget": {"type": "daily", "amount": 300}, "ad_copy": {"languages": {"en": {"headline": "TEST", "primary_text": "TEST text"}}}}, timeout=30)
    r = admin.post(f"{u}/assets", files={"file": ("qa.png", PNG, "image/png")}, data={"asset_type": "photo", "label": "QA photo"}, timeout=30)
    assert r.status_code == 200, r.text
    asset = next(a for a in r.json()["assets"] if a["label"] == "QA photo")
    assert asset["is_actual_property_photo"] is True
    ST["upload_draft"], ST["upload_asset"] = d["id"], asset["id"]
    admin.put(u, json={"selected_asset_ids": [asset["id"]]}, timeout=30)
    assert admin.post(f"{u}/submit-review", json={}, timeout=30).status_code == 200
    r = admin.post(f"{u}/reject", json={"comment": "Fix headline"}, timeout=30).json()
    assert r["status"] == "draft" and r["review_feedback"] == "Fix headline"


def test_asset_upload_rules(admin):
    u = f"{API}/ads/drafts/{ST['upload_draft']}"
    r = admin.post(f"{u}/assets", files={"file": ("qa.png", PNG, "image/png")}, data={"asset_type": "video", "label": "bad"}, timeout=30)
    assert r.status_code == 400
    r = admin.delete(f"{u}/assets/{ST['upload_asset']}", timeout=30)
    assert r.status_code == 200 and all(a["id"] != ST["upload_asset"] for a in r.json()["assets"])


def test_performance(admin):
    r = admin.get(f"{API}/ads/performance", timeout=30)
    assert r.status_code == 200
    d = r.json()
    assert d["test_mode"] is True and d["totals"]["spend"] == 0 and d["totals"]["impressions"] == 0
    assert all(i["meta_reported"] is None for i in d["items"])


# ---------- webhooks ----------
def test_webhook_security():
    r = requests.post(f"{API}/webhooks/meta-leads", json={"entry": []}, timeout=30)
    assert r.status_code == 503
    r = requests.get(f"{API}/webhooks/meta-leads", params={"hub.mode": "subscribe", "hub.challenge": "1", "hub.verify_token": "x"}, timeout=30)
    assert r.status_code == 503
    r = requests.get(f"{API}/webhooks/facebook", params={"hub.mode": "subscribe", "hub.challenge": "12345", "hub.verify_token": "x"}, timeout=30)
    assert r.status_code == 200 and r.text.strip() == "12345"


def test_webhook_simulation_dedupe(admin):
    phone = "+9198" + "".join(random.choice("0123456789") for _ in range(8))
    lg = f"QA_LG_{uuid.uuid4().hex[:10]}"
    body = {"leadgen_id": lg, "field_data": {"full_name": "QA Meta Lead", "phone_number": phone, "email": "qa@x.in", "city": "Vasai"}, "consent_checked": True}
    r = admin.post(f"{API}/ads/webhook-test", json=body, timeout=30)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d.get("created") is True and d["lead_id"]
    lid = d["lead_id"]
    ST["leads"].append(lid)
    ld = admin.get(f"{API}/leads/{lid}", timeout=30)
    if ld.status_code == 405:  # no plain GET /leads/{id}; use detail endpoint
        print("NOTE: GET /api/leads/{id} -> 405; using /leads/{id}/detail")
        ld = admin.get(f"{API}/leads/{lid}/detail", timeout=30)
    assert ld.status_code == 200, ld.text[:300]
    ld = ld.json()
    ld = ld.get("lead", ld)
    assert ld["source"] == "facebook" and ld["meta_ad"]["leadgen_id"] == lg and ld.get("lead_code") and "[Meta facebook lead form]" in ld["notes"]
    tl = admin.get(f"{API}/leads/{lid}/timeline", timeout=30)
    if tl.status_code == 200:
        items = tl.json() if isinstance(tl.json(), list) else tl.json().get("items", [])
        assert any(e.get("type") == "created" or e.get("kind") == "created" or e.get("event_type") == "created" for e in items), str(items)[:300]
    r2 = admin.post(f"{API}/ads/webhook-test", json=body, timeout=30).json()
    assert r2.get("duplicate_event") is True
    r3 = admin.post(f"{API}/ads/webhook-test", json={**body, "leadgen_id": lg + "_2"}, timeout=30).json()
    assert r3.get("attached_existing") is True and r3["lead_id"] == lid
    al = admin.get(f"{API}/ads/leads", timeout=30).json()
    assert any(i["id"] == lid for i in al["items"]) and al["events"]


# ---------- AI image ----------
def test_ai_image_async(admin):
    d = _new_draft(admin)
    u = f"{API}/ads/drafts/{d['id']}"
    r = admin.post(f"{u}/generate-image", json={}, timeout=60)
    assert r.status_code == 200, r.text
    a = next(x for x in r.json()["assets"] if x["type"] == "ai_image")
    assert a["status"] == "generating" and a["is_ai_generated"] is True and "not the actual property" in a["label"]
    assert admin.post(f"{u}/generate-image", json={}, timeout=60).status_code == 409
    r = admin.put(u, json={"selected_asset_ids": [a["id"]]}, timeout=30).json()
    assert a["id"] not in r["selected_asset_ids"]
    status = "generating"
    for _ in range(30):
        time.sleep(5)
        cur = next(x for x in admin.get(u, timeout=30).json()["assets"] if x["id"] == a["id"])
        status = cur["status"]
        if status != "generating":
            break
    print("AI image final status:", status, cur.get("url"), cur.get("error"))
    assert status == "ready" and cur["url"]


# ---------- audit / setup / AI health ----------
def test_audit_setup_health(admin):
    au = admin.get(f"{API}/ads/audit", timeout=30).json()
    acts = {i["action"] for i in au["items"]}
    for a in ("draft_create", "approve", "publish_dry_run", "webhook_test", "blocked"):
        assert a in acts, a
    sg = admin.get(f"{API}/ads/setup-guide", timeout=30).json()
    assert sg["steps"] and "META_APP_SECRET" in sg["env_keys"]
    h = admin.get(f"{API}/ai/health", timeout=60).json()
    integ = h.get("integrations")
    ma = integ.get("meta_ads") if isinstance(integ, dict) else next((x for x in integ if x.get("key") == "meta_ads"), None)
    assert ma is not None and ma.get("configured") is False, str(integ)[:300]
    s = admin.get(f"{API}/ai/settings", timeout=30).json()
    am = s.get("agents_meta")
    ads = am.get("ads") if isinstance(am, dict) else next((x for x in am if x.get("key") == "ads"), None)
    assert ads is not None, str(am)[:300]


def test_delete_draft_admin(admin):
    d = _new_draft(admin)
    assert admin.delete(f"{API}/ads/drafts/{d['id']}", timeout=30).status_code == 200
    assert admin.get(f"{API}/ads/drafts/{d['id']}", timeout=30).status_code == 404
    ST["drafts"].remove(d["id"])
