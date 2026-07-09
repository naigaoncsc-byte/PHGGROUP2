"""Iteration 6 — External Lead Webhooks + LeadIn temperature + assigned_to
+ /api/staff/eligible-for-leads.
"""
import os
import uuid
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://hub-real-estate.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"

ADMIN_EMAIL = "superadmin@propertyhubs.com"
ADMIN_PASSWORD = "Admin@123"


@pytest.fixture(scope="module")
def admin_client():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=15)
    if r.status_code != 200:
        pytest.skip(f"admin login failed: {r.status_code} {r.text}")
    return s


# ---------- Webhooks ----------
class TestWebhooksFacebookMeta:
    def test_facebook_meta_lead_ads_shape(self, admin_client):
        """Native Facebook Lead Ads shape: entry[].changes[].value.field_data[]."""
        tag = f"TEST_FB_{uuid.uuid4().hex[:6]}"
        payload = {
            "entry": [{
                "id": "PAGE_ID_1",
                "time": 1700000000,
                "changes": [{
                    "field": "leadgen",
                    "value": {
                        "form_name": "Naigaon 2BHK Leads",
                        "campaign_name": "Diwali Sale 2025",
                        "ad_name": "Vasai Villa Ad",
                        "leadgen_id": "lg_" + uuid.uuid4().hex[:6],
                        "form_id": "form_123",
                        "field_data": [
                            {"name": "full_name", "values": [tag]},
                            {"name": "phone_number", "values": ["9998887711"]},
                            {"name": "email", "values": ["fbmeta@test.com"]},
                            {"name": "budget", "values": ["50L-1Cr"]},
                        ],
                    }
                }]
            }]
        }
        r = requests.post(f"{API}/webhooks/facebook", json=payload, timeout=10)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d.get("ok") is True
        assert d.get("leads_created") == 1
        assert len(d.get("ids", [])) == 1

        # verify lead persisted with source=facebook
        leads = admin_client.get(f"{API}/leads?source=facebook", timeout=10).json()
        found = [ld for ld in leads if ld.get("name") == tag]
        assert found, f"lead not found for {tag}"
        lead = found[0]
        assert lead["source"] == "facebook"
        assert lead["phone"] == "9998887711"
        assert lead["email"] == "fbmeta@test.com"
        assert lead["stage"] == "new"
        assert lead.get("temperature") == "warm"
        # form_name + campaign_name should appear in notes
        assert "Naigaon 2BHK Leads" in lead.get("notes", "")
        assert "Diwali Sale 2025" in lead.get("notes", "")

    def test_facebook_flat_zapier_shape(self, admin_client):
        tag = f"TEST_FBflat_{uuid.uuid4().hex[:6]}"
        payload = {
            "name": tag,
            "phone": "9998887722",
            "email": "flat@test.com",
            "budget": "80L",
            "form_name": "Zapier Import",
        }
        r = requests.post(f"{API}/webhooks/facebook", json=payload, timeout=10)
        assert r.status_code == 200, r.text
        assert r.json().get("leads_created") == 1

        # verify persisted
        leads = admin_client.get(f"{API}/leads?source=facebook", timeout=10).json()
        assert any(ld.get("name") == tag for ld in leads)

    def test_meta_alias_endpoint(self, admin_client):
        tag = f"TEST_META_{uuid.uuid4().hex[:6]}"
        r = requests.post(f"{API}/webhooks/meta", json={
            "name": tag, "phone": "9998887799", "email": "meta@t.com",
        }, timeout=10)
        assert r.status_code == 200
        leads = admin_client.get(f"{API}/leads?source=facebook", timeout=10).json()
        assert any(ld.get("name") == tag for ld in leads), "meta alias should create a facebook-source lead"

    def test_facebook_verify_challenge(self):
        """GET /api/webhooks/facebook?hub.mode=subscribe&hub.verify_token=&hub.challenge=1234"""
        r = requests.get(
            f"{API}/webhooks/facebook",
            params={"hub.mode": "subscribe", "hub.verify_token": "", "hub.challenge": "1234"},
            timeout=10,
        )
        assert r.status_code == 200, r.text
        # Should return the challenge integer (or string) as body
        text = r.text.strip().strip('"')
        assert text in ("1234", "1234\n") or r.json() == 1234, f"unexpected challenge response: {r.text!r}"

    def test_facebook_verify_missing_challenge_403(self):
        r = requests.get(
            f"{API}/webhooks/facebook",
            params={"hub.mode": "subscribe"},
            timeout=10,
        )
        assert r.status_code == 403


class TestWebhooksOtherSources:
    def test_email_webhook(self, admin_client):
        tag = f"TEST_EM_{uuid.uuid4().hex[:6]}"
        payload = {
            "from_name": tag,
            "from_email": "sender@t.com",
            "subject": "Interested in Vasai flat",
            "body": "Please share options in Vasai East",
            "phone": "9998887744",
        }
        r = requests.post(f"{API}/webhooks/email", json=payload, timeout=10)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d.get("source") == "email"
        leads = admin_client.get(f"{API}/leads?source=email", timeout=10).json()
        found = [ld for ld in leads if ld.get("name") == tag]
        assert found, f"email lead not found: {tag}"
        lead = found[0]
        assert lead["source"] == "email"
        assert lead["phone"] == "9998887744"
        assert lead["email"] == "sender@t.com"

    def test_instagram_webhook(self, admin_client):
        tag = f"TEST_IG_{uuid.uuid4().hex[:6]}"
        r = requests.post(f"{API}/webhooks/instagram", json={
            "name": tag, "phone": "9998887755", "message": "DM from Insta: 3BHK Vasai budget 90L",
        }, timeout=10)
        assert r.status_code == 200, r.text
        assert r.json().get("source") == "instagram"
        leads = admin_client.get(f"{API}/leads?source=instagram", timeout=10).json()
        assert any(ld.get("name") == tag for ld in leads)

    def test_generic_webhook(self, admin_client):
        tag = f"TEST_GEN_{uuid.uuid4().hex[:6]}"
        r = requests.post(f"{API}/webhooks/generic", json={
            "name": tag, "phone": "9998887766", "interest": "Warehouse Bhiwandi",
        }, timeout=10)
        assert r.status_code == 200
        assert r.json().get("source") == "generic"
        leads = admin_client.get(f"{API}/leads?source=generic", timeout=10).json()
        assert any(ld.get("name") == tag for ld in leads)


# ---------- Lead temperature ----------
class TestLeadTemperature:
    def test_lead_accepts_temperature_hot(self, admin_client):
        payload = {
            "name": f"TEST_Temp_hot_{uuid.uuid4().hex[:5]}",
            "phone": "9111222001", "source": "manual", "temperature": "hot",
        }
        r = admin_client.post(f"{API}/leads", json=payload, timeout=10)
        assert r.status_code == 200, r.text
        assert r.json()["temperature"] == "hot"
        lid = r.json()["id"]
        # persisted
        leads = admin_client.get(f"{API}/leads", timeout=10).json()
        assert next(ld for ld in leads if ld["id"] == lid)["temperature"] == "hot"

    def test_lead_default_temperature_is_warm(self, admin_client):
        payload = {"name": f"TEST_Temp_def_{uuid.uuid4().hex[:5]}", "phone": "9111222002", "source": "manual"}
        r = admin_client.post(f"{API}/leads", json=payload, timeout=10)
        assert r.status_code == 200
        assert r.json()["temperature"] == "warm"

    def test_lead_invalid_temperature_422(self, admin_client):
        r = admin_client.post(f"{API}/leads", json={
            "name": "TEST_bad_temp", "phone": "9111222003", "source": "manual",
            "temperature": "lukewarm",
        }, timeout=10)
        assert r.status_code == 422, r.text

    def test_lead_temperature_cold(self, admin_client):
        r = admin_client.post(f"{API}/leads", json={
            "name": f"TEST_Temp_cold_{uuid.uuid4().hex[:5]}", "phone": "9111222004",
            "source": "manual", "temperature": "cold",
        }, timeout=10)
        assert r.status_code == 200
        assert r.json()["temperature"] == "cold"


# ---------- Lead assigned_to ----------
class TestLeadAssignment:
    def test_lead_accepts_assigned_to_and_name(self, admin_client):
        payload = {
            "name": f"TEST_assigned_{uuid.uuid4().hex[:5]}",
            "phone": "9333222001", "source": "manual",
            "assigned_to": "user123",
            "assigned_to_name": "Alice Sales",
        }
        r = admin_client.post(f"{API}/leads", json=payload, timeout=10)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["assigned_to"] == "user123"
        assert d["assigned_to_name"] == "Alice Sales"

        # verify persisted via list
        lid = d["id"]
        leads = admin_client.get(f"{API}/leads", timeout=10).json()
        row = next(ld for ld in leads if ld["id"] == lid)
        assert row["assigned_to"] == "user123"
        assert row["assigned_to_name"] == "Alice Sales"

    def test_lead_update_assignment(self, admin_client):
        c = admin_client.post(f"{API}/leads", json={
            "name": f"TEST_assign_upd_{uuid.uuid4().hex[:5]}", "phone": "9333222002",
            "source": "manual",
        }, timeout=10).json()
        lid = c["id"]
        upd = {**c, "assigned_to": "user_new", "assigned_to_name": "Bob Tele"}
        for k in ("id", "created_at", "updated_at"):
            upd.pop(k, None)
        r = admin_client.put(f"{API}/leads/{lid}", json=upd, timeout=10)
        assert r.status_code == 200, r.text
        assert r.json()["assigned_to"] == "user_new"
        assert r.json()["assigned_to_name"] == "Bob Tele"


# ---------- /api/staff/eligible-for-leads ----------
class TestEligibleForLeads:
    ELIGIBLE_ROLES = {"sales_executive", "telecaller", "team_leader", "manager", "reception"}

    def test_requires_auth(self):
        r = requests.get(f"{API}/staff/eligible-for-leads", timeout=10)
        assert r.status_code == 401

    def test_shape_and_role_filter(self, admin_client):
        # Register a manager-role user (eligible)
        s = requests.Session()
        s.headers.update({"Content-Type": "application/json"})
        mgr_email = f"mgr_elig_{uuid.uuid4().hex[:6]}@example.com"
        reg = s.post(f"{API}/auth/register", json={
            "email": mgr_email, "password": "Passw0rd!",
            "name": "TEST Eligible Mgr", "role": "manager",
        }, timeout=10)
        assert reg.status_code == 200

        # Also register a customer (INELIGIBLE)
        s2 = requests.Session()
        s2.headers.update({"Content-Type": "application/json"})
        cust_email = f"cust_elig_{uuid.uuid4().hex[:6]}@example.com"
        s2.post(f"{API}/auth/register", json={
            "email": cust_email, "password": "Passw0rd!",
            "name": "TEST Ineligible Cust", "role": "customer",
        }, timeout=10)

        # Also add a staff row (HR-managed staff, sales_executive role)
        staff_email = f"staff_elig_{uuid.uuid4().hex[:6]}@example.com"
        st = admin_client.post(f"{API}/staff", json={
            "name": "TEST Staff Sales",
            "email": staff_email, "phone": "9333400001",
            "role": "sales_executive", "designation": "Sr SE",
            "department": "Sales", "branch": "HQ",
        }, timeout=10)
        assert st.status_code == 200

        r = admin_client.get(f"{API}/staff/eligible-for-leads", timeout=10)
        assert r.status_code == 200, r.text
        data = r.json()

        # Shape
        assert "eligible_roles" in data
        assert set(data["eligible_roles"]) == self.ELIGIBLE_ROLES
        assert "items" in data and isinstance(data["items"], list)

        for it in data["items"]:
            # required keys
            for k in ("id", "name", "role", "branch", "email", "source"):
                assert k in it, f"missing {k} in item {it}"
            assert it["role"] in self.ELIGIBLE_ROLES, f"ineligible role {it['role']} present"
            assert it["source"] in ("user", "staff")

        emails = {i.get("email") for i in data["items"]}
        # Manager (user account) should appear
        assert mgr_email in emails, "manager user account missing from eligible list"
        # Customer should NOT appear
        assert cust_email not in emails, "customer should not appear as eligible"
        # Staff sales_executive should appear
        assert staff_email in emails, "staff sales_executive missing from eligible list"

    def test_super_admin_not_included(self, admin_client):
        r = admin_client.get(f"{API}/staff/eligible-for-leads", timeout=10)
        assert r.status_code == 200
        data = r.json()
        # Verify super_admin (seeded) NOT in list
        assert not any(it.get("role") == "super_admin" for it in data["items"]), \
            "super_admin should not be included in eligible-for-leads"
        assert ADMIN_EMAIL not in {i.get("email") for i in data["items"]}
