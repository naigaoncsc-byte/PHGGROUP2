# Iteration 25: Role-Based Lead Access & Reporting Hierarchy (leads RBAC, assignment authority, linked data, users/teams/hierarchy)
import os
import random
import pytest
import requests
from datetime import datetime, timedelta, timezone

BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0]).rstrip("/")
API = f"{BASE_URL}/api"
PW = "TestPass@2026#"
ADMIN = ("admin@propertyhubs.com", "PhG@2026#Launch!7Q")
EMAILS = {"sm": "test_sm@propertyhubs.com", "mA": "test_mgr_a@propertyhubs.com", "mB": "test_mgr_b@propertyhubs.com",
          "tA": "test_tc_a@propertyhubs.com", "tB": "test_tc_b@propertyhubs.com", "tC": "test_tc_c@propertyhubs.com"}
CREATED_LEADS, CREATED_USERS, CREATED_TEAMS, CREATED_FU, CREATED_SV = [], [], [], [], []


def _login(email, pw):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": pw})
    if r.status_code != 200:
        pytest.skip(f"login failed {email}: {r.status_code} {r.text[:120]}")
    return s


def phone():
    return f"9{random.randint(100000000, 999999999)}"


def today_ist():
    return (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)).date().isoformat()


@pytest.fixture(scope="module")
def S():
    sess = {"adm": _login(*ADMIN)}
    for k, e in EMAILS.items():
        sess[k] = _login(e, PW)
    users = sess["adm"].get(f"{API}/users").json()
    ids = {k: next(u["id"] for u in users if u["email"] == e) for k, e in EMAILS.items()}
    teams = {t["name"]: t["id"] for t in sess["adm"].get(f"{API}/teams").json()}
    yield {"s": sess, "id": ids, "teams": teams}
    adm = sess["adm"]
    for fid in CREATED_FU:
        adm.delete(f"{API}/follow-ups/{fid}")
    for sid in CREATED_SV:
        adm.delete(f"{API}/site-visits/{sid}")
    for lid in CREATED_LEADS:
        adm.delete(f"{API}/leads/{lid}")
        adm.delete(f"{API}/leads/trash/{lid}/purge")
    for uid in CREATED_USERS:
        adm.delete(f"{API}/users/{uid}")
    for tid in CREATED_TEAMS:
        adm.delete(f"{API}/teams/{tid}")


def detail(s, lid):
    return s.get(f"{API}/leads/{lid}/detail").status_code


def lst(s):
    return {l["id"] for l in s.get(f"{API}/leads").json()}


def mk(s, name, **kw):
    r = s.post(f"{API}/leads?force=1", json={"name": name, "phone": phone(), **kw})
    if r.status_code == 200:
        CREATED_LEADS.append(r.json()["id"])
    return r


@pytest.fixture(scope="module")
def L1(S):
    r = mk(S["s"]["mA"], "TEST_S1 Lead", assigned_to=S["id"]["tA"])
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture(scope="module")
def L3(S):
    r = mk(S["s"]["tA"], "TEST_S3 Self Lead")
    assert r.status_code == 200, r.text
    return r.json()


# --- Scenario 1: manager assigned lead
def test_s1_manager_assigned(S, L1):
    i, s = S["id"], S["s"]
    assert L1["assignment_type"] == "manager_assigned"
    assert L1["assigned_by"] == i["mA"] and L1["reporting_manager_id"] == i["mA"]
    assert L1["lead_owner_id"] == i["tA"] and L1["created_by"] == i["mA"]
    for k in ("tA", "mA", "sm", "adm"):
        assert detail(s[k], L1["id"]) == 200, k
    for k in ("mB", "tB", "tC"):
        assert detail(s[k], L1["id"]) == 403, k
        assert L1["id"] not in lst(s[k]), k


# --- Scenario 3/4: telecaller self lead + linked endpoints 403
def test_s3_self_lead(S, L3):
    i, s = S["id"], S["s"]
    assert L3["assignment_type"] == "self" and L3["assigned_to"] == i["tA"]
    assert L3["reporting_manager_id"] == i["mA"] and L3["team_id"] == S["teams"]["TEST Team A"]
    assert L3["team_name"] == "TEST Team A"
    for k in ("tA", "mA", "sm", "adm"):
        assert detail(s[k], L3["id"]) == 200, k
        assert L3["id"] in lst(s[k]), k
    for k in ("tB", "mB", "tC"):
        assert detail(s[k], L3["id"]) == 403, k
        assert L3["id"] not in lst(s[k]), k


def test_s4_linked_endpoints_forbidden(S, L3):
    s, lid = S["s"], L3["id"]
    for k in ("tB", "mB"):
        u = s[k]
        assert u.get(f"{API}/leads/{lid}/timeline").status_code == 403
        assert u.get(f"{API}/leads/{lid}/journey").status_code == 403
        assert u.get(f"{API}/leads/{lid}/communications").status_code == 403
        assert u.get(f"{API}/call-logs", params={"entity_type": "lead", "entity_id": lid}).status_code == 403
        assert u.post(f"{API}/follow-ups", json={"lead_id": lid, "follow_up_date": "2026-12-01"}).status_code == 403
        assert u.post(f"{API}/site-visits", json={"lead_id": lid, "visit_date": "2026-12-01", "property_address": "x"}).status_code == 403
        assert u.put(f"{API}/leads/{lid}", json={"name": "hack", "phone": L3["phone"]}).status_code == 403
        assert u.post(f"{API}/leads/{lid}/communications", json={"lead_id": lid, "body": "x"}).status_code == 403
        assert u.delete(f"{API}/leads/{lid}").status_code == 403


# --- Assignment authority
def test_assign_authority(S, L3):
    i, s = S["id"], S["s"]
    assert mk(s["tA"], "TEST_bad", assigned_to=i["tB"]).status_code == 403
    assert mk(s["mA"], "TEST_bad2", assigned_to=i["tC"]).status_code == 403
    r = mk(s["mA"], "TEST_reassign", assigned_to=i["tA"])
    lid = r.json()["id"]
    assert s["mA"].put(f"{API}/leads/{lid}", json={"name": "TEST_reassign", "phone": r.json()["phone"], "assigned_to": i["tC"]}).status_code == 403
    assert s["mA"].post(f"{API}/leads/bulk-assign", json={"lead_ids": [lid], "assigned_to": i["tC"], "assigned_to_name": "x"}).status_code == 403
    rb = s["mA"].post(f"{API}/leads/bulk-assign", json={"lead_ids": [lid], "assigned_to": i["tB"], "assigned_to_name": "x"})
    assert rb.status_code == 200 and rb.json()["modified"] == 1, rb.text
    d = s["mA"].get(f"{API}/leads/{lid}/detail").json()
    assert d["assigned_to"] == i["tB"] and d["reassignment_history"][-1]["to"] == i["tB"]
    # telecaller cannot bulk-assign
    assert s["tA"].post(f"{API}/leads/bulk-assign", json={"lead_ids": [L3["id"]], "assigned_to": i["tA"], "assigned_to_name": "x"}).status_code == 403


# --- Scenario 5: admin sees all, scoped reports/dashboard
def test_s5_scoped_reports(S, L1, L3):
    i, s = S["id"], S["s"]
    ids = lst(s["adm"])
    assert L1["id"] in ids and L3["id"] in ids
    assert s["adm"].get(f"{API}/dashboard/stats").json()["total_leads"] >= s["mB"].get(f"{API}/dashboard/stats").json()["total_leads"]
    rb = s["mB"].get(f"{API}/reports/staff")
    assert rb.status_code == 200
    rows_b = {r.get("id") or r.get("user_id") for r in rb.json()["rows"]} - {None, "", "unassigned"}
    assert rows_b <= {i["mB"], i["tC"]}, rows_b
    rows_a = {r.get("id") or r.get("user_id") for r in s["mA"].get(f"{API}/reports/staff").json()["rows"]} - {None, "", "unassigned"}
    assert rows_a <= {i["mA"], i["tA"], i["tB"]}, rows_a


# --- Scenario 6: transfer, previous owner loses access
def test_s6_transfer(S, L1):
    i, s = S["id"], S["s"]
    r = s["mA"].put(f"{API}/leads/{L1['id']}", json={"name": "TEST_S1 Lead", "phone": L1["phone"], "assigned_to": i["tB"]})
    assert r.status_code == 200, r.text
    d = s["mA"].get(f"{API}/leads/{L1['id']}/detail").json()
    assert d["assigned_to"] == i["tB"] and d["assigned_by"] == i["mA"] and d["created_by"] == i["mA"]
    h = d["reassignment_history"][-1]
    assert h["from"] == i["tA"] and h["to"] == i["tB"] and h["by"] == i["mA"]
    assert detail(s["tB"], L1["id"]) == 200
    assert detail(s["tA"], L1["id"]) == 403
    tl = s["mA"].get(f"{API}/leads/{L1['id']}/timeline").json()
    assert any(e["event_type"] == "assigned" and "Reassigned" in e["title"] for e in tl)


def test_plain_edit_keeps_ownership(S, L3):
    s, i = S["s"], S["id"]
    r = s["tA"].put(f"{API}/leads/{L3['id']}", json={"name": "TEST_S3 Self Lead edited", "phone": L3["phone"]})
    assert r.status_code == 200, r.text
    d = s["tA"].get(f"{API}/leads/{L3['id']}/detail").json()
    assert d["assigned_to"] == i["tA"] and d["assignment_type"] == "self" and d["reporting_manager_id"] == i["mA"]


# --- Linked data scoping
def test_linked_scoping(S, L3):
    s, i = S["s"], S["id"]
    t = today_ist()
    fu = s["tA"].post(f"{API}/follow-ups", json={"lead_id": L3["id"], "follow_up_date": t})
    assert fu.status_code == 200, fu.text
    fid = fu.json()["id"]
    sv = s["tA"].post(f"{API}/site-visits", json={"lead_id": L3["id"], "visit_date": t, "property_address": "TEST_addr"})
    assert sv.status_code == 200, sv.text
    sid = sv.json()["id"]
    CREATED_FU.append(fid); CREATED_SV.append(sid)
    fl = lambda k: {f["id"] for f in s[k].get(f"{API}/follow-ups").json()["items"]}
    assert fid in fl("mA") and fid not in fl("mB") and fid not in fl("tB")
    sl = lambda k: {v["id"] for v in s[k].get(f"{API}/site-visits").json()}
    assert sid in sl("mA") and sid not in sl("mB")
    assert fid not in str(s["mB"].get(f"{API}/follow-ups/reminders").json())
    ag_b = s["mB"].get(f"{API}/daily-agenda").json()
    assert fid not in str(ag_b) and sid not in str(ag_b)
    ag_a = s["mA"].get(f"{API}/daily-agenda").json()
    assert ag_a["is_admin"] is True
    assert {x["id"] for x in ag_a["staff"]} <= {i["mA"], i["tA"], i["tB"]}, ag_a["staff"]
    assert fid in str(ag_a)
    # IDOR checks on site visit mutation by unrelated user
    S["sid"] = sid


def test_site_visit_mutation_idor(S):
    s = S["s"]
    sid = S.get("sid")
    if not sid:
        pytest.skip("no site visit")
    r = s["tC"].patch(f"{API}/site-visits/{sid}/complete")
    assert r.status_code == 403, f"Telecaller C could complete another team's site visit: {r.status_code}"


# --- Users / teams / hierarchy
def test_users_teams_hierarchy(S):
    s, i = S["s"], S["id"]
    adm = s["adm"]
    assert "senior_manager" in str(adm.get(f"{API}/users/allowed-roles").json())
    r = adm.post(f"{API}/users", json={"email": f"test_iter25_{random.randint(1000,9999)}@propertyhubs.com", "password": PW, "name": "TEST_iter25 SM", "role": "senior_manager"})
    assert r.status_code == 200, r.text
    nu = r.json(); CREATED_USERS.append(nu["id"])
    assert nu["role"] == "senior_manager" and nu["employee_id"].startswith("PHG-")
    assert adm.put(f"{API}/users/{nu['id']}", json={"reports_to": nu["id"]}).status_code == 400
    assert adm.put(f"{API}/users/{i['sm']}", json={"reports_to": i["tA"]}).status_code == 400
    # teams CRUD
    t = adm.post(f"{API}/teams", json={"name": "TEST_iter25 Team"})
    assert t.status_code == 200; tid = t.json()["id"]; CREATED_TEAMS.append(tid)
    assert any(x["id"] == tid for x in adm.get(f"{API}/teams").json())
    assert adm.put(f"{API}/teams/{tid}", json={"name": "TEST_iter25 Team2"}).json()["name"] == "TEST_iter25 Team2"
    assert s["tA"].post(f"{API}/teams", json={"name": "TEST_x"}).status_code == 403
    assert adm.delete(f"{API}/teams/{S['teams']['TEST Team A']}").status_code == 400
    assert adm.delete(f"{API}/teams/{tid}").status_code == 200
    CREATED_TEAMS.remove(tid)
    # hierarchy
    tree = adm.get(f"{API}/hierarchy").json()
    sm_node = next(n for n in tree["roots"] if n["id"] == i["sm"])
    kids = {c["id"]: c for c in sm_node["children"]}
    assert i["mA"] in kids and i["mB"] in kids
    assert {c["id"] for c in kids[i["mA"]]["children"]} >= {i["tA"], i["tB"]}
    assert {c["id"] for c in kids[i["mB"]]["children"]} >= {i["tC"]}
    ta = s["mA"].get(f"{API}/hierarchy").json()
    assert [n["id"] for n in ta["roots"]] == [i["mA"]]
    el = {x["id"] for x in s["mA"].get(f"{API}/staff/eligible-for-leads").json()["items"]}
    assert i["tA"] in el and i["tB"] in el and i["tC"] not in el
    ela = {x["id"] for x in adm.get(f"{API}/staff/eligible-for-leads").json()["items"]}
    assert {i["tA"], i["tB"], i["tC"]} <= ela


def test_unassigned_inquiry_admin_only(S):
    s = S["s"]
    p = phone()
    r = requests.post(f"{API}/inquiries", json={"name": "TEST_iter25 inquiry", "phone": p, "email": "test_iter25@example.com"})
    assert r.status_code == 200, r.text
    al = s["adm"].get(f"{API}/leads", params={"search": p}).json()
    assert len(al) == 1
    CREATED_LEADS.append(al[0]["id"])
    for k in ("sm", "mA", "tA"):
        assert s[k].get(f"{API}/leads", params={"search": p}).json() == [], k
        assert detail(s[k], al[0]["id"]) == 403
