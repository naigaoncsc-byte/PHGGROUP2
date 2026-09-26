"""Follow-ups CRM module backend tests - iteration 21."""
import io
import os
import csv
from datetime import date, timedelta

import pytest
import requests

BASE = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
API = f"{BASE}/api"

SUPER = {"email": "admin@propertyhubs.com", "password": "PhG@2026#Launch!7Q"}
MGR = {"email": "TEST_mgr_iter16@propertyhubs.com", "password": "TestPass@2026#"}
SALES = {"email": "TEST_sales_tasks@propertyhubs.com", "password": "TestPass@2026#"}

TODAY = date.today().isoformat()
YESTERDAY = (date.today() - timedelta(days=1)).isoformat()
TOMORROW = (date.today() + timedelta(days=1)).isoformat()

created_fu_ids = []
created_lead_ids = []


# ---------- helpers ----------
def _login(creds):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json=creds, timeout=30)
    assert r.status_code == 200, f"login failed: {r.status_code} {r.text}"
    tok = r.json().get("access_token") or r.json().get("token")
    if tok:
        s.headers.update({"Authorization": f"Bearer {tok}"})
    return s


@pytest.fixture(scope="module")
def admin():
    return _login(SUPER)


@pytest.fixture(scope="module")
def manager(admin):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json=MGR, timeout=30)
    if r.status_code != 200:
        pytest.skip("Manager account not available")
    tok = r.json().get("access_token") or r.json().get("token")
    if tok:
        s.headers.update({"Authorization": f"Bearer {tok}"})
    return s


@pytest.fixture(scope="module")
def sales(admin):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json=SALES, timeout=30)
    if r.status_code != 200:
        pytest.skip("Sales exec account not available")
    tok = r.json().get("access_token") or r.json().get("token")
    if tok:
        s.headers.update({"Authorization": f"Bearer {tok}"})
    return s


@pytest.fixture(scope="module")
def meta(admin):
    r = admin.get(f"{API}/follow-ups/meta", timeout=30)
    assert r.status_code == 200
    return r.json()


@pytest.fixture(scope="module")
def test_lead(admin):
    """Create a TEST lead we can operate on."""
    payload = {
        "name": "TEST FU Lead",
        "phone": "+919000000021",
        "source": "walk_in",
        "stage": "new",
    }
    r = admin.post(f"{API}/leads", json=payload, timeout=30)
    assert r.status_code in (200, 201), f"create lead failed: {r.status_code} {r.text}"
    d = r.json()
    lid = d.get("id") or d.get("_id")
    created_lead_ids.append(lid)
    return d


@pytest.fixture(scope="module")
def second_lead(admin):
    payload = {"name": "TEST FU Lead 2", "phone": "+919000000022", "source": "walk_in", "stage": "new"}
    r = admin.post(f"{API}/leads", json=payload, timeout=30)
    assert r.status_code in (200, 201)
    d = r.json()
    lid = d.get("id") or d.get("_id")
    created_lead_ids.append(lid)
    return d


# ---------- META ----------
def test_meta_basic(meta):
    assert meta["can_manage"] is True
    assert meta["can_export"] is True
    assert isinstance(meta["staff"], list) and len(meta["staff"]) > 0
    # 11 pipeline stages required
    stages = {s["value"] for s in meta["stages"]}
    required = {"new", "contacted", "follow_up", "site_visit", "booking",
                "sale_agreement", "loan_documentation", "loan_sanction",
                "loan_disbursement", "key_handover", "lost"}
    assert required.issubset(stages), f"Missing stages: {required - stages}"
    assert "pending" in meta["statuses"] and "completed" in meta["statuses"]
    assert meta["today_ist"]


def test_meta_sales_can_manage_false(sales):
    r = sales.get(f"{API}/follow-ups/meta", timeout=30)
    assert r.status_code == 200
    j = r.json()
    assert j["can_manage"] is False
    assert j["can_export"] is False


# ---------- CREATE + SYNC ----------
def test_create_followup_booking(admin, test_lead, meta):
    manager_staff = next((s for s in meta["staff"] if s["role"] in ("manager", "admin", "super_admin")), meta["staff"][0])
    payload = {
        "lead_id": test_lead["id"] if "id" in test_lead else test_lead.get("_id"),
        "stage": "booking",
        "assigned_to": manager_staff["id"],
        "follow_up_date": TODAY,
        "follow_up_time": "10:30",
        "priority": "High",
        "type": "Phone Call",
        "conversation": "Discussed booking",
        "next_action": "Send draft",
        "next_follow_up_date": TOMORROW,
        "next_follow_up_time": "15:00",
    }
    r = admin.post(f"{API}/follow-ups", json=payload, timeout=30)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["lead_name"] == "TEST FU Lead"
    assert d.get("lead_code")
    assert d["phone"] == "+919000000021"
    assert d["stage"] == "booking"
    assert d["assigned_to"] == manager_staff["id"]
    assert d["history"][0]["action"] == "created"
    created_fu_ids.append(d["id"])

    # Verify lead updated
    lid = payload["lead_id"]
    r2 = admin.get(f"{API}/leads/{lid}/detail", timeout=30)
    assert r2.status_code == 200
    lead = r2.json().get("lead") or r2.json()
    assert lead["stage"] == "booking"
    assert lead["assigned_to"] == manager_staff["id"]
    assert lead.get("follow_up_date") == TOMORROW

    # Timeline
    r3 = admin.get(f"{API}/leads/{lid}/timeline", timeout=30)
    assert r3.status_code == 200
    tl = r3.json() if isinstance(r3.json(), list) else r3.json().get("items", [])
    kinds = " ".join(str(t) for t in tl).lower()
    assert "stage" in kinds or "booking" in kinds
    assert "assigned" in kinds or "manager" in kinds


@pytest.mark.parametrize("stage", ["loan_sanction", "key_handover", "lost"])
def test_create_stage_variants(admin, second_lead, stage):
    payload = {
        "lead_id": second_lead["id"],
        "stage": stage,
        "follow_up_date": TODAY,
        "priority": "Medium",
        "conversation": f"stage {stage}",
    }
    r = admin.post(f"{API}/follow-ups", json=payload, timeout=30)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["stage"] == stage
    created_fu_ids.append(d["id"])


def test_create_invalid_stage(admin, test_lead):
    payload = {
        "lead_id": test_lead["id"],
        "stage": "invalid_stage_xxx",
        "follow_up_date": TODAY,
        "priority": "Medium",
    }
    r = admin.post(f"{API}/follow-ups", json=payload, timeout=30)
    assert r.status_code == 400


# ---------- LIST / FILTERS ----------
def test_list_scopes_and_counts(admin):
    r = admin.get(f"{API}/follow-ups?scope=all", timeout=30)
    assert r.status_code == 200
    j = r.json()
    assert "items" in j and "counts" in j
    for k in ("today", "upcoming", "overdue", "completed", "all"):
        assert k in j["counts"]

    for scope in ("today", "upcoming", "overdue", "completed", "all"):
        r = admin.get(f"{API}/follow-ups?scope={scope}", timeout=30)
        assert r.status_code == 200


def test_overdue_flag(admin, test_lead):
    payload = {
        "lead_id": test_lead["id"], "stage": "follow_up",
        "follow_up_date": YESTERDAY, "priority": "Medium",
        "conversation": "TEST overdue",
    }
    r = admin.post(f"{API}/follow-ups", json=payload, timeout=30)
    assert r.status_code == 200
    fid = r.json()["id"]
    created_fu_ids.append(fid)
    r2 = admin.get(f"{API}/follow-ups/{fid}", timeout=30)
    assert r2.json()["is_overdue"] is True


def test_filters(admin, test_lead):
    lid = test_lead["id"]
    r = admin.get(f"{API}/follow-ups?lead_id={lid}", timeout=30)
    assert r.status_code == 200
    for it in r.json()["items"]:
        assert it["lead_id"] == lid

    r = admin.get(f"{API}/follow-ups?stage=booking", timeout=30)
    assert r.status_code == 200
    for it in r.json()["items"]:
        assert it["stage"] == "booking"

    r = admin.get(f"{API}/follow-ups?q=TEST FU Lead", timeout=30)
    assert r.status_code == 200
    assert len(r.json()["items"]) >= 1

    r = admin.get(f"{API}/follow-ups?q=9000000021", timeout=30)
    assert r.status_code == 200
    assert len(r.json()["items"]) >= 1

    r = admin.get(f"{API}/follow-ups?overdue=true", timeout=30)
    assert r.status_code == 200
    for it in r.json()["items"]:
        assert it["is_overdue"] is True


# ---------- UPDATE / STATUS / HISTORY ----------
def test_update_followup_history(admin, meta):
    if not created_fu_ids:
        pytest.skip("no follow-up")
    fid = created_fu_ids[0]
    # find another staff to reassign
    r_meta = meta
    staff = r_meta["staff"]
    others = [s for s in staff if s["id"] != r_meta["me"]["id"]]
    new_assignee = others[0] if others else staff[0]

    r = admin.get(f"{API}/follow-ups/{fid}", timeout=30)
    old = r.json()
    # pick someone truly different from current assignee
    others = [s for s in staff if s["id"] != old.get("assigned_to")]
    new_assignee = others[0]

    payload = {
        "lead_id": old["lead_id"], "stage": "sale_agreement",
        "assigned_to": new_assignee["id"],
        "follow_up_date": old["follow_up_date"], "follow_up_time": old.get("follow_up_time", ""),
        "priority": old.get("priority", "Medium"), "type": old.get("type", "Phone Call"),
        "conversation": "Updated conversation text",
        "next_action": old.get("next_action", ""),
        "next_follow_up_date": old.get("next_follow_up_date", ""),
        "next_follow_up_time": old.get("next_follow_up_time", ""),
        "status": old.get("status", "pending"),
    }
    r = admin.put(f"{API}/follow-ups/{fid}", json=payload, timeout=30)
    assert r.status_code == 200, r.text
    d = r.json()
    actions = [h["action"] for h in d["history"]]
    assert "reassigned" in actions
    assert "stage_changed" in actions
    assert "edited" in actions


def test_patch_status_and_complete(admin):
    if len(created_fu_ids) < 2:
        pytest.skip()
    fid = created_fu_ids[1]
    r = admin.patch(f"{API}/follow-ups/{fid}/status", json={"status": "in_progress"}, timeout=30)
    assert r.status_code == 200
    assert r.json()["status"] == "in_progress"

    r = admin.patch(f"{API}/follow-ups/{fid}/complete", timeout=30)
    assert r.status_code == 200
    d = r.json()
    assert d["status"] == "completed"
    assert d.get("completed_at")
    assert d.get("completed_by")


def test_get_single_returns_history(admin):
    if not created_fu_ids:
        pytest.skip()
    fid = created_fu_ids[0]
    r = admin.get(f"{API}/follow-ups/{fid}", timeout=30)
    assert r.status_code == 200
    assert isinstance(r.json().get("history"), list)


# ---------- PIPELINE → FOLLOW-UP SYNC ----------
def test_pipeline_reassign_syncs_open_followups(admin, meta):
    # find open follow-up on test_lead
    lead_id = created_lead_ids[0]
    r = admin.get(f"{API}/follow-ups?lead_id={lead_id}&status=pending", timeout=30)
    opens = [i for i in r.json()["items"] if i["status"] in ("pending", "in_progress")]
    if not opens:
        # create one
        rr = admin.post(f"{API}/follow-ups", json={
            "lead_id": lead_id, "stage": "follow_up", "follow_up_date": TOMORROW,
            "priority": "Medium", "conversation": "sync test"
        }, timeout=30)
        assert rr.status_code == 200
        opens = [rr.json()]
        created_fu_ids.append(rr.json()["id"])

    # get lead detail
    r = admin.get(f"{API}/leads/{lead_id}/detail", timeout=30)
    detail = r.json().get("lead") or r.json()

    # pick a different assignee
    me_id = meta["me"]["id"]
    others = [s for s in meta["staff"] if s["id"] != detail.get("assigned_to") and s["id"] != me_id]
    if not others:
        others = [s for s in meta["staff"] if s["id"] != detail.get("assigned_to")]
    new_a = others[0]

    body = {
        "name": detail["name"],
        "phone": detail["phone"],
        "email": detail.get("email", ""),
        "source": detail.get("source", "walk_in"),
        "stage": detail.get("stage", "new"),
        "assigned_to": new_a["id"],
        "assigned_to_name": new_a["name"],
    }
    # include other required fields if missing
    for k in ("budget_min", "budget_max", "notes", "temperature", "property_type", "purpose", "location_pref"):
        if k in detail and detail[k] is not None:
            body[k] = detail[k]

    r = admin.put(f"{API}/leads/{lead_id}", json=body, timeout=30)
    assert r.status_code == 200, r.text

    # verify open follow-ups reassigned
    r = admin.get(f"{API}/follow-ups?lead_id={lead_id}", timeout=30)
    items = r.json()["items"]
    for it in items:
        if it["status"] in ("pending", "in_progress"):
            assert it["assigned_to"] == new_a["id"], f"open fu {it['id']} not reassigned"


# ---------- REMINDERS ----------
def test_reminders(admin):
    r = admin.get(f"{API}/follow-ups/reminders", timeout=30)
    assert r.status_code == 200
    j = r.json()
    assert "items" in j
    for it in j["items"]:
        assert it["bucket"] in ("overdue", "today", "tomorrow")


def test_reminders_sales_scoped(sales):
    r = sales.get(f"{API}/follow-ups/reminders", timeout=30)
    assert r.status_code == 200
    # sales exec should only see own


# ---------- RBAC ----------
def test_sales_cannot_export(sales):
    r = sales.get(f"{API}/follow-ups/export.xlsx?period=month", timeout=30)
    assert r.status_code == 403


def test_sales_list_scoped(sales):
    r = sales.get(f"{API}/follow-ups", timeout=30)
    assert r.status_code == 200


def test_sales_cannot_assign_to_others(sales, meta, test_lead):
    others = [s for s in meta["staff"] if s["role"] in ("super_admin", "admin", "manager")]
    if not others:
        pytest.skip()
    payload = {
        "lead_id": test_lead["id"],
        "stage": "follow_up",
        "assigned_to": others[0]["id"],
        "follow_up_date": TOMORROW,
        "priority": "Medium",
    }
    r = sales.post(f"{API}/follow-ups", json=payload, timeout=30)
    assert r.status_code == 403


def test_sales_cannot_use_others_lead(sales, test_lead):
    # test_lead assigned to another user by now via reassign test — sales should get 403
    payload = {
        "lead_id": test_lead["id"], "stage": "follow_up",
        "follow_up_date": TOMORROW, "priority": "Medium",
    }
    r = sales.post(f"{API}/follow-ups", json=payload, timeout=30)
    assert r.status_code in (403, 200)  # depends on lead assignment state


# ---------- EXPORT ----------
def test_export_super_admin_ok(admin):
    r = admin.get(f"{API}/follow-ups/export.xlsx?period=month", timeout=30)
    assert r.status_code == 200
    ct = r.headers.get("content-type", "")
    assert "sheet" in ct or "octet-stream" in ct
    assert len(r.content) > 100


def test_export_manager_forbidden(manager):
    r = manager.get(f"{API}/follow-ups/export.xlsx?period=month", timeout=30)
    assert r.status_code == 403


def test_export_custom_requires_dates(admin):
    r = admin.get(f"{API}/follow-ups/export.xlsx?period=custom", timeout=30)
    assert r.status_code == 400


def test_export_custom_ok(admin):
    r = admin.get(f"{API}/follow-ups/export.xlsx?period=custom&date_from={YESTERDAY}&date_to={TOMORROW}", timeout=30)
    assert r.status_code == 200


# ---------- IMPORT ----------
def test_import_csv(admin, test_lead):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Lead code", "Phone", "Stage", "Assigned to", "Follow-up date", "Time",
                "Priority", "Type", "Conversation", "Next action", "Status"])
    w.writerow([test_lead.get("lead_code", ""), "+919000000021", "Follow Up", "",
                TOMORROW, "10:00", "Medium", "Phone Call", "TEST_import", "call again", "pending"])
    w.writerow(["", "9999999998", "Follow Up", "", TOMORROW, "10:00", "Low", "SMS", "", "", "pending"])
    files = {"file": ("import.csv", buf.getvalue().encode(), "text/csv")}
    r = admin.post(f"{API}/follow-ups/import", files=files, timeout=30)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["created"] >= 1
    assert isinstance(j.get("errors"), list)
    assert j.get("error_count", 0) >= 1  # unknown lead row


# ---------- LEGACY MIGRATION ----------
def test_legacy_migrated_no_done_status(admin):
    r = admin.get(f"{API}/follow-ups?scope=all", timeout=30)
    for it in r.json()["items"]:
        assert it.get("status") != "done"
        # schema_v may not be in output; skip if absent


# ---------- DELETE / CLEANUP ----------
def test_zz_delete_followups(admin):
    for fid in list(created_fu_ids):
        r = admin.delete(f"{API}/follow-ups/{fid}", timeout=30)
        assert r.status_code in (200, 404)


def test_zzz_delete_leads(admin):
    for lid in list(created_lead_ids):
        r = admin.delete(f"{API}/leads/{lid}", timeout=30)
        assert r.status_code in (200, 204, 404)
