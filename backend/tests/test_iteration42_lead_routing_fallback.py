# Iteration 42 (extra): fallback assignee when nobody on duty in pool roles; ack authorization probe
import uuid

import pytest
import requests

from test_iteration42_lead_routing import API, RESTORE, _login, _inquiry, _find_alert, _phone

LEADS: list = []


@pytest.fixture(scope="module")
def admin():
    s = _login("admin@propertyhubs.com", "PhG@2026#Launch!7Q")
    yield s
    s.put(f"{API}/settings/lead-routing", json=RESTORE, timeout=30)
    for lid in LEADS:
        s.delete(f"{API}/leads/{lid}", timeout=30)
        s.delete(f"{API}/leads/trash/{lid}/purge", timeout=30)


@pytest.fixture(scope="module")
def mgr():
    return _login("TEST_mgr_iter16@propertyhubs.com", "TestPass@2026#")


@pytest.fixture(scope="module")
def sales():
    return _login("TEST_sales_tasks@propertyhubs.com", "TestPass@2026#")


def test_fallback_when_nobody_on_duty(admin, mgr):
    r = admin.put(f"{API}/settings/lead-routing", json={"pool_roles": ["reception"], "fallback_assignee_id": mgr.uid}, timeout=30)
    assert r.status_code == 200, r.text
    d = r.json()
    print("on_duty reception:", d["on_duty"], "fallback name:", d["fallback_assignee_name"])
    assert d["fallback_assignee_name"]
    if d["on_duty"]:
        pytest.skip("reception staff on duty")
    name = f"TEST_RR fb {uuid.uuid4().hex[:4]}"
    _inquiry(name, _phone())
    a = _find_alert(admin, name)
    LEADS.append(a["lead_id"])
    assert a["assigned_to"] == mgr.uid and a["assignment_type"] == "fallback", a
    assert _find_alert(mgr, name), "fallback assignee (manager) does not see the alert"
    tl = admin.get(f"{API}/leads/{a['lead_id']}/timeline", timeout=30).json()
    assert any("Fallback" in (t.get("description") or t.get("detail") or str(t)) for t in tl)


def test_ack_by_unrelated_user(admin, sales):
    admin.put(f"{API}/settings/lead-routing", json=RESTORE, timeout=30)
    admin.put(f"{API}/settings/lead-routing", json={"sources": ["meta"]}, timeout=30)
    name = f"TEST_RR unrel {uuid.uuid4().hex[:4]}"
    _inquiry(name, _phone())
    admin.put(f"{API}/settings/lead-routing", json={"sources": ["meta", "website"]}, timeout=30)
    a = _find_alert(admin, name)
    LEADS.append(a["lead_id"])
    assert not a["assigned_to"]
    r = sales.post(f"{API}/lead-alerts/{a['id']}/ack", json={"action": "called"}, timeout=30)
    print("unrelated sales ack on unassigned alert ->", r.status_code)
    rep = admin.get(f"{API}/lead-response-report", params={"date_from": "2026-12-17", "date_to": "2026-12-17"}, timeout=30).json()
    row = next(x for x in rep["leads"] if x["id"] == a["id"])
    print("report row after unrelated ack:", row["status"], row["responded_by"])
