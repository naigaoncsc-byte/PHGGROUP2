"""
Iteration 8 backend tests:
  - GET /api/reports/staff — filters (role, branch, date range), new metrics (site_visits, active_pipeline), branches_available
  - GET /api/reports/staff/export — xlsx binary with proper headers and filename
  - GET /api/calendar/followups — events, by_date, today, total, is_overdue; sales_executive scope; assigned_to filter
  - Regression: /api/reports/summary, /api/leads CRUD (with follow_up_date), /api/auth/login

Runs against REACT_APP_BACKEND_URL from /app/frontend/.env
Super admin: superadmin@propertyhubs.com / Admin@123
"""
import os
import io
import re
import time
import uuid
from datetime import datetime, timezone, timedelta
import pytest
import requests

_FRONT_ENV = "/app/frontend/.env"
BASE_URL = None
with open(_FRONT_ENV, "r") as f:
    for line in f:
        if line.startswith("REACT_APP_BACKEND_URL="):
            BASE_URL = line.split("=", 1)[1].strip()
            break
assert BASE_URL, "REACT_APP_BACKEND_URL not set"
BASE_URL = BASE_URL.rstrip("/")
API = f"{BASE_URL}/api"

SUPER_EMAIL = "superadmin@propertyhubs.com"
SUPER_PASS = "Admin@123"


def _login(email, password):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, f"login {email} failed: {r.status_code} {r.text}"
    return s


@pytest.fixture(scope="module")
def super_session():
    return _login(SUPER_EMAIL, SUPER_PASS)


# ---------------- Auth regression ----------------
class TestAuthRegression:
    def test_login_success(self):
        s = requests.Session()
        r = s.post(f"{API}/auth/login", json={"email": SUPER_EMAIL, "password": SUPER_PASS})
        assert r.status_code == 200
        assert "user" in r.json() or r.json().get("id")

    def test_login_bad_password(self):
        s = requests.Session()
        r = s.post(f"{API}/auth/login", json={"email": SUPER_EMAIL, "password": "wrong"})
        assert r.status_code in (400, 401)


# ---------------- /api/reports/staff ----------------
class TestReportsStaff:
    def test_no_filters_shape(self, super_session):
        r = super_session.get(f"{API}/reports/staff")
        assert r.status_code == 200, r.text
        j = r.json()
        # required top-level fields
        for k in ("generated_at", "roles_available", "branches_available",
                  "totals", "rows", "start_date", "end_date",
                  "role_filter", "branch_filter"):
            assert k in j, f"missing {k} in response"
        assert isinstance(j["branches_available"], list)
        assert isinstance(j["rows"], list)
        # totals required keys
        for k in ("staff", "active_leads", "converted", "overall_conversion", "unassigned_leads"):
            assert k in j["totals"]
        # each row must include new fields
        if j["rows"]:
            row = j["rows"][0]
            for k in ("site_visits", "active_pipeline", "total_leads",
                     "converted", "lost", "hot_leads", "conversion_rate",
                     "followups_upcoming", "stages", "temps"):
                assert k in row, f"row missing {k}"

    def test_filter_role_admin(self, super_session):
        r = super_session.get(f"{API}/reports/staff", params={"role": "admin"})
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["role_filter"] == "admin"
        # every row should be role=admin
        for row in j["rows"]:
            assert row["role"] == "admin"

    def test_filter_branch(self, super_session):
        # First fetch to discover a real branch
        base = super_session.get(f"{API}/reports/staff").json()
        branches = base.get("branches_available") or []
        if not branches:
            pytest.skip("No branches available in dataset")
        target = branches[0]
        r = super_session.get(f"{API}/reports/staff", params={"branch": target})
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["branch_filter"] == target
        for row in j["rows"]:
            assert row["branch"] == target

    def test_filter_date_range_full_2026(self, super_session):
        r = super_session.get(f"{API}/reports/staff",
                              params={"start_date": "2026-01-01", "end_date": "2026-12-31"})
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["start_date"] == "2026-01-01"
        assert j["end_date"] == "2026-12-31"
        # response structure preserved
        assert "rows" in j and "totals" in j

    def test_filter_date_range_narrow_returns_zero_or_less(self, super_session):
        """Compare narrow range vs no-filter: narrow totals should be <= no-filter totals."""
        base = super_session.get(f"{API}/reports/staff").json()
        # A very narrow future range (should have 0 leads for most cases)
        r = super_session.get(f"{API}/reports/staff",
                              params={"start_date": "2099-01-01", "end_date": "2099-01-02"}).json()
        assert r["totals"]["active_leads"] <= base["totals"]["active_leads"]

    def test_forbidden_for_sales_executive(self, super_session):
        # create sales exec + login
        u = uuid.uuid4().hex[:6]
        email = f"test_sales_{u}@propertyhubs.com"
        cr = super_session.post(f"{API}/users", json={
            "email": email, "password": "Test@123",
            "name": f"TEST_Sales_{u}", "role": "sales_executive",
        })
        assert cr.status_code == 200, cr.text
        try:
            s = _login(email, "Test@123")
            r = s.get(f"{API}/reports/staff")
            assert r.status_code == 403
        finally:
            super_session.delete(f"{API}/users/{cr.json()['id']}")


# ---------------- /api/reports/staff/export ----------------
class TestReportsStaffExport:
    def test_export_xlsx_no_filters(self, super_session):
        r = super_session.get(f"{API}/reports/staff/export")
        assert r.status_code == 200, r.text[:400]
        ct = r.headers.get("content-type", "")
        assert "spreadsheetml.sheet" in ct or "openxmlformats" in ct, f"unexpected CT: {ct}"
        cd = r.headers.get("content-disposition", "")
        assert "attachment" in cd
        assert "staff-report-" in cd and ".xlsx" in cd
        # non-empty binary
        assert len(r.content) > 500
        # xlsx magic (PK zip header)
        assert r.content[:2] == b"PK"

    def test_export_xlsx_with_filters(self, super_session):
        params = {"role": "admin", "start_date": "2026-01-01", "end_date": "2026-12-31"}
        r = super_session.get(f"{API}/reports/staff/export", params=params)
        assert r.status_code == 200
        assert r.content[:2] == b"PK"
        assert len(r.content) > 500

    def test_export_forbidden_for_sales_executive(self, super_session):
        u = uuid.uuid4().hex[:6]
        email = f"test_salesx_{u}@propertyhubs.com"
        cr = super_session.post(f"{API}/users", json={
            "email": email, "password": "Test@123",
            "name": f"TEST_SalesX_{u}", "role": "sales_executive",
        })
        assert cr.status_code == 200
        try:
            s = _login(email, "Test@123")
            r = s.get(f"{API}/reports/staff/export")
            assert r.status_code == 403
        finally:
            super_session.delete(f"{API}/users/{cr.json()['id']}")


# ---------------- /api/calendar/followups ----------------
class TestCalendarFollowups:
    @pytest.fixture(scope="class")
    def lead_with_followup(self, super_session):
        """Create a lead with a future follow_up_date to guarantee events."""
        future = (datetime.now(timezone.utc) + timedelta(days=5)).date().isoformat()
        payload = {
            "name": f"TEST_Iter8_CalLead_{uuid.uuid4().hex[:6]}",
            "phone": "9800000123",
            "source": "manual",
            "follow_up_date": future,
            "temperature": "hot",
            "stage": "new",
        }
        r = super_session.post(f"{API}/leads", json=payload)
        assert r.status_code == 200, r.text
        lid = r.json()["id"]
        yield {"id": lid, "date": future, "name": payload["name"]}
        # cleanup
        super_session.delete(f"{API}/leads/{lid}")
        super_session.delete(f"{API}/leads/trash/{lid}/purge")

    def test_shape_and_fields(self, super_session, lead_with_followup):
        # month range that contains the fixture
        today = datetime.now(timezone.utc).date()
        start = today.replace(day=1).isoformat()
        # end = last day approx
        end = (today.replace(day=1) + timedelta(days=60)).isoformat()
        r = super_session.get(f"{API}/calendar/followups", params={"start": start, "end": end})
        assert r.status_code == 200, r.text
        j = r.json()
        for k in ("events", "by_date", "today", "total"):
            assert k in j, f"missing {k}"
        assert isinstance(j["events"], list)
        assert isinstance(j["by_date"], dict)
        # find our seeded event
        ours = [e for e in j["events"] if e["id"] == lead_with_followup["id"]]
        assert ours, "seeded lead not in events"
        ev = ours[0]
        for k in ("id", "date", "name", "stage", "temperature", "is_overdue"):
            assert k in ev
        assert ev["date"] == lead_with_followup["date"]
        assert ev["is_overdue"] is False  # future date
        assert ev["temperature"] == "hot"
        # by_date has date bucket
        assert lead_with_followup["date"] in j["by_date"]

    def test_overdue_flag(self, super_session):
        """Past follow_up_date with active stage should be is_overdue=True."""
        past = (datetime.now(timezone.utc) - timedelta(days=5)).date().isoformat()
        payload = {
            "name": f"TEST_Iter8_Overdue_{uuid.uuid4().hex[:6]}",
            "phone": "9800000124",
            "source": "manual",
            "follow_up_date": past,
            "stage": "new",
        }
        cr = super_session.post(f"{API}/leads", json=payload)
        assert cr.status_code == 200, cr.text
        lid = cr.json()["id"]
        try:
            r = super_session.get(f"{API}/calendar/followups",
                                  params={"start": past, "end": past})
            assert r.status_code == 200
            events = r.json()["events"]
            ours = [e for e in events if e["id"] == lid]
            assert ours and ours[0]["is_overdue"] is True
        finally:
            super_session.delete(f"{API}/leads/{lid}")
            super_session.delete(f"{API}/leads/trash/{lid}/purge")

    def test_sales_executive_only_sees_own_leads(self, super_session):
        """A sales_executive user should only get events for leads assigned to them."""
        # Create sales_executive
        u = uuid.uuid4().hex[:6]
        email = f"test_sales_cal_{u}@propertyhubs.com"
        cr_u = super_session.post(f"{API}/users", json={
            "email": email, "password": "Test@123",
            "name": f"TEST_SalesCal_{u}", "role": "sales_executive",
        })
        assert cr_u.status_code == 200, cr_u.text
        sales_id = cr_u.json()["id"]
        sales_name = cr_u.json()["name"]

        future = (datetime.now(timezone.utc) + timedelta(days=7)).date().isoformat()
        # Lead assigned to this sales exec
        lead_a = super_session.post(f"{API}/leads", json={
            "name": f"TEST_Iter8_Assigned_{u}",
            "phone": "9800000200", "source": "manual",
            "follow_up_date": future,
            "assigned_to": sales_id, "assigned_to_name": sales_name,
        }).json()
        # Lead assigned to someone else (or unassigned)
        lead_b = super_session.post(f"{API}/leads", json={
            "name": f"TEST_Iter8_Other_{u}",
            "phone": "9800000201", "source": "manual",
            "follow_up_date": future,
            "assigned_to": "someone_else",
        }).json()
        try:
            sales_s = _login(email, "Test@123")
            r = sales_s.get(f"{API}/calendar/followups",
                            params={"start": future, "end": future})
            assert r.status_code == 200, r.text
            ids = [e["id"] for e in r.json()["events"]]
            assert lead_a["id"] in ids, "own lead not visible"
            assert lead_b["id"] not in ids, "other's lead leaked to sales_executive"
        finally:
            super_session.delete(f"{API}/leads/{lead_a['id']}")
            super_session.delete(f"{API}/leads/{lead_b['id']}")
            super_session.delete(f"{API}/leads/trash/{lead_a['id']}/purge")
            super_session.delete(f"{API}/leads/trash/{lead_b['id']}/purge")
            super_session.delete(f"{API}/users/{sales_id}")

    def test_assigned_to_filter_for_manager(self, super_session):
        """A manager/admin can filter events by assigned_to."""
        future = (datetime.now(timezone.utc) + timedelta(days=8)).date().isoformat()
        lead_a = super_session.post(f"{API}/leads", json={
            "name": f"TEST_Iter8_FilterA_{uuid.uuid4().hex[:6]}",
            "phone": "9800000300", "source": "manual",
            "follow_up_date": future,
            "assigned_to": "specific_user_xyz",
        }).json()
        lead_b = super_session.post(f"{API}/leads", json={
            "name": f"TEST_Iter8_FilterB_{uuid.uuid4().hex[:6]}",
            "phone": "9800000301", "source": "manual",
            "follow_up_date": future,
            "assigned_to": "another_user_abc",
        }).json()
        try:
            r = super_session.get(f"{API}/calendar/followups",
                                  params={"start": future, "end": future,
                                          "assigned_to": "specific_user_xyz"})
            assert r.status_code == 200
            ids = [e["id"] for e in r.json()["events"]]
            assert lead_a["id"] in ids
            assert lead_b["id"] not in ids
        finally:
            for lid in (lead_a["id"], lead_b["id"]):
                super_session.delete(f"{API}/leads/{lid}")
                super_session.delete(f"{API}/leads/trash/{lid}/purge")


# ---------------- Regression /api/reports/summary + /api/leads ----------------
class TestRegression:
    def test_reports_summary_still_works(self, super_session):
        r = super_session.get(f"{API}/reports/summary")
        assert r.status_code == 200, r.text
        j = r.json()
        # summary should at least return a dict with some totals
        assert isinstance(j, dict)

    def test_leads_crud_with_follow_up_date(self, super_session):
        future = (datetime.now(timezone.utc) + timedelta(days=3)).date().isoformat()
        # CREATE
        payload = {
            "name": f"TEST_Iter8_Reg_{uuid.uuid4().hex[:6]}",
            "phone": "9800000900", "source": "manual",
            "follow_up_date": future, "temperature": "warm", "stage": "new",
        }
        cr = super_session.post(f"{API}/leads", json=payload)
        assert cr.status_code == 200, cr.text
        lead = cr.json()
        lid = lead["id"]
        assert lead["follow_up_date"] == future
        try:
            # LIST includes it
            g = super_session.get(f"{API}/leads")
            assert g.status_code == 200
            assert lid in [x["id"] for x in g.json()]

            # UPDATE follow_up_date (backend requires full LeadIn payload)
            new_date = (datetime.now(timezone.utc) + timedelta(days=10)).date().isoformat()
            up = super_session.put(f"{API}/leads/{lid}",
                                   json={**payload, "follow_up_date": new_date})
            assert up.status_code == 200, up.text
            assert up.json()["follow_up_date"] == new_date

            # Verify persistence via list
            g2 = super_session.get(f"{API}/leads")
            found = next(x for x in g2.json() if x["id"] == lid)
            assert found["follow_up_date"] == new_date
        finally:
            super_session.delete(f"{API}/leads/{lid}")
            super_session.delete(f"{API}/leads/trash/{lid}/purge")
