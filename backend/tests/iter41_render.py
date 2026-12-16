import os, requests, pypdfium2 as pdfium
BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
s = requests.Session()
s.post(f"{BASE}/api/auth/login", json={"email": "admin@propertyhubs.com", "password": "PhG@2026#Launch!7Q", "location": {"lat": 19.391, "lng": 72.8397, "accuracy": 20}})
payload = {"customer_name": "TEST_Preview Customer", "items": [
    {"description": "Brokerage", "qty": 1, "rate": 5000000, "discount": 0, "tax_rate": 0},
    {"description": "Doc charges", "qty": 2, "rate": 250000, "discount": 0, "tax_rate": 18}]}
pdfs = {"preview": s.post(f"{BASE}/api/bills/preview-pdf", json=payload).content,
        "bill1": s.get(f"{BASE}/api/bills/6ab574c7f06bdee9a02c5790/pdf").content,
        "bill2": s.get(f"{BASE}/api/bills/6ab574dbf06bdee9a02c5791/pdf").content}
for k, c in pdfs.items():
    doc = pdfium.PdfDocument(c)
    for i in range(len(doc)):
        doc[i].render(scale=1.3).to_pil().convert("RGB").save(f"/tmp/{k}_p{i+1}.jpg", quality=60)
    print(k, len(doc))
