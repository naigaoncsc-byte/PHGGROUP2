"""Iteration 22 — Data Centre (Excel export / import) backend tests."""
import os, io, csv, random
import pytest
import requests
from openpyxl import load_workbook, Workbook

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://hub-real-estate.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"

SUPER = {"email": "admin@propertyhubs.com", "password": "PhG@2026#Launch!7Q"}
MGR = {"email": "TEST_mgr_iter16@propertyhubs.com", "password": "TestPass@2026#"}

ALL_MODULES = ["properties", "listings", "leads", "follow_ups", "site_visits", "meetings",
               "customers", "staff", "attendance", "leaves", "legal", "bills", "website", "reports"]

# --- fixtures ---------------------------------------------------------------
@pytest.fixture(scope="module")
def super_client():
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json=SUPER, timeout=15)
    assert r.status_code == 200, r.text
    return s

@pytest.fixture(scope="module")
def mgr_client():
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json=MGR, timeout=15)
    if r.status_code != 200:
        pytest.skip(f"Manager login failed: {r.text}")
    return s

@pytest.fixture(scope="module")
def super_name(super_client):
    me = super_client.get(f"{API}/auth/me").json()
    return me.get("name") or "Super Admin"


# --- /data/modules ----------------------------------------------------------
def test_modules_super_admin(super_client):
    r = super_client.get(f"{API}/data/modules")
    assert r.status_code == 200
    mods = r.json()["modules"]
    keys = [m["key"] for m in mods]
    assert len(mods) == 14
    for k in ALL_MODULES:
        assert k in keys, f"missing {k}"
    rep = next(m for m in mods if m["key"] == "reports")
    assert rep["importable"] is False
    legal = next(m for m in mods if m["key"] == "legal")
    assert len(legal["sheets"]) == 2
    web = next(m for m in mods if m["key"] == "website")
    assert len(web["sheets"]) == 4

def test_modules_manager_forbidden(mgr_client):
    r = mgr_client.get(f"{API}/data/modules")
    assert r.status_code == 403


# --- exports per module -----------------------------------------------------
@pytest.mark.parametrize("mod", ALL_MODULES)
def test_export_period_all(super_client, mod):
    r = super_client.get(f"{API}/data/export.xlsx", params={"module": mod, "period": "all"}, timeout=30)
    assert r.status_code == 200, f"{mod}: {r.status_code} {r.text[:200]}"
    assert "spreadsheetml" in r.headers.get("content-type", "")
    wb = load_workbook(io.BytesIO(r.content), read_only=True, data_only=True)
    if mod == "reports":
        # 5 summary sheets
        assert len(wb.sheetnames) == 5, wb.sheetnames
    else:
        # first cell must be "ID"
        ws = wb[wb.sheetnames[0]]
        first_row = next(ws.iter_rows(min_row=1, max_row=1, values_only=True))
        assert first_row[0] == "ID", f"{mod} first header != ID: {first_row[:3]}"
    if mod == "legal":
        assert set(wb.sheetnames) == {"Agreements", "Quotations"}, wb.sheetnames
    if mod == "website":
        assert len(wb.sheetnames) == 4

@pytest.mark.parametrize("period", ["month", "quarter", "year"])
def test_export_periods_leads(super_client, period):
    r = super_client.get(f"{API}/data/export.xlsx", params={"module": "leads", "period": period}, timeout=30)
    assert r.status_code == 200

def test_export_custom_missing_dates(super_client):
    r = super_client.get(f"{API}/data/export.xlsx", params={"module": "leads", "period": "custom"})
    assert r.status_code == 400

def test_export_custom_narrow_range(super_client):
    # Narrow future range → should return 200 with just header row
    r = super_client.get(f"{API}/data/export.xlsx", params={"module": "leads", "period": "custom",
                                                            "date_from": "2099-01-01", "date_to": "2099-01-02"})
    assert r.status_code == 200
    wb = load_workbook(io.BytesIO(r.content), read_only=True, data_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    assert len(rows) == 1  # only header

def test_export_unknown_module(super_client):
    r = super_client.get(f"{API}/data/export.xlsx", params={"module": "nope", "period": "all"})
    assert r.status_code == 404

def test_export_manager_forbidden(mgr_client):
    r = mgr_client.get(f"{API}/data/export.xlsx", params={"module": "leads", "period": "all"})
    assert r.status_code == 403


# --- leads round-trip -------------------------------------------------------
@pytest.fixture(scope="module")
def leads_workbook(super_client):
    r = super_client.get(f"{API}/data/export.xlsx", params={"module": "leads", "period": "all"}, timeout=30)
    assert r.status_code == 200
    return r.content

def _load(bytes_):
    return load_workbook(io.BytesIO(bytes_), data_only=True)

def test_leads_import_round_trip(super_client, leads_workbook, super_name):
    wb = _load(leads_workbook)
    ws = wb.active
    headers = [c.value for c in ws[1]]
    notes_col = headers.index("Notes") + 1
    name_col = headers.index("Name") + 1
    assigned_col = headers.index("Assigned to") + 1
    phone_col = headers.index("Phone") + 1
    stage_col = headers.index("Stage") + 1
    assert ws.max_row >= 2, "need at least one existing lead"

    # modify Notes of first data row
    marker = "TEST_DX_NOTE_UPDATE"
    ws.cell(row=2, column=notes_col).value = marker

    # append new row
    new_row = [None] * len(headers)
    new_phone = f"9{random.randint(100000000, 999999999)}"
    new_row[name_col - 1] = "TEST_DX Lead"
    new_row[phone_col - 1] = new_phone
    new_row[stage_col - 1] = "contacted"
    new_row[assigned_col - 1] = super_name
    ws.append(new_row)

    buf = io.BytesIO(); wb.save(buf); buf.seek(0)
    files = {"file": ("leads.xlsx", buf.getvalue(),
                      "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
    r = super_client.post(f"{API}/data/import", params={"module": "leads"}, files=files, timeout=60)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["created"] == 1, data
    assert data["updated"] >= 1, data

    # verify new lead exists
    q = super_client.get(f"{API}/leads", params={"search": "TEST_DX"}).json()
    items = q.get("items") if isinstance(q, dict) else q
    assert items and len(items) >= 1
    lead = next((l for l in items if l.get("name") == "TEST_DX Lead"), None)
    assert lead is not None
    assert lead.get("lead_code", "").startswith("LD-")
    assert lead.get("assigned_to")  # resolved
    _test_leads_import_round_trip_cleanup.new_id = lead["id"]

    # verify update persisted on existing row
    existing_id = str(ws.cell(row=2, column=1).value)
    got = super_client.get(f"{API}/leads/{existing_id}/detail")
    assert got.status_code == 200, got.text
    body = got.json()
    lead_obj = body.get("lead", body)
    assert lead_obj.get("notes") == marker

    # idempotency: re-import same file → created 0, updated N
    files2 = {"file": ("leads.xlsx", buf.getvalue(),
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
    r2 = super_client.post(f"{API}/data/import", params={"module": "leads"}, files=files2, timeout=60)
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["created"] == 0, d2
    assert d2["updated"] >= 2, d2

def _test_leads_import_round_trip_cleanup():
    pass
_test_leads_import_round_trip_cleanup.new_id = None


# --- customers / staff / listings via CSV ----------------------------------
def _csv_bytes(rows):
    out = io.StringIO()
    csv.writer(out).writerows(rows)
    return out.getvalue().encode("utf-8-sig")

def test_customers_import_csv(super_client):
    rows = [["Name", "Phone", "Email", "Customer type"],
            ["TEST_DX Cust", "9000098765", "test_dx_cust@example.com", "buyer"]]
    files = {"file": ("customers.csv", _csv_bytes(rows), "text/csv")}
    r = super_client.post(f"{API}/data/import", params={"module": "customers"}, files=files)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["created"] == 1
    # re-import → updated 1
    files = {"file": ("customers.csv", _csv_bytes(rows), "text/csv")}
    r2 = super_client.post(f"{API}/data/import", params={"module": "customers"}, files=files)
    d2 = r2.json()
    assert d2["created"] == 0 and d2["updated"] == 1

def test_staff_import_csv(super_client):
    suffix = random.randint(100000, 999999)
    rows = [["Name", "Email", "Phone", "Role"],
            [f"TEST_DX Staff {suffix}", f"test_dx_staff_{suffix}@example.com", f"9000{suffix}", "sales_executive"]]
    files = {"file": ("staff.csv", _csv_bytes(rows), "text/csv")}
    r = super_client.post(f"{API}/data/import", params={"module": "staff"}, files=files)
    assert r.status_code == 200, r.text
    assert r.json()["created"] == 1

def test_listings_import_csv(super_client):
    rows = [["Title", "Property type", "Purpose", "City", "Price"],
            ["TEST_DX Flat", "flat", "sale", "Pune", "5000000"]]
    files = {"file": ("listings.csv", _csv_bytes(rows), "text/csv")}
    r = super_client.post(f"{API}/data/import", params={"module": "listings"}, files=files)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["created"] == 1
    # verify listing_code assigned
    q = super_client.get(f"{API}/listings", params={"search": "TEST_DX"}).json()
    items = q.get("items") if isinstance(q, dict) else q
    assert items and items[0].get("listing_code", "").startswith("LS-") or items[0].get("listing_code")


# --- attendance staff resolution -------------------------------------------
def test_attendance_unknown_staff_error(super_client):
    rows = [["Staff", "Date", "Status"],
            ["Nobody Unknown TEST_DX", "01-01-2026", "present"]]
    files = {"file": ("att.csv", _csv_bytes(rows), "text/csv")}
    r = super_client.post(f"{API}/data/import", params={"module": "attendance"}, files=files)
    assert r.status_code == 200
    d = r.json()
    assert d["created"] == 0
    assert d["error_count"] >= 1
    assert any("staff" in e.lower() and "not found" in e.lower() for e in d["errors"])


# --- follow_ups lead resolution --------------------------------------------
def test_follow_ups_unknown_lead_error(super_client):
    # Use a code with digits unlikely to match any existing lead phone
    rows = [["Lead code", "Stage", "Follow-up date"],
            ["LD-NOMATCH-0000000001", "contacted", "01-01-2026"]]
    files = {"file": ("fu.csv", _csv_bytes(rows), "text/csv")}
    r = super_client.post(f"{API}/data/import", params={"module": "follow_ups"}, files=files)
    assert r.status_code == 200
    d = r.json()
    assert d["created"] == 0
    assert d["error_count"] >= 1


# --- website multi-sheet ---------------------------------------------------
def test_website_multi_sheet_wrong_name_skipped(super_client):
    suffix = random.randint(100000, 999999)
    wb = Workbook()
    ws = wb.active; ws.title = "Branches"
    ws.append(["Name", "Branch code", "City"]); ws.append([f"TEST_DX Branch {suffix}", f"TDX{suffix}", "Pune"])
    ws2 = wb.create_sheet("BadSheetName")
    ws2.append(["Name"]); ws2.append(["irrelevant"])
    buf = io.BytesIO(); wb.save(buf); buf.seek(0)
    files = {"file": ("web.xlsx", buf.getvalue(),
                      "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
    r = super_client.post(f"{API}/data/import", params={"module": "website"}, files=files)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["created"] >= 1
    assert any("skipped" in e.lower() for e in d["errors"])


# --- legal agreements ------------------------------------------------------
def test_legal_agreements_new(super_client):
    suffix = random.randint(100000, 999999)
    wb = Workbook()
    ws = wb.active; ws.title = "Agreements"
    ws.append(["Agreement no", "Type", "First party", "Second party"])
    ws.append([f"TESTDX-AGR-{suffix}", "sale", "TEST_DX First", "TEST_DX Second"])
    ws2 = wb.create_sheet("Quotations")
    ws2.append(["Quotation no"]) # empty (no data)
    buf = io.BytesIO(); wb.save(buf); buf.seek(0)
    files = {"file": ("legal.xlsx", buf.getvalue(),
                      "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
    r = super_client.post(f"{API}/data/import", params={"module": "legal"}, files=files)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["created"] >= 1


# --- bills -----------------------------------------------------------------
def test_bills_new(super_client):
    suffix = random.randint(100000, 999999)
    rows = [["Bill no", "Customer", "Customer mobile", "Final payable"],
            [f"TESTDX-BILL-{suffix}", "TEST_DX Customer", "9000022222", "100000"]]
    files = {"file": ("bills.csv", _csv_bytes(rows), "text/csv")}
    r = super_client.post(f"{API}/data/import", params={"module": "bills"}, files=files)
    assert r.status_code == 200, r.text
    assert r.json()["created"] == 1


# --- reports import rejected ----------------------------------------------
def test_reports_import_rejected(super_client):
    files = {"file": ("x.csv", _csv_bytes([["A"], ["1"]]), "text/csv")}
    r = super_client.post(f"{API}/data/import", params={"module": "reports"}, files=files)
    assert r.status_code == 400


# --- RBAC on import --------------------------------------------------------
def test_import_manager_forbidden(mgr_client):
    files = {"file": ("x.csv", _csv_bytes([["Name"], ["y"]]), "text/csv")}
    r = mgr_client.post(f"{API}/data/import", params={"module": "leads"}, files=files)
    assert r.status_code == 403


# --- cleanup (zz to run last) ---------------------------------------------
def test_zz_cleanup(super_client):
    # delete leads created by TEST_DX
    q = super_client.get(f"{API}/leads", params={"search": "TEST_DX"}).json()
    items = q.get("items") if isinstance(q, dict) else q or []
    for l in items or []:
        if "TEST_DX" in (l.get("name") or "") or "TEST_DX" in (l.get("notes") or ""):
            super_client.delete(f"{API}/leads/{l['id']}")
    # customers
    q = super_client.get(f"{API}/customers", params={"search": "TEST_DX"}).json()
    items = q.get("items") if isinstance(q, dict) else q or []
    for c in items or []:
        if "TEST_DX" in (c.get("name") or ""):
            super_client.delete(f"{API}/customers/{c['id']}")
    # listings
    q = super_client.get(f"{API}/listings", params={"search": "TEST_DX"}).json()
    items = q.get("items") if isinstance(q, dict) else q or []
    for l in items or []:
        if "TEST_DX" in (l.get("title") or ""):
            super_client.delete(f"{API}/listings/{l['id']}")
