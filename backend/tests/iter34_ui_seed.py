# Iteration 34 UI seed: TEST_ lead + site visit owned by test_tc_a (prints ids)
import os, random, requests
from datetime import datetime, timedelta, timezone
API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
LOC = {"lat": 19.391, "lng": 72.8397, "accuracy": 20, "address": "Test"}
TODAY = (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)).date().isoformat()
s = requests.Session()
assert s.post(f"{API}/auth/login", json={"email": "test_tc_a@propertyhubs.com", "password": "TestPass@2026#", "location": LOC}).status_code == 200
l = s.post(f"{API}/leads", json={"name": "TEST_UI34 Lead", "phone": f"+9198{random.randint(10000000, 99999999)}", "source": "walk_in", "stage": "new"}).json()
pid = s.get(f"{API}/property-search", params={"q": ""}).json()["items"][0]["id"]
r = s.post(f"{API}/follow-ups", json={"lead_id": l["id"], "follow_up_date": TODAY, "stage": "site_visit", "outcome": "answered", "site_visit": {"visit_date": TODAY, "visit_time": "15:00", "property_ids": [pid]}})
print(l["id"], r.json()["site_visit_id"], pid, r.json()["id"])
