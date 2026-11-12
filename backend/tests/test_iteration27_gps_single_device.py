# Iteration 27: Mandatory GPS login, single-device sessions, location tracking APIs
import os
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
ADMIN = ("admin@propertyhubs.com", "PhG@2026#Launch!7Q")
PW = "TestPass@2026#"
LOC = {"lat": 19.391, "lng": 72.8397, "accuracy": 20, "address": "Test"}
REPLACED = "Your account has been logged in on another device. Your previous session has been terminated."
GPS_MSG = "GPS Location Permission is Mandatory. Please Enable Location Access to Continue."


def login(email, pw=PW, loc=LOC):
    s = requests.Session()
    body = {"email": email, "password": pw}
    if loc is not None:
        body["location"] = loc
    r = s.post(f"{API}/auth/login", json=body, timeout=30)
    return s, r


def ok_login(email, pw=PW):
    s, r = login(email, pw)
    assert r.status_code == 200, r.text
    return s


def user_id(admin_s, email):
    r = admin_s.get(f"{API}/users", timeout=30)
    assert r.status_code == 200
    data = r.json()
    items = data if isinstance(data, list) else data.get("items", data.get("users", []))
    for u in items:
        if u["email"].lower() == email.lower():
            return u["id"]
    pytest.fail(f"user {email} not found")


# --- GPS mandatory login ---
class TestGpsLogin:
    def test_login_without_location_428(self):
        _, r = login("test_sm@propertyhubs.com", loc=None)
        assert r.status_code == 428
        assert r.json()["detail"] == GPS_MSG

    def test_login_invalid_lat_422(self):
        _, r = login("test_sm@propertyhubs.com", loc={"lat": 95, "lng": 72.8})
        assert r.status_code == 422

    def test_login_with_location_ok(self):
        s, r = login("test_sm@propertyhubs.com")
        assert r.status_code == 200
        assert "access_token" in s.cookies and "refresh_token" in s.cookies
        rs = s.get(f"{API}/auth/session")
        assert rs.status_code == 200 and rs.json()["ok"] is True and rs.json()["sid"]
        me = s.get(f"{API}/auth/me")
        assert me.status_code == 200 and me.json()["email"] == "test_sm@propertyhubs.com"

    def test_wrong_password_401(self):
        _, r = login("test_sm@propertyhubs.com", pw="nope-wrong")
        assert r.status_code == 401


# --- Single device ---
class TestSingleDevice:
    def test_second_login_replaces_first(self):
        s1 = ok_login("test_sm@propertyhubs.com")
        s2 = ok_login("test_sm@propertyhubs.com")
        r = s1.get(f"{API}/auth/session")
        assert r.status_code == 401 and r.json()["detail"] == REPLACED
        r = s1.get(f"{API}/leads")
        assert r.status_code == 401 and r.json()["detail"] == REPLACED
        rr = s1.post(f"{API}/auth/refresh")
        assert rr.status_code == 401
        assert s2.get(f"{API}/auth/session").status_code == 200
        assert s2.get(f"{API}/leads").status_code == 200
        # logout ends S2
        cookies = dict(s2.cookies)
        assert s2.post(f"{API}/auth/logout").status_code == 200
        r = requests.get(f"{API}/auth/session", cookies=cookies)
        assert r.status_code == 401

    def test_change_password_ends_session_and_admin_reset(self):
        admin = ok_login(*ADMIN)
        uid = user_id(admin, "test_tc_b@propertyhubs.com")
        try:
            s3 = ok_login("test_tc_b@propertyhubs.com")
            r = s3.post(f"{API}/auth/change-password", json={"current_password": PW, "new_password": "TempPass@2026#X"})
            assert r.status_code == 200 and r.json().get("relogin") is True
            assert s3.get(f"{API}/auth/session").status_code == 401
            # login with new password, then admin resets → session ends
            s4 = ok_login("test_tc_b@propertyhubs.com", "TempPass@2026#X")
            r = admin.put(f"{API}/users/{uid}", json={"password": PW})
            assert r.status_code == 200, r.text
            assert s4.get(f"{API}/auth/session").status_code == 401
        finally:
            admin.put(f"{API}/users/{uid}", json={"password": PW})
        ok_login("test_tc_b@propertyhubs.com")  # password restored


# --- Location APIs ---
class TestLocation:
    def test_ping_and_history(self):
        s = ok_login("test_tc_a@propertyhubs.com")
        r = s.post(f"{API}/location/ping", json={"lat": 19.4, "lng": 72.85, "accuracy": 15, "address": "TEST_ping addr"})
        assert r.status_code == 200 and r.json()["address"] == "TEST_ping addr" and r.json()["kind"] == "ping"
        h = s.get(f"{API}/location/my-history")
        assert h.status_code == 200
        kinds = [i["kind"] for i in h.json()["items"]]
        assert "login" in kinds and "ping" in kinds
        assert all("_id" not in i for i in h.json()["items"])

    def test_ping_invalid(self):
        s = ok_login("test_tc_a@propertyhubs.com")
        assert s.post(f"{API}/location/ping", json={"lat": 100, "lng": 0}).status_code == 422

    def test_tracking_admin(self):
        s = ok_login(*ADMIN)
        r = s.get(f"{API}/location/tracking")
        assert r.status_code == 200
        d = r.json()
        assert d["is_admin"] is True and len(d["rows"]) > 5
        me = [x for x in d["rows"] if x["name"] and x["online"] and x["latest"]]
        assert me, "expected at least one online row with latest"
        row = d["rows"][0]
        for k in ("latest", "trail", "online", "device", "ip", "points"):
            assert k in row
        assert s.get(f"{API}/location/tracking?date=bad").status_code == 400
        y = s.get(f"{API}/location/tracking?date=2020-01-01")
        assert y.status_code == 200 and all(x["latest"] is None for x in y.json()["rows"])

    def test_tracking_manager_scope(self):
        s = ok_login("test_mgr_a@propertyhubs.com")
        r = s.get(f"{API}/location/tracking")
        assert r.status_code == 200
        names = {x["name"] for x in r.json()["rows"]}
        print("manager A rows:", names)
        assert r.json()["is_admin"] is False
        assert not any("Telecaller C" in n for n in names)
        assert any("Telecaller A" in n for n in names) and any("Telecaller B" in n for n in names)
        assert len(names) == 3
        sess = s.get(f"{API}/location/sessions")
        assert sess.status_code == 200
        allowed_emails = {"test_mgr_a@propertyhubs.com", "test_tc_a@propertyhubs.com", "test_tc_b@propertyhubs.com"}
        assert all(x["user_email"] in allowed_emails for x in sess.json())
        # manager cannot terminate
        if sess.json():
            assert s.post(f"{API}/location/sessions/{sess.json()[0]['sid']}/terminate").status_code == 403

    def test_tracking_telecaller_forbidden(self):
        s = ok_login("test_tc_a@propertyhubs.com")
        assert s.get(f"{API}/location/tracking").status_code == 403
        assert s.get(f"{API}/location/sessions").status_code == 403

    def test_admin_sessions_and_terminate(self):
        admin = ok_login(*ADMIN)
        tc = ok_login("test_tc_c@propertyhubs.com")
        sid = tc.get(f"{API}/auth/session").json()["sid"]
        r = admin.get(f"{API}/location/sessions")
        assert r.status_code == 200
        sids = {x["sid"] for x in r.json()}
        assert sid in sids
        assert all("_id" not in x and "user_agent" not in x for x in r.json())
        t = admin.post(f"{API}/location/sessions/{sid}/terminate")
        assert t.status_code == 200
        r = tc.get(f"{API}/leads")
        assert r.status_code == 401 and r.json()["detail"].startswith("Your session has ended")
        assert admin.post(f"{API}/location/sessions/{sid}/terminate").status_code == 404
