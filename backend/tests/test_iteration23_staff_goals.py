"""Iteration 23 — Staff Goals module regression tests.

Covers /api/goals/{meta,,,dashboard,records,monthly} incl. RBAC (super_admin vs sales_executive),
validation, actuals accounting (calls / follow_ups / site_visits / bookings), history[] tracking.
"""
import os
import random
import requests
import pytest

def _read_frontend_env():
    try:
        with open("/app/frontend/.env") as f:
            for line in f:
                if line.startswith("REACT_APP_BACKEND_URL="):
                    return line.split("=", 1)[1].strip()
    except Exception:
        return None
    return None


BASE = (os.environ.get("REACT_APP_BACKEND_URL") or _read_frontend_env()).rstrip("/")
ADMIN = ("admin@propertyhubs.com", "PhG@2026#Launch!7Q")
SALES = ("TEST_sales_tasks@propertyhubs.com", "TestPass@2026#")


def _login(email, password):
    s = requests.Session()
    r = s.post(f"{BASE}/api/auth/login", json={"email": email, "password": password}, timeout=20)
    assert r.status_code == 200, f"login failed {email}: {r.status_code} {r.text}"
    return s, r.json().get("user") or {}


@pytest.fixture(scope="module")
def admin_ctx():
    s, u = _login(*ADMIN)
    return s, u


@pytest.fixture(scope="module")
def sales_ctx():
    s, u = _login(*SALES)
    return s, u


@pytest.fixture(scope="module")
def meta(admin_ctx):
    s, _ = admin_ctx
    r = s.get(f"{BASE}/api/goals/meta", timeout=15)
    assert r.status_code == 200
    return r.json()


# ---------- Meta / RBAC ----------
class TestMeta:
    def test_admin_meta(self, meta):
        assert meta["is_admin"] is True
        assert len(meta["staff"]) >= 2
        assert set(meta["periods"]) == {"daily", "weekly", "monthly", "yearly"}
        assert {m["key"] for m in meta["metrics"]} == {"calls", "follow_ups", "site_visits", "bookings"}
        assert meta["today_ist"]

    def test_sales_meta_self_only(self, sales_ctx):
        s, u = sales_ctx
        r = s.get(f"{BASE}/api/goals/meta", timeout=15)
        assert r.status_code == 200
        j = r.json()
        assert j["is_admin"] is False
        assert len(j["staff"]) == 1
        assert j["staff"][0]["id"] == j["me"]["id"]


# ---------- Goals CRUD / validation / history ----------
class TestGoalsCRUD:
    _created = []

    def test_list_admin(self, admin_ctx):
        s, _ = admin_ctx
        r = s.get(f"{BASE}/api/goals", timeout=15)
        assert r.status_code == 200
        assert "items" in r.json()

    def test_create_multi_staff(self, admin_ctx, meta):
        s, u = admin_ctx
        staff_ids = [meta["me"]["id"]] + [x["id"] for x in meta["staff"] if x["id"] != meta["me"]["id"]][:1]
        assert len(staff_ids) >= 2
        payload = {
            "staff_ids": staff_ids,
            "period": "weekly",
            "targets": {"calls": 40, "follow_ups": 20, "site_visits": 4, "bookings": 2},
            "start_date": meta["today_ist"],
            "end_date": "",
            "note": "TEST_iter23 weekly push",
        }
        r = s.post(f"{BASE}/api/goals", json=payload, timeout=20)
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["ok"] is True and len(j["items"]) == len(staff_ids)
        for g in j["items"]:
            assert g["targets"] == payload["targets"]
            assert len(g["history"]) == 1 and g["history"][0]["action"] == "created"
            TestGoalsCRUD._created.append(g["id"])

    def test_create_empty_staff_400(self, admin_ctx, meta):
        s, _ = admin_ctx
        r = s.post(f"{BASE}/api/goals", json={
            "staff_ids": [], "period": "daily", "targets": {"calls": 1},
            "start_date": meta["today_ist"],
        }, timeout=15)
        assert r.status_code == 400

    def test_create_end_before_start_400(self, admin_ctx, meta):
        s, _ = admin_ctx
        r = s.post(f"{BASE}/api/goals", json={
            "staff_ids": [meta["me"]["id"]], "period": "daily", "targets": {"calls": 1},
            "start_date": "2026-02-10", "end_date": "2026-02-01",
        }, timeout=15)
        assert r.status_code == 400

    def test_sales_cannot_create_for_other(self, sales_ctx, meta):
        s, u = sales_ctx
        # try to set goal for super admin
        other = meta["me"]["id"]
        r = s.post(f"{BASE}/api/goals", json={
            "staff_ids": [other], "period": "daily", "targets": {"calls": 5},
            "start_date": meta["today_ist"],
        }, timeout=15)
        assert r.status_code == 403

    def test_sales_can_create_self(self, sales_ctx):
        s, _ = sales_ctx
        me = s.get(f"{BASE}/api/goals/meta").json()["me"]["id"]
        r = s.post(f"{BASE}/api/goals", json={
            "staff_ids": [me], "period": "daily", "targets": {"calls": 3, "follow_ups": 2, "site_visits": 1, "bookings": 0},
            "start_date": s.get(f"{BASE}/api/goals/meta").json()["today_ist"],
            "note": "TEST_iter23 self",
        }, timeout=15)
        assert r.status_code == 200, r.text
        TestGoalsCRUD._created.append(r.json()["items"][0]["id"])

    def test_edit_appends_history(self, admin_ctx, meta):
        assert TestGoalsCRUD._created, "no goal created earlier"
        gid = TestGoalsCRUD._created[0]
        s, _ = admin_ctx
        new_targets = {"calls": 50, "follow_ups": 25, "site_visits": 5, "bookings": 3}
        r = s.put(f"{BASE}/api/goals/{gid}", json={
            "staff_ids": [meta["me"]["id"]],  # ignored for update but required by schema
            "period": "weekly",
            "targets": new_targets,
            "start_date": meta["today_ist"],
            "end_date": "",
            "note": "TEST_iter23 weekly push (edited)",
        }, timeout=15)
        assert r.status_code == 200, r.text
        g = r.json()
        assert g["targets"] == new_targets
        assert any(h["action"] == "edited" for h in g["history"])
        edited = [h for h in g["history"] if h["action"] == "edited"][-1]
        assert "previous_targets" in edited

    def test_sales_cannot_delete_others(self, sales_ctx):
        gid = TestGoalsCRUD._created[0]  # created by admin
        s, _ = sales_ctx
        r = s.delete(f"{BASE}/api/goals/{gid}", timeout=15)
        assert r.status_code == 403

    def test_admin_delete_created(self, admin_ctx):
        s, _ = admin_ctx
        # delete all except the first (leave the edited/history one for dashboard)
        for gid in TestGoalsCRUD._created[1:]:
            r = s.delete(f"{BASE}/api/goals/{gid}", timeout=15)
            assert r.status_code == 200
        TestGoalsCRUD._created = TestGoalsCRUD._created[:1]


# ---------- Actuals wiring (calls / follow_ups / site_visits / bookings) ----------
class TestActuals:
    lead_id = None
    fu_id = None
    sv_id = None

    def _dashboard_daily_row(self, s, metric):
        r = s.get(f"{BASE}/api/goals/dashboard", timeout=20)
        assert r.status_code == 200, r.text
        j = r.json()
        rows = j["periods"]["daily"]["rows"]
        return next(x for x in rows if x["metric"] == metric)

    def test_00_baseline_and_seed_lead(self, admin_ctx, meta):
        s, u = admin_ctx
        # baseline achieved counts for the day BEFORE we create anything
        before = {m: self._dashboard_daily_row(s, m)["achieved"] for m in ["calls", "follow_ups", "site_visits", "bookings"]}
        TestActuals._before = before

        # create daily goal for super_admin (target 5 each) — to check "target 5 achieved 1 → 4 below target"
        # but a daily goal (100/50/10/5) is said to already exist. We'll add another; latest start wins
        s.post(f"{BASE}/api/goals", json={
            "staff_ids": [meta["me"]["id"]], "period": "daily",
            "targets": {"calls": 5, "follow_ups": 5, "site_visits": 5, "bookings": 5},
            "start_date": meta["today_ist"], "note": "TEST_iter23 daily",
        }, timeout=15)

        # Seed a lead
        suffix = random.randint(100000, 999999)
        r = s.post(f"{BASE}/api/leads", json={
            "name": f"TEST_iter23 Lead {suffix}",
            "phone": f"98{suffix:08d}"[:10],
            "source": "manual",
            "interest": "TEST",
            "assigned_to": meta["me"]["id"],
            "assigned_to_name": meta["me"]["name"],
        }, timeout=15)
        assert r.status_code == 200, r.text
        TestActuals.lead_id = r.json()["id"]

    def test_01_call_log(self, admin_ctx, meta):
        s, _ = admin_ctx
        r = s.post(f"{BASE}/api/call-logs", json={
            "entity_type": "lead", "entity_id": TestActuals.lead_id,
            "call_date": meta["today_ist"],
            "notes": "TEST_iter23 call", "outcome": "interested",
        }, timeout=15)
        assert r.status_code in (200, 201), r.text
        row = self._dashboard_daily_row(s, "calls")
        assert row["achieved"] == TestActuals._before["calls"] + 1, row

    def test_02_follow_up_completed(self, admin_ctx, meta):
        s, u = admin_ctx
        r = s.post(f"{BASE}/api/follow-ups", json={
            "lead_id": TestActuals.lead_id,
            "assigned_to": meta["me"]["id"], "assigned_to_name": meta["me"]["name"],
            "follow_up_date": meta["today_ist"],
            "conversation": "TEST_iter23 fu",
        }, timeout=15)
        assert r.status_code in (200, 201), r.text
        TestActuals.fu_id = r.json()["id"]
        rc = s.patch(f"{BASE}/api/follow-ups/{TestActuals.fu_id}/complete", timeout=15)
        assert rc.status_code == 200, rc.text
        row = self._dashboard_daily_row(s, "follow_ups")
        assert row["achieved"] >= TestActuals._before["follow_ups"] + 1

    def test_03_site_visit_completed(self, admin_ctx, meta):
        s, _ = admin_ctx
        r = s.post(f"{BASE}/api/site-visits", json={
            "lead_id": TestActuals.lead_id,
            "visit_date": meta["today_ist"],
            "property_address": "TEST_iter23 addr",
        }, timeout=15)
        assert r.status_code in (200, 201), r.text
        TestActuals.sv_id = r.json().get("id") or r.json().get("_id")
        # site-visit id may come as string via doc_to_out; get it via GET
        if not TestActuals.sv_id:
            lst = s.get(f"{BASE}/api/site-visits?lead_id={TestActuals.lead_id}").json()
            TestActuals.sv_id = lst[0]["id"] if isinstance(lst, list) else lst.get("items", [{}])[0].get("id")
        rc = s.patch(f"{BASE}/api/site-visits/{TestActuals.sv_id}/complete", timeout=15)
        assert rc.status_code == 200, rc.text
        row = self._dashboard_daily_row(s, "site_visits")
        assert row["achieved"] >= TestActuals._before["site_visits"] + 1

    def test_04_booking_via_advance(self, admin_ctx):
        s, _ = admin_ctx
        # advance forward-only through stages until booking
        for stage in ["contacted", "follow_up", "site_visit", "booking"]:
            r = s.post(f"{BASE}/api/leads/{TestActuals.lead_id}/advance-journey", json={"to": stage}, timeout=15)
            # some stages may 400 if already past, ignore
            if r.status_code not in (200, 400):
                assert False, f"advance to {stage} → {r.status_code} {r.text}"
        row = self._dashboard_daily_row(s, "bookings")
        assert row["achieved"] >= TestActuals._before["bookings"] + 1

    def test_05_booking_counted_once(self, admin_ctx):
        s, _ = admin_ctx
        row_before = self._dashboard_daily_row(s, "bookings")
        # advance to next stage and back not allowed (forward-only); advance further
        r = s.post(f"{BASE}/api/leads/{TestActuals.lead_id}/advance-journey", json={"to": "sale_agreement"}, timeout=15)
        assert r.status_code == 200, r.text
        row_after = self._dashboard_daily_row(s, "bookings")
        assert row_after["achieved"] == row_before["achieved"], "booking must be counted only once per lead"

    def test_06_records_endpoint(self, admin_ctx, meta):
        s, _ = admin_ctx
        today = meta["today_ist"]
        r = s.get(f"{BASE}/api/goals/records", params={"metric": "follow_ups", "start": today, "end": today}, timeout=15)
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["metric"] == "follow_ups" and "rule" in j and j["rule"]
        assert j["count"] == len(j["items"])
        # dashboard achieved must equal records count
        dash = self._dashboard_daily_row(s, "follow_ups")
        assert dash["achieved"] == j["count"]
        for it in j["items"]:
            assert {"id", "when", "title", "link"}.issubset(it.keys())

    def test_07_records_rbac(self, sales_ctx, meta):
        s, _ = sales_ctx
        today = meta["today_ist"]
        # requesting another staff_id: server falls back to self (no 403) OR returns 403; both acceptable per spec
        r = s.get(f"{BASE}/api/goals/records", params={"metric": "calls", "start": today, "end": today,
                                                       "staff_id": meta["me"]["id"]}, timeout=15)
        assert r.status_code in (200, 403)

    def test_08_row_status_label_math(self, admin_ctx):
        s, _ = admin_ctx
        row = self._dashboard_daily_row(s, "bookings")
        # We created 1 booking; target for the latest daily goal is 5 → 4 below (unless there was a prior booking today)
        if row["target"] > 0:
            diff = row["achieved"] - row["target"]
            if diff < 0:
                assert row["status_label"] == f"{-diff} below target"
                assert row["remaining"] == -diff
            elif diff > 0:
                assert row["status_label"] == f"{diff} above target"
                assert row["above"] == diff
            else:
                assert row["status_label"] == "on target"
            if row["target"]:
                assert row["pct"] == round(row["achieved"] * 100 / row["target"], 1)


# ---------- Monthly ----------
class TestMonthly:
    def test_current_in_progress(self, admin_ctx, meta):
        s, _ = admin_ctx
        m = meta["today_ist"][:7]
        r = s.get(f"{BASE}/api/goals/monthly", params={"month": m, "staff_id": "all"}, timeout=20)
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["month"] == m and j["in_progress"] is True and j["days_elapsed"] >= 1
        assert isinstance(j["rows"], list) and len(j["rows"]) >= 1
        # summary equals sum of rows
        for k in ["calls", "follow_ups", "site_visits", "bookings"]:
            assert j["summary"][k]["actual"] == sum(r["metrics"][k]["actual"] for r in j["rows"])
            assert j["summary"][k]["target"] == sum(r["metrics"][k]["target"] for r in j["rows"])

    def test_past_month_not_in_progress(self, admin_ctx):
        s, _ = admin_ctx
        r = s.get(f"{BASE}/api/goals/monthly", params={"month": "2024-01"}, timeout=20)
        assert r.status_code == 200
        j = r.json()
        assert j["in_progress"] is False and j["days_elapsed"] is None

    def test_sales_sees_only_self(self, sales_ctx, meta):
        s, _ = sales_ctx
        r = s.get(f"{BASE}/api/goals/monthly", params={"month": meta["today_ist"][:7], "staff_id": "all"}, timeout=20)
        assert r.status_code == 200
        j = r.json()
        assert len(j["rows"]) == 1


# ---------- Cleanup ----------
def test_zz_cleanup(admin_ctx):
    s, _ = admin_ctx
    # delete created lead
    if TestActuals.lead_id:
        s.delete(f"{BASE}/api/leads/{TestActuals.lead_id}")
    # delete remaining TEST_ goals (this run + prior TEST_)
    r = s.get(f"{BASE}/api/goals", timeout=15).json()
    for g in r.get("items", []):
        if "TEST_iter23" in (g.get("note") or ""):
            s.delete(f"{BASE}/api/goals/{g['id']}")
