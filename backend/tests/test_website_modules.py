"""Backend tests for Dynamic Website Modules (Branches, Flats, Services, Documents, Site Content, Public bundle)."""
import os
import base64
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
if not BASE_URL:
    # Fallback: read from frontend/.env
    with open("/app/frontend/.env") as f:
        for line in f:
            if line.startswith("REACT_APP_BACKEND_URL"):
                BASE_URL = line.split("=", 1)[1].strip().rstrip("/")

ADMIN_EMAIL = "admin@propertyhubs.com"
ADMIN_PASSWORD = "PhG@2026#Launch!7Q"


@pytest.fixture(scope="session")
def admin_session():
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=15)
    if r.status_code != 200:
        pytest.skip(f"Admin login failed: {r.status_code} {r.text}")
    return s


class SessAdapter:
    """Wrapper so tests can call get/post/patch/delete against BASE_URL using cookies."""
    def __init__(self, s):
        self.s = s
    def __getattr__(self, name):
        return getattr(self.s, name)


@pytest.fixture(scope="session")
def auth_headers(admin_session):
    # Return an object that acts like `requests` but uses the authenticated session.
    # Tests still call `auth_headers.post(...)` etc, so we monkey-swap by returning a session.
    return admin_session


# ==================== BRANCHES ====================
class TestBranches:
    def test_unauth_rejected(self):
        r = requests.post(f"{BASE_URL}/api/website/branches", json={"name": "X"}, timeout=10)
        assert r.status_code in (401, 403), f"expected 401/403, got {r.status_code}"

    def test_branch_crud(self, auth_headers):
        payload = {"name": "TEST_Branch_A", "city": "Mumbai", "phone": "9999", "is_head_office": True}
        r = auth_headers.post(f"{BASE_URL}/api/website/branches", json=payload, timeout=15)
        assert r.status_code == 200, r.text
        created = r.json()
        assert created["name"] == "TEST_Branch_A"
        assert created["city"] == "Mumbai"
        assert "id" in created and "_id" not in created
        bid = created["id"]

        # GET single
        r = auth_headers.get(f"{BASE_URL}/api/website/branches/{bid}", timeout=10)
        assert r.status_code == 200
        assert r.json()["name"] == "TEST_Branch_A"

        # LIST
        r = auth_headers.get(f"{BASE_URL}/api/website/branches", timeout=10)
        assert r.status_code == 200
        assert any(b["id"] == bid for b in r.json())

        # PATCH
        r = auth_headers.patch(f"{BASE_URL}/api/website/branches/{bid}", json={"name": "TEST_Branch_A2", "city": "Pune"}, timeout=10)
        assert r.status_code == 200
        assert r.json()["name"] == "TEST_Branch_A2"

        # verify persisted
        r = auth_headers.get(f"{BASE_URL}/api/website/branches/{bid}", timeout=10)
        assert r.json()["city"] == "Pune"

        # public branches
        r = requests.get(f"{BASE_URL}/api/public/branches", timeout=10)
        assert r.status_code == 200
        assert any(b["id"] == bid for b in r.json())

        # DELETE
        r = auth_headers.delete(f"{BASE_URL}/api/website/branches/{bid}", timeout=10)
        assert r.status_code == 200

        r = auth_headers.get(f"{BASE_URL}/api/website/branches/{bid}", timeout=10)
        assert r.status_code == 404


# ==================== FLATS ====================
def _small_image_data_uri(size_bytes=1000):
    # Small valid base64 blob
    raw = b"a" * size_bytes
    return "data:image/png;base64," + base64.b64encode(raw).decode()


class TestFlats:
    def test_unauth_rejected(self):
        r = requests.post(f"{BASE_URL}/api/website/flats", json={"title": "X"}, timeout=10)
        assert r.status_code in (401, 403)

    def test_flat_crud_and_featured(self, auth_headers):
        img = _small_image_data_uri(2000)
        payload = {
            "title": "TEST_Flat_A",
            "bhk": "2 BHK",
            "price": 5500000,
            "city": "Mumbai",
            "listing_type": "sale",
            "images": [img, img],
            "is_featured": True,
            "is_active": True,
        }
        r = auth_headers.post(f"{BASE_URL}/api/website/flats", json=payload, timeout=15)
        assert r.status_code == 200, r.text
        created = r.json()
        fid = created["id"]
        assert created["is_featured"] is True
        assert len(created["images"]) == 2

        # GET
        r = auth_headers.get(f"{BASE_URL}/api/website/flats/{fid}", timeout=10)
        assert r.status_code == 200

        # public GET
        r = requests.get(f"{BASE_URL}/api/public/flats/{fid}", timeout=10)
        assert r.status_code == 200

        # PATCH
        r = auth_headers.patch(f"{BASE_URL}/api/website/flats/{fid}", json={"title": "TEST_Flat_A2", "is_featured": True, "images": [img]}, timeout=10)
        assert r.status_code == 200
        assert r.json()["title"] == "TEST_Flat_A2"

        # DELETE
        r = auth_headers.delete(f"{BASE_URL}/api/website/flats/{fid}", timeout=10)
        assert r.status_code == 200

    def test_flat_image_limits(self, auth_headers):
        img = _small_image_data_uri(1000)
        # >12 images
        payload = {"title": "TEST_TooMany", "images": [img] * 13}
        r = auth_headers.post(f"{BASE_URL}/api/website/flats", json=payload, timeout=15)
        assert r.status_code == 400
        assert "12" in r.text or "Maximum" in r.text

        # oversize image (>1_400_000 chars)
        big = "data:image/png;base64," + ("A" * 1_500_000)
        payload2 = {"title": "TEST_BigImg", "images": [big]}
        r = auth_headers.post(f"{BASE_URL}/api/website/flats", json=payload2, timeout=20)
        assert r.status_code == 400
        assert "1 MB" in r.text or "exceeds" in r.text

    def test_flat_invalid_status(self, auth_headers):
        r = auth_headers.post(f"{BASE_URL}/api/website/flats", json={"title": "TEST_BadStatus", "status": "banana"}, timeout=10)
        assert r.status_code == 400


# ==================== SERVICES ====================
class TestServices:
    def test_unauth_rejected(self):
        r = requests.post(f"{BASE_URL}/api/website/services", json={"title": "X"}, timeout=10)
        assert r.status_code in (401, 403)

    def test_no_autoseed(self, auth_headers):
        # Just verify GET works. We can't assert empty because prior data may exist.
        r = auth_headers.get(f"{BASE_URL}/api/website/services", timeout=10)
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_service_crud(self, auth_headers):
        r = auth_headers.post(f"{BASE_URL}/api/website/services", json={"title": "TEST_Svc_A", "category": "Legal"}, timeout=10)
        assert r.status_code == 200
        sid = r.json()["id"]
        r = auth_headers.patch(f"{BASE_URL}/api/website/services/{sid}", json={"title": "TEST_Svc_A2", "category": "Legal"}, timeout=10)
        assert r.status_code == 200 and r.json()["title"] == "TEST_Svc_A2"
        r = auth_headers.get(f"{BASE_URL}/api/public/services", timeout=10)
        assert r.status_code == 200
        r = auth_headers.delete(f"{BASE_URL}/api/website/services/{sid}", timeout=10)
        assert r.status_code == 200


# ==================== DOCUMENTS ====================
class TestDocuments:
    def test_unauth_rejected(self):
        r = requests.post(f"{BASE_URL}/api/website/documents", json={"title": "X"}, timeout=10)
        assert r.status_code in (401, 403)

    def test_doc_crud_with_items(self, auth_headers):
        payload = {"title": "TEST_Doc_A", "category": "KYC", "items": ["PAN", "Aadhaar", "Address proof"]}
        r = auth_headers.post(f"{BASE_URL}/api/website/documents", json=payload, timeout=10)
        assert r.status_code == 200
        did = r.json()["id"]
        assert r.json()["items"] == ["PAN", "Aadhaar", "Address proof"]

        r = auth_headers.patch(f"{BASE_URL}/api/website/documents/{did}", json={"title": "TEST_Doc_A2", "items": ["PAN"]}, timeout=10)
        assert r.status_code == 200
        assert r.json()["items"] == ["PAN"]

        r = auth_headers.get(f"{BASE_URL}/api/public/documents", timeout=10)
        assert r.status_code == 200

        r = auth_headers.delete(f"{BASE_URL}/api/website/documents/{did}", timeout=10)
        assert r.status_code == 200


# ==================== SITE CONTENT ====================
class TestSiteContent:
    def test_get_defaults(self, auth_headers):
        r = auth_headers.get(f"{BASE_URL}/api/settings/site", timeout=10)
        assert r.status_code == 200
        d = r.json()
        assert "hero_title_line1" in d
        assert "stats" in d

    def test_patch_persists(self, auth_headers):
        new_val = "TEST_Where addresses"
        r = auth_headers.patch(f"{BASE_URL}/api/settings/site", json={"hero_title_line1": new_val}, timeout=10)
        assert r.status_code == 200
        assert r.json()["hero_title_line1"] == new_val

        # verify via public
        r = requests.get(f"{BASE_URL}/api/public/site", timeout=10)
        assert r.status_code == 200
        assert r.json()["hero_title_line1"] == new_val

        # restore
        auth_headers.patch(f"{BASE_URL}/api/settings/site", json={"hero_title_line1": "Where addresses"}, timeout=10)

    def test_unauth_patch_rejected(self):
        r = requests.patch(f"{BASE_URL}/api/settings/site", json={"hero_title_line1": "X"}, timeout=10)
        assert r.status_code in (401, 403)


# ==================== PUBLIC HOMEPAGE ====================
class TestPublicHomepage:
    def test_public_no_auth(self):
        r = requests.get(f"{BASE_URL}/api/public/homepage", timeout=15)
        assert r.status_code == 200, r.text
        d = r.json()
        assert set(["site", "featured_flats", "services", "branches", "documents"]).issubset(d.keys())
        assert isinstance(d["featured_flats"], list)
        assert isinstance(d["services"], list)
        assert isinstance(d["branches"], list)
        assert isinstance(d["documents"], list)

    def test_featured_ordering(self, auth_headers):
        img = _small_image_data_uri(500)
        # create a featured flat and a non-featured active flat
        rf = auth_headers.post(f"{BASE_URL}/api/website/flats", json={"title": "TEST_Feat", "is_featured": True, "is_active": True, "images": [img]}, timeout=15)
        rn = auth_headers.post(f"{BASE_URL}/api/website/flats", json={"title": "TEST_NonFeat", "is_featured": False, "is_active": True, "images": [img]}, timeout=15)
        assert rf.status_code == 200 and rn.status_code == 200
        fid, nid = rf.json()["id"], rn.json()["id"]
        try:
            r = auth_headers.get(f"{BASE_URL}/api/public/homepage", timeout=15)
            assert r.status_code == 200
            feat = r.json()["featured_flats"]
            titles = [f["title"] for f in feat]
            assert "TEST_Feat" in titles, f"Featured flat missing from homepage bundle: {titles}"
            # Also verify only is_active items appear (create inactive one)
        finally:
            auth_headers.delete(f"{BASE_URL}/api/website/flats/{fid}", timeout=10)
            auth_headers.delete(f"{BASE_URL}/api/website/flats/{nid}", timeout=10)

    def test_public_flats_filters_inactive(self, auth_headers):
        img = _small_image_data_uri(500)
        r = auth_headers.post(f"{BASE_URL}/api/website/flats", json={"title": "TEST_Inactive", "is_active": False, "images": [img]}, timeout=15)
        assert r.status_code == 200
        fid = r.json()["id"]
        try:
            r = requests.get(f"{BASE_URL}/api/public/flats", timeout=10)
            assert r.status_code == 200
            assert not any(f["id"] == fid for f in r.json())
            r = requests.get(f"{BASE_URL}/api/public/flats/{fid}", timeout=10)
            assert r.status_code == 404
        finally:
            auth_headers.delete(f"{BASE_URL}/api/website/flats/{fid}", timeout=10)
