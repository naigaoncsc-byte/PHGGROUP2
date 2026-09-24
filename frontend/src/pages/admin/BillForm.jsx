import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { toast, Toaster } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectTrigger, SelectValue, SelectContent, SelectItem } from "@/components/ui/select";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { FileText, Save, Eye, Printer, Download, MessageCircle, ArrowLeft, Building2, User, Landmark, Receipt, CreditCard } from "lucide-react";

const TODAY = new Date().toISOString().slice(0, 10);
const FLAT_TYPES = ["1RK", "1BHK", "2BHK", "3BHK", "Shop", "Office", "Other"];
const PAY_MODES = ["Cash", "UPI", "NEFT", "RTGS", "Cheque", "Bank Transfer"];

const EMPTY = {
  bill_no: "", bill_date: TODAY,
  builder_name: "", builder_company: "", project_name: "", builder_rera: "",
  builder_address: "", builder_mobile: "", builder_email: "", builder_gst: "",
  customer_name: "", joint_purchaser_name: "", customer_mobile: "", customer_email: "", customer_address: "", customer_pan: "",
  building_wing: "", flat_number: "", floor: "", flat_type: "", carpet_area: 0, property_address: "", project_rera: "",
  sale_booking_date: "", agreement_date: "", agreement_regn_number: "",
  total_agreement_value: 0, booking_amount: 0, down_payment: 0, loan_amount: 0, bank_name: "",
  brokerage_pct: 0, brokerage_amount: 0, documentation_charges: 0, other_charges: 0, discount: 0, tax_gst: 0,
  amount_received: 0, payment_date: "", payment_mode: "", transaction_ref: "",
  remarks: "", terms: "",
};

const num = (v) => Number(v) || 0;
const fmt = (v) => `₹ ${(Number(v) || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;

function Field({ label, children, span, optional }) {
  return (
    <div className={span === 2 ? "md:col-span-2" : ""}>
      <Label className="text-xs">{label} {optional && <span className="text-muted-foreground">(optional)</span>}</Label>
      {children}
    </div>
  );
}

function Section({ icon: Icon, title, children }) {
  return (
    <div className="rounded-xl border border-border bg-card p-4 md:p-5">
      <div className="flex items-center gap-2 mb-4">
        <Icon size={15} className="text-brand" />
        <div className="text-[10px] uppercase tracking-[0.22em] text-brand">{title}</div>
      </div>
      <div className="grid md:grid-cols-3 gap-3">{children}</div>
    </div>
  );
}

export default function BillForm() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const { id } = useParams();
  const [searchParams] = useSearchParams();
  const readOnly = searchParams.get("view") === "1";
  const isEdit = Boolean(id);

  const [form, setForm] = useState(EMPTY);
  const [company, setCompany] = useState(null);
  const [busy, setBusy] = useState(false);
  const [shareOpen, setShareOpen] = useState(false);
  const [sharePhone, setSharePhone] = useState("");
  const [shareBusy, setShareBusy] = useState(false);

  useEffect(() => {
    (async () => {
      try { const { data } = await api.get("/settings/company"); setCompany(data); } catch {}
      if (isEdit) {
        try {
          const { data } = await api.get(`/bills/${id}`);
          setForm({ ...EMPTY, ...data });
        } catch { toast.error("Bill not found"); navigate("/admin/bills"); }
      } else {
        // Default terms from company settings
        try {
          const { data } = await api.get("/settings/company");
          setForm((f) => ({ ...f, terms: data.bill_terms || "" }));
        } catch {}
      }
    })();
    // eslint-disable-next-line
  }, [id]);

  // ---------- Auto calculations (live) ----------
  const calc = useMemo(() => {
    const total = num(form.total_agreement_value);
    const pct = num(form.brokerage_pct);
    const brokerage = pct > 0 ? Math.round(total * pct) / 100 : num(form.brokerage_amount);
    const finalPayable = Math.max(0, brokerage + num(form.documentation_charges) + num(form.other_charges) + num(form.tax_gst) - num(form.discount));
    const balanceAgr = total - num(form.booking_amount) - num(form.down_payment) - num(form.loan_amount);
    const received = num(form.amount_received);
    const balanceDue = finalPayable - received;
    const status = finalPayable > 0 ? (received >= finalPayable ? "paid" : received > 0 ? "partially_paid" : "unpaid") : "unpaid";
    return { brokerage, finalPayable, balanceAgr, balanceDue, status };
  }, [form.total_agreement_value, form.brokerage_pct, form.brokerage_amount, form.documentation_charges, form.other_charges, form.tax_gst, form.discount, form.booking_amount, form.down_payment, form.loan_amount, form.amount_received]);

  const payload = () => ({
    ...form,
    carpet_area: num(form.carpet_area),
    total_agreement_value: num(form.total_agreement_value),
    booking_amount: num(form.booking_amount), down_payment: num(form.down_payment), loan_amount: num(form.loan_amount),
    brokerage_pct: num(form.brokerage_pct), brokerage_amount: num(form.brokerage_amount),
    documentation_charges: num(form.documentation_charges), other_charges: num(form.other_charges),
    discount: num(form.discount), tax_gst: num(form.tax_gst), amount_received: num(form.amount_received),
  });

  const save = async () => {
    if (!form.customer_name.trim()) { toast.error("Customer name is required"); return null; }
    setBusy(true);
    try {
      const { data } = isEdit
        ? await api.patch(`/bills/${id}`, payload())
        : await api.post("/bills", payload());
      toast.success(`Bill ${data.bill_no} ${isEdit ? "updated" : "saved"}`);
      if (!isEdit) navigate(`/admin/bills/${data.id}/edit`, { replace: true });
      return data;
    } catch (e) {
      toast.error(e.response?.data?.detail || "Save failed");
      return null;
    } finally { setBusy(false); }
  };

  const previewPdf = async () => {
    setBusy(true);
    try {
      const res = await api.post("/bills/preview-pdf", payload(), { responseType: "blob" });
      const url = URL.createObjectURL(res.data);
      window.open(url, "_blank");
    } catch { toast.error("Preview failed"); }
    finally { setBusy(false); }
  };

  const downloadPdf = async (billId) => {
    if (!billId) { toast.error("Save the bill first"); return; }
    try {
      const res = await api.get(`/bills/${billId}/pdf`, { responseType: "blob" });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement("a"); a.href = url; a.download = `${form.bill_no.replace(/\//g, "_") || "bill"}.pdf`; a.click();
      URL.revokeObjectURL(url);
    } catch { toast.error("Download failed"); }
  };

  const printBill = async (billId) => {
    if (!billId) { toast.error("Save the bill first"); return; }
    try {
      const res = await api.get(`/bills/${billId}/pdf`, { responseType: "blob" });
      const url = URL.createObjectURL(res.data);
      const w = window.open(url, "_blank");
      if (w) setTimeout(() => w.print(), 1200);
    } catch { toast.error("Print failed"); }
  };

  const sendWhatsApp = async () => {
    if (!id) { toast.error("Save the bill first"); return; }
    const cleaned = (sharePhone || "").replace(/\D/g, "");
    if (cleaned.length < 10) { toast.error("Enter a valid 10-digit WhatsApp number"); return; }
    const waNumber = cleaned.length === 10 ? `91${cleaned}` : cleaned;
    setShareBusy(true);
    try {
      const res = await api.post(`/bills/${id}/share`, {});
      const url = res.data.share_url;
      const msg = `Hi ${form.customer_name},\nPlease find your Bill / Invoice ${form.bill_no} from Property Hubs here:\n${url}\n\nAmount: ${fmt(calc.finalPayable)} · Balance Due: ${fmt(calc.balanceDue)}\n\nRegards,\nProperty Hubs`;
      window.open(`https://wa.me/${waNumber}?text=${encodeURIComponent(msg)}`, "_blank", "noopener");
      toast.success("Opening WhatsApp with the bill link");
      setShareOpen(false);
    } catch (e) {
      toast.error(e.response?.data?.detail || "Share failed");
    } finally { setShareBusy(false); }
  };

  const dis = readOnly || busy;
  const statusStyle = { paid: "bg-emerald-100 text-emerald-700", partially_paid: "bg-amber-100 text-amber-800", unpaid: "bg-red-100 text-red-700" }[calc.status];

  return (
    <div className="space-y-5 max-w-5xl mx-auto">
      <Toaster position="top-right" richColors />
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <Button variant="ghost" size="sm" onClick={() => navigate("/admin/bills")} className="mb-2 -ml-2" data-testid="back-btn"><ArrowLeft size={14} className="mr-1" />Bill History</Button>
          <h1 className="font-display text-3xl leading-tight">{readOnly ? "View Bill" : isEdit ? "Edit Bill" : "New Sale Bill / Invoice"}</h1>
        </div>
        <div className="flex gap-2 flex-wrap">
          <Button variant="outline" onClick={previewPdf} disabled={busy} data-testid="bill-preview-btn"><Eye size={14} className="mr-1" />Preview Bill</Button>
          {!readOnly && (
            <Button onClick={save} disabled={busy} className="bg-brand text-white hover:bg-brand-600" data-testid="bill-save-btn"><Save size={14} className="mr-1" />{busy ? "Saving…" : isEdit ? "Update Bill" : "Save Bill"}</Button>
          )}
        </div>
      </div>

      {/* Company banner (auto from settings) */}
      <div className="rounded-xl border border-gold/40 bg-gold/5 p-4 text-sm" data-testid="company-banner">
        <div className="text-[10px] uppercase tracking-widest text-gold-dark mb-1">Billed by (from Admin → Company Settings)</div>
        <div className="font-semibold">{company?.company_name || "PROPERTY HUBS"} · Real Estate Consultant</div>
        <div className="text-xs text-muted-foreground mt-0.5">
          MahaRERA: {company?.rera_number || "—"} · {company?.office_address || ""} · Mob: {company?.mobile || "—"} · {company?.email || "—"} · {company?.website || "—"}
        </div>
      </div>

      {/* Bill info */}
      <Section icon={Receipt} title="Bill / Invoice">
        <Field label="Bill / Invoice No." >
          <Input value={form.bill_no} onChange={(e) => setForm({ ...form, bill_no: e.target.value })} disabled={dis}
            placeholder={isEdit ? "" : "Auto: PH/SALE/2026/0001"} data-testid="b-billno" />
          {!isEdit && <div className="text-[10px] text-muted-foreground mt-1">Leave blank to auto-generate. You can type your own number.</div>}
        </Field>
        <Field label="Bill Date">
          <Input type="date" value={form.bill_date} onChange={(e) => setForm({ ...form, bill_date: e.target.value })} disabled={dis} data-testid="b-date" />
        </Field>
      </Section>

      {/* Customer */}
      <Section icon={User} title="Customer / Purchaser Details">
        <Field label="Customer Name *"><Input value={form.customer_name} onChange={(e) => setForm({ ...form, customer_name: e.target.value })} disabled={dis} data-testid="b-cust-name" /></Field>
        <Field label="Joint Purchaser Name" optional><Input value={form.joint_purchaser_name} onChange={(e) => setForm({ ...form, joint_purchaser_name: e.target.value })} disabled={dis} data-testid="b-joint" /></Field>
        <Field label="Mobile Number"><Input value={form.customer_mobile} onChange={(e) => setForm({ ...form, customer_mobile: e.target.value })} disabled={dis} data-testid="b-cust-mobile" /></Field>
        <Field label="Email ID" optional><Input value={form.customer_email} onChange={(e) => setForm({ ...form, customer_email: e.target.value })} disabled={dis} data-testid="b-cust-email" /></Field>
        <Field label="PAN Number" optional><Input value={form.customer_pan} onChange={(e) => setForm({ ...form, customer_pan: e.target.value })} disabled={dis} data-testid="b-cust-pan" /></Field>
        <Field label="Address" span={2} optional><Textarea rows={2} value={form.customer_address} onChange={(e) => setForm({ ...form, customer_address: e.target.value })} disabled={dis} data-testid="b-cust-addr" /></Field>
      </Section>

      {/* Builder */}
      <Section icon={Building2} title="Builder / Developer Details">
        <Field label="Builder / Developer Name"><Input value={form.builder_name} onChange={(e) => setForm({ ...form, builder_name: e.target.value })} disabled={dis} data-testid="b-builder-name" /></Field>
        <Field label="Company Name"><Input value={form.builder_company} onChange={(e) => setForm({ ...form, builder_company: e.target.value })} disabled={dis} data-testid="b-builder-company" /></Field>
        <Field label="Builder RERA Reg. No."><Input value={form.builder_rera} onChange={(e) => setForm({ ...form, builder_rera: e.target.value })} disabled={dis} data-testid="b-builder-rera" /></Field>
        <Field label="Mobile Number"><Input value={form.builder_mobile} onChange={(e) => setForm({ ...form, builder_mobile: e.target.value })} disabled={dis} data-testid="b-builder-mobile" /></Field>
        <Field label="Email ID" optional><Input value={form.builder_email} onChange={(e) => setForm({ ...form, builder_email: e.target.value })} disabled={dis} data-testid="b-builder-email" /></Field>
        <Field label="GST Number" optional><Input value={form.builder_gst} onChange={(e) => setForm({ ...form, builder_gst: e.target.value })} disabled={dis} data-testid="b-builder-gst" /></Field>
        <Field label="Office Address" span={2} optional><Textarea rows={2} value={form.builder_address} onChange={(e) => setForm({ ...form, builder_address: e.target.value })} disabled={dis} data-testid="b-builder-addr" /></Field>
      </Section>

      {/* Property */}
      <Section icon={Building2} title="Property Details">
        <Field label="Project Name"><Input value={form.project_name} onChange={(e) => setForm({ ...form, project_name: e.target.value })} disabled={dis} data-testid="b-project" /></Field>
        <Field label="Building / Wing"><Input value={form.building_wing} onChange={(e) => setForm({ ...form, building_wing: e.target.value })} disabled={dis} data-testid="b-wing" /></Field>
        <Field label="Flat Number"><Input value={form.flat_number} onChange={(e) => setForm({ ...form, flat_number: e.target.value })} disabled={dis} data-testid="b-flat" /></Field>
        <Field label="Floor"><Input value={form.floor} onChange={(e) => setForm({ ...form, floor: e.target.value })} disabled={dis} data-testid="b-floor" /></Field>
        <Field label="Flat Type">
          <Select value={form.flat_type || undefined} onValueChange={(v) => setForm({ ...form, flat_type: v })} disabled={dis}>
            <SelectTrigger data-testid="b-flattype"><SelectValue placeholder="Select" /></SelectTrigger>
            <SelectContent>{FLAT_TYPES.map((t) => <SelectItem key={t} value={t} data-testid={`b-flattype-${t}`}>{t}</SelectItem>)}</SelectContent>
          </Select>
        </Field>
        <Field label="Carpet Area (sq mtr)"><Input type="number" step="any" value={form.carpet_area} onChange={(e) => setForm({ ...form, carpet_area: e.target.value })} disabled={dis} data-testid="b-area" /></Field>
        <Field label="Project RERA Number"><Input value={form.project_rera} onChange={(e) => setForm({ ...form, project_rera: e.target.value })} disabled={dis} data-testid="b-project-rera" /></Field>
        <Field label="Property Address" span={2}><Textarea rows={2} value={form.property_address} onChange={(e) => setForm({ ...form, property_address: e.target.value })} disabled={dis} data-testid="b-prop-addr" /></Field>
      </Section>

      {/* Transaction */}
      <Section icon={Landmark} title="Transaction Details">
        <Field label="Sale / Booking Date"><Input type="date" value={form.sale_booking_date} onChange={(e) => setForm({ ...form, sale_booking_date: e.target.value })} disabled={dis} data-testid="b-sale-date" /></Field>
        <Field label="Agreement Date"><Input type="date" value={form.agreement_date} onChange={(e) => setForm({ ...form, agreement_date: e.target.value })} disabled={dis} data-testid="b-agr-date" /></Field>
        <Field label="Agreement Registration No."><Input value={form.agreement_regn_number} onChange={(e) => setForm({ ...form, agreement_regn_number: e.target.value })} disabled={dis} data-testid="b-agr-regn" /></Field>
        <Field label="Total Agreement Value (₹)"><Input type="number" value={form.total_agreement_value} onChange={(e) => setForm({ ...form, total_agreement_value: e.target.value })} disabled={dis} data-testid="b-total-value" /></Field>
        <Field label="Booking Amount (₹)"><Input type="number" value={form.booking_amount} onChange={(e) => setForm({ ...form, booking_amount: e.target.value })} disabled={dis} data-testid="b-booking" /></Field>
        <Field label="Down Payment (₹)"><Input type="number" value={form.down_payment} onChange={(e) => setForm({ ...form, down_payment: e.target.value })} disabled={dis} data-testid="b-down" /></Field>
        <Field label="Loan Amount (₹)"><Input type="number" value={form.loan_amount} onChange={(e) => setForm({ ...form, loan_amount: e.target.value })} disabled={dis} data-testid="b-loan" /></Field>
        <Field label="Bank / Loan Provider"><Input value={form.bank_name} onChange={(e) => setForm({ ...form, bank_name: e.target.value })} disabled={dis} data-testid="b-bank" /></Field>
        <Field label="Balance (Agreement) — auto">
          <div className="rounded-lg bg-muted px-3 py-2 text-sm font-semibold" data-testid="b-balance-agr">{fmt(calc.balanceAgr)}</div>
        </Field>
      </Section>

      {/* Charges */}
      <Section icon={Receipt} title="Brokerage / Service Charges">
        <Field label="Brokerage % (of agreement value)"><Input type="number" step="any" value={form.brokerage_pct} onChange={(e) => setForm({ ...form, brokerage_pct: e.target.value })} disabled={dis} data-testid="b-broker-pct" /></Field>
        <Field label="Brokerage Amount (₹)">
          <Input type="number" value={num(form.brokerage_pct) > 0 ? calc.brokerage : form.brokerage_amount} disabled={dis || num(form.brokerage_pct) > 0}
            onChange={(e) => setForm({ ...form, brokerage_amount: e.target.value })} data-testid="b-broker-amt"
            className={num(form.brokerage_pct) > 0 ? "bg-muted" : ""} />
          {num(form.brokerage_pct) > 0 && <div className="text-[10px] text-muted-foreground mt-1">Auto = % × agreement value</div>}
        </Field>
        <Field label="Documentation Charges (₹)"><Input type="number" value={form.documentation_charges} onChange={(e) => setForm({ ...form, documentation_charges: e.target.value })} disabled={dis} data-testid="b-doc" /></Field>
        <Field label="Other Charges (₹)"><Input type="number" value={form.other_charges} onChange={(e) => setForm({ ...form, other_charges: e.target.value })} disabled={dis} data-testid="b-other" /></Field>
        <Field label="Discount (₹)"><Input type="number" value={form.discount} onChange={(e) => setForm({ ...form, discount: e.target.value })} disabled={dis} data-testid="b-discount" /></Field>
        <Field label="Tax / GST (₹)" optional><Input type="number" value={form.tax_gst} onChange={(e) => setForm({ ...form, tax_gst: e.target.value })} disabled={dis} data-testid="b-tax" /></Field>
        <Field label="Final Payable Amount — auto">
          <div className="rounded-lg bg-gold/10 border border-gold/40 px-3 py-2 font-display text-xl text-brand" data-testid="b-final">{fmt(calc.finalPayable)}</div>
          <div className="text-[10px] text-muted-foreground mt-1">= Brokerage + Documentation + Other + Tax − Discount</div>
        </Field>
      </Section>

      {/* Payment */}
      <Section icon={CreditCard} title="Payment Details">
        <Field label="Amount Received (₹)"><Input type="number" value={form.amount_received} onChange={(e) => setForm({ ...form, amount_received: e.target.value })} disabled={dis} data-testid="b-received" /></Field>
        <Field label="Payment Date"><Input type="date" value={form.payment_date} onChange={(e) => setForm({ ...form, payment_date: e.target.value })} disabled={dis} data-testid="b-pay-date" /></Field>
        <Field label="Payment Mode">
          <Select value={form.payment_mode || undefined} onValueChange={(v) => setForm({ ...form, payment_mode: v })} disabled={dis}>
            <SelectTrigger data-testid="b-pay-mode"><SelectValue placeholder="Select" /></SelectTrigger>
            <SelectContent>{PAY_MODES.map((m) => <SelectItem key={m} value={m} data-testid={`b-pay-mode-${m}`}>{m}</SelectItem>)}</SelectContent>
          </Select>
        </Field>
        <Field label="Transaction / UTR / Cheque No." optional><Input value={form.transaction_ref} onChange={(e) => setForm({ ...form, transaction_ref: e.target.value })} disabled={dis} data-testid="b-utr" /></Field>
        <Field label="Balance Due — auto">
          <div className="rounded-lg bg-red-50 border border-red-200 px-3 py-2 text-sm font-semibold text-red-700" data-testid="b-balance-due">{fmt(calc.balanceDue)}</div>
        </Field>
        <Field label="Payment Status — auto">
          <div className={`rounded-lg px-3 py-2 text-sm font-semibold uppercase tracking-widest ${statusStyle}`} data-testid="b-pay-status">{calc.status.replace("_", " ")}</div>
        </Field>
      </Section>

      {/* Remarks + Terms */}
      <Section icon={FileText} title="Remarks & Terms">
        <Field label="Remarks / Notes" span={2} optional>
          <Textarea rows={3} value={form.remarks} onChange={(e) => setForm({ ...form, remarks: e.target.value })} disabled={dis} data-testid="b-remarks" />
        </Field>
        <Field label="Terms & Conditions (editable)" span={2}>
          <Textarea rows={5} value={form.terms} onChange={(e) => setForm({ ...form, terms: e.target.value })} disabled={dis} data-testid="b-terms" className="text-xs" />
          <div className="text-[10px] text-muted-foreground mt-1">Defaults come from Admin → Company Settings. You can adjust per bill.</div>
        </Field>
      </Section>

      {/* Action bar */}
      <div className="sticky bottom-3 rounded-xl border border-border bg-card/95 backdrop-blur p-3 flex gap-2 flex-wrap justify-end shadow-lg">
        <Button variant="outline" onClick={previewPdf} disabled={busy} data-testid="bill-preview-btn-2"><Eye size={14} className="mr-1" />Preview Bill</Button>
        <Button variant="outline" onClick={() => printBill(id)} disabled={!id} data-testid="bill-print-btn"><Printer size={14} className="mr-1" />Print</Button>
        <Button variant="outline" onClick={() => downloadPdf(id)} disabled={!id} data-testid="bill-pdf-btn"><Download size={14} className="mr-1" />Download PDF</Button>
        <Button variant="outline" className="border-emerald-300 text-emerald-700 hover:bg-emerald-50" onClick={() => { setSharePhone((form.customer_mobile || "").replace(/\D/g, "").slice(-10)); setShareOpen(true); }} disabled={!id} data-testid="bill-whatsapp-btn"><MessageCircle size={14} className="mr-1" />WhatsApp</Button>
        {!readOnly && (
          <Button onClick={save} disabled={busy} className="bg-brand text-white hover:bg-brand-600" data-testid="bill-save-btn-2"><Save size={14} className="mr-1" />{busy ? "Saving…" : isEdit ? "Update Bill" : "Save Bill"}</Button>
        )}
      </div>

      {/* WhatsApp share dialog */}
      <Dialog open={shareOpen} onOpenChange={setShareOpen}>
        <DialogContent className="max-w-md" data-testid="bill-whatsapp-dialog">
          <DialogHeader><DialogTitle className="font-display text-2xl flex items-center gap-2"><MessageCircle size={20} className="text-emerald-600" /> Send Bill on WhatsApp</DialogTitle></DialogHeader>
          <div className="space-y-4">
            <div className="rounded-lg bg-emerald-50 border border-emerald-200 p-3 text-xs text-emerald-900">
              <div className="font-semibold mb-1">{form.bill_no} — {form.customer_name}</div>
              A public download link (valid 7 days) will be generated and WhatsApp will open with a pre-filled message.
            </div>
            <div>
              <Label>Customer WhatsApp number</Label>
              <div className="flex gap-2 items-center mt-1">
                <span className="text-sm font-medium bg-muted px-2 py-2 rounded border border-border">+91</span>
                <Input inputMode="numeric" maxLength={10} value={sharePhone} onChange={(e) => setSharePhone(e.target.value.replace(/\D/g, "").slice(0, 10))} placeholder="10-digit mobile" data-testid="bill-wa-phone" />
              </div>
            </div>
            <DialogFooter>
              <Button variant="outline" onClick={() => setShareOpen(false)} disabled={shareBusy}>Cancel</Button>
              <Button className="bg-emerald-600 hover:bg-emerald-700 text-white" onClick={sendWhatsApp} disabled={shareBusy || !sharePhone || sharePhone.length < 10} data-testid="bill-wa-send">
                <MessageCircle size={14} className="mr-2" />{shareBusy ? "Generating…" : "Open WhatsApp"}
              </Button>
            </DialogFooter>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
