import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { ArrowLeft, Pencil, Download, FileType2, Printer, AlertTriangle, History } from "lucide-react";
import { downloadBill, openBillPdf, fmtInr, maskAccount } from "@/lib/billDownload";

const STATUS = { paid: "bg-emerald-100 text-emerald-700", partially_paid: "bg-amber-100 text-amber-800", unpaid: "bg-red-100 text-red-700" };
const Row = ({ k, v }) => (v ? <div className="flex justify-between gap-3 py-0.5"><span className="text-muted-foreground">{k}</span><span className="text-right">{v}</span></div> : null);
const Card = ({ title, children, testId }) => <div className="rounded-xl border border-border bg-card p-4 text-sm" data-testid={testId}><div className="text-[10px] uppercase tracking-[0.22em] text-brand mb-2">{title}</div>{children}</div>;

export default function BillDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [bill, setBill] = useState(null);
  const [perms, setPerms] = useState({});
  const [history, setHistory] = useState(null);
  useEffect(() => {
    api.get(`/bills/${id}`).then((r) => setBill(r.data)).catch(() => { toast.error("Invoice not found"); navigate("/admin/bills"); });
    api.get("/bills-me-permissions").then((r) => setPerms(r.data.permissions || {})).catch(() => {});
  }, [id, navigate]);
  if (!bill) return <div className="text-sm text-muted-foreground">Loading…</div>;
  const c = bill.company || {}; const b = bill.bank || {};
  const dl = async (fmt) => { const r = await downloadBill(bill, fmt); if (r === "verification_required" && perms.edit_invoice) navigate(`/admin/bills/${id}/edit`); };
  return (
    <div className="space-y-4 max-w-5xl mx-auto" data-testid="bill-detail">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div><Button variant="ghost" size="sm" onClick={() => navigate("/admin/bills")} className="mb-2 -ml-2" data-testid="bill-detail-back"><ArrowLeft size={14} className="mr-1" />Bill History</Button>
          <h1 className="font-display text-3xl leading-tight" data-testid="bill-detail-no">{bill.bill_no}</h1>
          <div className="text-sm text-muted-foreground">{bill.bill_date}{bill.due_date ? ` · due ${bill.due_date}` : ""} · <span className={`px-2 py-0.5 rounded text-[10px] uppercase tracking-widest ${STATUS[bill.payment_status]}`} data-testid="bill-detail-status">{(bill.payment_status || "unpaid").replace("_", " ")}</span></div></div>
        <div className="flex flex-wrap gap-2">
          {perms.edit_invoice && <Button asChild className="bg-brand text-white hover:bg-brand-600" data-testid="bill-detail-edit"><Link to={`/admin/bills/${id}/edit`}><Pencil size={14} className="mr-1" />Edit Invoice</Link></Button>}
          <Button variant="outline" onClick={() => openBillPdf(bill, true)} data-testid="bill-detail-print"><Printer size={14} className="mr-1" />Print</Button>
          <Button variant="outline" onClick={() => dl("pdf")} disabled={perms.download === false} data-testid="bill-detail-pdf"><Download size={14} className="mr-1" />Download PDF</Button>
          <Button variant="outline" onClick={() => dl("docx")} disabled={perms.download === false} data-testid="bill-detail-docx"><FileType2 size={14} className="mr-1" />Download Word (.docx)</Button>
        </div>
      </div>
      {bill.verification_required && <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900 flex gap-2" data-testid="bill-detail-verify"><AlertTriangle size={14} className="shrink-0 mt-0.5" />This invoice has no saved company / bank details (created before snapshots were introduced). Downloads are blocked until an authorized user verifies the details in Edit Invoice. Current defaults are never substituted silently.</div>}
      <div className="grid gap-3 md:grid-cols-2">
        <Card title="Issuing company (as saved on this invoice)" testId="bill-detail-company">{c.company_name ? <>{c.logo_url && <img src={c.logo_url} alt="logo" className="h-10 mb-2 object-contain" />}<div className="font-semibold">{c.company_name}</div><div className="text-xs text-muted-foreground">{c.office_address}</div><Row k="Branch" v={c.branch} /><Row k="Phone" v={c.mobile} /><Row k="Email" v={c.email} /><Row k="GSTIN" v={c.gstin} /><Row k="PAN" v={c.pan} /><Row k="MahaRERA" v={c.rera_number} /><Row k="Signatory" v={c.signatory_name} /></> : <span className="text-muted-foreground">Not saved</span>}</Card>
        <Card title="Bank & payment details" testId="bill-detail-bank">{b.bank_name || b.upi_id ? <div className="flex gap-3"><div className="flex-1"><Row k="Account holder" v={b.account_holder} /><Row k="Bank" v={b.bank_name} /><Row k="Branch" v={b.branch} /><Row k="Account no." v={maskAccount(b.account_number)} /><Row k="IFSC" v={b.ifsc} /><Row k="Type" v={b.account_type} /><Row k="UPI" v={b.upi_id} /></div>{bill.qr_data_url && <img src={bill.qr_data_url} alt="UPI QR" className="h-20 w-20 border border-border rounded" data-testid="bill-detail-qr" />}</div> : <span className="text-muted-foreground">No bank details on this invoice</span>}</Card>
        <Card title="Customer" testId="bill-detail-customer"><div className="font-semibold">{bill.customer_name}</div><Row k="Joint purchaser" v={bill.joint_purchaser_name} /><Row k="Mobile" v={bill.customer_mobile} /><Row k="Email" v={bill.customer_email} /><Row k="PAN" v={bill.customer_pan} /><Row k="GSTIN" v={bill.customer_gstin} /><Row k="Address" v={bill.customer_address} /></Card>
        <Card title="Property" testId="bill-detail-property"><Row k="Project" v={bill.project_name} /><Row k="Builder" v={bill.builder_name} /><Row k="Wing" v={bill.building_wing} /><Row k="Flat / Shop" v={bill.flat_number} /><Row k="Floor" v={bill.floor} /><Row k="Address" v={bill.property_address} /><Row k="Project RERA" v={bill.project_rera} /><Row k="Reference" v={bill.reference_number} /></Card>
      </div>
      <Card title="Charges" testId="bill-detail-charges">
        {bill.items?.length ? <table className="w-full text-sm"><thead className="text-[10px] uppercase text-muted-foreground"><tr><th className="text-left py-1">Description</th><th className="text-right">Qty</th><th className="text-right">Rate</th><th className="text-right">Disc.</th><th className="text-right">Tax</th><th className="text-right">Amount</th></tr></thead><tbody>{bill.items.map((it, i) => <tr key={i} className="border-t border-border"><td className="py-1">{it.description}</td><td className="text-right">{it.qty}</td><td className="text-right">{fmtInr(it.rate)}</td><td className="text-right">{it.discount ? fmtInr(it.discount) : "—"}</td><td className="text-right">{it.tax_rate ? `${it.tax_rate}%` : "—"}</td><td className="text-right">{fmtInr(it.total)}</td></tr>)}</tbody></table>
          : <><Row k="Brokerage" v={fmtInr(bill.brokerage_amount)} /><Row k="Documentation" v={bill.documentation_charges ? fmtInr(bill.documentation_charges) : ""} /><Row k="Other charges" v={bill.other_charges ? fmtInr(bill.other_charges) : ""} /><Row k="Tax / GST" v={bill.tax_gst ? fmtInr(bill.tax_gst) : ""} /><Row k="Discount" v={bill.discount ? `- ${fmtInr(bill.discount)}` : ""} /></>}
        <div className="mt-2 border-t border-border pt-2 flex flex-wrap justify-between gap-2"><div className="text-xs italic text-muted-foreground">{bill.amount_in_words}</div><div className="font-display text-2xl text-brand" data-testid="bill-detail-total">{fmtInr(bill.final_payable)}</div></div>
        <div className="grid grid-cols-2 gap-2 text-xs mt-2"><div>Received: <b>{fmtInr(bill.amount_received)}</b>{bill.payment_mode ? ` · ${bill.payment_mode}` : ""}{bill.transaction_ref ? ` · ${bill.transaction_ref}` : ""}</div><div className="text-right">Balance due: <b className="text-red-700" data-testid="bill-detail-due">{fmtInr(bill.balance_due)}</b></div></div>
      </Card>
      <div className="rounded-xl border border-border bg-card p-4"><button type="button" className="text-sm inline-flex items-center gap-2 text-brand" onClick={() => history ? setHistory(null) : api.get(`/bills/${id}/history`).then((r) => setHistory(r.data.history || []))} data-testid="bill-detail-history-toggle"><History size={14} />{history ? "Hide edit history" : "Show edit history"}</button>
        {history && <div className="mt-3 divide-y divide-border text-xs" data-testid="bill-detail-history">{history.length === 0 && <div className="text-muted-foreground py-2">No edits recorded yet.</div>}{history.map((h, i) => <div key={i} className="py-2"><div className="font-medium">{h.by_name} · {h.at_ist || h.at}</div><ul className="mt-1 space-y-0.5 text-muted-foreground">{(h.changes || []).map((ch, j) => <li key={j}><span className="text-foreground">{ch.field}</span>: {String(ch.from ?? "—")} → {String(ch.to ?? "—")}</li>)}</ul></div>)}</div>}</div>
    </div>
  );
}
