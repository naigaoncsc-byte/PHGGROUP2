import os, sys, requests

API = os.environ.get("API_URL", open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0]) + "/api"
PW = "TestPass@2026#"


def login(email, pw):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": pw, "location": {"lat": 19.391, "lng": 72.8397, "accuracy": 20, "address": "Test GPS"}})
    assert r.status_code == 200, (email, r.text)
    return s, r.json()


def ensure_user(adm, email, name, role, reports_to="", team_id=""):
    users = adm.get(f"{API}/users").json()
    u = next((x for x in users if x["email"] == email), None)
    body = {"name": name, "role": role, "reports_to": reports_to, "team_id": team_id}
    if u:
        r = adm.put(f"{API}/users/{u['id']}", json={**body, "password": PW, "active": True})
    else:
        r = adm.post(f"{API}/users", json={**body, "email": email, "password": PW, "phone": "9876543210"})
    assert r.status_code == 200, r.text
    return r.json()


adm, _ = login("admin@propertyhubs.com", "PhG@2026#Launch!7Q")
teams = {t["name"]: t for t in adm.get(f"{API}/teams").json()}
for tn in ("TEST Team A", "TEST Team B"):
    if tn not in teams:
        teams[tn] = adm.post(f"{API}/teams", json={"name": tn}).json()
sm = ensure_user(adm, "test_sm@propertyhubs.com", "TEST Senior Mgr", "senior_manager")
mA = ensure_user(adm, "test_mgr_a@propertyhubs.com", "TEST Manager A", "manager", sm["id"], teams["TEST Team A"]["id"])
mB = ensure_user(adm, "test_mgr_b@propertyhubs.com", "TEST Manager B", "manager", sm["id"], teams["TEST Team B"]["id"])
tA = ensure_user(adm, "test_tc_a@propertyhubs.com", "TEST Telecaller A", "telecaller", mA["id"], teams["TEST Team A"]["id"])
tB = ensure_user(adm, "test_tc_b@propertyhubs.com", "TEST Telecaller B", "telecaller", mA["id"], teams["TEST Team A"]["id"])
tC = ensure_user(adm, "test_tc_c@propertyhubs.com", "TEST Telecaller C", "telecaller", mB["id"], teams["TEST Team B"]["id"])
adm.put(f"{API}/teams/{teams['TEST Team A']['id']}", json={"name": "TEST Team A", "manager_id": mA["id"]})
adm.put(f"{API}/teams/{teams['TEST Team B']['id']}", json={"name": "TEST Team B", "manager_id": mB["id"]})
print("hierarchy ready; employee_id A:", tA.get("employee_id"))

sA, _ = login(mA["email"], PW); sB, _ = login(mB["email"], PW); sSM, _ = login(sm["email"], PW)
sTA, _ = login(tA["email"], PW); sTB, _ = login(tB["email"], PW); sTC, _ = login(tC["email"], PW)

# Scenario 1: Manager A assigns lead to Telecaller A
r = sA.post(f"{API}/leads?force=1", json={"name": "TEST S1 Lead", "phone": "9811100001", "assigned_to": tA["id"]})
assert r.status_code == 200, r.text
L1 = r.json(); assert L1["assignment_type"] == "manager_assigned" and L1["assigned_by"] == mA["id"] and L1["reporting_manager_id"] == mA["id"], L1
def can(s, lid): return s.get(f"{API}/leads/{lid}/detail").status_code
def lst(s): return {l["id"] for l in s.get(f"{API}/leads").json()}
assert can(sTA, L1["id"]) == 200 and L1["id"] in lst(sTA)
assert can(sA, L1["id"]) == 200 and can(sSM, L1["id"]) == 200 and can(adm, L1["id"]) == 200
assert can(sB, L1["id"]) == 403 and L1["id"] not in lst(sB), "Manager B must not see Manager A's lead"
assert can(sTB, L1["id"]) == 403 and can(sTC, L1["id"]) == 403
print("S1/S2 OK")

# Scenario 3: Telecaller A self lead
r = sTA.post(f"{API}/leads?force=1", json={"name": "TEST S3 Self Lead", "phone": "9811100002"})
assert r.status_code == 200, r.text
L3 = r.json(); assert L3["assignment_type"] == "self" and L3["assigned_to"] == tA["id"] and L3["reporting_manager_id"] == mA["id"] and L3["team_id"] == teams["TEST Team A"]["id"], L3
assert can(sA, L3["id"]) == 200 and can(sSM, L3["id"]) == 200 and can(adm, L3["id"]) == 200
assert can(sTB, L3["id"]) == 403 and can(sB, L3["id"]) == 403 and can(sTC, L3["id"]) == 403
# timeline / follow-ups / site visits protected too
assert sTB.get(f"{API}/leads/{L3['id']}/timeline").status_code == 403
assert sB.get(f"{API}/leads/{L3['id']}/journey").status_code == 403
assert sTB.post(f"{API}/follow-ups", json={"lead_id": L3["id"], "follow_up_date": "2026-12-01"}).status_code == 403
assert sTB.post(f"{API}/site-visits", json={"lead_id": L3["id"], "visit_date": "2026-12-01", "property_address": "x"}).status_code == 403
assert sTB.put(f"{API}/leads/{L3['id']}", json={"name": "hack", "phone": "9811100002"}).status_code == 403
print("S3/S4 OK")

# Telecaller cannot assign to others
r = sTA.post(f"{API}/leads?force=1", json={"name": "TEST bad", "phone": "9811100003", "assigned_to": tB["id"]})
assert r.status_code == 403, r.text
# Manager A cannot assign to Team B member
r = sA.post(f"{API}/leads?force=1", json={"name": "TEST bad2", "phone": "9811100004", "assigned_to": tC["id"]})
assert r.status_code == 403, r.text
print("assign authority OK")

# Scenario 5: admin sees all
ids = lst(adm); assert L1["id"] in ids and L3["id"] in ids
# Scenario 6: Manager A transfers L1 to Telecaller B
r = sA.put(f"{API}/leads/{L1['id']}", json={"name": "TEST S1 Lead", "phone": "9811100001", "assigned_to": tB["id"]})
assert r.status_code == 200, r.text
d = sA.get(f"{API}/leads/{L1['id']}/detail").json()
assert d["assigned_to"] == tB["id"] and d["reassignment_history"][-1]["from"] == tA["id"] and d["reassignment_history"][-1]["to"] == tB["id"], d.get("reassignment_history")
assert d["created_by"] == mA["id"]
assert can(sTB, L1["id"]) == 200 and can(sTA, L1["id"]) == 403, "previous owner must lose access"
# follow-up created by TA on L3 visible to manager A list, not B
fu = sTA.post(f"{API}/follow-ups", json={"lead_id": L3["id"], "follow_up_date": "2026-12-01"}).json()
assert fu["id"] in {f["id"] for f in sA.get(f"{API}/follow-ups").json()["items"]}
assert fu["id"] not in {f["id"] for f in sB.get(f"{API}/follow-ups").json()["items"]}
# dashboard stats scoped
assert sB.get(f"{API}/dashboard/stats").json()["total_leads"] <= adm.get(f"{API}/dashboard/stats").json()["total_leads"]
# eligible staff scoped
elig = {x["id"] for x in sA.get(f"{API}/staff/eligible-for-leads").json()["items"]}
assert tA["id"] in elig and tC["id"] not in elig
tree = sA.get(f"{API}/hierarchy").json(); assert tree["roots"][0]["id"] == mA["id"]
print("S5/S6 + scoping OK")

# cleanup
for lid in (L1["id"], L3["id"]):
    adm.delete(f"{API}/leads/{lid}"); adm.delete(f"{API}/leads/trash/{lid}/purge")
print("ALL PASS")
