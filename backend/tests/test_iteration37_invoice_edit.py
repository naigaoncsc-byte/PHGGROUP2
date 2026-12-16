# Iteration 37: Sale Bill / Invoice — edit invoice, company & bank snapshots, line items, QR, history, permissions, PDF + DOCX; + Meta Ads retest
import base64
import io
import os
import uuid

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
ADMIN = ("admin@propertyhubs.com", "PhG@2026#Launch!7Q")
MGR = ("test_mgr_a@propertyhubs.com", "TestPass@2026#")
TC = ("test_tc_a@propertyhubs.com", "TestPass@2026#")
LOC = {"lat": 19.391, "lng": 72.8397, "accuracy": 20, "address": "Test"}
BILL_EDIT = "6ab574c7f06bdee9a02c5790"   # PH/SALE/2026/0001 verified
BILL_LEGACY = "6ab574dbf06bdee9a02c5791"  # PH/SALE/2026/0002 legacy
LISTING_ID = "6ab6ba472b3976ba4b40dd56"  # status unpublished
AVAIL_PROP = "6a4fe05f84a9b34c58af7dd7"  # property status available
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
ST: dict = {"drafts": []}
EDITABLE = ["bill_no", "bill_date", "customer_name", "customer_mobile", "customer_email", "customer_address", "builder_name", "builder_company",
            "project_name", "flat_number", "total_agreement_value", "brokerage_pct", "brokerage_amount", "documentation_charges", "other_charges",
            "discount", "tax_gst", "amount_received", "booking_amount", "down_payment", "loan_amount", "terms", "remarks", "items", "company", "bank",
            "customer_gstin", "due_date", "reference_number"]


def _login(email, pw):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": pw, "location": LOC}, timeout=30)
    assert r.status_code == 200, f"{email}: {r.status_code} {r.text}"
    return s


def _body(b, **over):
    out = {k: b.get(k) for k in EDITABLE if k in b}
    out.update(over)
    return out


def _defaults():
    roles = ["super_admin", "admin", "senior_manager", "manager", "accountant", "legal", "document_executive"]
    return {"admin": {"edit_invoice": True, "edit_company_bank": False, "manage_company_defaults": True, "download": True},
            **{r: {"edit_invoice": False, "edit_company_bank": False, "manage_company_defaults": False, "download": True} for r in roles[2:]}}


@pytest.fixture(scope="module")
def admin():
    s = _login(*ADMIN)
    orig = s.get(f"{API}/bills/{BILL_EDIT}", timeout=30).json()
    ST["orig_edit"] = orig
    yield s
    # restore matrix to defaults
    s.put(f"{API}/bills-permissions", json={"matrix": _defaults()}, timeout=30)
    # restore bill 0001 content
    s.patch(f"{API}/bills/{BILL_EDIT}", json=_body(orig), timeout=30)
    for d in ST["drafts"]:
        s.delete(f"{API}/ads/drafts/{d}", timeout=30)


@pytest.fixture(scope="module")
def mgr():
    return _login(*MGR)


@pytest.fixture(scope="module")
def tc():
    return _login(*TC)


# ---------- permissions ----------
def test_me_permissions(admin, mgr, tc):
    p = admin.get(f"{API}/bills-me-permissions", timeout=30).json()["permissions"]
    assert all(p[a] for a in ("edit_invoice", "edit_company_bank", "manage_company_defaults", "download"))
    p = mgr.get(f"{API}/bills-me-permissions", timeout=30).json()["permissions"]
    assert p == {"edit_invoice": False, "edit_company_bank": False, "manage_company_defaults": False, "download": True}, p
    j = tc.get(f"{API}/bills-me-permissions", timeout=30).json()
    assert j["permissions"]["download"] is False and j["can_view"] is False
    assert tc.get(f"{API}/bills/{BILL_EDIT}", timeout=30).status_code == 403
    assert tc.get(f"{API}/bills/{BILL_EDIT}/docx", timeout=30).status_code == 403


def test_permissions_matrix(admin, mgr):
    r = admin.get(f"{API}/bills-permissions", timeout=30)
    assert r.status_code == 200
    j = r.json()
    assert [a["key"] for a in j["actions"]] == ["edit_invoice", "edit_company_bank", "manage_company_defaults", "download"]
    assert j["matrix"]["admin"]["edit_company_bank"] is False and j["matrix"]["admin"]["edit_invoice"] is True
    assert mgr.get(f"{API}/bills-permissions", timeout=30).status_code == 403
    assert mgr.put(f"{API}/bills-permissions", json={"matrix": j["matrix"]}, timeout=30).status_code == 403


def test_permission_enforcement_manager(admin, mgr):
    b = admin.get(f"{API}/bills/{BILL_EDIT}", timeout=30).json()
    assert mgr.patch(f"{API}/bills/{BILL_EDIT}", json=_body(b), timeout=30).status_code == 403
    m = _defaults(); m["manager"]["edit_invoice"] = True
    r = admin.put(f"{API}/bills-permissions", json={"matrix": m}, timeout=30)
    assert r.status_code == 200 and r.json()["matrix"]["manager"]["edit_invoice"] is True
    try:
        r = mgr.patch(f"{API}/bills/{BILL_EDIT}", json=_body(b, customer_name=b["customer_name"] + " X"), timeout=30)
        assert r.status_code == 200, r.text
        assert r.json()["customer_name"].endswith(" X")
        co = {**b["company"], "company_name": "TEST_Mgr Co"}
        r = mgr.patch(f"{API}/bills/{BILL_EDIT}", json=_body(b, company=co), timeout=30)
        assert r.status_code == 403 and "Company & Bank" in r.text, r.text
        bk = {**b["bank"], "bank_name": "TEST bank"}
        r = mgr.patch(f"{API}/bills/{BILL_EDIT}", json=_body(b, bank=bk), timeout=30)
        assert r.status_code == 403
        # manager without manage_company_defaults
        assert mgr.post(f"{API}/settings/bank-accounts", json={"account_holder": "TEST_x"}, timeout=30).status_code == 403
        assert mgr.post(f"{API}/settings/company-profiles", json={"company_name": "TEST_x"}, timeout=30).status_code == 403
    finally:
        r = admin.put(f"{API}/bills-permissions", json={"matrix": _defaults()}, timeout=30)
        assert r.json()["matrix"]["manager"]["edit_invoice"] is False
        admin.patch(f"{API}/bills/{BILL_EDIT}", json=_body(b), timeout=30)


# ---------- company & bank defaults CRUD ----------
def test_company_bank_crud(admin, mgr):
    j = admin.get(f"{API}/settings/company-profiles", timeout=30).json()
    assert {"profiles", "bank_accounts", "legacy_company", "can_manage"} <= set(j) and j["can_manage"] is True
    ST["default_profile"] = next(p["id"] for p in j["profiles"] if p["is_default"])
    ST["default_bank"] = next(p["id"] for p in j["bank_accounts"] if p["is_default"])
    r = admin.post(f"{API}/settings/bank-accounts", json={"account_holder": "TEST_Holder", "bank_name": "TEST Bank", "account_number": "999988887777", "ifsc": "TEST0001", "upi_id": "test@upi"}, timeout=30)
    assert r.status_code == 200, r.text
    bid = r.json()["id"]; assert r.json()["is_default"] is False
    r = admin.post(f"{API}/settings/company-profiles", json={"company_name": "TEST_Co Profile", "gstin": "27TEST"}, timeout=30)
    assert r.status_code == 200
    pid = r.json()["id"]
    try:
        r = admin.put(f"{API}/settings/bank-accounts/{bid}", json={"account_holder": "TEST_Holder2", "bank_name": "TEST Bank", "is_default": True}, timeout=30)
        assert r.status_code == 200 and r.json()["is_default"] is True
        j = admin.get(f"{API}/settings/company-profiles", timeout=30).json()
        assert [b["id"] for b in j["bank_accounts"] if b["is_default"]] == [bid]
        assert mgr.put(f"{API}/settings/bank-accounts/{bid}", json={"account_holder": "x"}, timeout=30).status_code == 403
        assert mgr.delete(f"{API}/settings/company-profiles/{pid}", timeout=30).status_code == 403
        r = admin.put(f"{API}/settings/company-profiles/{pid}", json={"company_name": "TEST_Co Profile 2"}, timeout=30)
        assert r.json()["company_name"] == "TEST_Co Profile 2"
    finally:
        # restore HDFC default
        hd = next(b for b in admin.get(f"{API}/settings/company-profiles", timeout=30).json()["bank_accounts"] if b["id"] == ST["default_bank"])
        admin.put(f"{API}/settings/bank-accounts/{ST['default_bank']}", json={**{k: hd.get(k) for k in ("label", "account_holder", "bank_name", "branch", "account_number", "ifsc", "account_type", "upi_id")}, "is_default": True}, timeout=30)
        assert admin.delete(f"{API}/settings/bank-accounts/{bid}", timeout=30).json()["ok"] is True
        assert admin.delete(f"{API}/settings/company-profiles/{pid}", timeout=30).json()["ok"] is True
    j = admin.get(f"{API}/settings/company-profiles", timeout=30).json()
    assert [b["id"] for b in j["bank_accounts"] if b["is_default"]] == [ST["default_bank"]]
    assert all(p["id"] != pid for p in j["profiles"])


# ---------- legacy flow ----------
def test_legacy_verification_flow(admin):
    b = admin.get(f"{API}/bills/{BILL_LEGACY}", timeout=30).json()
    if not b["verification_required"]:
        pytest.skip("bill 0002 already verified")
    for ext in ("pdf", "docx"):
        r = admin.get(f"{API}/bills/{BILL_LEGACY}/{ext}", timeout=30)
        assert r.status_code == 409 and r.json()["detail"]["code"] == "verification_required", r.text
    r = admin.patch(f"{API}/bills/{BILL_LEGACY}", json=_body(b, company=None), timeout=30)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "verification_required"
    co = {"company_name": "Property Hub Group", "office_address": "Vasai West", "mobile": "9999999999", "email": "test@example.com", "gstin": "27ABCDE1234F1Z5", "pan": "ABCDE1234F", "rera_number": "A51700000001", "signatory_name": "TEST Signatory"}
    bk = {"account_holder": "Property Hub Group", "bank_name": "HDFC Bank", "branch": "Vasai", "account_number": "50100012341234", "ifsc": "HDFC0000001", "account_type": "Current", "upi_id": "propertyhub@hdfcbank"}
    r = admin.patch(f"{API}/bills/{BILL_LEGACY}", json=_body(b, company=co, bank=bk), timeout=30)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["verification_required"] is False and j["details_verified_by"]
    assert len(j["edit_history"]) == 1
    ch = {c["field"]: c for c in j["edit_history"][0]["changes"]}
    assert "company.company_name" in ch
    assert ch["bank.account_number"]["to"].endswith("1234") and "50100012341234" not in str(j["edit_history"])
    assert j["qr_data_url"].startswith("data:image/png;base64")
    h = admin.get(f"{API}/bills/{BILL_LEGACY}/history", timeout=30).json()
    assert len(h["history"]) == 1


def test_legacy_downloads(admin):
    from docx import Document
    from pypdf import PdfReader
    b = admin.get(f"{API}/bills/{BILL_LEGACY}", timeout=30).json()
    r = admin.get(f"{API}/bills/{BILL_LEGACY}/pdf", timeout=60)
    assert r.status_code == 200, r.text[:300]
    assert 'Sale_Invoice_PH-SALE-2026-0002.pdf' in r.headers["content-disposition"]
    txt = "".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(r.content)).pages)
    assert b["company"]["company_name"] in txt and "Rupees" in txt and b["bank"]["bank_name"] in txt, txt[:800]
    r = admin.get(f"{API}/bills/{BILL_LEGACY}/docx", timeout=60)
    assert r.status_code == 200
    assert 'Sale_Invoice_PH-SALE-2026-0002.docx' in r.headers["content-disposition"]
    doc = Document(io.BytesIO(r.content))
    cells = " | ".join(c.text for t in doc.tables for row in t.rows for c in row.cells)
    assert b["company"]["company_name"] in cells and b["bank"]["bank_name"] in cells, cells[:800]


# ---------- edit invoice e2e ----------
def test_edit_items_totals_qr_history(admin):
    before_legacy = admin.get(f"{API}/bills/{BILL_LEGACY}", timeout=30).json()
    before_defaults = admin.get(f"{API}/settings/company-profiles", timeout=30).json()
    b = admin.get(f"{API}/bills/{BILL_EDIT}", timeout=30).json()
    items = [{"description": "Brokerage on sale of Flat 302", "qty": 1, "rate": 70000, "discount": 0, "tax_rate": 18},
             {"description": "Documentation charges", "qty": 1, "rate": 6000, "discount": 500, "tax_rate": 0}]
    r = admin.patch(f"{API}/bills/{BILL_EDIT}", json=_body(b, items=items), timeout=30)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["final_payable"] == 88100 and j["subtotal"] == 75500 and j["tax_total"] == 12600
    assert j["amount_in_words"] == "Rupees Eighty Eight Thousand One Hundred Only"
    assert j["balance_due"] == round(88100 - (j.get("amount_received") or 0), 2)
    rec = j.get("amount_received") or 0
    assert j["payment_status"] == ("paid" if rec >= 88100 else "partially_paid" if rec > 0 else "unpaid")
    qr0 = j["qr_data_url"]
    r = admin.patch(f"{API}/bills/{BILL_EDIT}", json=_body(j, bank={**j["bank"], "upi_id": "qa.test@icici"}), timeout=30)
    j2 = r.json()
    assert r.status_code == 200 and j2["qr_data_url"].startswith("data:image/png;base64") and j2["qr_data_url"] != qr0
    r = admin.patch(f"{API}/bills/{BILL_EDIT}", json=_body(j2, bank={**j2["bank"], "upi_id": ""}), timeout=30)
    assert r.json()["qr_data_url"] == ""
    j3 = r.json()
    r = admin.patch(f"{API}/bills/{BILL_EDIT}", json=_body(j3, company={**j3["company"], "company_name": "TEST_Renamed Co"}), timeout=30)
    j4 = r.json()
    last = j4["edit_history"][-1]["changes"]
    assert any(c["field"] == "company.company_name" and c["to"] == "TEST_Renamed Co" for c in last)
    h = admin.get(f"{API}/bills/{BILL_EDIT}/history", timeout=30).json()["history"]
    assert h[0]["at"] == j4["edit_history"][-1]["at"]
    # isolation
    after_legacy = admin.get(f"{API}/bills/{BILL_LEGACY}", timeout=30).json()
    assert after_legacy["company"] == before_legacy["company"] and after_legacy["bank"] == before_legacy["bank"]
    after_defaults = admin.get(f"{API}/settings/company-profiles", timeout=30).json()
    assert after_defaults["profiles"] == before_defaults["profiles"] and after_defaults["bank_accounts"] == before_defaults["bank_accounts"]
    # duplicate bill_no
    r = admin.patch(f"{API}/bills/{BILL_EDIT}", json=_body(j4, bill_no=after_legacy["bill_no"]), timeout=30)
    assert r.status_code in (400, 409), r.text


def test_create_bill_defaults_and_delete(admin):
    r = admin.post(f"{API}/bills", json={"customer_name": "TEST_QA New", "bill_date": "2026-12-15", "total_agreement_value": 1000000, "brokerage_pct": 1}, timeout=30)
    assert r.status_code == 200, r.text
    j = r.json()
    try:
        assert j["company"]["company_name"] == "Property Hub Group" and j["company"]["profile_id"]
        assert j["bank"]["bank_name"] == "HDFC Bank" and j["qr_data_url"].startswith("data:image/png")
        assert j["items"] == [] and j["edit_history"] == [] and j["final_payable"] == 10000
        assert j["verification_required"] is False
    finally:
        assert admin.delete(f"{API}/bills/{j['id']}", timeout=30).status_code == 200
    assert admin.get(f"{API}/bills/{j['id']}", timeout=30).status_code == 404


def test_assets_upload(admin):
    r = admin.post(f"{API}/bills/assets", files={"file": ("l.png", PNG, "image/png")}, data={"kind": "logo"}, timeout=30)
    assert r.status_code == 200, r.text
    assert r.json()["kind"] == "logo" and "/api/listings/media/" in r.json()["url"]
    r = admin.post(f"{API}/bills/assets", files={"file": ("l.png", PNG, "image/png")}, data={"kind": "invalid"}, timeout=30)
    assert r.status_code == 400


# ---------- Meta ads retest ----------
def _draft(admin, src="listing", pid=LISTING_ID):
    r = admin.post(f"{API}/ads/drafts", json={"property_source": src, "property_id": pid, "kind": "paid_campaign", "name": f"TEST_ad_{uuid.uuid4().hex[:6]}"}, timeout=30)
    assert r.status_code == 200, r.text
    ST["drafts"].append(r.json()["id"])
    return r.json()


def _approve(admin, d):
    u = f"{API}/ads/drafts/{d['id']}"
    admin.put(u, json={"budget": {"type": "daily", "amount": 300}, "destination": {"type": "lead_form"}, "ad_copy": {"languages": {"en": {"headline": "TEST", "primary_text": "TEST text"}}}}, timeout=30)
    r = admin.post(f"{u}/assets", files={"file": ("qa.png", PNG, "image/png")}, data={"asset_type": "photo", "label": "QA"}, timeout=30)
    a = r.json()["assets"][-1]
    admin.put(u, json={"selected_asset_ids": [a["id"]]}, timeout=30)
    r = admin.post(f"{u}/submit-review", json={}, timeout=30)
    assert r.status_code == 200, r.text
    r = admin.post(f"{u}/approve", json={}, timeout=30)
    assert r.status_code == 200, r.text
    return r.json()


def test_meta_connection(admin):
    j = admin.get(f"{API}/ads/connection", timeout=30).json()
    assert j["webhook_url"].endswith("/api/webhooks/meta-leads"), j.get("webhook_url")
    assert j["config"]["verify_token"] is False


def test_meta_http_destination(admin):
    d = _draft(admin)
    r = admin.put(f"{API}/ads/drafts/{d['id']}", json={"destination": {"type": "website", "url": "http://example.com"}}, timeout=30)
    assert r.status_code == 400


def test_meta_idempotency_scoping(admin):
    a, b = _approve(admin, _draft(admin, "property", AVAIL_PROP)), _approve(admin, _draft(admin, "property", AVAIL_PROP))
    key = f"QA_{uuid.uuid4().hex}"
    r = admin.post(f"{API}/ads/drafts/{a['id']}/publish", json={"confirm": True, "idempotency_key": key}, timeout=30)
    assert r.status_code == 200 and r.json()["result"]["mode"] == "test", r.text
    r = admin.post(f"{API}/ads/drafts/{b['id']}/publish", json={"confirm": True, "idempotency_key": key}, timeout=30)
    assert r.status_code == 409, r.text
    # older version: bump a, re-approve, reuse key
    u = f"{API}/ads/drafts/{a['id']}"
    admin.put(u, json={"budget": {"type": "daily", "amount": 400}}, timeout=30)
    admin.post(f"{u}/submit-review", json={}, timeout=30)
    admin.post(f"{u}/approve", json={}, timeout=30)
    r = admin.post(f"{u}/publish", json={"confirm": True, "idempotency_key": key}, timeout=30)
    assert r.status_code == 409, r.text


def test_meta_unavailable_property_blocked(admin):
    from dotenv import load_dotenv
    from pymongo import MongoClient
    from bson import ObjectId
    load_dotenv("/app/backend/.env")
    d = _draft(admin)
    u = f"{API}/ads/drafts/{d['id']}"
    admin.put(u, json={"budget": {"type": "daily", "amount": 300}, "destination": {"type": "lead_form"}, "ad_copy": {"languages": {"en": {"headline": "TEST", "primary_text": "TEST text"}}}}, timeout=30)
    db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    db.ad_campaigns.update_one({"_id": ObjectId(d["id"])}, {"$set": {"property_snapshot.availability": "sold"}})
    j = admin.get(u, timeout=30).json()
    assert any("only advertise available / published properties" in w for w in j["compliance_warnings"]), j["compliance_warnings"]
    r = admin.post(f"{u}/submit-review", json={}, timeout=30)
    assert r.status_code == 400 and any("only advertise available" in i for i in r.json()["detail"]["issues"])
