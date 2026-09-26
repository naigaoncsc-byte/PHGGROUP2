"""Backend tests for Website Listings module (iteration 20)."""
import io
import os
import struct
import zlib
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://hub-real-estate.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"

ADMIN = {"email": "admin@propertyhubs.com", "password": "PhG@2026#Launch!7Q"}
MANAGER = {"email": "TEST_mgr_iter16@propertyhubs.com", "password": "TestPass@2026#"}
SALES = {"email": "TEST_sales_tasks@propertyhubs.com", "password": "TestPass@2026#"}


def _tiny_png() -> bytes:
    # 1x1 red PNG generated procedurally
    sig = b"\x89PNG\r\n\x1a\n"
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    raw = b"\x00\xff\x00\x00"
    idat = zlib.compress(raw)
    return sig + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def _login(creds):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json=creds, timeout=15)
    assert r.status_code == 200, f"login failed for {creds['email']}: {r.status_code} {r.text}"
    return s


@pytest.fixture(scope="module")
def admin():
    return _login(ADMIN)


@pytest.fixture(scope="module")
def manager():
    return _login(MANAGER)


@pytest.fixture(scope="module")
def sales():
    return _login(SALES)


@pytest.fixture(scope="module")
def created_ids():
    ids = []
    yield ids
    # cleanup with admin
    try:
        s = _login(ADMIN)
        for i in ids:
            s.delete(f"{API}/listings/{i}", timeout=10)
    except Exception as e:
        print("cleanup err", e)


# ---- meta ----
def test_meta(admin):
    r = admin.get(f"{API}/listings/meta")
    assert r.status_code == 200
    d = r.json()
    for k in ("can_view", "can_create", "can_edit", "can_archive", "property_types", "purposes", "statuses", "cities"):
        assert k in d
    assert d["can_view"] and d["can_create"] and d["can_edit"] and d["can_archive"]
    assert "flat" in d["property_types"]
    assert "sale" in d["purposes"] and "rent" in d["purposes"]


def test_permissions_listings_module(admin):
    r = admin.get(f"{API}/permissions")
    assert r.status_code == 200
    j = r.json()
    mods = j.get("modules") if isinstance(j, dict) else j
    assert "listings" in (mods or []) or any(m == "listings" for m in (mods or []))


# ---- create ----
def test_create_publish_sale(admin, created_ids):
    payload = {
        "title": "TEST_ Sale Andheri Sea Flat", "property_type": "flat", "purpose": "sale",
        "project_name": "TEST Proj", "builder_name": "TEST Builder", "location": "Andheri West",
        "city": "Mumbai", "carpet_area": 850, "configuration": "2 BHK", "floor": "10", "total_floors": "20",
        "furnishing": "semi_furnished", "parking": "1", "possession_status": "ready_to_move",
        "description": "test", "amenities": ["Pool", "Gym"], "photos": [], "video_link": "",
        "price": 18500000, "maintenance_charges": 3000, "rera_number": "P51234", "featured": True,
    }
    r = admin.post(f"{API}/listings?publish=true", json=payload)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["status"] == "published"
    assert d["listing_code"].startswith("PH-L-")
    assert d.get("featured") is True
    created_ids.append(d["id"])


def test_create_draft_rent(admin, created_ids):
    payload = {
        "title": "TEST_ Office Rent Vasai", "property_type": "office", "purpose": "rent",
        "location": "Vasai East", "city": "Vasai", "price": 35000,
    }
    r = admin.post(f"{API}/listings", json=payload)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["status"] == "draft"
    created_ids.append(d["id"])


def test_publish_price_zero_fails(admin):
    payload = {"title": "TEST_ zero price", "property_type": "flat", "purpose": "sale", "price": 0}
    r = admin.post(f"{API}/listings?publish=true", json=payload)
    assert r.status_code == 400


# ---- public search ----
def test_public_search_andheri_sale(admin, created_ids):
    # depends on the sale created above
    r = requests.get(f"{API}/public/listings", params={"q": "andheri"})
    assert r.status_code == 200
    d = r.json()
    assert d["total"] >= 1
    ids = [i["id"] for i in d["items"]]
    assert created_ids[0] in ids
    # never contains drafts
    for it in d["items"]:
        assert it.get("status", "published") == "published"


def test_public_search_rent_vasai_hidden_when_draft(created_ids):
    r = requests.get(f"{API}/public/listings", params={"q": "vasai", "purpose": "rent"})
    assert r.status_code == 200
    d = r.json()
    assert created_ids[1] not in [i["id"] for i in d["items"]]


def test_publish_rent_then_search(admin, created_ids):
    rid = created_ids[1]
    r = admin.patch(f"{API}/listings/{rid}/status", json={"status": "published"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "published"
    r = requests.get(f"{API}/public/listings", params={"q": "vasai", "purpose": "rent"})
    assert r.status_code == 200
    assert r.json()["total"] >= 1


def test_public_filters_combined(created_ids):
    r = requests.get(f"{API}/public/listings", params={"q": "vasai", "purpose": "rent", "property_type": "office", "min_price": 1000, "max_price": 100000})
    assert r.status_code == 200
    assert r.json()["total"] >= 1


def test_public_sort_price(admin, created_ids):
    r = requests.get(f"{API}/public/listings", params={"sort": "price_asc", "purpose": "sale"})
    assert r.status_code == 200
    prices = [i["price"] for i in r.json()["items"]]
    assert prices == sorted(prices)


def test_public_unknown_q_zero():
    r = requests.get(f"{API}/public/listings", params={"q": "zzznoexistlocxyz"})
    assert r.status_code == 200
    assert r.json()["total"] == 0


# ---- update / price change ----
def test_update_price_reflects_public(admin, created_ids):
    sid = created_ids[0]
    # fetch existing
    cur = admin.get(f"{API}/listings/{sid}").json()
    body = {k: cur.get(k) for k in ["title","property_type","purpose","project_name","builder_name","address","location","city","carpet_area","configuration","floor","total_floors","furnishing","parking","possession_status","description","amenities","photos","video_link","price","maintenance_charges","rera_number","featured"]}
    body["price"] = 19999999
    r = admin.put(f"{API}/listings/{sid}", json=body)
    assert r.status_code == 200, r.text
    pd = requests.get(f"{API}/public/listings/{sid}").json()
    assert pd["price"] == 19999999


def test_put_unpublish(admin, created_ids):
    sid = created_ids[0]
    cur = admin.get(f"{API}/listings/{sid}").json()
    body = {k: cur.get(k) for k in ["title","property_type","purpose","project_name","builder_name","address","location","city","carpet_area","configuration","floor","total_floors","furnishing","parking","possession_status","description","amenities","photos","video_link","price","maintenance_charges","rera_number","featured"]}
    r = admin.put(f"{API}/listings/{sid}?publish=false", json=body)
    assert r.status_code == 200
    assert r.json()["status"] == "unpublished"
    # public detail 404
    r2 = requests.get(f"{API}/public/listings/{sid}")
    assert r2.status_code == 404
    # not in list
    r3 = requests.get(f"{API}/public/listings", params={"q": "andheri"})
    assert sid not in [i["id"] for i in r3.json()["items"]]
    # republish for further tests
    admin.patch(f"{API}/listings/{sid}/status", json={"status": "published"})


def test_patch_archived_then_publish_zero_price(admin, created_ids):
    rid = created_ids[1]
    r = admin.patch(f"{API}/listings/{rid}/status", json={"status": "archived"})
    assert r.status_code == 200
    # create zero-price and try publish
    payload = {"title": "TEST_ zero pub", "property_type": "flat", "purpose": "sale", "price": 0}
    c = admin.post(f"{API}/listings", json=payload).json()
    created_ids.append(c["id"])
    r2 = admin.patch(f"{API}/listings/{c['id']}/status", json={"status": "published"})
    assert r2.status_code == 400
    # restore rent listing
    admin.patch(f"{API}/listings/{rid}/status", json={"status": "published"})


# ---- admin list ----
def test_admin_list_counts(admin):
    r = admin.get(f"{API}/listings", params={"status": "all"})
    assert r.status_code == 200
    d = r.json()
    assert "items" in d and "counts" in d
    for s in ("draft", "published", "unpublished", "archived", "all"):
        assert s in d["counts"]


# ---- upload ----
def test_upload_image(admin):
    files = {"file": ("t.png", _tiny_png(), "image/png")}
    r = admin.post(f"{API}/listings/upload", files=files)
    assert r.status_code == 200, r.text
    d = r.json()
    assert "url" in d and "token" in d
    r2 = requests.get(d["url"])
    assert r2.status_code == 200
    assert "image" in r2.headers.get("content-type", "")


def test_upload_non_image(admin):
    files = {"file": ("t.txt", b"hello", "text/plain")}
    r = admin.post(f"{API}/listings/upload", files=files)
    assert r.status_code == 400


# ---- RBAC ----
def test_sales_rbac(sales):
    r = sales.get(f"{API}/listings/meta")
    assert r.status_code == 200
    d = r.json()
    assert d["can_create"] is True
    assert d["can_edit"] is False
    assert d["can_archive"] is False
    # publish forbidden
    payload = {"title": "TEST_ sales attempt", "property_type": "flat", "purpose": "sale", "price": 100000}
    r = sales.post(f"{API}/listings?publish=true", json=payload)
    assert r.status_code == 403
    # draft OK
    r = sales.post(f"{API}/listings", json=payload)
    assert r.status_code == 200, r.text
    lid = r.json()["id"]
    # patch published forbidden
    r2 = sales.patch(f"{API}/listings/{lid}/status", json={"status": "published"})
    assert r2.status_code == 403
    r3 = sales.patch(f"{API}/listings/{lid}/status", json={"status": "archived"})
    assert r3.status_code == 403
    # cleanup
    _login(ADMIN).delete(f"{API}/listings/{lid}")


def test_manager_rbac(manager, created_ids):
    r = manager.get(f"{API}/listings/meta")
    assert r.status_code == 200
    d = r.json()
    assert d["can_edit"] is True
    assert d["can_archive"] is False
    # try archive on the sale listing -> 403
    sid = created_ids[0]
    r2 = manager.patch(f"{API}/listings/{sid}/status", json={"status": "archived"})
    assert r2.status_code == 403
    # publish/unpublish OK - unpublish then republish
    r3 = manager.patch(f"{API}/listings/{sid}/status", json={"status": "unpublished"})
    assert r3.status_code == 200
    r4 = manager.patch(f"{API}/listings/{sid}/status", json={"status": "published"})
    assert r4.status_code == 200


def test_delete_only_super(manager, created_ids):
    # manager cannot hard delete
    sid = created_ids[0]
    r = manager.delete(f"{API}/listings/{sid}")
    assert r.status_code == 403


# ---- homepage featured ----
def test_homepage_featured(created_ids):
    r = requests.get(f"{API}/public/homepage")
    assert r.status_code == 200
    d = r.json()
    ff = d.get("featured_flats") or []
    assert len(ff) >= 1
    # featured=True should come first
    if len(ff) > 1:
        featured_flags = [bool(x.get("is_featured")) for x in ff]
        # Non-increasing
        for i in range(len(featured_flags) - 1):
            assert featured_flags[i] >= featured_flags[i + 1]
    for x in ff:
        for k in ("id", "title", "images", "listing_type", "price"):
            assert k in x
