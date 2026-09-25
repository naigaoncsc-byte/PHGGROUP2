"""Task Tracker (unified Tasks + To-Do) backend tests - iteration 19."""
import os
import time
import pytest
import requests
from datetime import date, timedelta

BASE = os.environ.get("REACT_APP_BACKEND_URL", "https://hub-real-estate.preview.emergentagent.com").rstrip("/")
API = f"{BASE}/api"

SUPER = {"email": "admin@propertyhubs.com", "password": "PhG@2026#Launch!7Q"}
SALES = {"email": "TEST_sales_tasks@propertyhubs.com", "password": "TestPass@2026#"}

created_task_ids = []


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
def sales(admin):
    # Try login; else create
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json=SALES, timeout=30)
    if r.status_code != 200:
        payload = {"email": SALES["email"], "password": SALES["password"], "name": "TEST Sales Tasks", "role": "sales_executive", "phone": "+919999999901"}
        rr = admin.post(f"{API}/users", json=payload, timeout=30)
        assert rr.status_code in (200, 201), f"create sales user failed: {rr.status_code} {rr.text}"
    return _login(SALES)


# --- Meta ----------------------------------------------------------------
def test_meta_super_admin(admin):
    r = admin.get(f"{API}/tasks/meta", timeout=30)
    assert r.status_code == 200
    d = r.json()
    for k in ("can_view", "can_create", "can_manage", "can_delete"):
        assert d[k] is True, f"{k} not true for super admin"
    assert isinstance(d.get("staff"), list) and len(d["staff"]) >= 1
    assert isinstance(d.get("categories"), list) and len(d["categories"]) >= 1
    assert d.get("priorities") == ["low", "medium", "high", "very_high", "now"]
    assert "not_started" in d.get("statuses", [])
    assert d.get("today_ist")


# --- Create + list ------------------------------------------------------
@pytest.fixture(scope="module")
def another_staff(admin):
    d = admin.get(f"{API}/tasks/meta", timeout=30).json()
    me = d["me"]["id"]
    for s in d["staff"]:
        if s["id"] != me and s.get("role") != "customer":
            return s
    pytest.skip("No other staff available")


def test_create_task_auto_delegated(admin, another_staff):
    today = date.today().isoformat()
    payload = {
        "title": f"TEST Task {int(time.time())}",
        "description": "created by backend test",
        "category": "Office Work",
        "due_date": today,
        "due_time": "18:00",
        "priority": "high",
        "assigned_to": another_staff["id"],
    }
    r = admin.post(f"{API}/tasks", json=payload, timeout=30)
    assert r.status_code == 200, r.text
    t = r.json()
    created_task_ids.append(t["id"])
    assert t["status"] == "delegated", f"expected delegated got {t['status']}"
    assert t["is_due_today"] is True
    assert t.get("history") and t["history"][0]["action"] == "created"
    assert t["assigned_to"] == another_staff["id"]


def test_list_in_progress_and_counts(admin):
    tid = created_task_ids[-1]
    r = admin.get(f"{API}/tasks?tab=in_progress", timeout=30)
    assert r.status_code == 200
    d = r.json()
    ids = [t["id"] for t in d["items"]]
    assert tid in ids
    assert d["counts"]["due_today"] >= 1
    r2 = admin.get(f"{API}/tasks?tab=completed", timeout=30)
    ids2 = [t["id"] for t in r2.json()["items"]]
    assert tid not in ids2


def test_filters_and_overdue(admin):
    yesterday = (date.today() - timedelta(days=2)).isoformat()
    payload = {"title": f"TEST Overdue {int(time.time())}", "due_date": yesterday, "priority": "low", "category": "Sales"}
    r = admin.post(f"{API}/tasks", json=payload, timeout=30)
    assert r.status_code == 200
    t = r.json()
    created_task_ids.append(t["id"])
    assert t["is_overdue"] is True
    assert t["display_status"] == "overdue"
    # filter by status=overdue
    r2 = admin.get(f"{API}/tasks?tab=in_progress&status=overdue", timeout=30)
    assert r2.status_code == 200
    assert t["id"] in [x["id"] for x in r2.json()["items"]]
    # q filter
    r3 = admin.get(f"{API}/tasks?tab=in_progress&q=TEST Overdue", timeout=30)
    assert t["id"] in [x["id"] for x in r3.json()["items"]]
    # sort priority asc → 'now' first
    r4 = admin.get(f"{API}/tasks?tab=in_progress&sort=priority&order=asc", timeout=30)
    assert r4.status_code == 200
    # due_from / due_to
    r5 = admin.get(f"{API}/tasks?tab=in_progress&due_from={yesterday}&due_to={yesterday}", timeout=30)
    assert t["id"] in [x["id"] for x in r5.json()["items"]]


# --- Complete / Reopen -------------------------------------------------
def test_complete_and_reopen(admin):
    tid = created_task_ids[0]
    r = admin.patch(f"{API}/tasks/{tid}/complete", timeout=30)
    assert r.status_code == 200
    t = r.json()
    assert t["status"] == "completed"
    assert t.get("completed_at")
    assert t.get("completed_by_name")
    assert any(h["action"] == "completed" for h in t["history"])
    # Only in completed tab
    r2 = admin.get(f"{API}/tasks?tab=completed", timeout=30)
    assert tid in [x["id"] for x in r2.json()["items"]]
    r3 = admin.get(f"{API}/tasks?tab=in_progress", timeout=30)
    assert tid not in [x["id"] for x in r3.json()["items"]]
    # Reopen
    r4 = admin.patch(f"{API}/tasks/{tid}/reopen", timeout=30)
    assert r4.status_code == 200
    t4 = r4.json()
    assert t4["status"] != "completed"
    assert t4.get("completed_at") in (None, "")
    assert any(h["action"] == "reopened" for h in t4["history"])


def test_status_endpoint_and_completed_400(admin):
    tid = created_task_ids[0]
    r = admin.patch(f"{API}/tasks/{tid}/status", json={"status": "in_progress"}, timeout=30)
    assert r.status_code == 200
    assert r.json()["status"] == "in_progress"
    # complete then try status → 400
    admin.patch(f"{API}/tasks/{tid}/complete", timeout=30)
    r2 = admin.patch(f"{API}/tasks/{tid}/status", json={"status": "in_progress"}, timeout=30)
    assert r2.status_code == 400
    # reopen for cleanup
    admin.patch(f"{API}/tasks/{tid}/reopen", timeout=30)


def test_edit_and_reassign_history(admin, another_staff):
    tid = created_task_ids[0]
    # Get current
    cur = admin.get(f"{API}/tasks/{tid}", timeout=30).json()
    # find yet another staff
    staff = admin.get(f"{API}/tasks/meta", timeout=30).json()["staff"]
    me = admin.get(f"{API}/tasks/meta", timeout=30).json()["me"]["id"]
    other = next((s["id"] for s in staff if s["id"] not in (me, cur.get("assigned_to"))), None)
    if not other:
        pytest.skip("Only one other staff")
    payload = {
        "title": cur["title"] + " (edited)",
        "description": cur.get("description", ""),
        "category": cur.get("category") or "Office Work",
        "due_date": cur.get("due_date") or date.today().isoformat(),
        "due_time": cur.get("due_time") or "",
        "priority": cur.get("priority") or "medium",
        "status": cur.get("status") or "in_progress",
        "assigned_to": other,
    }
    r = admin.put(f"{API}/tasks/{tid}", json=payload, timeout=30)
    assert r.status_code == 200, r.text
    t = r.json()
    actions = [h["action"] for h in t["history"]]
    assert "edited" in actions
    assert "reassigned" in actions


def test_get_history_and_delete(admin):
    # Create a throwaway
    payload = {"title": f"TEST Delete {int(time.time())}", "due_date": date.today().isoformat(), "priority": "medium"}
    r = admin.post(f"{API}/tasks", json=payload, timeout=30)
    assert r.status_code == 200
    tid = r.json()["id"]
    g = admin.get(f"{API}/tasks/{tid}", timeout=30)
    assert g.status_code == 200
    assert isinstance(g.json().get("history"), list)
    d = admin.delete(f"{API}/tasks/{tid}", timeout=30)
    assert d.status_code == 200
    g2 = admin.get(f"{API}/tasks/{tid}", timeout=30)
    assert g2.status_code == 404


# --- Permissions --------------------------------------------------------
def test_sales_permissions(admin, sales, another_staff):
    m = sales.get(f"{API}/tasks/meta", timeout=30)
    assert m.status_code == 200
    md = m.json()
    assert md["can_manage"] is False
    assert md["can_delete"] is False
    # sales list — should not include the admin-only overdue task
    admin_task = created_task_ids[1]  # overdue
    lst = sales.get(f"{API}/tasks?tab=in_progress", timeout=30).json()
    assert admin_task not in [x["id"] for x in lst["items"]]
    # assigning to another staff → 403
    r = sales.post(f"{API}/tasks", json={"title": "TEST sales assign", "assigned_to": another_staff["id"], "due_date": date.today().isoformat()}, timeout=30)
    assert r.status_code == 403
    # reopen → 403 (create a completed task via admin first, complete it, then try reopen)
    tid = created_task_ids[0]
    admin.patch(f"{API}/tasks/{tid}/complete", timeout=30)
    r2 = sales.patch(f"{API}/tasks/{tid}/reopen", timeout=30)
    assert r2.status_code == 403
    admin.patch(f"{API}/tasks/{tid}/reopen", timeout=30)
    # get admin_task → 403
    r3 = sales.get(f"{API}/tasks/{admin_task}", timeout=30)
    assert r3.status_code == 403


# --- Perms matrix, export, related-search, regression -------------------
def test_permissions_matrix_has_tasks(admin):
    r = admin.get(f"{API}/permissions", timeout=30)
    assert r.status_code == 200
    d = r.json()
    mods = d.get("modules") or []
    ids = [m.get("id") if isinstance(m, dict) else m for m in mods]
    assert "tasks" in ids, f"'tasks' not in modules: {ids}"


def test_export_xlsx(admin):
    r = admin.get(f"{API}/tasks/export.xlsx?tab=all", timeout=30)
    assert r.status_code == 200
    ct = r.headers.get("content-type", "")
    assert "spreadsheetml" in ct or "officedocument" in ct


def test_related_search(admin):
    r = admin.get(f"{API}/tasks/related-search?type=lead&q=", timeout=30)
    assert r.status_code == 200
    assert "items" in r.json()


def test_productivity_regression(admin):
    r = admin.get(f"{API}/productivity/summary", timeout=30)
    assert r.status_code == 200
    d = r.json()
    assert "todays_tasks" in d
    assert "todays_todos" in d


def test_todo_categories(admin):
    r = admin.get(f"{API}/todo-categories", timeout=30)
    assert r.status_code == 200


# --- Cleanup ----------------------------------------------------------------
def test_cleanup(admin):
    for tid in created_task_ids:
        admin.delete(f"{API}/tasks/{tid}", timeout=30)
