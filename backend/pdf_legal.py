"""PDF generation for Property Hubs Group legal agreements (Sale / Rent / Leave & License)."""
from io import BytesIO
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.enums import TA_JUSTIFY, TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.colors import HexColor
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, KeepTogether
)
from reportlab.pdfgen import canvas


BRAND = HexColor("#0F4C81")
GOLD = HexColor("#D4AF37")
MUTED = HexColor("#5A6773")


def _num_to_words_inr(amount: float) -> str:
    """Convert INR amount to Indian-style words (in Lakhs/Crores)."""
    try:
        n = int(round(amount))
    except Exception:
        return ""

    if n == 0:
        return "Zero"

    ones = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine",
            "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen",
            "Seventeen", "Eighteen", "Nineteen"]
    tens = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]

    def below_100(x):
        if x < 20:
            return ones[x]
        return tens[x // 10] + (" " + ones[x % 10] if x % 10 else "")

    def below_1000(x):
        if x < 100:
            return below_100(x)
        return ones[x // 100] + " Hundred" + (" and " + below_100(x % 100) if x % 100 else "")

    parts = []
    crore = n // 10000000
    n %= 10000000
    lakh = n // 100000
    n %= 100000
    thousand = n // 1000
    n %= 1000
    rest = n

    if crore:
        parts.append(f"{below_1000(crore)} Crore")
    if lakh:
        parts.append(f"{below_1000(lakh)} Lakh")
    if thousand:
        parts.append(f"{below_1000(thousand)} Thousand")
    if rest:
        parts.append(below_1000(rest))
    return " ".join(parts).strip()


def _brand_footer_header(canvas_obj: canvas.Canvas, doc, company):
    canvas_obj.saveState()
    w, h = A4
    # Top brand strip
    canvas_obj.setFillColor(BRAND)
    canvas_obj.rect(0, h - 18 * mm, w, 18 * mm, fill=1, stroke=0)
    canvas_obj.setFillColor(GOLD)
    canvas_obj.rect(0, h - 20 * mm, w, 2 * mm, fill=1, stroke=0)
    # Header text
    canvas_obj.setFillColorRGB(1, 1, 1)
    canvas_obj.setFont("Helvetica-Bold", 12)
    canvas_obj.drawString(15 * mm, h - 10 * mm, company.get("name", "Property Hubs Group"))
    canvas_obj.setFont("Helvetica", 8)
    canvas_obj.drawString(15 * mm, h - 15 * mm, "Estate · Advisory · Investment")
    canvas_obj.setFont("Helvetica", 8)
    canvas_obj.drawRightString(w - 15 * mm, h - 10 * mm, company.get("rera", ""))
    canvas_obj.drawRightString(w - 15 * mm, h - 15 * mm, company.get("phone", ""))
    # Footer
    canvas_obj.setStrokeColor(BRAND)
    canvas_obj.setLineWidth(0.4)
    canvas_obj.line(15 * mm, 15 * mm, w - 15 * mm, 15 * mm)
    canvas_obj.setFillColor(MUTED)
    canvas_obj.setFont("Helvetica", 7)
    canvas_obj.drawString(15 * mm, 10 * mm, f"{company.get('name','')} · {company.get('address','')}")
    canvas_obj.drawRightString(w - 15 * mm, 10 * mm, f"Page {doc.page}")
    canvas_obj.drawString(15 * mm, 6 * mm, f"{company.get('rera','')} · {company.get('email','')} · {company.get('phone','')}")
    # Faint watermark
    canvas_obj.saveState()
    canvas_obj.setFont("Helvetica-Bold", 60)
    canvas_obj.setFillColor(HexColor("#EEF2F7"))
    canvas_obj.translate(w / 2, h / 2)
    canvas_obj.rotate(30)
    canvas_obj.drawCentredString(0, 0, "PROPERTY HUBS")
    canvas_obj.restoreState()
    canvas_obj.restoreState()


def _styles():
    ss = getSampleStyleSheet()
    ss.add(ParagraphStyle(name="AgreementTitle", parent=ss["Heading1"], fontName="Helvetica-Bold",
                          fontSize=18, textColor=BRAND, alignment=TA_CENTER, spaceAfter=6))
    ss.add(ParagraphStyle(name="AgreementSubtitle", parent=ss["Normal"], fontName="Helvetica",
                          fontSize=9, textColor=MUTED, alignment=TA_CENTER, spaceAfter=14, letterSpacing=2))
    ss.add(ParagraphStyle(name="SectionLabel", parent=ss["Normal"], fontName="Helvetica-Bold",
                          fontSize=8, textColor=BRAND, spaceBefore=8, spaceAfter=2, letterSpacing=1))
    ss.add(ParagraphStyle(name="SectionHead", parent=ss["Heading3"], fontName="Helvetica-Bold",
                          fontSize=11, textColor=BRAND, spaceBefore=6, spaceAfter=4))
    ss.add(ParagraphStyle(name="Body", parent=ss["Normal"], fontName="Helvetica", fontSize=10,
                          alignment=TA_JUSTIFY, leading=15, spaceAfter=4))
    ss.add(ParagraphStyle(name="Meta", parent=ss["Normal"], fontName="Helvetica", fontSize=8.5,
                          textColor=MUTED, alignment=TA_LEFT))
    ss.add(ParagraphStyle(name="Clause", parent=ss["Normal"], fontName="Helvetica", fontSize=10,
                          alignment=TA_JUSTIFY, leading=15, spaceAfter=6, leftIndent=14))
    return ss


def _party_block(styles, title: str, name: str, address: str, pan: str = ""):
    rows = [
        [Paragraph(f"<b>{title}</b>", styles["Meta"])],
        [Paragraph(f"<b>{name or '—'}</b>", styles["Body"])],
        [Paragraph(address or "—", styles["Meta"])],
    ]
    if pan:
        rows.append([Paragraph(f"PAN: {pan}", styles["Meta"])])
    t = Table(rows, colWidths=[180 * mm])
    t.setStyle(TableStyle([
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 1),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
    ]))
    return t


def _signature_block(styles, party_first: str, party_second: str, witness_1: str = "", witness_2: str = ""):
    data = [
        [Paragraph(f"<b>{party_first}</b>", styles["Meta"]), Paragraph(f"<b>{party_second}</b>", styles["Meta"])],
        [Paragraph("_________________________", styles["Meta"]), Paragraph("_________________________", styles["Meta"])],
        [Paragraph("Signature &amp; Date", styles["Meta"]), Paragraph("Signature &amp; Date", styles["Meta"])],
    ]
    if witness_1 or witness_2:
        data.append([Paragraph(""), Paragraph("")])
        data.append([
            Paragraph(f"<b>Witness 1:</b> {witness_1 or '—'}", styles["Meta"]),
            Paragraph(f"<b>Witness 2:</b> {witness_2 or '—'}", styles["Meta"]),
        ])
        data.append([Paragraph("_________________________", styles["Meta"]),
                     Paragraph("_________________________", styles["Meta"])])
    t = Table(data, colWidths=[95 * mm, 95 * mm])
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    return KeepTogether([Spacer(1, 30), t])


def generate_agreement_pdf(agreement: dict, company: dict) -> bytes:
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=30 * mm, bottomMargin=25 * mm,
        title=f"{agreement.get('agreement_type','').title()} Agreement",
    )
    ss = _styles()
    story = []

    a_type = agreement["agreement_type"]
    if a_type == "sale":
        title = "AGREEMENT FOR SALE"
        first_role = "SELLER"
        second_role = "PURCHASER"
    elif a_type == "rent":
        title = "RENTAL AGREEMENT"
        first_role = "LICENSOR / LANDLORD"
        second_role = "LICENSEE / TENANT"
    else:  # leave_license
        title = "LEAVE & LICENSE AGREEMENT"
        first_role = "LICENSOR"
        second_role = "LICENSEE"

    story.append(Paragraph(title, ss["AgreementTitle"]))
    story.append(Paragraph("EXECUTED UNDER THE MAHARASHTRA REGULATION OF REAL ESTATE ACT", ss["AgreementSubtitle"]))

    meta_tbl = Table([
        [Paragraph(f"<b>Agreement No.</b><br/>{agreement.get('agreement_no','—')}", ss["Meta"]),
         Paragraph(f"<b>Date</b><br/>{agreement.get('agreement_date','—')}", ss["Meta"]),
         Paragraph(f"<b>Place</b><br/>{agreement.get('place','—')}", ss["Meta"]),
         Paragraph(f"<b>{company.get('rera','')}</b><br/>Regulatory Reference", ss["Meta"])],
    ], colWidths=[45 * mm, 45 * mm, 45 * mm, 45 * mm])
    meta_tbl.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.5, BRAND),
        ("INNERGRID", (0, 0), (-1, -1), 0.3, HexColor("#DAE7F3")),
        ("BACKGROUND", (0, 0), (-1, 0), HexColor("#F0F6FC")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(meta_tbl)
    story.append(Spacer(1, 10))

    # Parties
    story.append(Paragraph("PARTIES TO THIS AGREEMENT", ss["SectionHead"]))
    story.append(_party_block(ss, f"{first_role} — “Party of the First Part”",
                              agreement.get("party_first_name",""), agreement.get("party_first_address",""),
                              agreement.get("party_first_pan","")))
    story.append(Spacer(1, 6))
    story.append(_party_block(ss, f"{second_role} — “Party of the Second Part”",
                              agreement.get("party_second_name",""), agreement.get("party_second_address",""),
                              agreement.get("party_second_pan","")))

    # Property
    story.append(Paragraph("SCHEDULE OF PROPERTY", ss["SectionHead"]))
    prop_tbl = Table([
        [Paragraph("<b>Address</b>", ss["Meta"]), Paragraph(agreement.get("property_address","—"), ss["Body"])],
        [Paragraph("<b>Type</b>", ss["Meta"]), Paragraph(agreement.get("property_type","—"), ss["Body"])],
        [Paragraph("<b>Built-up Area</b>", ss["Meta"]),
         Paragraph(f"{agreement.get('property_area_sqft','—')} sq. ft.", ss["Body"])],
        [Paragraph("<b>Description</b>", ss["Meta"]),
         Paragraph(agreement.get("property_description","—"), ss["Body"])],
    ], colWidths=[38 * mm, 142 * mm])
    prop_tbl.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.4, HexColor("#DAE7F3")),
        ("INNERGRID", (0, 0), (-1, -1), 0.3, HexColor("#DAE7F3")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(prop_tbl)

    # Commercial Terms
    story.append(Paragraph("CONSIDERATION & COMMERCIAL TERMS", ss["SectionHead"]))
    consid = float(agreement.get("consideration", 0) or 0)
    consid_words = _num_to_words_inr(consid)
    if a_type == "sale":
        story.append(Paragraph(
            f"The Party of the First Part agrees to sell and the Party of the Second Part agrees to purchase the "
            f"above-described property for a total consideration of "
            f"<b>₹ {consid:,.0f}/-</b> (Rupees {consid_words} only).",
            ss["Body"]))
        pdate = agreement.get("possession_date") or "on or before completion of registration formalities"
        story.append(Paragraph(f"Possession shall be handed over {pdate}.", ss["Body"]))
    else:
        deposit = float(agreement.get("security_deposit", 0) or 0)
        duration = int(agreement.get("duration_months", 11) or 11)
        story.append(Paragraph(
            f"The Party of the First Part hereby grants a licence to occupy the said premises to the Party of the "
            f"Second Part for a period of <b>{duration} months</b> commencing "
            f"<b>{agreement.get('possession_date','—')}</b>, at a monthly compensation of "
            f"<b>₹ {consid:,.0f}/-</b> (Rupees {consid_words} only) payable in advance on or before the 5th of every "
            f"calendar month.", ss["Body"]))
        story.append(Paragraph(
            f"An interest-free refundable security deposit of <b>₹ {deposit:,.0f}/-</b> "
            f"(Rupees {_num_to_words_inr(deposit)} only) shall be paid by the Licensee to the Licensor on or before "
            f"the date of possession, and shall be refunded on peaceful hand-over of vacant possession, subject to "
            f"deduction of dues, damages beyond fair wear-and-tear, and unpaid utilities.", ss["Body"]))

    # Standard clauses
    story.append(Paragraph("STANDARD TERMS & CONDITIONS", ss["SectionHead"]))

    if a_type == "sale":
        clauses = [
            "1. The Seller warrants that the property is free from all encumbrances, mortgages, liens, litigation, tenancies and claims of any nature whatsoever, and that the Seller has clear and marketable title.",
            "2. The Purchaser shall bear all stamp duty, registration charges and incidental legal costs applicable to this transaction.",
            "3. Registration of the Sale Deed shall be executed within thirty (30) days of full payment of consideration, at a Sub-Registrar office of the parties' choosing.",
            "4. All statutory dues, property tax, maintenance charges and utility bills up to and including the date of registration shall be borne by the Seller. All charges accruing thereafter shall be to the account of the Purchaser.",
            "5. This Agreement shall be governed by the laws of India and shall be subject to the exclusive jurisdiction of the courts at the place of execution mentioned herein.",
            "6. Any dispute arising out of or in connection with this Agreement shall first be attempted to be settled through mutual discussion; failing which, referred to arbitration under the Arbitration & Conciliation Act, 1996.",
            "7. Time is of the essence in respect of all payments and performance obligations under this Agreement.",
        ]
    else:
        clauses = [
            "1. The Licensee shall use the premises solely for residential purposes and shall not carry on any illegal, immoral or hazardous activity on the premises.",
            "2. The Licensee shall not sub-let, assign or part with possession of the premises or any part thereof.",
            "3. The Licensee shall pay all electricity, water, gas, internet and other utility charges as applicable during the licence period.",
            "4. Monthly maintenance / society charges shall be borne by the Licensor. Charges for exclusive use amenities (e.g., car parking, club) shall be to the Licensee's account if separately notified.",
            "5. The Licensee shall permit the Licensor or authorised representative to inspect the premises upon reasonable prior notice.",
            "6. Either party may terminate this agreement by giving one (1) month's written notice, or in the event of material breach that remains uncured for fifteen (15) days after written notice.",
            "7. Stamp duty and registration charges applicable to this Leave & License Agreement shall be borne by the Licensee unless otherwise agreed in writing.",
            "8. This Agreement shall be governed by the laws of India and shall be subject to the exclusive jurisdiction of the courts at the place of execution mentioned herein.",
        ]

    for c in clauses:
        story.append(Paragraph(c, ss["Clause"]))

    # Custom terms
    if agreement.get("custom_terms"):
        story.append(Paragraph("ADDITIONAL TERMS", ss["SectionHead"]))
        for line in agreement["custom_terms"].split("\n"):
            line = line.strip()
            if line:
                story.append(Paragraph(line, ss["Clause"]))

    # Execution
    story.append(Paragraph("IN WITNESS WHEREOF", ss["SectionHead"]))
    story.append(Paragraph(
        f"IN WITNESS WHEREOF the parties hereto have set their respective hands to this Agreement at "
        f"<b>{agreement.get('place','—')}</b> on the day, month and year first hereinabove written, "
        f"in the presence of the witnesses named below.",
        ss["Body"]))

    story.append(_signature_block(ss, first_role, second_role,
                                  agreement.get("witness_1",""), agreement.get("witness_2","")))

    # RERA / Broker footer stamp
    story.append(Spacer(1, 18))
    footer_row = Table([[
        Paragraph(
            f"<b>Facilitated &amp; drafted by {company.get('name','')}</b><br/>"
            f"{company.get('address','')}<br/>"
            f"<b>{company.get('rera','')}</b> · {company.get('phone','')} · {company.get('email','')}",
            ss["Meta"]
        )
    ]], colWidths=[180 * mm])
    footer_row.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.6, BRAND),
        ("BACKGROUND", (0, 0), (-1, -1), HexColor("#F0F6FC")),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(footer_row)

    def _on_page(canvas_obj, doc_):
        _brand_footer_header(canvas_obj, doc_, company)

    doc.build(story, onFirstPage=_on_page, onLaterPages=_on_page)
    return buf.getvalue()
