import os, requests
BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
s = requests.Session()
s.post(f"{BASE}/api/auth/login", json={"email": "admin@propertyhubs.com", "password": "PhG@2026#Launch!7Q", "location": {"lat": 19.391, "lng": 72.8397, "accuracy": 20}})
src = s.get(f"{BASE}/api/legal/quotations/6afadbea5cc3923172cd738d").json()
body = {k: v for k, v in src.items() if k not in ("id", "payment", "advance", "balance", "payment_history")}
body["party_first_name"] = "TEST_BadDue"
q = s.post(f"{BASE}/api/legal/quotations", json=body).json()
qid = q["id"]
try:
    r = s.patch(f"{BASE}/api/legal/quotations/{qid}/payment", json={"payment_due_date": "2026-12-01T10:00"})
    print("patch", r.status_code)
    print("list", s.get(f"{BASE}/api/legal/quotations").status_code)
    print("get", s.get(f"{BASE}/api/legal/quotations/{qid}").status_code)
    r = s.patch(f"{BASE}/api/legal/quotations/{qid}/payment", json={"payment_due_date": "20261201"})
    print("compact date", r.status_code, r.json().get("payment"))
    # total 0 quotation: amounts accepted without cap?
finally:
    print("del", s.delete(f"{BASE}/api/legal/quotations/{qid}?permanent=true").status_code)
print("list after", s.get(f"{BASE}/api/legal/quotations").status_code, [x["party_first_name"] for x in s.get(f"{BASE}/api/legal/quotations").json()])
print("trash", [x.get("party_first_name") for x in s.get(f"{BASE}/api/legal/quotations/trash").json()])
