# Iteration 36 probe: idempotency key scope across ads + cleanup of UI-created draft
import os, uuid, base64, requests
API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
LOC = {"lat": 19.391, "lng": 72.8397, "accuracy": 20}
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
s = requests.Session()
assert s.post(f"{API}/auth/login", json={"email": "admin@propertyhubs.com", "password": "PhG@2026#Launch!7Q", "location": LOC}).status_code == 200
for d in s.get(f"{API}/ads/drafts").json()["items"]:
    print(d["id"], d["name"], d["status"], d["version"], d["created_at"])
ui = "6afcb36c4dc633fa72b66d16"
key = f"QA_X_{uuid.uuid4().hex}"
r = s.post(f"{API}/ads/drafts/{ui}/publish", json={"confirm": True, "idempotency_key": key})
print("UI draft publish", r.status_code, r.json().get("result", {}).get("mode"))
b = s.post(f"{API}/ads/drafts", json={"property_source": "listing", "property_id": "6ab6ba472b3976ba4b40dd57", "name": "TEST_idem_b"}).json()
u = f"{API}/ads/drafts/{b['id']}"
s.put(u, json={"budget": {"type": "daily", "amount": 200}, "ad_copy": {"languages": {"en": {"headline": "TEST", "primary_text": "TEST body"}}}})
aset = s.post(f"{u}/assets", files={"file": ("q.png", PNG, "image/png")}, data={"asset_type": "photo"}).json()["assets"][-1]
s.put(u, json={"selected_asset_ids": [aset["id"]]})
print("submit", s.post(f"{u}/submit-review", json={}).status_code, "approve", s.post(f"{u}/approve", json={}).status_code)
r = s.post(f"{u}/publish", json={"confirm": True, "idempotency_key": key}).json()
print("draft B with reused key -> idempotent_replay:", r.get("idempotent_replay"), "would_send present:", bool((r.get("result") or {}).get("would_send")))
# cleanup only what this probe/UI test created
print("del B", s.delete(u).status_code, "del UI", s.delete(f"{API}/ads/drafts/{ui}").status_code)
