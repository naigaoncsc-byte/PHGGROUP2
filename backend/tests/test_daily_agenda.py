# Daily Agenda popup (GET /api/daily-agenda + quick actions) regression tests
import os
from datetime import date, timedelta
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
ADMIN = ("admin@propertyhubs.com", "PhG@2026#Launch!7Q")
SALES = ("TEST_sales_tasks@propertyhubs.com", "TestPass@2026#")

CREATED = {"tasks": [], "follow-ups": [], "site-visits": []}


def _login(email, pw):
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": pw})
    if r.status_code != 200:
        pytest.skip(f"login failed {email}: {r.status_code} {r.text[:200]}")
    me = s.get(f"{BASE_URL}/api/auth/me").json()
    s.user = me.get("user", me) if isinstance(me, dict) else me
    return s


@pytest.fixture(scope="module")
def admin():
    return _login(*ADMIN)


@pytest.fixture(scope="module")
def sales():
    return _login(*SALES)


@pytest.fixture(scope="module")
def ctx(admin):
    ag = admin.get(f"{BASE_URL}/api/daily-agenda").json()
    today, tomorrow = ag["today_ist"], ag["tomorrow_ist"]
    yesterday = (date.fromisoformat(today) - timedelta(days=1)).isoformat()
    leads = admin.get(f"{BASE_URL}/api/leads").json()
    leads = leads.get("items", leads) if isinstance(leads, dict) else leads
    lead = next((l for l in leads if l.get("phone")), leads[0])
    c = {"today": today, "tomorrow": tomorrow, "yesterday": yesterday, "lead": lead}

    def mk(path, body):
        r = admin.post(f"{BASE_URL}/api/{path}", json=body)
        assert r.status_code in (200, 201), f"{path} {r.status_code} {r.text[:300]}"
        i = r.json()["id"]
        CREATED[path].append(i)
        return i
    c["task_today"] = mk("tasks", {"title": "TEST_agenda task today", "due_date": today, "due_time": "23:59", "priority": "high"})
    c["task_tom"] = mk("tasks", {"title": "TEST_agenda task tomorrow", "due_date": tomorrow, "due_time": "10:00"})
    c["task_yday"] = mk("tasks", {"title": "TEST_agenda task yesterday", "due_date": yesterday, "due_time": "10:00"})
    c["fu_today"] = mk("follow-ups", {"lead_id": lead["id"], "follow_up_date": today, "follow_up_time": "23:59", "next_action": "TEST_agenda fu today"})
    c["fu_tom"] = mk("follow-ups", {"lead_id": lead["id"], "follow_up_date": tomorrow, "follow_up_time": "11:00", "next_action": "TEST_agenda fu tom"})
    c["sv_today"] = mk("site-visits", {"lead_id": lead["id"], "visit_date": today, "visit_time": "23:59", "property_address": "TEST_agenda Plot 42 Hyderabad"})
    yield c
    for path, ids in CREATED.items():
        for i in ids:
            admin.delete(f"{BASE_URL}/api/{path}/{i}")


def _agenda(s, **params):
    r = s.get(f"{BASE_URL}/api/daily-agenda", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def _find(ag, item_id):
    out = []
    for tab in ("today", "tomorrow"):
        for sec, items in ag[tab].items():
            for i in items:
                if i["id"] == item_id:
                    out.append((tab, sec, i))
    return out


class TestAgendaShape:
    def test_shape_and_ist(self, admin):
        from datetime import datetime, timezone
        ag = _agenda(admin)
        assert set(ag["today"]) == {"tasks", "follow_ups", "site_visits", "pending", "overdue"}
        assert set(ag["tomorrow"]) == {"tasks", "follow_ups", "site_visits"}
        for k in ("today", "tomorrow", "total", "today_open", "today_completed", "overdue", "pending"):
            assert isinstance(ag["counts"][k], int)
        assert ag["is_admin"] is True and isinstance(ag["staff"], list) and len(ag["staff"]) > 0
        ist = (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)).date()
        print("server today_ist", ag["today_ist"], "real IST", ist)
        assert ag["tomorrow_ist"] == (date.fromisoformat(ag["today_ist"]) + timedelta(days=1)).isoformat()


class TestAgendaSections:
    def test_sections(self, admin, ctx):
        ag = _agenda(admin)
        assert [x[1] for x in _find(ag, ctx["task_today"])] == ["tasks"]
        assert [(x[0], x[1]) for x in _find(ag, ctx["task_tom"])] == [("tomorrow", "tasks")]
        assert [(x[0], x[1]) for x in _find(ag, ctx["fu_today"])] == [("today", "follow_ups")]
        assert [(x[0], x[1]) for x in _find(ag, ctx["fu_tom"])] == [("tomorrow", "follow_ups")]
        assert [(x[0], x[1]) for x in _find(ag, ctx["sv_today"])] == [("today", "site_visits")]
        yd = _find(ag, ctx["task_yday"])
        assert [(x[0], x[1]) for x in yd] == [("today", "overdue")]
        assert yd[0][2]["bucket"] == "overdue"

    def test_counts_and_dedupe(self, admin, ctx):
        ag = _agenda(admin)
        keys = [i["key"] for tab in ("today", "tomorrow") for s in ag[tab].values() for i in s]
        today_keys = {i["key"] for s in ag["today"].values() for i in s}
        tom_keys = {i["key"] for s in ag["tomorrow"].values() for i in s}
        assert len(keys) == len(set(keys)), "duplicate keys across sections"
        assert ag["counts"]["today"] == len(today_keys)
        assert ag["counts"]["tomorrow"] == len(tom_keys)
        assert ag["counts"]["overdue"] == len(ag["today"]["overdue"])

    def test_customer_meta(self, admin, ctx):
        ag = _agenda(admin)
        fu = _find(ag, ctx["fu_today"])[0][2]
        assert fu["customer_name"] == ctx["lead"]["name"]
        assert fu["phone"] == ctx["lead"].get("phone", "")
        sv = _find(ag, ctx["sv_today"])[0][2]
        assert sv["property"] == "TEST_agenda Plot 42 Hyderabad"
        assert sv["customer_name"] == ctx["lead"]["name"]


class TestAgendaActions:
    def _act(self, s, kind, i, **body):
        return s.post(f"{BASE_URL}/api/daily-agenda/{kind}/{i}/action", json=body)

    def test_remark_and_visible(self, admin, ctx):
        r = self._act(admin, "task", ctx["task_today"], action="remark", remarks="TEST_remark hello")
        assert r.status_code == 200
        it = _find(_agenda(admin), ctx["task_today"])[0][2]
        assert it["remarks"] == "TEST_remark hello"

    def test_validation(self, admin, ctx):
        assert self._act(admin, "task", ctx["task_today"], action="reschedule").status_code == 400
        assert self._act(admin, "task", ctx["task_today"], action="remark", remarks="  ").status_code == 400
        assert self._act(admin, "task", "000000000000000000000000", action="complete").status_code == 404
        assert self._act(admin, "task", "badid", action="complete").status_code == 404

    def test_reschedule_all(self, admin, ctx):
        t = ctx["tomorrow"]
        assert self._act(admin, "task", ctx["task_yday"], action="reschedule", date=t, time="09:15").status_code == 200
        d = admin.get(f"{BASE_URL}/api/tasks/{ctx['task_yday']}").json()
        d = d.get("task", d)
        assert d["due_date"] == t and d["due_time"] == "09:15"
        assert self._act(admin, "follow_up", ctx["fu_tom"], action="reschedule", date=ctx["today"], time="23:58").status_code == 200
        f = admin.get(f"{BASE_URL}/api/follow-ups/{ctx['fu_tom']}").json()
        f = f.get("follow_up", f)
        assert f["follow_up_date"] == ctx["today"] and f["follow_up_time"] == "23:58"
        lead = admin.get(f"{BASE_URL}/api/leads/{ctx['lead']['id']}/detail").json()
        lead = lead.get("lead", lead)
        assert lead.get("follow_up_date") == ctx["today"]
        assert self._act(admin, "site_visit", ctx["sv_today"], action="reschedule", date=t, time="12:00").status_code == 200
        svs = admin.get(f"{BASE_URL}/api/site-visits", params={"lead_id": ctx["lead"]["id"]}).json()
        sv = next(s for s in svs if s["id"] == ctx["sv_today"])
        assert sv["visit_date"] == t and sv["visit_time"] == "12:00"
        ag = _agenda(admin)
        assert [(x[0], x[1]) for x in _find(ag, ctx["task_yday"])] == [("tomorrow", "tasks")]
        assert [(x[0], x[1]) for x in _find(ag, ctx["sv_today"])] == [("tomorrow", "site_visits")]

    def test_complete_all(self, admin, ctx):
        for kind, key in (("task", "task_today"), ("follow_up", "fu_today"), ("site_visit", "sv_today")):
            assert self._act(admin, kind, ctx[key], action="complete").status_code == 200
        t = admin.get(f"{BASE_URL}/api/tasks/{ctx['task_today']}").json()
        assert t.get("task", t)["status"] == "completed"
        f = admin.get(f"{BASE_URL}/api/follow-ups/{ctx['fu_today']}").json()
        assert f.get("follow_up", f)["status"] == "completed"
        svs = admin.get(f"{BASE_URL}/api/site-visits", params={"lead_id": ctx["lead"]["id"]}).json()
        assert next(s for s in svs if s["id"] == ctx["sv_today"])["status"] == "completed"
        it = _find(_agenda(admin), ctx["task_today"])[0][2]
        assert it["bucket"] == "completed"


class TestAgendaRBAC:
    def test_sales_scope(self, admin, sales, ctx):
        sid = sales.user["id"]
        ag = _agenda(sales)
        assert ag["is_admin"] is False and ag["staff"] == []
        for tab in ("today", "tomorrow"):
            for sec, items in ag[tab].items():
                for i in items:
                    if i["kind"] in ("task", "follow_up"):
                        assert i["assigned_to"] == sid, (sec, i)
        # admin-owned task not visible
        assert _find(ag, ctx["task_tom"]) == []
        # forbidden action on someone else's task
        r = sales.post(f"{BASE_URL}/api/daily-agenda/task/{ctx['task_tom']}/action", json={"action": "complete"})
        assert r.status_code == 403
        # sales exec cannot widen scope with staff_id
        ag2 = _agenda(sales, staff_id=admin.user["id"])
        assert ag2["staff_id"] == sid

    def test_admin_staff_filter(self, admin, sales, ctx):
        sid = sales.user["id"]
        r = sales.post(f"{BASE_URL}/api/tasks", json={"title": "TEST_agenda sales own", "due_date": ctx["today"], "due_time": "23:59"})
        assert r.status_code in (200, 201), r.text
        tid = r.json()["id"]
        CREATED["tasks"].append(tid)
        own = _agenda(sales)
        assert _find(own, tid), "sales exec own task missing"
        ag = _agenda(admin, staff_id=sid)
        assert ag["staff_id"] == sid
        assert _find(ag, tid)
        for tab in ("today", "tomorrow"):
            for items in ag[tab].values():
                for i in items:
                    if i["kind"] in ("task", "follow_up"):
                        assert i["assigned_to"] == sid
        assert _find(ag, ctx["task_tom"]) == []
