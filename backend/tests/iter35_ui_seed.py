# Iteration 35 UI seed: creates a TEST_ lead for tc_a (prints id). Purge: python3 iter35_ui_seed.py purge <id>
import os, random, sys
import requests
API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
LOC = {"lat": 19.391, "lng": 72.8397, "accuracy": 20, "address": "Test"}
if len(sys.argv) > 2 and sys.argv[1] == "purge":
    s = requests.Session(); s.post(f"{API}/auth/login", json={"email": "admin@propertyhubs.com", "password": "PhG@2026#Launch!7Q", "location": LOC})
    print(s.delete(f"{API}/leads/{sys.argv[2]}").status_code)
else:
    s = requests.Session(); s.post(f"{API}/auth/login", json={"email": "test_tc_a@propertyhubs.com", "password": "TestPass@2026#", "location": LOC})
    r = s.post(f"{API}/leads", json={"name": "TEST_AI UI Lead", "phone": "9" + "".join(random.choice("0123456789") for _ in range(9)), "source": "manual", "interest": "2BHK"})
    print(r.json()["id"])
