# Restore expected voice state: Super Admin ON all 16 modules, test_tc_a ON (followups only), everyone else OFF
import os
import requests

API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
LOC = {"lat": 19.391, "lng": 72.8397, "accuracy": 20, "address": "Test"}
MODULES = ["leads", "customers", "followups", "communications", "properties", "site_visits", "deals", "payments", "attendance",
           "employees", "tasks", "goals", "reports", "documents", "notifications", "admin_settings"]
s = requests.Session()
assert s.post(f"{API}/auth/login", json={"email": "admin@propertyhubs.com", "password": "PhG@2026#Launch!7Q", "location": LOC}).status_code == 200
s.post(f"{API}/voice/permissions/bulk", json={"all": True, "voice_access": False})
items = {u["email"].lower(): u for u in s.get(f"{API}/voice/permissions").json()["items"]}
print(s.put(f"{API}/voice/permissions/{items['admin@propertyhubs.com']['id']}", json={"voice_access": True, "voice_permissions": {m: True for m in MODULES}}).status_code)
print(s.put(f"{API}/voice/permissions/{items['test_tc_a@propertyhubs.com']['id']}", json={"voice_access": True, "voice_permissions": {"followups": True}}).status_code)
on = [(u["email"], [k for k, v in u["voice_permissions"].items() if v]) for u in s.get(f"{API}/voice/permissions").json()["items"] if u["voice_access"]]
print(on)
