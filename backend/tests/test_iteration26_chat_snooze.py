# Iteration 26: Team Chat (DM/group/lead threads/sharing/unread) + Daily Agenda Snooze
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
CREATED_LEADS, CREATED_FU = [], []
IST = timezone(timedelta(hours=5, minutes=30))


def _login(email, pw):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": pw})
    if r.status_code != 200:
        pytest.skip(f"login failed {email}: {r.status_code}")
    return s


@pytest.fixture(scope="module")
def S():
    sess = {"adm": _login(*ADMIN)}
    for k, e in EMAILS.items():
        sess[k] = _login(e, PW)
    users = sess["adm"].get(f"{API}/users").json()
    ids = {k: next(u["id"] for u in users if u["email"] == e) for k, e in EMAILS.items()}
    names = {k: next(u["name"] for u in users if u["email"] == e) for k, e in EMAILS.items()}
    yield {"s": sess, "id": ids, "name": names}
    adm = sess["adm"]
    for fid in CREATED_FU:
        adm.delete(f"{API}/follow-ups/{fid}")
    for lid in CREATED_LEADS:
        adm.delete(f"{API}/leads/{lid}")
        adm.delete(f"{API}/leads/trash/{lid}/purge")


@pytest.fixture(scope="module")
def LEAD(S):
    # Team A lead owned by Telecaller A
    r = S["s"]["tA"].post(f"{API}/leads?force=1", json={"name": "TEST_ChatLead Zebra", "phone": f"9{random.randint(100000000, 999999999)}"})
    assert r.status_code == 200, r.text
    CREATED_LEADS.append(r.json()["id"])
    return r.json()


@pytest.fixture(scope="module")
def DM(S):
    r = S["s"]["mA"].post(f"{API}/chat/rooms", json={"type": "direct", "member_ids": [S["id"]["tA"]]})
    assert r.status_code == 200, r.text
    return r.json()


# ---- Rooms ----
class TestRooms:
    def test_dm_title_and_dedupe(self, S, DM):
        assert DM["title"] == S["name"]["tA"]
        r2 = S["s"]["tA"].post(f"{API}/chat/rooms", json={"type": "direct", "member_ids": [S["id"]["mA"]]})
        assert r2.status_code == 200
        assert r2.json()["id"] == DM["id"]
        assert r2.json()["title"] == S["name"]["mA"]

    def test_dm_invalid_member_counts(self, S):
        s = S["s"]["mA"]
        assert s.post(f"{API}/chat/rooms", json={"type": "direct", "member_ids": []}).status_code == 400
        assert s.post(f"{API}/chat/rooms", json={"type": "direct", "member_ids": [S["id"]["tA"], S["id"]["tB"]]}).status_code == 400

    def test_group_create_and_validation(self, S):
        s = S["s"]["mA"]
        r = s.post(f"{API}/chat/rooms", json={"type": "group", "name": "TEST_Group it26", "member_ids": [S["id"]["tA"], S["id"]["tB"]]})
        assert r.status_code == 200, r.text
        g = r.json()
        assert S["name"]["mA"] in g["member_names"] and len(g["member_names"]) == 3
        assert g["title"] == "TEST_Group it26"
        assert s.post(f"{API}/chat/rooms", json={"type": "group", "name": "", "member_ids": [S["id"]["tA"]]}).status_code == 400
        assert s.post(f"{API}/chat/rooms", json={"type": "group", "name": "X", "member_ids": ["64b000000000000000000000"]}).status_code == 400
        rooms = s.get(f"{API}/chat/rooms").json()
        assert any(x["id"] == g["id"] for x in rooms)

    def test_contacts_excludes_self_and_customers(self, S):
        c = S["s"]["mA"].get(f"{API}/chat/contacts").json()
        assert all(x["id"] != S["id"]["mA"] for x in c)
        assert all(x["role"] != "customer" for x in c)
        assert any(x["id"] == S["id"]["tA"] for x in c)


# ---- Messages + unread ----
class TestMessages:
    def test_member_send_and_nonmember_forbidden(self, S, DM):
        r = S["s"]["mA"].post(f"{API}/chat/rooms/{DM['id']}/messages", json={"text": "TEST hello it26"})
        assert r.status_code == 200 and r.json()["text"] == "TEST hello it26"
        assert S["s"]["tC"].post(f"{API}/chat/rooms/{DM['id']}/messages", json={"text": "x"}).status_code == 403
        assert S["s"]["tC"].get(f"{API}/chat/rooms/{DM['id']}/messages").status_code == 403
        assert S["s"]["mA"].post(f"{API}/chat/rooms/{DM['id']}/messages", json={"text": "   "}).status_code == 400

    def test_unread_flow(self, S, DM):
        tA = S["s"]["tA"]
        tA.get(f"{API}/chat/rooms/{DM['id']}/messages")
        base = tA.get(f"{API}/chat/unread").json()["unread"]
        S["s"]["mA"].post(f"{API}/chat/rooms/{DM['id']}/messages", json={"text": "TEST unread ping"})
        after = tA.get(f"{API}/chat/unread").json()["unread"]
        assert after == base + 1
        rooms = tA.get(f"{API}/chat/rooms").json()
        room = next(x for x in rooms if x["id"] == DM["id"])
        assert room["unread"] >= 1 and room["last_message"] == "TEST unread ping"
        msgs = tA.get(f"{API}/chat/rooms/{DM['id']}/messages").json()["items"]
        assert msgs[-1]["text"] == "TEST unread ping"
        rooms = tA.get(f"{API}/chat/rooms").json()
        assert next(x for x in rooms if x["id"] == DM["id"])["unread"] == 0
        assert tA.get(f"{API}/chat/unread").json()["unread"] == base


# ---- Lead threads ----
class TestLeadThreads:
    def test_access(self, S, LEAD):
        ids = set()
        for k in ("tA", "mA", "sm", "adm"):
            r = S["s"][k].get(f"{API}/chat/rooms/lead/{LEAD['id']}")
            assert r.status_code == 200, (k, r.text)
            assert r.json()["lead"]["id"] == LEAD["id"] and r.json()["lead"]["name"] == LEAD["name"]
            ids.add(r.json()["id"])
        assert len(ids) == 1
        for k in ("tC", "mB"):
            assert S["s"][k].get(f"{API}/chat/rooms/lead/{LEAD['id']}").status_code == 403

    def test_message_logs_timeline_and_rooms_visibility(self, S, LEAD):
        rid = S["s"]["tA"].get(f"{API}/chat/rooms/lead/{LEAD['id']}").json()["id"]
        r = S["s"]["tA"].post(f"{API}/chat/rooms/{rid}/messages", json={"text": "TEST lead thread msg"})
        assert r.status_code == 200
        tl = S["s"]["tA"].get(f"{API}/leads/{LEAD['id']}/timeline").json()
        tl = tl if isinstance(tl, list) else tl.get("items", tl.get("events", []))
        assert any((e.get("event_type") or e.get("type")) == "note" and "Team chat:" in (e.get("title") or "") for e in tl), tl[:3]
        assert any(x["id"] == rid for x in S["s"]["mA"].get(f"{API}/chat/rooms").json())
        assert not any(x["id"] == rid for x in S["s"]["mB"].get(f"{API}/chat/rooms").json())
        assert S["s"]["mB"].get(f"{API}/chat/rooms/{rid}/messages").status_code == 403
        assert S["s"]["tC"].post(f"{API}/chat/rooms/{rid}/messages", json={"text": "x"}).status_code == 403


# ---- Sharing ----
class TestSharing:
    def test_share_search_scope(self, S, LEAD):
        a = S["s"]["mA"].get(f"{API}/chat/share-search", params={"q": "TEST_ChatLead"}).json()["items"]
        assert any(i["kind"] == "lead" and i["id"] == LEAD["id"] for i in a)
        b = S["s"]["mB"].get(f"{API}/chat/share-search", params={"q": "TEST_ChatLead"}).json()["items"]
        assert not any(i["id"] == LEAD["id"] for i in b)
        assert S["s"]["mA"].get(f"{API}/chat/share-search", params={"q": "T"}).json()["items"] == []

    def test_attachments(self, S, LEAD):
        # group with Manager B + Manager A: Manager B has no access to Team A lead
        g = S["s"]["mB"].post(f"{API}/chat/rooms", json={"type": "group", "name": "TEST_Share it26", "member_ids": [S["id"]["mA"]]}).json()
        r = S["s"]["mB"].post(f"{API}/chat/rooms/{g['id']}/messages", json={"text": "", "attachments": [{"kind": "lead", "id": LEAD["id"]}]})
        assert r.status_code == 403
        r = S["s"]["mA"].post(f"{API}/chat/rooms/{g['id']}/messages", json={"text": "", "attachments": [{"kind": "lead", "id": LEAD["id"]}]})
        assert r.status_code == 200, r.text
        att = r.json()["attachments"][0]
        assert att["label"] == LEAD["name"] and att["sub"]
        props = requests.get(f"{API}/properties").json()
        props = props if isinstance(props, list) else props.get("items", [])
        if props:
            r = S["s"]["mA"].post(f"{API}/chat/rooms/{g['id']}/messages", json={"attachments": [{"kind": "property", "id": props[0]["id"]}]})
            assert r.status_code == 200 and r.json()["attachments"][0]["label"]
        r = S["s"]["mA"].post(f"{API}/chat/rooms/{g['id']}/messages", json={"attachments": [{"kind": "property", "id": "64b000000000000000000000"}]})
        assert r.status_code == 404


# ---- Snooze ----
class TestSnooze:
    def _find(self, data, fid):
        for sec in ("today", "tomorrow"):
            for items in data[sec].values():
                for i in items:
                    if i["id"] == fid:
                        return i
        return None

    def test_snooze_flow(self, S, LEAD):
        tA = S["s"]["tA"]
        today = tA.get(f"{API}/daily-agenda").json()["today_ist"]
        r = tA.post(f"{API}/follow-ups", json={"lead_id": LEAD["id"], "follow_up_date": today, "follow_up_time": "23:50", "assigned_to": S["id"]["tA"], "next_action": "TEST snooze fu"})
        assert r.status_code == 200, r.text
        fid = r.json()["id"]
        CREATED_FU.append(fid)
        assert self._find(tA.get(f"{API}/daily-agenda").json(), fid)
        base_sn = tA.get(f"{API}/daily-agenda").json()["counts"]["snoozed"]

        r = tA.post(f"{API}/daily-agenda/follow_up/{fid}/snooze", json={"until": "1h"})
        assert r.status_code == 200
        su = datetime.fromisoformat(r.json()["snoozed_until"])
        delta = (su - datetime.now(IST)).total_seconds()
        assert 3500 < delta < 3700, delta
        d = tA.get(f"{API}/daily-agenda").json()
        assert self._find(d, fid) is None and d["counts"]["snoozed"] == base_sn + 1
        it = self._find(tA.get(f"{API}/daily-agenda", params={"include_snoozed": "true"}).json(), fid)
        assert it and it["snoozed"] is True

        # per-user: Manager A still sees it
        mA = S["s"]["mA"].get(f"{API}/daily-agenda", params={"staff_id": S["id"]["tA"]}).json()
        assert self._find(mA, fid) and not self._find(mA, fid)["snoozed"]

        r = tA.post(f"{API}/daily-agenda/follow_up/{fid}/snooze", json={"until": "tomorrow"})
        su = datetime.fromisoformat(r.json()["snoozed_until"])
        assert su.hour == 8 and su.minute == 0 and su.date() == (datetime.now(IST).date() + timedelta(days=1))

        assert tA.post(f"{API}/daily-agenda/follow_up/{fid}/snooze", json={"until": "clear"}).json()["snoozed_until"] == ""
        assert self._find(tA.get(f"{API}/daily-agenda").json(), fid)

        assert S["s"]["tC"].post(f"{API}/daily-agenda/follow_up/{fid}/snooze", json={"until": "1h"}).status_code == 403
        assert tA.post(f"{API}/daily-agenda/bogus/{fid}/snooze", json={"until": "1h"}).status_code == 422
        assert tA.post(f"{API}/daily-agenda/follow_up/{fid}/snooze", json={"until": "2h"}).status_code == 422
        # due date unchanged
        fu = tA.get(f"{API}/follow-ups/{fid}").json()
        assert fu["follow_up_date"] == today
