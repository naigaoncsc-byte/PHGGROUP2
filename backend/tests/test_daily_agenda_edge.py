# Daily Agenda edge cases: site-visit RBAC for lead-assigned staff, invalid date values
import os
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")


def _login(email, pw):
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": pw})
    if r.status_code != 200:
        pytest.skip("login failed")
    me = s.get(f"{BASE_URL}/api/auth/me").json()
    s.user = me.get("user", me)
    return s


class TestAgendaEdge:
    def test_site_visit_on_assigned_lead(self):
        admin = _login("admin@propertyhubs.com", "PhG@2026#Launch!7Q")
        sales = _login("TEST_sales_tasks@propertyhubs.com", "TestPass@2026#")
        leads = sales.get(f"{BASE_URL}/api/leads").json()
        leads = leads.get("items", leads) if isinstance(leads, dict) else leads
        mine = [l for l in leads if l.get("assigned_to") == sales.user["id"]]
        if not mine:
            pytest.skip("no lead assigned to sales exec")
        today = admin.get(f"{BASE_URL}/api/daily-agenda").json()["today_ist"]
        r = admin.post(f"{BASE_URL}/api/site-visits", json={"lead_id": mine[0]["id"], "visit_date": today, "visit_time": "23:59", "property_address": "TEST_edge visit"})
        sid = r.json()["id"]
        try:
            ag = sales.get(f"{BASE_URL}/api/daily-agenda").json()
            visible = any(i["id"] == sid for i in ag["today"]["site_visits"])
            act = sales.post(f"{BASE_URL}/api/daily-agenda/site_visit/{sid}/action", json={"action": "remark", "remarks": "TEST_x"})
            print("visible to sales:", visible, "action status:", act.status_code)
            assert not (visible and act.status_code == 403), "Site visit shown to lead owner but actions return 403"
        finally:
            admin.delete(f"{BASE_URL}/api/site-visits/{sid}")

    def test_invalid_date_rejected(self):
        admin = _login("admin@propertyhubs.com", "PhG@2026#Launch!7Q")
        r = admin.post(f"{BASE_URL}/api/tasks", json={"title": "TEST_edge date", "due_date": "2026-11-07"})
        tid = r.json()["id"]
        try:
            a = admin.post(f"{BASE_URL}/api/daily-agenda/task/{tid}/action", json={"action": "reschedule", "date": "2026-13-45", "time": "99:99"})
            print("invalid date status", a.status_code)
            assert a.status_code == 400
        finally:
            admin.delete(f"{BASE_URL}/api/tasks/{tid}")
