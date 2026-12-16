# Iteration 37 cleanup helper: delete TEST_ company profiles created via UI and restore bill 0001 item description
import os
import requests
BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
s = requests.Session()
s.post(f"{BASE}/auth/login", json={"email": "admin@propertyhubs.com", "password": "PhG@2026#Launch!7Q", "location": {"lat": 19.391, "lng": 72.8397, "accuracy": 20}}, timeout=30).raise_for_status()
j = s.get(f"{BASE}/settings/company-profiles", timeout=30).json()
for p in j["profiles"]:
    if p["company_name"].startswith("TEST_UI"):
        print("delete profile", p["id"], s.delete(f"{BASE}/settings/company-profiles/{p['id']}", timeout=30).status_code)
b = s.get(f"{BASE}/bills/6ab574c7f06bdee9a02c5790", timeout=30).json()
if any("(UI test)" in i["description"] for i in b["items"]):
    from test_iteration37_invoice_edit import _body
    items = [{**i, "description": i["description"].replace(" (UI test)", "")} for i in b["items"]]
    r = s.patch(f"{BASE}/bills/6ab574c7f06bdee9a02c5790", json=_body(b, items=items), timeout=30)
    print("restore bill", r.status_code, r.json()["final_payable"], [i["description"] for i in r.json()["items"]])
