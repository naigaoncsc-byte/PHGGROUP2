"""Iteration 17 — Productivity Suite (Tasks, Todos, Meetings, Notes) end-to-end backend tests."""
import os
import pytest
import requests

BASE_URL = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") if os.environ.get("REACT_APP_BACKEND_URL") else "https://hub-real-estate.preview.emergentagent.com"
API = f"{BASE_URL}/api"

ADMIN = {"email": "admin@propertyhubs.com", "password": "PhG@2026#Launch!7Q"}
MGR = {"email": "TEST_mgr_iter16@propertyhubs.com", "password": "TestPass@2026#"}


def _login(creds):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json=creds, timeout=15)
    assert r.status_code == 200, f"login failed {r.status_code} {r.text}"
    return s


@pytest.fixture(scope="module")
def admin_sess():
    return _login(ADMIN)


@pytest.fixture(scope="module")
def mgr_sess():
    return _login(MGR)


# ---------- Tasks ----------
class TestTasks:
    def test_task_crud_flow(self, admin_sess):
        payload = {
            "title": "TEST_iter17 task",
            "description": "check task",
            "due_date": "2026-12-31",
            "priority": "high",
            "status": "open",
        }
        r = admin_sess.post(f"{API}/tasks", json=payload)
        assert r.status_code == 200, r.text
        tid = r.json()["id"]

        # list
        r = admin_sess.get(f"{API}/tasks")
        assert r.status_code == 200
        assert any(t["id"] == tid for t in r.json())

        # filter by status=open
        r = admin_sess.get(f"{API}/tasks?status=open")
        assert r.status_code == 200
        assert all(t["status"] == "open" for t in r.json())

        # toggle -> done
        r = admin_sess.patch(f"{API}/tasks/{tid}/toggle")
        assert r.status_code == 200
        assert r.json()["status"] == "done"

        # filter by status=done
        r = admin_sess.get(f"{API}/tasks?status=done")
        assert r.status_code == 200
        assert any(t["id"] == tid for t in r.json())

        # update
        payload["title"] = "TEST_iter17 task updated"
        payload["priority"] = "medium"
        payload["status"] = "done"
        r = admin_sess.put(f"{API}/tasks/{tid}", json=payload)
        assert r.status_code == 200

        # verify updated
        r = admin_sess.get(f"{API}/tasks?status=done")
        assert any(t["id"] == tid and t["title"] == "TEST_iter17 task updated" for t in r.json())

        # delete
        r = admin_sess.delete(f"{API}/tasks/{tid}")
        assert r.status_code == 200
        r = admin_sess.get(f"{API}/tasks")
        assert all(t["id"] != tid for t in r.json())


# ---------- Todos ----------
class TestTodos:
    def test_todo_crud_and_privacy(self, admin_sess, mgr_sess):
        r = admin_sess.post(f"{API}/todos", json={"text": "TEST_iter17 admin todo"})
        assert r.status_code == 200
        admin_todo_id = r.json()["id"]

        r = mgr_sess.post(f"{API}/todos", json={"text": "TEST_iter17 mgr todo"})
        assert r.status_code == 200
        mgr_todo_id = r.json()["id"]

        # Admin does NOT see mgr todo, mgr does NOT see admin todo
        admin_list = admin_sess.get(f"{API}/todos").json()
        mgr_list = mgr_sess.get(f"{API}/todos").json()
        assert any(t["id"] == admin_todo_id for t in admin_list)
        assert all(t["id"] != mgr_todo_id for t in admin_list), "admin leaked mgr todo"
        assert any(t["id"] == mgr_todo_id for t in mgr_list)
        assert all(t["id"] != admin_todo_id for t in mgr_list), "mgr leaked admin todo"

        # toggle
        r = admin_sess.patch(f"{API}/todos/{admin_todo_id}/toggle")
        assert r.status_code == 200 and r.json()["done"] is True

        # admin can NOT toggle mgr's todo
        r = admin_sess.patch(f"{API}/todos/{mgr_todo_id}/toggle")
        assert r.status_code == 404

        # cleanup
        assert admin_sess.delete(f"{API}/todos/{admin_todo_id}").status_code == 200
        assert mgr_sess.delete(f"{API}/todos/{mgr_todo_id}").status_code == 200


# ---------- Meetings ----------
class TestMeetings:
    def test_meeting_crud(self, admin_sess):
        payload = {
            "title": "TEST_iter17 meeting",
            "meeting_date": "2026-12-15",
            "meeting_time": "10:30",
            "duration_min": 45,
            "location": "HQ",
            "online_link": "https://meet.example.com/x",
            "agenda": "Q4 review",
            "notes": "prep slides",
            "status": "scheduled",
        }
        r = admin_sess.post(f"{API}/meetings", json=payload)
        assert r.status_code == 200
        mid = r.json()["id"]

        r = admin_sess.get(f"{API}/meetings?status=scheduled")
        assert r.status_code == 200
        assert any(m["id"] == mid for m in r.json())

        payload["title"] = "TEST_iter17 meeting updated"
        payload["status"] = "completed"
        r = admin_sess.put(f"{API}/meetings/{mid}", json=payload)
        assert r.status_code == 200

        r = admin_sess.get(f"{API}/meetings?status=completed")
        assert any(m["id"] == mid and m["title"] == "TEST_iter17 meeting updated" for m in r.json())

        r = admin_sess.get(f"{API}/meetings?status=cancelled")
        assert all(m["id"] != mid for m in r.json())

        r = admin_sess.delete(f"{API}/meetings/{mid}")
        assert r.status_code == 200


# ---------- Notes ----------
class TestNotes:
    def test_note_crud_and_privacy(self, admin_sess, mgr_sess):
        payload = {
            "title": "TEST_iter17 note",
            "body": "Body of note with keyword ZEBRA17",
            "color": "blue",
            "tags": ["alpha", "beta"],
            "pinned": True,
        }
        r = admin_sess.post(f"{API}/notes", json=payload)
        assert r.status_code == 200
        nid = r.json()["id"]

        # mgr creates its own note
        r = mgr_sess.post(f"{API}/notes", json={"title": "TEST_iter17 mgr note", "body": "mgr body", "color": "yellow"})
        assert r.status_code == 200
        mgr_nid = r.json()["id"]

        # admin GET /notes - should NOT contain mgr's note
        admin_notes = admin_sess.get(f"{API}/notes").json()
        assert any(n["id"] == nid for n in admin_notes)
        assert all(n["id"] != mgr_nid for n in admin_notes), "notes leaked cross-user"

        # search by keyword
        r = admin_sess.get(f"{API}/notes", params={"q": "ZEBRA17"})
        assert r.status_code == 200
        assert any(n["id"] == nid for n in r.json())

        # verify color/tags/pinned stored
        matched = [n for n in admin_notes if n["id"] == nid][0]
        assert matched["color"] == "blue"
        assert set(matched["tags"]) == {"alpha", "beta"}
        assert matched["pinned"] is True

        # update: change color, remove tag, unpin
        upd = {"title": payload["title"], "body": payload["body"], "color": "green", "tags": ["alpha"], "pinned": False}
        r = admin_sess.put(f"{API}/notes/{nid}", json=upd)
        assert r.status_code == 200

        # admin cannot update mgr's note
        r = admin_sess.put(f"{API}/notes/{mgr_nid}", json=upd)
        assert r.status_code == 404

        # cleanup
        assert admin_sess.delete(f"{API}/notes/{nid}").status_code == 200
        assert mgr_sess.delete(f"{API}/notes/{mgr_nid}").status_code == 200


# ---------- Productivity summary & schedules ----------
class TestSummary:
    def test_productivity_summary(self, admin_sess):
        r = admin_sess.get(f"{API}/productivity/summary")
        assert r.status_code == 200
        d = r.json()
        for k in ("todays_leads", "todays_followups", "todays_tasks", "todays_todos"):
            assert k in d and "count" in d[k]

    def test_schedules(self, admin_sess):
        r = admin_sess.get(f"{API}/schedules")
        assert r.status_code == 200
        d = r.json()
        assert "reminders" in d and "meetings" in d
        assert isinstance(d["meetings"], list) and isinstance(d["reminders"], list)
