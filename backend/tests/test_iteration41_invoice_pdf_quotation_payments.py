# Iteration 41: Invoice PDF re-theme (navy/gold) + Quotation payment tracking (advance/balance)
import io
import os
import re
import time
import pytest
import requests
import pdfplumber

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
LOC = {"lat": 19.391, "lng": 72.8397, "accuracy": 20}
ADMIN = ("admin@propertyhubs.com", "PhG@2026#Launch!7Q")
SALES = ("TEST_sales_tasks@propertyhubs.com", "TestPass@2026#")
BILL_ITEMS_ID = "6ab574c7f06bdee9a02c5790"
REAL_QID = "6afadbea5cc3923172cd738d"


def _login(email, pwd):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": pwd, "location": LOC}, timeout=30)
    if r.status_code != 200:
        pytest.skip(f"login failed for {email}: {r.status_code} {r.text[:100]}")
    return s


def _pdf_text(content):
    with pdfplumber.open(io.BytesIO(content)) as pdf:
        return len(pdf.pages), "\n".join((p.extract_text() or "") for p in pdf.pages)


@pytest.fixture(scope="module")
def admin():
    return _login(*ADMIN)


# ---------------- Invoice PDF ----------------
class TestInvoicePdf:
    def test_bill_pdf_items_branch(self, admin):
        r = admin.get(f"{API}/bills/{BILL_ITEMS_ID}/pdf", timeout=60)
        assert r.status_code == 200, r.text[:200]
        assert r.headers["content-type"].startswith("application/pdf")
        n, t = _pdf_text(r.content)
        print("PAGES", n); print(t[:3000])
        assert "INVOICE NO" in t.upper()
        assert "FINAL PAYABLE AMOUNT" in t.upper()
        assert "₹87,100.00" in t
        assert "Page 1" in t

    def test_bill_pdf_legacy_branch(self, admin):
        bills = admin.get(f"{API}/bills", timeout=30).json()
        legacy = [b for b in bills if not b.get("items")]
        if not legacy:
            pytest.skip("no legacy bill")
        for b in legacy[:3]:
            r = admin.get(f"{API}/bills/{b['id']}/pdf", timeout=60)
            if r.status_code == 409 and "verification_required" in r.text:
                continue  # pre-existing rule: legacy bill without saved company/bank snapshot
            assert r.status_code == 200, (b["id"], r.text[:200])
            _, t = _pdf_text(r.content)
            print(b["id"], t[:1500])
            assert "INVOICE NO" in t.upper()
            assert "₹" in t
            assert "Page 1" in t
            assert re.search(r"₹\d{1,2}(,\d{2})*,\d{3}\.\d{2}", t)

    def test_bill_docx_unchanged(self, admin):
        r = admin.get(f"{API}/bills/{BILL_ITEMS_ID}/docx", timeout=60)
        assert r.status_code == 200
        assert r.content[:2] == b"PK"

    def test_preview_pdf_items_indian_grouping(self, admin):
        payload = {"customer_name": "TEST_Preview Customer", "items": [
            {"description": "Brokerage", "qty": 1, "rate": 5000000, "discount": 0, "tax_rate": 0},
            {"description": "Doc charges", "qty": 2, "rate": 250000, "discount": 0, "tax_rate": 18}]}
        r = admin.post(f"{API}/bills/preview-pdf", json=payload, timeout=60)
        assert r.status_code == 200, r.text[:300]
        _, t = _pdf_text(r.content)
        print(t[:3000])
        up = t.upper()
        assert "SUBTOTAL" in up and "TAX" in up and "FINAL PAYABLE AMOUNT" in up
        assert "₹55,00,000.00" in t  # subtotal
        assert "₹55,90,000.00" in t  # total incl 18% on 5,00,000

    def test_bill_pdf_404(self, admin):
        assert admin.get(f"{API}/bills/000000000000000000000000/pdf").status_code == 404


# ---------------- Quotation payments ----------------
@pytest.fixture(scope="module")
def tq(admin):
    src = admin.get(f"{API}/legal/quotations/{REAL_QID}").json()
    skip = {"id", "quotation_no", "status", "quotation_total", "created_at", "updated_at", "created_by_id", "created_by_name",
            "updated_by_id", "updated_by_name", "payment", "advance", "balance", "payment_due_date", "payment_notes",
            "payment_updated_at", "payment_updated_by", "payment_history"}
    body = {k: v for k, v in src.items() if k not in skip}
    body["party_first_name"] = "TEST_Seller Pay"
    body["party_second_name"] = "TEST_Buyer Pay"
    r = admin.post(f"{API}/legal/quotations", json=body, timeout=30)
    assert r.status_code == 200, r.text
    q = r.json()
    yield {"id": q["id"], "total": q["quotation_total"], "body": body}
    admin.delete(f"{API}/legal/quotations/{q['id']}?permanent=true")


def _pay(admin, qid, due="", adv=0, adv_date="", bal=0, bal_date="", notes=""):
    return admin.patch(f"{API}/legal/quotations/{qid}/payment", json={
        "payment_due_date": due, "advance": {"amount": adv, "date": adv_date, "mode": "UPI", "reference": "TEST_REF"},
        "balance": {"amount": bal, "date": bal_date, "mode": "Cash", "reference": ""}, "payment_notes": notes}, timeout=30)


class TestQuotationPayments:
    def test_list_and_get_have_payment(self, admin, tq):
        lst = admin.get(f"{API}/legal/quotations").json()
        row = next(x for x in lst if x["id"] == tq["id"])
        for k in ("total", "received", "balance_due", "status", "payment_due_date", "days_overdue"):
            assert k in row["payment"]
        assert row["payment"]["status"] == "pending"
        assert tq["total"] > 0
        g = admin.get(f"{API}/legal/quotations/{tq['id']}").json()
        assert g["payment"]["balance_due"] == tq["total"]

    def test_advance_only_partial(self, admin, tq):
        r = _pay(admin, tq["id"], due="2027-01-31", adv=1000, adv_date="2026-12-17")
        assert r.status_code == 200, r.text
        p = r.json()["payment"]
        assert p["status"] == "partially_paid"
        assert p["received"] == 1000
        assert p["balance_due"] == round(tq["total"] - 1000, 2)
        g = admin.get(f"{API}/legal/quotations/{tq['id']}").json()
        assert g["advance"]["amount"] == 1000 and g["advance"]["mode"] == "UPI"
        assert g["payment_updated_by"]
        assert len(g["payment_history"]) >= 1

    def test_full_paid(self, admin, tq):
        r = _pay(admin, tq["id"], due="2027-01-31", adv=1000, adv_date="2026-12-17", bal=tq["total"] - 1000, bal_date="2026-12-17")
        assert r.status_code == 200, r.text
        assert r.json()["payment"]["status"] == "paid"
        assert r.json()["payment"]["balance_due"] == 0

    def test_overdue(self, admin, tq):
        r = _pay(admin, tq["id"], due="2026-12-10")
        assert r.status_code == 200
        p = r.json()["payment"]
        assert p["status"] == "overdue" and p["days_overdue"] == 7, p

    def test_partial_past_due_is_overdue(self, admin, tq):
        r = _pay(admin, tq["id"], due="2026-12-10", adv=500, adv_date="2026-12-01")
        assert r.json()["payment"]["status"] == "overdue"

    def test_pending_future_and_none(self, admin, tq):
        assert _pay(admin, tq["id"], due="2027-03-01").json()["payment"]["status"] == "pending"
        assert _pay(admin, tq["id"], due="").json()["payment"]["status"] == "pending"

    def test_validation(self, admin, tq):
        assert _pay(admin, tq["id"], adv=tq["total"] + 1, adv_date="2026-12-17").status_code == 400
        assert _pay(admin, tq["id"], adv=100).status_code == 400
        assert _pay(admin, tq["id"], adv=-5, adv_date="2026-12-17").status_code == 422
        assert _pay(admin, tq["id"], due="31-12-2026").status_code == 400
        assert _pay(admin, tq["id"], adv=10, adv_date="bad").status_code == 400
        assert _pay(admin, "000000000000000000000000").status_code == 404
        assert _pay(admin, "notanid").status_code == 404

    def test_due_date_with_time_suffix_does_not_500(self, admin, tq):
        # passes [:10] validation but stored raw -> summary uses date.fromisoformat(full) -> 500 ?
        r = _pay(admin, tq["id"], due="2026-12-01T10:00")
        code = r.status_code
        lst_code = admin.get(f"{API}/legal/quotations").status_code
        _pay(admin, tq["id"], due="")  # cleanup
        assert code in (200, 400), f"PATCH returned {code}"
        assert lst_code == 200, f"list returned {lst_code} after bad due date stored"

    def test_edit_quotation_keeps_payment(self, admin, tq):
        _pay(admin, tq["id"], due="2027-01-31", adv=2000, adv_date="2026-12-17")
        body = dict(tq["body"]); body["place"] = "TEST_Place Edit"
        r = admin.patch(f"{API}/legal/quotations/{tq['id']}", json=body)
        assert r.status_code == 200, r.text
        g = admin.get(f"{API}/legal/quotations/{tq['id']}").json()
        assert g["place"] == "TEST_Place Edit"
        assert g["advance"]["amount"] == 2000
        assert g["payment_due_date"] == "2027-01-31"
        assert g["payment"]["status"] == "partially_paid"

    def test_quotation_pdf_no_payment_text(self, admin, tq):
        r = admin.get(f"{API}/legal/quotations/{tq['id']}/pdf", timeout=60)
        assert r.status_code == 200 and r.headers["content-type"].startswith("application/pdf")
        _, t = _pdf_text(r.content)
        for w in ("Advance received", "Partially", "Overdue", "TEST_REF", "Balance due"):
            assert w.lower() not in t.lower(), w

    def test_sales_exec_forbidden(self, tq):
        s = _login(*SALES)
        r = s.patch(f"{API}/legal/quotations/{tq['id']}/payment", json={"payment_due_date": ""})
        assert r.status_code == 403

    def test_accountant_allowed(self, admin, tq):
        email = f"TEST_acct_{int(time.time())}@propertyhubs.com"
        r = admin.post(f"{API}/users", json={"email": email, "password": "TestPass@2026#", "name": "TEST Accountant",
                                              "role": "accountant", "phone": "9876500011"})
        assert r.status_code == 200, r.text
        uid = r.json()["id"]
        try:
            s = _login(email, "TestPass@2026#")
            assert s.get(f"{API}/legal/quotations").status_code == 200
            r2 = s.patch(f"{API}/legal/quotations/{tq['id']}/payment", json={"payment_due_date": "", "advance": {"amount": 0}, "balance": {"amount": 0}})
            assert r2.status_code == 200, r2.text
        finally:
            admin.delete(f"{API}/users/{uid}")

    def test_trashed_404(self, admin, tq):
        _pay(admin, tq["id"])  # reset
        assert admin.delete(f"{API}/legal/quotations/{tq['id']}").status_code == 200  # soft
        assert _pay(admin, tq["id"]).status_code == 404
