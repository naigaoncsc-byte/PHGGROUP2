# Helper: seed/cleanup TEST_ agenda data for UI tests. usage: python agenda_ui_seed.py seed|cleanup
import json, os, sys, requests
B = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
F = "/tmp/agenda_ui_ids.json"
s = requests.Session()
s.post(f"{B}/api/auth/login", json={"email": "admin@propertyhubs.com", "password": "PhG@2026#Launch!7Q"}).raise_for_status()
if sys.argv[1] == "seed":
    today = s.get(f"{B}/api/daily-agenda").json()["today_ist"]
    leads = s.get(f"{B}/api/leads").json()
    leads = leads.get("items", leads) if isinstance(leads, dict) else leads
    lead = next(l for l in leads if l.get("phone"))
    ids = {"lead": lead["id"], "phone": lead["phone"], "today": today}
    ids["fu"] = s.post(f"{B}/api/follow-ups", json={"lead_id": lead["id"], "follow_up_date": today, "follow_up_time": "23:59", "next_action": "TEST_UI followup"}).json()["id"]
    ids["task"] = s.post(f"{B}/api/tasks", json={"title": "TEST_UI task today", "due_date": today, "due_time": "23:59"}).json()["id"]
    ids["task2"] = s.post(f"{B}/api/tasks", json={"title": "TEST_UI task today 2", "due_date": today, "due_time": "23:59"}).json()["id"]
    json.dump(ids, open(F, "w"))
    print(ids)
else:
    ids = json.load(open(F))
    for k, p in (("fu", "follow-ups"), ("task", "tasks"), ("task2", "tasks")):
        print(k, s.delete(f"{B}/api/{p}/{ids[k]}").status_code)
