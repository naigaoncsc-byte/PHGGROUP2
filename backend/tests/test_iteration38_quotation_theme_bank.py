# Iteration 38: Legal Quotation PDF re-theme (navy/gold) + Quotation Settings → Bank Account Details
import io
import os
import re
import subprocess
import tempfile

import pytest
import requests
from pypdf import PdfReader
from docx import Document

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
LOC = {"lat": 19.391, "lng": 72.8397, "accuracy": 20}
QID = "6afadbea5cc3923172cd738d"
BOM_ID = "6b22d7ca510b4e70ed442b15"
AGREEMENT_FIELDS = None  # resolved from GET doc


def _login(email, pw):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": pw, "location": LOC}, timeout=30)
    if r.status_code != 200:
        pytest.skip(f"login failed {email}: {r.status_code} {r.text[:200]}")
    tok = s.cookies.get("access_token") or (r.json() or {}).get("access_token")
    if tok:
        s.headers["Authorization"] = f"Bearer {tok}"
    return s


def _pdf_text(b):
    rd = PdfReader(io.BytesIO(b))
    return rd, "\n".join((p.extract_text() or "") for p in rd.pages)


def _norm(t):
    return re.sub(r"\s+", " ", t)


PATCH_KEYS = ["agreement_type", "agreement_no", "quotation_no", "party_first_name", "party_first_address", "party_first_mobile", "party_first_pan",
              "party_second_name", "party_second_address", "party_second_mobile", "party_second_pan", "property_address", "property_area_sqft",
              "ready_reckoner_value", "place", "agreement_date", "custom_terms", "agreement_value", "downpayment", "government_value", "stamp_duty",
              "regn_fee", "dhc", "society_trf_set", "other_service_chg", "documents_required", "quotation_base", "stamp_duty_pct", "regn_fee_pct",
              "bank_account_id", "show_bank_details", "show_payment_qr"]


def _payload_from(doc, **over):
    # Send the entire stored doc minus meta (PATCH is a full model_dump $set)
    skip = {"id", "_id", "created_at", "updated_at", "created_by_id", "created_by_name", "updated_by_id", "updated_by_name", "quotation_total", "deleted_at"}
    p = {k: v for k, v in doc.items() if k not in skip}
    p.update(over)
    return p


@pytest.fixture(scope="class")
def admin():
    return _login("admin@propertyhubs.com", "PhG@2026#Launch!7Q")


@pytest.fixture(scope="class")
def mgr():
    return _login("test_mgr_a@propertyhubs.com", "TestPass@2026#")


@pytest.fixture(scope="class")
def state():
    return {}


class TestQuotationBankAndTheme:
    # ---- Bank accounts list
    def test_01_list_admin(self, admin, state):
        r = admin.get(f"{API}/legal/quotation-settings/bank-accounts")
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["can_manage"] is True
        bom = [i for i in d["items"] if i["id"] == BOM_ID]
        assert bom, "Bank of Maharashtra account missing"
        assert bom[0]["is_default"] is True
        assert bom[0]["account_number_masked"].endswith("5678")
        assert "•" not in bom[0]["account_number"] and bom[0]["account_number"].endswith("5678")
        assert "_id" not in bom[0]
        state["bom"] = bom[0]

    def test_02_list_manager_masked(self, mgr):
        r = mgr.get(f"{API}/legal/quotation-settings/bank-accounts")
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["can_manage"] is False
        for i in d["items"]:
            assert i["account_number"] == i["account_number_masked"], i
            assert not re.fullmatch(r"\d{6,}", i["account_number"] or "x")

    # ---- Validation
    def test_03_create_mismatch_400(self, admin):
        r = admin.post(f"{API}/legal/quotation-settings/bank-accounts", json={"bank_name": "TEST_x", "account_number": "112233445566", "confirm_account_number": "112233445567", "ifsc": "QABK0001234"})
        assert r.status_code == 400, r.text

    def test_04_create_bad_ifsc_400(self, admin):
        r = admin.post(f"{API}/legal/quotation-settings/bank-accounts", json={"bank_name": "TEST_x", "account_number": "112233445566", "confirm_account_number": "112233445566", "ifsc": "abc"})
        assert r.status_code == 400, r.text

    def test_05_create_bad_type_422(self, admin):
        r = admin.post(f"{API}/legal/quotation-settings/bank-accounts", json={"bank_name": "TEST_x", "account_number": "112233445566", "confirm_account_number": "112233445566", "ifsc": "QABK0001234", "account_type": "Fixed"})
        assert r.status_code == 422, r.text

    def test_06_create_valid(self, admin, state):
        body = {"account_holder": "Shree Samarth Consultancy", "bank_name": "QA Bank", "account_number": "112233445566", "confirm_account_number": "112233445566",
                "ifsc": "qabk0001234", "branch_name": "Vasai", "account_type": "Savings", "upi_id": "qa@upi", "is_default": False}
        r = admin.post(f"{API}/legal/quotation-settings/bank-accounts", json=body)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["ifsc"] == "QABK0001234"
        assert d["is_default"] is False
        assert d["account_number"] == "112233445566"
        assert d["account_number_masked"].endswith("5566")
        state["qa"] = d["id"]
        lst = admin.get(f"{API}/legal/quotation-settings/bank-accounts").json()["items"]
        assert any(i["id"] == d["id"] and i["bank_name"] == "QA Bank" for i in lst)
        assert [i["id"] for i in lst if i["is_default"]] == [BOM_ID]

    def test_07_manager_forbidden(self, mgr, state):
        qa = state["qa"]
        assert mgr.post(f"{API}/legal/quotation-settings/bank-accounts", json={"bank_name": "TEST_m"}).status_code == 403
        assert mgr.put(f"{API}/legal/quotation-settings/bank-accounts/{qa}", json={"bank_name": "TEST_m"}).status_code == 403
        assert mgr.patch(f"{API}/legal/quotation-settings/bank-accounts/{qa}/active").status_code == 403

    def test_08_put_update(self, admin, state):
        qa = state["qa"]
        body = {"account_holder": "Shree Samarth Consultancy", "bank_name": "QA Bank", "account_number": "112233445566", "confirm_account_number": "112233445566",
                "ifsc": "QABK0001234", "branch_name": "Vasai West", "account_type": "Current", "upi_id": "qa@upi", "is_default": False, "is_active": True}
        r = admin.put(f"{API}/legal/quotation-settings/bank-accounts/{qa}", json=body)
        assert r.status_code == 200, r.text
        assert r.json()["branch_name"] == "Vasai West" and r.json()["account_type"] == "Current"
        state["qa_body"] = body

    def test_09_put_404(self, admin, state):
        r = admin.put(f"{API}/legal/quotation-settings/bank-accounts/000000000000000000000000", json=state["qa_body"])
        assert r.status_code == 404

    def test_10_default_swap_and_restore(self, admin, state):
        qa = state["qa"]
        r = admin.put(f"{API}/legal/quotation-settings/bank-accounts/{qa}", json={**state["qa_body"], "is_default": True})
        assert r.status_code == 200 and r.json()["is_default"] is True
        lst = admin.get(f"{API}/legal/quotation-settings/bank-accounts").json()["items"]
        assert [i["id"] for i in lst if i["is_default"]] == [qa]
        # restore BOM default
        bom = state["bom"]
        bb = {k: bom.get(k) for k in ["account_holder", "bank_name", "account_number", "ifsc", "branch_name", "account_type", "upi_id", "qr_url", "is_active"]}
        bb.update({"confirm_account_number": bom["account_number"], "is_default": True})
        r = admin.put(f"{API}/legal/quotation-settings/bank-accounts/{BOM_ID}", json=bb)
        assert r.status_code == 200, r.text
        lst = admin.get(f"{API}/legal/quotation-settings/bank-accounts").json()["items"]
        assert [i["id"] for i in lst if i["is_default"]] == [BOM_ID]

    def test_11_toggle_active(self, admin, state):
        qa = state["qa"]
        r1 = admin.patch(f"{API}/legal/quotation-settings/bank-accounts/{qa}/active")
        assert r1.status_code == 200 and r1.json()["is_active"] is False
        r2 = admin.patch(f"{API}/legal/quotation-settings/bank-accounts/{qa}/active")
        assert r2.status_code == 200 and r2.json()["is_active"] is True

    # ---- PDF theme on saved quotation
    def test_20_saved_pdf_theme(self, admin, state):
        q = admin.get(f"{API}/legal/quotations/{QID}")
        assert q.status_code == 200, q.text
        state["orig"] = q.json()
        r = admin.get(f"{API}/legal/quotations/{QID}/pdf")
        assert r.status_code == 200 and r.headers["content-type"].startswith("application/pdf")
        rd, txt = _pdf_text(r.content)
        state["pdf_bytes"] = r.content
        t = _norm(txt)
        assert len(rd.pages) == 2, f"pages={len(rd.pages)}"
        assert "SHREE SAMARTH CONSULTANCY" in t
        assert "SAMARATH" not in t.upper()
        orig = state["orig"]
        if orig.get("show_bank_details") is not False:
            assert "BANK ACCOUNT DETAILS" in t
            assert "Bank of Maharashtra" in t or (orig.get("bank_account_id") and orig["bank_account_id"] != BOM_ID)
        assert "₹" in t
        assert re.search(r"₹\d{1,2}(,\d{2})*,\d{3}\.\d{2}", t), "no Indian-grouped amount"
        for s in ["DOCUMENTS REQ", "OUR LEGAL SERVICES", "TERMS", "Authorised Signatory"]:
            assert s in t, s
        state["pdf_text"] = t

    def test_21_total_matches(self, admin, state):
        o = state["orig"]
        def n(k):
            try: return float(o.get(k) or 0)
            except Exception: return 0.0
        base = max(n("agreement_value"), n("government_value")) if (o.get("quotation_base") or "higher") == "higher" else n(o.get("quotation_base"))
        sd = round(base * n("stamp_duty_pct") / 100, 2) if n("stamp_duty_pct") > 0 else n("stamp_duty")
        rg = round(base * n("regn_fee_pct") / 100, 2) if n("regn_fee_pct") > 0 else n("regn_fee")
        total = sd + rg + n("dhc") + n("society_trf_set") + n("other_service_chg")
        whole, frac = f"{total:.2f}".split(".")
        if len(whole) > 3:
            h, tl = whole[:-3], whole[-3:]
            parts = []
            while len(h) > 2:
                parts.insert(0, h[-2:]); h = h[:-2]
            if h: parts.insert(0, h)
            whole = ",".join(parts) + "," + tl
        exp = f"₹{whole}.{frac}"
        m = re.search(r"TOTAL\s*(₹[\d,]+\.\d{2})", state["pdf_text"])
        assert m, "TOTAL row not found"
        assert m.group(1) == exp, f"{m.group(1)} != {exp}"
        if o.get("quotation_total") is not None:
            assert abs(float(o["quotation_total"]) - total) < 0.01

    def test_22_pixel_colours(self, state):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "q.pdf")
            open(p, "wb").write(state["pdf_bytes"])
            subprocess.run(["pdftoppm", "-r", "40", "-png", p, os.path.join(d, "pg")], check=True)
            from PIL import Image
            pngs = sorted(f for f in os.listdir(d) if f.endswith(".png"))
            assert len(pngs) == 2
            navy = 0; pink = 0
            for f in pngs:
                im = Image.open(os.path.join(d, f)).convert("RGB")
                for (r, g, b) in im.getdata():
                    if abs(r - 6) < 14 and abs(g - 39) < 14 and abs(b - 80) < 14:
                        navy += 1
                    for (pr, pg, pb) in ((0xEC, 0x48, 0x99), (0xFD, 0xBA, 0x74), (0xFB, 0x92, 0x3C)):
                        if abs(r - pr) < 12 and abs(g - pg) < 12 and abs(b - pb) < 12:
                            pink += 1
            assert navy > 500, f"navy px={navy}"
            assert pink < 20, f"pink/peach px={pink}"

    def test_23_docx(self, admin):
        r = admin.get(f"{API}/legal/quotations/{QID}/docx")
        assert r.status_code == 200
        doc = Document(io.BytesIO(r.content))
        txt = " ".join(c.text for t in doc.tables for row in t.rows for c in row.cells)
        assert "BANK ACCOUNT DETAILS" in txt
        assert "Bank of Maharashtra" in txt
        alltxt = txt + " ".join(p.text for p in doc.paragraphs)
        assert "SAMARATH" not in alltxt.upper()

    # ---- Bank selection on quotation
    def test_30_show_bank_false(self, admin, state):
        r = admin.patch(f"{API}/legal/quotations/{QID}", json=_payload_from(state["orig"], show_bank_details=False))
        assert r.status_code == 200, r.text
        assert r.json()["show_bank_details"] is False
        g = admin.get(f"{API}/legal/quotations/{QID}").json()
        assert g["show_bank_details"] is False
        _, t = _pdf_text(admin.get(f"{API}/legal/quotations/{QID}/pdf").content)
        assert "BANK ACCOUNT DETAILS" not in t

    def test_31_select_qa_bank(self, admin, state):
        qa = state["qa"]
        r = admin.patch(f"{API}/legal/quotations/{QID}", json=_payload_from(state["orig"], show_bank_details=True, bank_account_id=qa, show_payment_qr=False))
        assert r.status_code == 200, r.text
        g = admin.get(f"{API}/legal/quotations/{QID}").json()
        assert g["bank_account_id"] == qa and g["show_bank_details"] is True and g["show_payment_qr"] is False
        _, t = _pdf_text(admin.get(f"{API}/legal/quotations/{QID}/pdf").content)
        t = _norm(t)
        assert "BANK ACCOUNT DETAILS" in t and "QA Bank" in t and "112233445566" in t
        assert "Bank of Maharashtra" not in t

    def test_32_preview_pdf(self, admin, state):
        p = _payload_from(state["orig"], show_bank_details=True, bank_account_id=state["qa"])
        r = admin.post(f"{API}/legal/quotation/preview.pdf", json=p)
        assert r.status_code == 200, r.text
        rd, t = _pdf_text(r.content)
        t = _norm(t)
        assert len(rd.pages) == 2
        assert "SHREE SAMARTH CONSULTANCY" in t and "QA Bank" in t
        r2 = admin.post(f"{API}/legal/quotation/preview.pdf", json={**p, "show_bank_details": False})
        assert "BANK ACCOUNT DETAILS" not in _pdf_text(r2.content)[1]

    def test_33_inactive_selected_falls_back_default(self, admin, state):
        qa = state["qa"]
        r = admin.patch(f"{API}/legal/quotation-settings/bank-accounts/{qa}/active")
        assert r.json()["is_active"] is False
        _, t = _pdf_text(admin.get(f"{API}/legal/quotations/{QID}/pdf").content)
        assert "QA Bank" not in t
        assert "Bank of Maharashtra" in _norm(t)

    def test_99_restore(self, admin, state):
        o = state["orig"]
        restore = {k: o.get(k) for k in ("bank_account_id", "show_bank_details", "show_payment_qr")}
        restore = {"bank_account_id": restore["bank_account_id"] or "", "show_bank_details": True if restore["show_bank_details"] is None else restore["show_bank_details"],
                   "show_payment_qr": True if restore["show_payment_qr"] is None else restore["show_payment_qr"]}
        r = admin.patch(f"{API}/legal/quotations/{QID}", json=_payload_from(o, **restore))
        assert r.status_code == 200
        lst = admin.get(f"{API}/legal/quotation-settings/bank-accounts").json()["items"]
        qa = [i for i in lst if i["id"] == state["qa"]][0]
        assert qa["is_active"] is False and qa["is_default"] is False
        assert [i["id"] for i in lst if i["is_default"]] == [BOM_ID]
