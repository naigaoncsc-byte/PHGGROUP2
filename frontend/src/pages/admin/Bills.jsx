import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "@/lib/api";
import { confirmDelete } from "@/lib/confirmDelete";
import { useAuth } from "@/context/AuthContext";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectTrigger, SelectValue, SelectContent, SelectItem } from "@/components/ui/select";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { Plus, FileText, Eye, CopyPlus, Printer, Download, MessageCircle, Trash2, Search, X, FileType2 } from "lucide-react";
import { downloadBill, openBillPdf } from "@/lib/billDownload";
import { ExportImportBar } from "@/components/ExportImportBar";

const STATUS_LABEL = { paid: "Paid", partially_paid: "Partially Paid", unpaid: "Unpaid" };
const STATUS_STYLE = {
  paid: "bg-emerald-100 text-emerald-700 border-emerald-200",
  partially_paid: "bg-amber-100 text-amber-800 border-amber-200",
  unpaid: "bg-red-100 text-red-700 border-red-200",
};
const fmt = (v) => `₹ ${(Number(v) || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;

export default function Bills() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const canEdit = user && ["super_admin", "admin", "senior_manager", "manager", "accountant"].includes(user.role);
  const [items, setItems] = useState([]);
  const [filters, setFilters] = useState({ customer: "", builder: "", project: "", flat: "", bill_no: "", date_from: "", date_to: "", payment_status: "all" });
  const [shareOpen, setShareOpen] = useState(false);
  const [shareBill, setShareBill] = useState(null);
  const [sharePhone, setSharePhone] = useState("");
  const [shareBusy, setShareBusy] = useState(false);

  const load = async () => {
    try {
      const params = {};
      Object.entries(filters).forEach(([k, v]) => { if (v && v !== "all") params[k] = v; });
      const { data } = await api.get("/bills", { params });
      setItems(data || []);
    } catch { setItems([]); }
  };
  useEffect(() => { load(); /* eslint-disable-next-line */ }, []);

  const search = (e) => { e?.preventDefault(); load(); };
  const clearFilters = () => { setFilters({ customer: "", builder: "", project: "", flat: "", bill_no: "", date_from: "", date_to: "", payment_status: "all" }); setTimeout(load, 50); };

  const [perms, setPerms] = useState({});
  useEffect(() => { api.get("/bills-me-permissions").then((r) => setPerms(r.data.permissions || {})).catch(() => {}); }, []);
  const downloadPdf = async (b) => { const r = await downloadBill(b, "pdf"); if (r === "verification_required" && perms.edit_invoice) navigate(`/admin/bills/${b.id}/edit`); };
  const downloadDocx = async (b) => { const r = await downloadBill(b, "docx"); if (r === "verification_required" && perms.edit_invoice) navigate(`/admin/bills/${b.id}/edit`); };
  const printBill = (b) => openBillPdf(b, true);

  const duplicateBill = async (b) => {
    try {
      const { data } = await api.post(`/bills/${b.id}/duplicate`);
      toast.success(`Duplicated → ${data.bill_no}`);
      load();
    } catch (e) { toast.error(e.response?.data?.detail || "Duplicate failed"); }
  };

  const deleteBill = async (b) => {
    if (!(await confirmDelete("Bills & Payments", `Delete bill ${b.bill_no}?`))) return;
    try {
      await api.delete(`/bills/${b.id}`);
      toast.success("Bill deleted");
      load();
    } catch (e) { toast.error(e.response?.data?.detail || "Delete failed"); }
  };

  const openShare = (b) => {
    const def = (b.customer_mobile || "").replace(/\D/g, "").slice(-10);
    setSharePhone(def);
    setShareBill(b);
    setShareOpen(true);
  };

  const sendWhatsApp = async () => {
    const cleaned = (sharePhone || "").replace(/\D/g, "");
    if (cleaned.length < 10) { toast.error("Enter a valid 10-digit WhatsApp number"); return; }
    const waNumber = cleaned.length === 10 ? `91${cleaned}` : cleaned;
    setShareBusy(true);
    try {
      const res = await api.post(`/bills/${shareBill.id}/share`, {});
      const url = res.data.share_url;
      const msg = `Hi ${shareBill.customer_name},\nPlease find your Bill / Invoice ${shareBill.bill_no} from Property Hub here:\n${url}\n\nAmount: ${fmt(shareBill.final_payable)} · Balance Due: ${fmt(shareBill.balance_due)}\n\nRegards,\nProperty Hub`;
      window.open(`https://wa.me/${waNumber}?text=${encodeURIComponent(msg)}`, "_blank", "noopener");
      toast.success("Opening WhatsApp with the bill link");
      setShareOpen(false);
    } catch (e) {
      toast.error(e.response?.data?.detail || "Share failed");
    } finally { setShareBusy(false); }
  };

  return (
    <div className="space-y-5">
      <div className="flex items-end justify-between flex-wrap gap-3">
        <div>
          <div className="text-[10px] uppercase tracking-[0.28em] text-brand mb-1">Property Hub</div>
          <h1 className="font-display text-4xl leading-tight">Sale Bill / Invoice</h1>
          <p className="text-sm text-muted-foreground mt-1">Generate professional bills for flats purchased from builders/developers.</p>
        </div>
        {canEdit && (
          <Button onClick={() => navigate("/admin/bills/new")} className="bg-brand text-white hover:bg-brand-600" data-testid="new-bill-btn">
            <Plus size={14} className="mr-1" />New Bill
          </Button>
        )}
      </div>
      <ExportImportBar module="bills" label="Sale Bills" />

      {/* Filters */}
      <form onSubmit={search} className="rounded-xl border border-border bg-card p-4" data-testid="bill-filters">
        <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-8 gap-3">
          <div className="col-span-2"><Label className="text-xs">Customer</Label><Input value={filters.customer} onChange={(e) => setFilters({ ...filters, customer: e.target.value })} placeholder="Name" data-testid="f-customer" /></div>
          <div className="col-span-2 md:col-span-1"><Label className="text-xs">Builder</Label><Input value={filters.builder} onChange={(e) => setFilters({ ...filters, builder: e.target.value })} placeholder="Builder" data-testid="f-builder" /></div>
          <div className="col-span-2 md:col-span-1"><Label className="text-xs">Project</Label><Input value={filters.project} onChange={(e) => setFilters({ ...filters, project: e.target.value })} placeholder="Project" data-testid="f-project" /></div>
          <div><Label className="text-xs">Flat No.</Label><Input value={filters.flat} onChange={(e) => setFilters({ ...filters, flat: e.target.value })} placeholder="302" data-testid="f-flat" /></div>
          <div><Label className="text-xs">Invoice No.</Label><Input value={filters.bill_no} onChange={(e) => setFilters({ ...filters, bill_no: e.target.value })} placeholder="PH/SALE/…" data-testid="f-billno" /></div>
          <div><Label className="text-xs">From</Label><Input type="date" value={filters.date_from} onChange={(e) => setFilters({ ...filters, date_from: e.target.value })} data-testid="f-from" /></div>
          <div><Label className="text-xs">To</Label><Input type="date" value={filters.date_to} onChange={(e) => setFilters({ ...filters, date_to: e.target.value })} data-testid="f-to" /></div>
        </div>
        <div className="flex items-center gap-2 mt-3 flex-wrap">
          <Select value={filters.payment_status} onValueChange={(v) => setFilters({ ...filters, payment_status: v })}>
            <SelectTrigger className="w-[180px]" data-testid="f-status"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All statuses</SelectItem>
              <SelectItem value="paid">Paid</SelectItem>
              <SelectItem value="partially_paid">Partially Paid</SelectItem>
              <SelectItem value="unpaid">Unpaid</SelectItem>
            </SelectContent>
          </Select>
          <Button type="submit" className="bg-brand text-white hover:bg-brand-600" data-testid="f-search"><Search size={14} className="mr-1" />Search</Button>
          <Button type="button" variant="outline" onClick={clearFilters} data-testid="f-clear"><X size={14} className="mr-1" />Clear</Button>
        </div>
      </form>

      {/* History table */}
      <div className="rounded-xl border border-border bg-card overflow-x-auto" data-testid="bill-history">
        <table className="w-full text-sm min-w-[1100px]">
          <thead className="bg-muted/50 text-xs uppercase tracking-widest text-muted-foreground">
            <tr>
              <th className="text-left px-4 py-3">Invoice No.</th>
              <th className="text-left px-4 py-3">Date</th>
              <th className="text-left px-4 py-3">Customer</th>
              <th className="text-left px-4 py-3">Builder</th>
              <th className="text-left px-4 py-3">Project</th>
              <th className="text-left px-4 py-3">Flat</th>
              <th className="text-right px-4 py-3">Agreement Value</th>
              <th className="text-right px-4 py-3">Bill Amount</th>
              <th className="text-right px-4 py-3">Received</th>
              <th className="text-right px-4 py-3">Balance</th>
              <th className="text-left px-4 py-3">Status</th>
              <th className="text-right px-4 py-3">Actions</th>
            </tr>
          </thead>
          <tbody>
            {items.length === 0 && (
              <tr><td colSpan={12} className="text-center py-12 text-muted-foreground">
                No bills yet. {canEdit && <>Click <b>New Bill</b> to create one.</>}
              </td></tr>
            )}
            {items.map((b) => (
              <tr key={b.id} className="border-t border-border hover:bg-muted/20" data-testid={`bill-row-${b.id}`}>
                <td className="px-4 py-3 font-mono text-xs">{b.bill_no}</td>
                <td className="px-4 py-3 text-xs text-muted-foreground">{b.bill_date}</td>
                <td className="px-4 py-3">{b.customer_name}</td>
                <td className="px-4 py-3 text-xs">{b.builder_name || b.builder_company || "—"}</td>
                <td className="px-4 py-3 text-xs">{b.project_name || "—"}</td>
                <td className="px-4 py-3 text-xs">{b.flat_number || "—"}</td>
                <td className="px-4 py-3 text-right text-xs">{fmt(b.total_agreement_value)}</td>
                <td className="px-4 py-3 text-right font-semibold">{fmt(b.final_payable)}</td>
                <td className="px-4 py-3 text-right text-xs text-emerald-700">{fmt(b.amount_received)}</td>
                <td className="px-4 py-3 text-right text-xs text-red-600">{fmt(b.balance_due)}</td>
                <td className="px-4 py-3"><span className={`text-[10px] uppercase tracking-widest px-2 py-0.5 rounded border ${STATUS_STYLE[b.payment_status]}`} data-testid={`bill-status-${b.id}`}>{STATUS_LABEL[b.payment_status]}</span></td>
                <td className="px-4 py-3 text-right whitespace-nowrap">
                  <Button variant="ghost" size="sm" asChild data-testid={`bill-view-${b.id}`} title="View"><Link to={`/admin/bills/${b.id}`}><Eye size={14} /></Link></Button>
                  {perms.edit_invoice && <Button variant="ghost" size="sm" asChild data-testid={`bill-edit-${b.id}`} title="Edit Invoice"><Link to={`/admin/bills/${b.id}/edit`}><FileText size={14} className="text-brand" /></Link></Button>}
                  {canEdit && <Button variant="ghost" size="sm" onClick={() => duplicateBill(b)} data-testid={`bill-dup-${b.id}`} title="Duplicate"><CopyPlus size={14} /></Button>}
                  <Button variant="ghost" size="sm" onClick={() => printBill(b)} data-testid={`bill-print-${b.id}`} title="Print"><Printer size={14} /></Button>
                  <Button variant="ghost" size="sm" onClick={() => downloadPdf(b)} disabled={perms.download === false} data-testid={`bill-download-${b.id}`} title="Download PDF"><Download size={14} /></Button>
                  <Button variant="ghost" size="sm" onClick={() => downloadDocx(b)} disabled={perms.download === false} data-testid={`bill-docx-${b.id}`} title="Download Word (.docx)"><FileType2 size={14} /></Button>
                  <Button variant="ghost" size="sm" onClick={() => openShare(b)} data-testid={`bill-whatsapp-${b.id}`} title="Share on WhatsApp"><MessageCircle size={14} className="text-emerald-600" /></Button>
                  {canEdit && <Button data-perm="delete" variant="ghost" size="sm" onClick={() => deleteBill(b)} data-testid={`bill-delete-${b.id}`} title="Delete"><Trash2 size={14} className="text-destructive" /></Button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* WhatsApp share dialog */}
      <Dialog open={shareOpen} onOpenChange={setShareOpen}>
        <DialogContent className="max-w-md" data-testid="bill-whatsapp-dialog">
          <DialogHeader>
            <DialogTitle className="font-display text-2xl flex items-center gap-2">
              <MessageCircle size={20} className="text-emerald-600" /> Send Bill on WhatsApp
            </DialogTitle>
          </DialogHeader>
          <div className="space-y-4">
            <div className="rounded-lg bg-emerald-50 border border-emerald-200 p-3 text-xs text-emerald-900">
              <div className="font-semibold mb-1">{shareBill?.bill_no} — {shareBill?.customer_name}</div>
              A public download link (valid 7 days) will be generated and WhatsApp will open with a pre-filled message.
            </div>
            <div>
              <Label>Customer WhatsApp number</Label>
              <div className="flex gap-2 items-center mt-1">
                <span className="text-sm font-medium bg-muted px-2 py-2 rounded border border-border">+91</span>
                <Input inputMode="numeric" maxLength={10} value={sharePhone}
                  onChange={(e) => setSharePhone(e.target.value.replace(/\D/g, "").slice(0, 10))}
                  placeholder="10-digit mobile" data-testid="bill-wa-phone" />
              </div>
            </div>
            <DialogFooter>
              <Button variant="outline" onClick={() => setShareOpen(false)} disabled={shareBusy}>Cancel</Button>
              <Button className="bg-emerald-600 hover:bg-emerald-700 text-white" onClick={sendWhatsApp}
                disabled={shareBusy || !sharePhone || sharePhone.length < 10} data-testid="bill-wa-send">
                <MessageCircle size={14} className="mr-2" />{shareBusy ? "Generating…" : "Open WhatsApp"}
              </Button>
            </DialogFooter>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
