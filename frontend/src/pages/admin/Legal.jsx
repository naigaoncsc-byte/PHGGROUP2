import { useEffect, useState } from "react";
import { api, formatCurrency } from "@/lib/api";
import { confirmDelete } from "@/lib/confirmDelete";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Plus, Download, Eye, Trash2, ShieldAlert, ScrollText, FileSignature, Clock, User, FileText, MessageCircle, RotateCcw, IndianRupee } from "lucide-react";
import { HoverCard, HoverCardContent, HoverCardTrigger } from "@/components/ui/hover-card";
import { toast } from "sonner";
import { useAuth } from "@/context/AuthContext";
import { QuotationBankPicker } from "@/components/legal/QuotationBankPicker";
import { QuotationPaymentDialog, PaymentBadge, PAY_STATUS } from "@/components/legal/QuotationPaymentDialog";
import { API } from "@/lib/api";
import PhoneInput, { validatePhone } from "@/components/PhoneInput";
import { ExportImportBar } from "@/components/ExportImportBar";

const TODAY = new Date().toISOString().slice(0, 10);

const EMPTY = {
  agreement_type: "sale",
  party_first_name: "", party_first_address: "", party_first_pan: "", party_first_mobile: "",
  party_second_name: "", party_second_address: "", party_second_pan: "", party_second_mobile: "",
  property_address: "", property_type: "flat", property_area_sqft: 0, property_description: "", ready_reckoner_value: 0,
  consideration: 0, token_amount: 0, security_deposit: 0, duration_months: 11, possession_date: "", renewal_date: "",
  place: "Vasai, Palghar", agreement_date: TODAY, witness_1: "", witness_2: "", custom_terms: "",
  workflow_status: "new",
  agreement_value: 0, downpayment: 0, government_value: 0, stamp_duty: 0, regn_fee: 0, dhc: 0, society_trf_set: 0, other_service_chg: 0,
  documents_required: "PAN CARD / ADHAR CARD COPY\nPHOTO\nSHARE CERTIFICATE\nSOC. MAINTENANCE BILL & SOC CERTIFICATE\nELECTRICITY BILL\nPROPERTY TAX\nASSESSMENT CERTIFICATE\nLOAN OUTSTANDING STATEMENT",
  quotation_base: "higher", stamp_duty_pct: 0, regn_fee_pct: 0,
  bank_account_id: "", show_bank_details: true, show_payment_qr: true,
};

const BUILTIN_TYPES = { sale: "Sale Agreement", rent: "Rental Agreement", leave_license: "Leave & License", manual: "Manual / Custom" };
const PCT_OPTIONS = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10];
const prettyType = (t, customTypes = []) => BUILTIN_TYPES[t] || (customTypes.find((c) => c.slug === t)?.name) || (t || "").replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

const WORKFLOW_STEPS = ["new", "in_progress", "completed", "delivered"];
const WORKFLOW_LABEL = { new: "New", in_progress: "In progress", completed: "Completed", delivered: "Delivered" };
const WORKFLOW_STYLE = {
  new: "bg-sky-100 text-sky-800 border-sky-200",
  in_progress: "bg-amber-100 text-amber-800 border-amber-200",
  completed: "bg-brand-50 text-brand border-brand/30",
  delivered: "bg-emerald-100 text-emerald-800 border-emerald-200",
};

export default function AdminLegal() {
  const { user } = useAuth();
  const isSuperAdmin = user?.role === "super_admin";
  const allowedCreate = user && ["super_admin", "admin", "senior_manager", "manager", "legal", "document_executive"].includes(user.role);
  const allowedView = user && ["super_admin", "admin", "senior_manager", "manager", "legal", "document_executive", "accountant"].includes(user.role);

  const [items, setItems] = useState([]);
  const [quotations, setQuotations] = useState([]);
  const [trashedQuotations, setTrashedQuotations] = useState([]);
  const [tab, setTab] = useState("agreements"); // 'agreements' | 'quotations' | 'trash'
  const [customTypes, setCustomTypes] = useState([]);
  const [newCustomType, setNewCustomType] = useState("");
  const [savingCustomType, setSavingCustomType] = useState(false);
  const [typeFilter, setTypeFilter] = useState("all");
  const [open, setOpen] = useState(false);
  const [quotationMode, setQuotationMode] = useState(false);
  const [editingQuotationId, setEditingQuotationId] = useState(null); // null = new, id = editing saved
  const [payQuotation, setPayQuotation] = useState(null);
  const [payFilter, setPayFilter] = useState("");
  const [dialogDirty, setDialogDirty] = useState(false); // becomes true when form changes after save
  const [form, setForm] = useState(EMPTY);
  const [busy, setBusy] = useState(false);
  const [shareOpen, setShareOpen] = useState(false);
  const [shareCtx, setShareCtx] = useState(null); // { source: 'quotation'|'agreement', agreementId?, defaultPhone?, title }
  const [sharePhone, setSharePhone] = useState("");
  const [shareFormat, setShareFormat] = useState("pdf");
  const [shareBusy, setShareBusy] = useState(false);

  const openShareForQuotation = () => {
    // Pull default WhatsApp number from Party 2 (client) then Party 1
    const def = (form.party_second_mobile || form.party_first_mobile || "").replace(/\D/g, "").slice(-10);
    setSharePhone(def);
    setShareFormat("pdf");
    setShareCtx({ source: "quotation", title: `Quotation for ${form.party_second_name || form.party_first_name || "client"}` });
    setShareOpen(true);
  };

  const openShareForAgreement = (a) => {
    const def = (a.party_second_mobile || a.party_first_mobile || "").replace(/\D/g, "").slice(-10);
    setSharePhone(def);
    setShareFormat("pdf");
    setShareCtx({ source: "agreement", agreementId: a.id, agreementNo: a.agreement_no, clientName: a.party_second_name, title: `Agreement ${a.agreement_no}` });
    setShareOpen(true);
  };

  const sendOnWhatsapp = async () => {
    const cleaned = (sharePhone || "").replace(/\D/g, "");
    if (cleaned.length < 10) { toast.error("Enter a valid 10-digit WhatsApp number"); return; }
    const waNumber = cleaned.length === 10 ? `91${cleaned}` : cleaned;
    setShareBusy(true);
    try {
      let res;
      if (shareCtx.source === "quotation") {
        res = await api.post("/legal/quotation/share", { ...quotationPayload(), share_format: shareFormat });
      } else if (shareCtx.source === "saved_quotation") {
        const kind = shareFormat === "docx" ? "quotation_docx" : "quotation_pdf";
        res = await api.post(`/legal/quotations/${shareCtx.quotationId}/share`, { kind });
      } else {
        const kind = shareFormat === "docx" ? "quotation_docx" : "agreement_pdf";
        res = await api.post(`/legal/agreements/${shareCtx.agreementId}/share`, { kind });
      }
      const url = res.data.share_url;
      const label = (shareCtx.source === "quotation" || shareCtx.source === "saved_quotation")
        ? `Hi, please find your quotation from Shree Samarth Consultancy here:\n${url}\n\nRegards,\nShree Samarth Consultancy`
        : `Hi, please find your ${shareCtx.title} from Shree Samarth Consultancy here:\n${url}\n\nRegards,\nShree Samarth Consultancy`;
      const wa = `https://wa.me/${waNumber}?text=${encodeURIComponent(label)}`;
      window.open(wa, "_blank", "noopener");
      toast.success("Opening WhatsApp — the link is copied in the message.");
      setShareOpen(false);
    } catch (e) {
      toast.error(e.response?.data?.detail || "WhatsApp share failed");
    } finally {
      setShareBusy(false);
    }
  };

  const load = async () => {
    if (!allowedView) return;
    const params = {};
    if (typeFilter !== "all") params.agreement_type = typeFilter;
    try {
      const { data } = await api.get("/legal/agreements", { params });
      setItems(data);
    } catch { setItems([]); }
  };

  const loadCustomTypes = async () => {
    if (!allowedView) return;
    try {
      const { data } = await api.get("/legal/custom-types");
      setCustomTypes(data || []);
    } catch { setCustomTypes([]); }
  };

  const loadQuotations = async () => {
    if (!allowedView) return;
    try {
      const { data } = await api.get("/legal/quotations");
      setQuotations(data || []);
    } catch { setQuotations([]); }
  };

  const loadTrashedQuotations = async () => {
    if (!isSuperAdmin) return;
    try {
      const { data } = await api.get("/legal/quotations/trash");
      setTrashedQuotations(data || []);
    } catch { setTrashedQuotations([]); }
  };

  useEffect(() => { load(); /* eslint-disable-next-line */ }, [typeFilter, allowedView]);
  useEffect(() => { loadCustomTypes(); loadQuotations(); loadTrashedQuotations(); /* eslint-disable-next-line */ }, [allowedView, isSuperAdmin]);

  // Auto-compute Government Value = Built-up Area (sq mtr) × Ready Reckoner Value
  useEffect(() => {
    const area = Number(form.property_area_sqft) || 0;
    const rrv = Number(form.ready_reckoner_value) || 0;
    if (area > 0 && rrv > 0) {
      const gv = Math.round(area * rrv * 100) / 100;
      setForm((f) => (Number(f.government_value) === gv ? f : { ...f, government_value: gv }));
    }
    // eslint-disable-next-line
  }, [form.property_area_sqft, form.ready_reckoner_value]);

  useEffect(() => {
    if (open && quotationMode) {
      // Scroll straight to Client Quotation section
      setTimeout(() => {
        const el = document.querySelector('[data-testid="quotation-section"]');
        if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
      }, 250);
    }
  }, [open, quotationMode]);

  const saveQuotation = async () => {
    if (!form.party_first_name || !form.party_second_name) { toast.error("Enter both party names"); return; }
    if (!form.property_address) { toast.error("Enter property address"); return; }
    setBusy(true);
    try {
      const { data } = await api.post("/legal/quotations", quotationPayload());
      toast.success(`Quotation saved — ${data.quotation_no}. You can now share it.`);
      await loadQuotations();
      setEditingQuotationId(data.id);
      setDialogDirty(false);
    } catch (e) {
      toast.error(e.response?.data?.detail || "Failed to save quotation");
    } finally {
      setBusy(false);
    }
  };

  const updateQuotation = async () => {
    if (!editingQuotationId) return;
    setBusy(true);
    try {
      const { data } = await api.patch(`/legal/quotations/${editingQuotationId}`, quotationPayload());
      toast.success(`Quotation updated — ${data.quotation_no}`);
      await loadQuotations();
      setDialogDirty(false);
    } catch (e) {
      toast.error(e.response?.data?.detail || "Failed to update quotation");
    } finally {
      setBusy(false);
    }
  };

  const openEditQuotation = (q) => {
    setForm({
      ...EMPTY,
      ...q,
      // ensure numeric fields are numbers
      property_area_sqft: q.property_area_sqft || 0,
      ready_reckoner_value: q.ready_reckoner_value || 0,
      agreement_value: q.agreement_value || 0,
      downpayment: q.downpayment || 0,
      government_value: q.government_value || 0,
      stamp_duty: q.stamp_duty || 0,
      regn_fee: q.regn_fee || 0,
      dhc: q.dhc || 0,
      society_trf_set: q.society_trf_set || 0,
      other_service_chg: q.other_service_chg || 0,
      quotation_base: q.quotation_base || "higher",
      bank_account_id: q.bank_account_id || "", show_bank_details: q.show_bank_details !== false, show_payment_qr: q.show_payment_qr !== false,
      stamp_duty_pct: q.stamp_duty_pct || 0,
      regn_fee_pct: q.regn_fee_pct || 0,
      documents_required: q.documents_required || EMPTY.documents_required,
    });
    setQuotationMode(true);
    setEditingQuotationId(q.id);
    setDialogDirty(false);
    setOpen(true);
  };

  const updateQuotationStatus = async (qid, status) => {
    try {
      await api.patch(`/legal/quotations/${qid}/status`, { status });
      toast.success(`Status updated to ${status}`);
      await loadQuotations();
    } catch (e) { toast.error(e.response?.data?.detail || "Failed to update"); }
  };

  const downloadSavedQuotationPdf = async (q) => {
    try {
      const res = await api.get(`/legal/quotations/${q.id}/pdf`, { responseType: "blob" });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement("a"); a.href = url; a.download = `${q.quotation_no.replace(/\//g, "_")}.pdf`; a.click();
      URL.revokeObjectURL(url);
    } catch (e) { toast.error("Download failed"); }
  };

  const shareSavedQuotationWhatsApp = (q) => {
    const def = (q.party_second_mobile || q.party_first_mobile || "").replace(/\D/g, "").slice(-10);
    setSharePhone(def);
    setShareFormat("pdf");
    setShareCtx({ source: "saved_quotation", quotationId: q.id, quotationNo: q.quotation_no, clientName: q.party_second_name, title: `Quotation ${q.quotation_no}` });
    setShareOpen(true);
  };

  const deleteSavedQuotation = async (q) => {
    if (!(await confirmDelete("Legal Documents", `Move quotation ${q.quotation_no} to trash?`))) return;
    try {
      await api.delete(`/legal/quotations/${q.id}`);
      toast.success(isSuperAdmin ? "Moved to Trash — restore from Trash tab anytime" : "Moved to Trash — Super Admin can restore it");
      await loadQuotations();
      await loadTrashedQuotations();
    } catch (e) { toast.error("Delete failed"); }
  };

  const restoreTrashedQuotation = async (q) => {
    try {
      await api.post(`/legal/quotations/${q.id}/restore`);
      toast.success(`Restored ${q.quotation_no}`);
      await loadQuotations();
      await loadTrashedQuotations();
    } catch (e) { toast.error("Restore failed"); }
  };

  const permanentlyDeleteQuotation = async (q) => {
    if (!(await confirmDelete("Legal Documents", `PERMANENTLY delete ${q.quotation_no}? This cannot be undone.`))) return;
    try {
      await api.delete(`/legal/quotations/${q.id}?permanent=true`);
      toast.success("Permanently deleted");
      await loadTrashedQuotations();
    } catch (e) { toast.error("Permanent delete failed"); }
  };

  const saveCustomType = async () => {
    const name = newCustomType.trim();
    if (name.length < 2) { toast.error("Enter a name (min 2 characters)"); return; }
    setSavingCustomType(true);
    try {
      const { data } = await api.post("/legal/custom-types", { name });
      toast.success(data.existed ? `Already exists — selected "${data.name}"` : `"${data.name}" added to types`);
      await loadCustomTypes();
      setForm((f) => ({ ...f, agreement_type: data.slug }));
      setNewCustomType("");
    } catch (e) {
      toast.error(e.response?.data?.detail || "Failed to save type");
    } finally { setSavingCustomType(false); }
  };

  const submit = async (e) => {
    e.preventDefault();
    // Validate mobile numbers (optional, but if present must be 10 digits)
    const p1 = validatePhone(form.party_first_mobile, { required: false });
    if (!p1.ok) { toast.error(`Party 1 mobile: ${p1.error}`); return; }
    const p2 = validatePhone(form.party_second_mobile, { required: false });
    if (!p2.ok) { toast.error(`Party 2 mobile: ${p2.error}`); return; }
    setBusy(true);
    try {
      const payload = {
        ...form,
        property_area_sqft: Number(form.property_area_sqft) || 0,
        ready_reckoner_value: Number(form.ready_reckoner_value) || 0,
        consideration: Number(form.consideration) || 0,
        token_amount: Number(form.token_amount) || 0,
        security_deposit: Number(form.security_deposit) || 0,
        duration_months: Number(form.duration_months) || 11,
        // Persist resolved quotation values so tables/PDFs stay consistent
        stamp_duty: computedStampDuty,
        regn_fee: computedRegnFee,
        stamp_duty_pct: Number(form.stamp_duty_pct) || 0,
        regn_fee_pct: Number(form.regn_fee_pct) || 0,
        quotation_base: form.quotation_base || "higher",
        bank_account_id: form.bank_account_id || "", show_bank_details: form.show_bank_details !== false, show_payment_qr: form.show_payment_qr !== false,
      };
      const { data } = await api.post("/legal/agreements", payload);
      toast.success(`Agreement created — ${data.agreement_no}`);
      setOpen(false); setForm(EMPTY); load();
    } catch (e) {
      toast.error(e.response?.data?.detail || "Failed to create agreement");
    } finally { setBusy(false); }
  };

  const downloadPdf = (a) => {
    window.open(`${API}/legal/agreements/${a.id}/pdf`, "_blank");
  };

  const previewPdf = async () => {
    try {
      setBusy(true);
      const payload = {
        ...form,
        property_area_sqft: Number(form.property_area_sqft) || 0,
        consideration: Number(form.consideration) || 0,
        token_amount: Number(form.token_amount) || 0,
        security_deposit: Number(form.security_deposit) || 0,
        duration_months: Number(form.duration_months) || 11,
      };
      const res = await api.post("/legal/preview", payload, { responseType: "blob" });
      const url = URL.createObjectURL(res.data);
      window.open(url, "_blank");
    } catch (e) {
      toast.error(e.response?.data?.detail || "Preview failed");
    } finally { setBusy(false); }
  };

  const quotationPayload = () => ({
    ...form,
    property_area_sqft: Number(form.property_area_sqft) || 0,
    ready_reckoner_value: Number(form.ready_reckoner_value) || 0,
    consideration: Number(form.consideration) || 0,
    token_amount: Number(form.token_amount) || 0,
    agreement_value: Number(form.agreement_value) || 0,
    downpayment: Number(form.downpayment) || 0,
    government_value: Number(form.government_value) || 0,
    stamp_duty: Number(form.stamp_duty) || 0,
    regn_fee: Number(form.regn_fee) || 0,
    dhc: Number(form.dhc) || 0,
    society_trf_set: Number(form.society_trf_set) || 0,
    other_service_chg: Number(form.other_service_chg) || 0,
    quotation_base: form.quotation_base || "higher",
    stamp_duty_pct: Number(form.stamp_duty_pct) || 0,
    regn_fee_pct: Number(form.regn_fee_pct) || 0,
    bank_account_id: form.bank_account_id || "", show_bank_details: form.show_bank_details !== false, show_payment_qr: form.show_payment_qr !== false,
  });

  // Base value used for percentage-based stamp duty / regn fee calc
  const baseValue = (() => {
    const av = Number(form.agreement_value) || 0;
    const gv = Number(form.government_value) || 0;
    if (form.quotation_base === "agreement_value") return av;
    if (form.quotation_base === "government_value") return gv;
    return Math.max(av, gv);
  })();

  // Auto-computed values when % is chosen (otherwise use raw stamp_duty / regn_fee input)
  const computedStampDuty = (Number(form.stamp_duty_pct) || 0) > 0
    ? Math.round((baseValue * (Number(form.stamp_duty_pct) || 0)) / 100 * 100) / 100
    : (Number(form.stamp_duty) || 0);
  const computedRegnFee = (Number(form.regn_fee_pct) || 0) > 0
    ? Math.round((baseValue * (Number(form.regn_fee_pct) || 0)) / 100 * 100) / 100
    : (Number(form.regn_fee) || 0);
  const quotationTotal = computedStampDuty + computedRegnFee + (Number(form.dhc) || 0) + (Number(form.society_trf_set) || 0) + (Number(form.other_service_chg) || 0);

  const generateQuotation = async (kind) => {
    try {
      setBusy(true);
      const res = await api.post(`/legal/quotation/preview.${kind}`, quotationPayload(), { responseType: "blob" });
      const url = URL.createObjectURL(res.data);
      if (kind === "pdf") {
        window.open(url, "_blank");
      } else {
        const a = document.createElement("a");
        a.href = url;
        a.download = `quotation_${(form.party_first_name || "client").replace(/[^a-z0-9]/gi, "_")}.docx`;
        a.click();
        setTimeout(() => URL.revokeObjectURL(url), 500);
      }
      toast.success(`Quotation ${kind.toUpperCase()} generated`);
    } catch (e) {
      toast.error(e.response?.data?.detail || "Quotation failed");
    } finally { setBusy(false); }
  };

  const del = async (a) => {
    if (!(await confirmDelete("Legal Documents", `Delete agreement ${a.agreement_no}?`))) return;
    try { await api.delete(`/legal/agreements/${a.id}`); toast.success("Deleted"); load(); }
    catch { toast.error("Delete failed"); }
  };

  const advanceStatus = async (a, next) => {
    const cur = a.workflow_status || "new";
    if (!window.confirm(`Move agreement ${a.agreement_no} from "${WORKFLOW_LABEL[cur]}" to "${WORKFLOW_LABEL[next]}"?\n\nThis cannot be reverted.`)) return;
    try {
      await api.patch(`/legal/agreements/${a.id}/workflow-status`, { workflow_status: next });
      toast.success(`Status → ${WORKFLOW_LABEL[next]}`);
      load();
    } catch (e) {
      toast.error(e.response?.data?.detail || "Status update failed");
    }
  };

  if (!allowedView) return (
    <div className="rounded-xl border border-border bg-card p-10 text-center max-w-lg mx-auto">
      <ShieldAlert className="mx-auto text-destructive mb-3" size={28} />
      <div className="font-display text-2xl">Access restricted</div>
      <p className="text-muted-foreground mt-2">The Legal module is available to Super Admin, Admin, Manager, Legal, Document Executive and Accountant roles.</p>
    </div>
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="text-[10px] uppercase tracking-[0.28em] text-brand mb-1">Legal · MahaRERA A031242502842</div>
          <h1 className="font-display text-4xl leading-tight">Agreements</h1>
          <p className="text-sm text-muted-foreground mt-1">Generate Sale, Rental and Leave &amp; License agreements — with your RERA number auto-embedded.</p>
        </div>
        <div className="flex gap-2 items-center">
          <Tabs value={typeFilter} onValueChange={setTypeFilter}>
            <TabsList data-testid="legal-type-tabs">
              <TabsTrigger value="all">All</TabsTrigger>
              <TabsTrigger value="sale">Sale</TabsTrigger>
              <TabsTrigger value="rent">Rent</TabsTrigger>
              <TabsTrigger value="leave_license">L&amp;L</TabsTrigger>
            </TabsList>
          </Tabs>
          {allowedCreate && (
            <>
              <Button
                onClick={() => { setForm(EMPTY); setQuotationMode(true); setEditingQuotationId(null); setDialogDirty(false); setOpen(true); }}
                className="bg-brand text-white hover:bg-brand-600"
                data-testid="new-quotation-btn"
              >
                <FileText size={14} className="mr-1" />New quotation
              </Button>
              <Button
                onClick={() => { setForm(EMPTY); setQuotationMode(false); setEditingQuotationId(null); setDialogDirty(false); setOpen(true); }}
                className="bg-brand-soft text-white hover:opacity-90"
                variant="outline"
                data-testid="new-agreement-btn"
              >
                <Plus size={14} className="mr-1" />New agreement
              </Button>
            </>
          )}
        </div>
      </div>
      <ExportImportBar module="legal" label="Legal (Agreements + Quotations)" />

      <div className="mb-4 flex gap-2 border-b border-border" data-testid="legal-section-tabs">
        <button
          onClick={() => setTab("agreements")}
          className={`px-4 py-2 text-sm font-medium border-b-2 -mb-px transition ${tab === "agreements" ? "border-brand text-brand" : "border-transparent text-muted-foreground hover:text-foreground"}`}
          data-testid="tab-agreements"
        >
          <FileSignature size={14} className="inline mr-1" />Agreements <span className="text-xs opacity-60">({items.length})</span>
        </button>
        <button
          onClick={() => setTab("quotations")}
          className={`px-4 py-2 text-sm font-medium border-b-2 -mb-px transition ${tab === "quotations" ? "border-brand text-brand" : "border-transparent text-muted-foreground hover:text-foreground"}`}
          data-testid="tab-quotations"
        >
          <FileText size={14} className="inline mr-1" />Quotations <span className="text-xs opacity-60">({quotations.length})</span>
        </button>
        {isSuperAdmin && (
          <button
            onClick={() => setTab("trash")}
            className={`px-4 py-2 text-sm font-medium border-b-2 -mb-px transition ${tab === "trash" ? "border-destructive text-destructive" : "border-transparent text-muted-foreground hover:text-foreground"}`}
            data-testid="tab-trash"
          >
            <Trash2 size={14} className="inline mr-1" />Trash <span className="text-xs opacity-60">({trashedQuotations.length})</span>
          </button>
        )}
      </div>

      {tab === "agreements" && (
      <div className="rounded-xl border border-border bg-card overflow-x-auto">
        <table className="w-full text-sm min-w-[820px]">
          <thead className="bg-muted/50 text-xs uppercase tracking-widest text-muted-foreground">
            <tr>
              <th className="text-left px-4 py-3">Agreement No.</th>
              <th className="text-left px-4 py-3">Type</th>
              <th className="text-left px-4 py-3">Parties</th>
              <th className="text-left px-4 py-3">Property</th>
              <th className="text-left px-4 py-3">Consideration</th>
              <th className="text-left px-4 py-3">Token</th>
              <th className="text-left px-4 py-3">Date</th>
              <th className="text-left px-4 py-3">Status</th>
              <th className="text-right px-4 py-3">Actions</th>
            </tr>
          </thead>
          <tbody>
            {items.length === 0 && (
              <tr><td colSpan={9} className="text-center py-16 text-muted-foreground">
                <ScrollText className="mx-auto mb-3 text-muted-foreground" size={28} />
                No agreements yet. Click <b>New agreement</b> to draft your first.
              </td></tr>
            )}
            {items.map((a) => {
              const cur = a.workflow_status || "new";
              const curIdx = WORKFLOW_STEPS.indexOf(cur);
              const nextStatus = curIdx >= 0 && curIdx < WORKFLOW_STEPS.length - 1 ? WORKFLOW_STEPS[curIdx + 1] : null;
              return (
              <tr key={a.id} className="border-t border-border hover:bg-muted/30" data-testid={`agreement-row-${a.id}`}>
                <td className="px-4 py-3 font-mono text-xs">{a.agreement_no}</td>
                <td className="px-4 py-3"><span className="text-xs uppercase tracking-widest bg-brand-50 text-brand px-2 py-0.5 rounded">{prettyType(a.agreement_type, customTypes)}</span></td>
                <td className="px-4 py-3"><div className="font-medium">{a.party_first_name}</div><div className="text-xs text-muted-foreground">↔ {a.party_second_name}</div></td>
                <td className="px-4 py-3 max-w-xs truncate">{a.property_address}</td>
                <td className="px-4 py-3 font-medium">{formatCurrency(a.consideration)}{a.agreement_type !== "sale" && <span className="text-xs text-muted-foreground">/mo</span>}</td>
                <td className="px-4 py-3 text-sm">{a.token_amount ? formatCurrency(a.token_amount) : <span className="text-muted-foreground">—</span>}</td>
                <td className="px-4 py-3 text-muted-foreground">{a.agreement_date}</td>
                <td className="px-4 py-3">
                  <div className="flex flex-col gap-1">
                    <HoverCard openDelay={80} closeDelay={100}>
                      <HoverCardTrigger asChild>
                        <span
                          className={`text-[10px] uppercase tracking-widest border px-2 py-0.5 rounded font-semibold w-fit cursor-help ${WORKFLOW_STYLE[cur]}`}
                          data-testid={`agreement-status-${a.id}`}
                        >
                          {WORKFLOW_LABEL[cur]}
                        </span>
                      </HoverCardTrigger>
                      <HoverCardContent side="right" align="start" className="w-80 p-4" data-testid={`status-timeline-${a.id}`}>
                        <div className="flex items-center gap-2 mb-3">
                          <Clock size={13} className="text-brand" />
                          <div className="text-[10px] uppercase tracking-[0.24em] text-brand font-semibold">Status timeline</div>
                        </div>
                        <ol className="relative border-l border-border ml-1 space-y-3">
                          {(() => {
                            const history = a.workflow_history || [];
                            const events = [];
                            events.push({
                              at: a.created_at,
                              by_name: a.created_by_name || "System",
                              to: "new",
                              label: "Agreement created",
                            });
                            history.forEach((h) => events.push({ ...h, label: `${WORKFLOW_LABEL[h.from] || h.from} → ${WORKFLOW_LABEL[h.to] || h.to}` }));
                            if (events.length === 1 && cur === "new") {
                              // no advancement yet
                            }
                            return events.map((e, i) => (
                              <li key={i} className="ml-4">
                                <div className={`absolute -left-[5px] w-2.5 h-2.5 rounded-full ${i === events.length - 1 ? "bg-brand" : "bg-muted-foreground/40"}`} />
                                <div className="text-xs font-medium">{e.label}</div>
                                <div className="text-[10px] text-muted-foreground flex items-center gap-1 mt-0.5">
                                  <User size={9} />{e.by_name || "—"}
                                  <span className="mx-1">·</span>
                                  {e.at ? new Date(e.at).toLocaleString() : "—"}
                                </div>
                              </li>
                            ));
                          })()}
                        </ol>
                      </HoverCardContent>
                    </HoverCard>
                    {allowedCreate && nextStatus && (
                      <Button
                        size="sm"
                        variant="outline"
                        className="h-6 px-2 text-[10px] uppercase tracking-widest w-fit"
                        onClick={() => advanceStatus(a, nextStatus)}
                        data-testid={`advance-status-${a.id}`}
                      >
                        → {WORKFLOW_LABEL[nextStatus]}
                      </Button>
                    )}
                  </div>
                </td>
                <td className="px-4 py-3 text-right">
                  <Button variant="ghost" size="sm" onClick={() => downloadPdf(a)} data-testid={`download-${a.id}`}><Download size={14} /></Button>
                  <Button variant="ghost" size="sm" onClick={() => openShareForAgreement(a)} data-testid={`whatsapp-${a.id}`} title="Send on WhatsApp"><MessageCircle size={14} className="text-emerald-600" /></Button>
                  <Button data-perm="delete" variant="ghost" size="sm" onClick={() => del(a)}><Trash2 size={14} className="text-destructive" /></Button>
                </td>
              </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      )}

      {tab === "quotations" && (<>
      <div className="flex flex-wrap gap-2 mb-3" data-testid="q-pay-filters">
        {[["", "All"], ["pending", "Pending"], ["partially_paid", "Advance received"], ["overdue", "Overdue"], ["paid", "Paid"]].map(([k, l]) => {
          const n = k ? quotations.filter((q) => q.payment?.status === k).length : quotations.length;
          const amt = quotations.filter((q) => !k || q.payment?.status === k).reduce((a, q) => a + (k === "paid" ? (q.payment?.received || 0) : (q.payment?.balance_due || 0)), 0);
          return (
            <button key={k} type="button" onClick={() => setPayFilter(k)} data-testid={`q-pay-filter-${k || "all"}`}
              className={`rounded-lg border px-3 py-2 text-left transition ${payFilter === k ? "border-brand bg-brand/5" : "border-border bg-card hover:border-brand/40"}`}>
              <div className="text-[10px] uppercase tracking-widest text-muted-foreground">{l}</div>
              <div className="font-display text-lg leading-tight">{n}</div>
              <div className="text-[10px] text-muted-foreground">{k === "paid" ? "received" : "balance due"} ₹ {amt.toLocaleString("en-IN", { maximumFractionDigits: 0 })}</div>
            </button>
          );
        })}
      </div>
      <div className="rounded-xl border border-border bg-card overflow-x-auto" data-testid="quotations-table">
        <table className="w-full text-sm min-w-[980px]">
          <thead className="bg-muted/50 text-xs uppercase tracking-widest text-muted-foreground">
            <tr>
              <th className="text-left px-4 py-3">Quotation No.</th>
              <th className="text-left px-4 py-3">Client</th>
              <th className="text-left px-4 py-3">Property</th>
              <th className="text-right px-4 py-3">Total (₹)</th>
              <th className="text-left px-4 py-3">Payment</th>
              <th className="text-left px-4 py-3">Date</th>
              <th className="text-left px-4 py-3">Status</th>
              <th className="text-right px-4 py-3">Actions</th>
            </tr>
          </thead>
          <tbody>
            {quotations.length === 0 && (
              <tr><td colSpan={8} className="text-center py-10 text-muted-foreground">
                No quotations saved yet. Click <b>New quotation</b> then <b>Save quotation</b> to persist one.
              </td></tr>
            )}
            {quotations.filter((q) => !payFilter || q.payment?.status === payFilter).map((q) => {
              const created = q.created_at ? new Date(q.created_at) : null;
              const statusColor = {
                draft: "bg-slate-100 text-slate-700 border-slate-200",
                sent: "bg-blue-100 text-blue-700 border-blue-200",
                accepted: "bg-emerald-100 text-emerald-700 border-emerald-200",
                rejected: "bg-red-100 text-red-700 border-red-200",
                converted: "bg-brand-50 text-brand border-brand/20",
              }[q.status] || "bg-slate-100 text-slate-700";
              return (
                <tr key={q.id} className="border-t border-border">
                  <td className="px-4 py-3 font-mono text-xs">{q.quotation_no}</td>
                  <td className="px-4 py-3">{q.party_second_name}<div className="text-[10px] text-muted-foreground">{q.party_second_mobile}</div></td>
                  <td className="px-4 py-3 text-xs text-muted-foreground">{q.property_address}</td>
                  <td className="px-4 py-3 text-right font-semibold">₹ {(q.quotation_total || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}</td>
                  <td className="px-4 py-3" data-testid={`q-pay-cell-${q.id}`}>
                    <PaymentBadge payment={q.payment} />
                    <div className="text-[10px] text-muted-foreground mt-1">
                      Recd ₹ {(q.payment?.received || 0).toLocaleString("en-IN")} · Due ₹ {(q.payment?.balance_due || 0).toLocaleString("en-IN")}{q.payment?.payment_due_date ? ` · by ${q.payment.payment_due_date}` : ""}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-xs text-muted-foreground">{created ? created.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" }) : "—"}</td>
                  <td className="px-4 py-3">
                    <Select value={q.status} onValueChange={(v) => updateQuotationStatus(q.id, v)}>
                      <SelectTrigger className={`h-7 text-[10px] uppercase tracking-widest border ${statusColor}`} data-testid={`q-status-${q.id}`}>
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="draft">Draft</SelectItem>
                        <SelectItem value="sent">Sent</SelectItem>
                        <SelectItem value="accepted">Accepted</SelectItem>
                        <SelectItem value="rejected">Rejected</SelectItem>
                        <SelectItem value="converted">Converted</SelectItem>
                      </SelectContent>
                    </Select>
                  </td>
                  <td className="px-4 py-3 text-right">
                    <Button variant="ghost" size="sm" onClick={() => setPayQuotation(q)} data-testid={`q-payment-${q.id}`} title="Record payment"><IndianRupee size={14} className={PAY_STATUS[q.payment?.status]?.cls.includes("red") ? "text-red-600" : "text-amber-600"} /></Button>
                    <Button variant="ghost" size="sm" onClick={() => openEditQuotation(q)} data-testid={`q-edit-${q.id}`} title="Edit quotation"><FileSignature size={14} className="text-brand" /></Button>
                    <Button variant="ghost" size="sm" onClick={() => downloadSavedQuotationPdf(q)} data-testid={`q-download-${q.id}`} title="Download PDF"><Download size={14} /></Button>
                    <Button variant="ghost" size="sm" onClick={() => shareSavedQuotationWhatsApp(q)} data-testid={`q-whatsapp-${q.id}`} title="Send on WhatsApp"><MessageCircle size={14} className="text-emerald-600" /></Button>
                    <Button data-perm="delete" variant="ghost" size="sm" onClick={() => deleteSavedQuotation(q)} data-testid={`q-delete-${q.id}`} title="Delete"><Trash2 size={14} className="text-destructive" /></Button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <QuotationPaymentDialog quotation={payQuotation} onClose={() => setPayQuotation(null)} onSaved={(d) => { setQuotations((qs) => qs.map((x) => (x.id === d.id ? d : x))); setPayQuotation(null); }} />
      </>)}

      {tab === "trash" && isSuperAdmin && (
      <div className="rounded-xl border border-destructive/30 bg-red-50/30 overflow-x-auto" data-testid="trash-table">
        <div className="p-3 bg-red-50 border-b border-destructive/20 text-xs text-red-800 flex items-center gap-2">
          <ShieldAlert size={14} className="text-destructive" />
          <span><b>Super Admin trash</b> — restore or permanently delete quotations that staff have removed.</span>
        </div>
        <table className="w-full text-sm min-w-[820px]">
          <thead className="bg-muted/50 text-xs uppercase tracking-widest text-muted-foreground">
            <tr>
              <th className="text-left px-4 py-3">Quotation No.</th>
              <th className="text-left px-4 py-3">Client</th>
              <th className="text-left px-4 py-3">Property</th>
              <th className="text-right px-4 py-3">Total (₹)</th>
              <th className="text-left px-4 py-3">Deleted by</th>
              <th className="text-left px-4 py-3">Deleted at</th>
              <th className="text-right px-4 py-3">Actions</th>
            </tr>
          </thead>
          <tbody>
            {trashedQuotations.length === 0 && (
              <tr><td colSpan={7} className="text-center py-10 text-muted-foreground">Trash is empty.</td></tr>
            )}
            {trashedQuotations.map((q) => {
              const deletedAt = q.deleted_at ? new Date(q.deleted_at) : null;
              return (
                <tr key={q.id} className="border-t border-border">
                  <td className="px-4 py-3 font-mono text-xs">{q.quotation_no}</td>
                  <td className="px-4 py-3">{q.party_second_name}</td>
                  <td className="px-4 py-3 text-xs text-muted-foreground">{q.property_address}</td>
                  <td className="px-4 py-3 text-right font-semibold">₹ {(q.quotation_total || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}</td>
                  <td className="px-4 py-3 text-xs">{q.deleted_by_name || "—"}</td>
                  <td className="px-4 py-3 text-xs text-muted-foreground">{deletedAt ? deletedAt.toLocaleString("en-IN", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) : "—"}</td>
                  <td className="px-4 py-3 text-right">
                    <Button variant="outline" size="sm" onClick={() => restoreTrashedQuotation(q)} data-testid={`trash-restore-${q.id}`} className="text-emerald-700 border-emerald-200 hover:bg-emerald-50">
                      <RotateCcw size={13} className="mr-1" />Restore
                    </Button>
                    <Button data-perm="delete" variant="ghost" size="sm" onClick={() => permanentlyDeleteQuotation(q)} data-testid={`trash-delete-${q.id}`} title="Delete permanently" className="ml-1">
                      <Trash2 size={14} className="text-destructive" />
                    </Button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      )}


      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-3xl max-h-[90vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle className="font-display text-2xl flex items-center gap-2">
              {quotationMode
                ? <><FileText size={20} className="text-brand" /> {editingQuotationId ? "Edit quotation" : "New quotation"}</>
                : <><FileSignature size={20} className="text-brand" /> New agreement</>}
            </DialogTitle>
          </DialogHeader>
          <form onSubmit={submit} className="space-y-4" data-testid="agreement-form">
            <div className="grid md:grid-cols-3 gap-3">
              <div><Label>Type</Label>
                <Select value={form.agreement_type} onValueChange={(v) => setForm({ ...form, agreement_type: v })}>
                  <SelectTrigger data-testid="a-type"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="sale">Sale Agreement</SelectItem>
                    <SelectItem value="rent">Rental Agreement</SelectItem>
                    <SelectItem value="leave_license">Leave &amp; License</SelectItem>
                    <SelectItem value="manual" data-testid="a-type-manual">Manual / Custom</SelectItem>
                    {customTypes.length > 0 && (
                      <div className="px-2 pt-2 pb-1 text-[10px] uppercase tracking-widest text-muted-foreground">Saved types</div>
                    )}
                    {customTypes.map((c) => (
                      <SelectItem key={c.id} value={c.slug} data-testid={`a-type-custom-${c.slug}`}>{c.name}</SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <div className="mt-2 flex gap-2">
                  <Input
                    placeholder="Add type (e.g. Gift Deed)"
                    value={newCustomType}
                    onChange={(e) => setNewCustomType(e.target.value)}
                    onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); saveCustomType(); } }}
                    className="text-xs h-8"
                    data-testid="a-type-add-input"
                  />
                  <Button type="button" size="sm" variant="outline" onClick={saveCustomType} disabled={savingCustomType || newCustomType.trim().length < 2} data-testid="a-type-add-btn">
                    <Plus size={12} className="mr-1" />Save
                  </Button>
                </div>
              </div>
              <div><Label>Agreement Date</Label><Input type="date" required value={form.agreement_date} onChange={(e) => setForm({ ...form, agreement_date: e.target.value })} data-testid="a-date" /></div>
              <div><Label>Place of execution</Label><Input required value={form.place} onChange={(e) => setForm({ ...form, place: e.target.value })} data-testid="a-place" /></div>
            </div>

            <div className="rounded-lg border border-border p-4 bg-muted/30">
              <div className="text-xs uppercase tracking-widest text-brand mb-3">Party 1 · {form.agreement_type === "sale" ? "Seller" : (form.agreement_type === "manual" ? "First Party" : "Licensor / Landlord (Owner)")}</div>
              <div className="grid md:grid-cols-2 gap-3">
                <div><Label>Full name</Label><Input required value={form.party_first_name} onChange={(e) => setForm({ ...form, party_first_name: e.target.value })} data-testid="a-p1-name" /></div>
                <div><Label>Mobile <span className="text-muted-foreground text-xs">(optional, 10 digits)</span></Label><PhoneInput required={false} value={form.party_first_mobile} onChange={(v) => setForm({ ...form, party_first_mobile: v })} data-testid="a-p1-mobile" /></div>
                <div><Label>PAN (optional)</Label><Input value={form.party_first_pan} onChange={(e) => setForm({ ...form, party_first_pan: e.target.value })} data-testid="a-p1-pan" /></div>
                <div className="md:col-span-2"><Label>Address <span className="text-muted-foreground text-xs">(optional)</span></Label><Textarea rows={2} value={form.party_first_address} onChange={(e) => setForm({ ...form, party_first_address: e.target.value })} /></div>
              </div>
            </div>

            <div className="rounded-lg border border-border p-4 bg-muted/30">
              <div className="text-xs uppercase tracking-widest text-brand mb-3">Party 2 · {form.agreement_type === "sale" ? "Purchaser" : (form.agreement_type === "manual" ? "Second Party" : "Licensee / Tenant")}</div>
              <div className="grid md:grid-cols-2 gap-3">
                <div><Label>Full name</Label><Input required value={form.party_second_name} onChange={(e) => setForm({ ...form, party_second_name: e.target.value })} data-testid="a-p2-name" /></div>
                <div><Label>Mobile <span className="text-muted-foreground text-xs">(optional, 10 digits)</span></Label><PhoneInput required={false} value={form.party_second_mobile} onChange={(v) => setForm({ ...form, party_second_mobile: v })} data-testid="a-p2-mobile" /></div>
                <div><Label>PAN (optional)</Label><Input value={form.party_second_pan} onChange={(e) => setForm({ ...form, party_second_pan: e.target.value })} data-testid="a-p2-pan" /></div>
                <div className="md:col-span-2"><Label>Address <span className="text-muted-foreground text-xs">(optional)</span></Label><Textarea rows={2} value={form.party_second_address} onChange={(e) => setForm({ ...form, party_second_address: e.target.value })} /></div>
              </div>
            </div>

            <div className="rounded-lg border border-border p-4">
              <div className="text-xs uppercase tracking-widest text-brand mb-3">Property</div>
              <div className="grid md:grid-cols-3 gap-3">
                <div className="md:col-span-2"><Label>Address</Label><Input required value={form.property_address} onChange={(e) => setForm({ ...form, property_address: e.target.value })} data-testid="a-prop-addr" /></div>
                <div><Label>Type</Label>
                  <Select value={form.property_type} onValueChange={(v) => setForm({ ...form, property_type: v })}>
                    <SelectTrigger><SelectValue /></SelectTrigger>
                    <SelectContent>{["flat","villa","plot","office","shop","warehouse","agricultural","residential","commercial"].map(t => <SelectItem key={t} value={t}>{t}</SelectItem>)}</SelectContent>
                  </Select>
                </div>
                <div><Label>Built-up Area <span className="text-muted-foreground text-xs">(sq mtr)</span></Label><Input type="number" step="any" value={form.property_area_sqft} onChange={(e) => setForm({ ...form, property_area_sqft: e.target.value })} data-testid="a-area" /></div>
                <div className="md:col-span-2"><Label>Ready Reckoner Value <span className="text-muted-foreground text-xs">(Rs. / sq mtr)</span></Label><Input type="number" step="any" value={form.ready_reckoner_value} onChange={(e) => setForm({ ...form, ready_reckoner_value: e.target.value })} placeholder="e.g. 72000" data-testid="a-rrv" /></div>
              </div>
            </div>

            <div className="rounded-lg border border-gold/40 bg-gold/5 p-4" data-testid="quotation-section">
              <div className="flex items-center justify-between mb-3 gap-2 flex-wrap">
                <div>
                  <div className="text-[10px] uppercase tracking-widest text-gold-dark">Client quotation</div>
                  <div className="text-xs text-muted-foreground">Fill in the breakdown, then generate a PDF or Word doc to share with the client.</div>
                </div>
                <div className="flex gap-2">
                  <Button type="button" size="sm" variant="outline" onClick={() => generateQuotation("pdf")} disabled={busy} data-testid="quote-pdf-btn"><FileText size={12} className="mr-1" />PDF</Button>
                  <Button type="button" size="sm" variant="outline" onClick={() => generateQuotation("docx")} disabled={busy} data-testid="quote-docx-btn"><Download size={12} className="mr-1" />Word</Button>
                  <Button type="button" size="sm" className="bg-emerald-600 hover:bg-emerald-700 text-white" onClick={openShareForQuotation} disabled={busy} data-testid="quote-whatsapp-btn"><MessageCircle size={12} className="mr-1" />WhatsApp</Button>
                </div>
              </div>
              <div className="grid md:grid-cols-3 gap-3">
                <div><Label className="text-xs">Agreement value (Rs.)</Label><Input type="number" value={form.agreement_value} onChange={(e) => setForm({ ...form, agreement_value: e.target.value })} data-testid="q-agreement" /></div>
                <div><Label className="text-xs">Downpayment (Rs.)</Label><Input type="number" value={form.downpayment} onChange={(e) => setForm({ ...form, downpayment: e.target.value })} data-testid="q-downpayment" /></div>
                <div><Label className="text-xs">Government value (Rs.) {(Number(form.property_area_sqft) > 0 && Number(form.ready_reckoner_value) > 0) && <span className="text-brand text-[10px]">· auto (area × RRV)</span>}</Label><Input type="number" value={form.government_value} onChange={(e) => setForm({ ...form, government_value: e.target.value })} data-testid="q-govvalue" /></div>
                <div className="md:col-span-3 rounded-lg bg-brand-50 border border-brand/20 p-3">
                  <div className="flex items-center justify-between gap-3 flex-wrap">
                    <div>
                      <Label className="text-xs">Calculate stamp duty &amp; regn. on</Label>
                      <div className="text-[10px] text-muted-foreground">Pick which value to use as base for the % calculation.</div>
                    </div>
                    <div className="min-w-[220px]">
                      <Select value={form.quotation_base || "higher"} onValueChange={(v) => setForm({ ...form, quotation_base: v })}>
                        <SelectTrigger data-testid="q-base"><SelectValue /></SelectTrigger>
                        <SelectContent>
                          <SelectItem value="higher" data-testid="q-base-higher">Higher of Agreement / Govt value</SelectItem>
                          <SelectItem value="agreement_value" data-testid="q-base-agreement">Agreement value</SelectItem>
                          <SelectItem value="government_value" data-testid="q-base-government">Government value</SelectItem>
                        </SelectContent>
                      </Select>
                    </div>
                    <div className="text-right">
                      <div className="text-[10px] uppercase tracking-widest text-brand">Base value</div>
                      <div className="font-display text-xl text-brand" data-testid="q-base-value">₹ {baseValue.toLocaleString("en-IN", { minimumFractionDigits: 2 })}</div>
                    </div>
                  </div>
                </div>
                <div className="md:col-span-2">
                  <Label className="text-xs">Stamp duty (Rs.)</Label>
                  <div className="flex gap-2">
                    <Input
                      type="number"
                      value={(Number(form.stamp_duty_pct) || 0) > 0 ? computedStampDuty : form.stamp_duty}
                      disabled={(Number(form.stamp_duty_pct) || 0) > 0}
                      onChange={(e) => setForm({ ...form, stamp_duty: e.target.value })}
                      data-testid="q-stampduty"
                      className={(Number(form.stamp_duty_pct) || 0) > 0 ? "bg-muted" : ""}
                    />
                    <Select value={String(form.stamp_duty_pct || 0)} onValueChange={(v) => setForm({ ...form, stamp_duty_pct: Number(v) })}>
                      <SelectTrigger className="w-[110px]" data-testid="q-stampduty-pct"><SelectValue /></SelectTrigger>
                      <SelectContent>
                        {PCT_OPTIONS.map((p) => <SelectItem key={p} value={String(p)} data-testid={`q-stampduty-pct-${p}`}>{p === 0 ? "Manual %" : `${p}%`}</SelectItem>)}
                      </SelectContent>
                    </Select>
                  </div>
                </div>
                <div>
                  <Label className="text-xs">Regn. fee (Rs.)</Label>
                  <div className="flex gap-2">
                    <Input
                      type="number"
                      value={(Number(form.regn_fee_pct) || 0) > 0 ? computedRegnFee : form.regn_fee}
                      disabled={(Number(form.regn_fee_pct) || 0) > 0}
                      onChange={(e) => setForm({ ...form, regn_fee: e.target.value })}
                      data-testid="q-regnfee"
                      className={(Number(form.regn_fee_pct) || 0) > 0 ? "bg-muted" : ""}
                    />
                    <Select value={String(form.regn_fee_pct || 0)} onValueChange={(v) => setForm({ ...form, regn_fee_pct: Number(v) })}>
                      <SelectTrigger className="w-[110px]" data-testid="q-regnfee-pct"><SelectValue /></SelectTrigger>
                      <SelectContent>
                        {PCT_OPTIONS.map((p) => <SelectItem key={p} value={String(p)} data-testid={`q-regnfee-pct-${p}`}>{p === 0 ? "Manual %" : `${p}%`}</SelectItem>)}
                      </SelectContent>
                    </Select>
                  </div>
                </div>
                <div><Label className="text-xs">DHC (Rs.)</Label><Input type="number" value={form.dhc} onChange={(e) => setForm({ ...form, dhc: e.target.value })} data-testid="q-dhc" /></div>
                <div><Label className="text-xs">Society trf. set (Rs.)</Label><Input type="number" value={form.society_trf_set} onChange={(e) => setForm({ ...form, society_trf_set: e.target.value })} data-testid="q-soctrf" /></div>
                <div><Label className="text-xs">Other &amp; service chg (Rs.)</Label><Input type="number" value={form.other_service_chg} onChange={(e) => setForm({ ...form, other_service_chg: e.target.value })} data-testid="q-other" /></div>
              </div>
              <QuotationBankPicker form={form} setForm={setForm} />
              <div className="grid gap-2 mt-3 md:grid-cols-2 items-end">
                <div>
                  <Label className="text-xs">Documents required <span className="text-muted-foreground">(one per line)</span></Label>
                  <Textarea rows={6} value={form.documents_required} onChange={(e) => setForm({ ...form, documents_required: e.target.value })} data-testid="q-docs" className="text-xs font-mono" />
                </div>
                <div className="rounded-lg bg-white p-3 border border-border">
                  <div className="text-[10px] uppercase tracking-widest text-brand mb-1">Quotation total</div>
                  <div className="font-display text-2xl text-brand" data-testid="q-total">
                    ₹ {quotationTotal.toLocaleString("en-IN", { minimumFractionDigits: 2 })}
                  </div>
                  <div className="text-[10px] text-muted-foreground mt-1">Stamp duty + regn + DHC + society + other/service</div>
                </div>
              </div>
            </div>

            {!quotationMode && (
              <div><Label>Additional / custom clauses (optional)</Label><Textarea rows={3} value={form.custom_terms} onChange={(e) => setForm({ ...form, custom_terms: e.target.value })} placeholder="One clause per line" /></div>
            )}

            <DialogFooter className="gap-2">
              {quotationMode ? (
                <div className="flex gap-2 flex-wrap w-full sm:w-auto sm:ml-auto items-center" data-testid="quotation-footer">
                  {editingQuotationId ? (
                    <>
                      <div className="text-xs text-emerald-700 bg-emerald-50 border border-emerald-200 rounded px-2 py-1 mr-auto sm:mr-0" data-testid="quotation-saved-badge">
                        ✓ Saved — you can now send to customer
                      </div>
                      <Button type="button" variant="outline" onClick={() => generateQuotation("pdf")} disabled={busy} data-testid="quotation-footer-pdf"><FileText size={14} className="mr-2" />PDF</Button>
                      <Button type="button" variant="outline" onClick={() => generateQuotation("docx")} disabled={busy} data-testid="quotation-footer-docx"><Download size={14} className="mr-2" />Word</Button>
                      <Button type="button" className="bg-emerald-600 hover:bg-emerald-700 text-white" onClick={openShareForQuotation} disabled={busy} data-testid="quotation-footer-whatsapp"><MessageCircle size={14} className="mr-2" />WhatsApp</Button>
                      <Button type="button" className="bg-brand text-white hover:bg-brand-600" onClick={updateQuotation} disabled={busy} data-testid="quotation-footer-update"><FileSignature size={14} className="mr-2" />{busy ? "Updating…" : "Update"}</Button>
                      <Button type="button" variant="ghost" onClick={() => setOpen(false)} data-testid="quotation-footer-close">Close</Button>
                    </>
                  ) : (
                    <>
                      <div className="text-xs text-muted-foreground mr-auto">Save first, then share via PDF / Word / WhatsApp</div>
                      <Button type="button" className="bg-brand text-white hover:bg-brand-600" onClick={saveQuotation} disabled={busy} data-testid="quotation-footer-save"><FileSignature size={14} className="mr-2" />{busy ? "Saving…" : "Save quotation"}</Button>
                      <Button type="button" variant="ghost" onClick={() => setOpen(false)} data-testid="quotation-footer-close">Close</Button>
                    </>
                  )}
                </div>
              ) : (
                <>
                  <Button type="button" variant="outline" onClick={previewPdf} disabled={busy} data-testid="a-preview"><Eye size={14} className="mr-2" />Preview</Button>
                  <Button type="submit" disabled={busy} className="bg-brand text-white hover:bg-brand-600" data-testid="a-submit"><FileSignature size={14} className="mr-2" />{busy ? "Generating…" : "Generate & save"}</Button>
                </>
              )}
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* WhatsApp share dialog */}
      <Dialog open={shareOpen} onOpenChange={setShareOpen}>
        <DialogContent className="max-w-md" data-testid="whatsapp-share-dialog">
          <DialogHeader>
            <DialogTitle className="font-display text-2xl flex items-center gap-2">
              <MessageCircle size={20} className="text-emerald-600" /> Send on WhatsApp
            </DialogTitle>
          </DialogHeader>
          <div className="space-y-4">
            <div className="rounded-lg bg-emerald-50 border border-emerald-200 p-3 text-xs text-emerald-900">
              <div className="font-semibold mb-1">{shareCtx?.title || "Document"}</div>
              A public download link (valid for 7 days) will be generated and WhatsApp will open with a pre-filled message. Tap send on WhatsApp to deliver.
            </div>
            <div>
              <Label>Client WhatsApp number</Label>
              <div className="flex gap-2 items-center mt-1">
                <span className="text-sm font-medium bg-muted px-2 py-2 rounded border border-border">+91</span>
                <Input
                  inputMode="numeric"
                  maxLength={10}
                  value={sharePhone}
                  onChange={(e) => setSharePhone(e.target.value.replace(/\D/g, "").slice(0, 10))}
                  placeholder="10-digit mobile"
                  data-testid="whatsapp-phone-input"
                />
              </div>
              <div className="text-[10px] text-muted-foreground mt-1">Pre-filled from client's mobile — edit if needed.</div>
            </div>
            <div>
              <Label>Attach as</Label>
              <div className="grid grid-cols-2 gap-2 mt-1">
                <button
                  type="button"
                  onClick={() => setShareFormat("pdf")}
                  className={`rounded-lg border p-3 text-left text-sm flex items-center gap-2 transition ${shareFormat === "pdf" ? "border-brand bg-brand-50 text-brand" : "border-border hover:border-brand/40"}`}
                  data-testid="share-format-pdf"
                >
                  <FileText size={16} /> PDF
                </button>
                <button
                  type="button"
                  onClick={() => setShareFormat("docx")}
                  className={`rounded-lg border p-3 text-left text-sm flex items-center gap-2 transition ${shareFormat === "docx" ? "border-brand bg-brand-50 text-brand" : "border-border hover:border-brand/40"}`}
                  data-testid="share-format-docx"
                >
                  <Download size={16} /> Word (.docx)
                </button>
              </div>
              {shareCtx?.source === "agreement" && shareFormat === "docx" && (
                <div className="text-[10px] text-amber-700 mt-1">Note: for saved agreements, Word share will send the quotation as .docx (agreement docx is not generated yet).</div>
              )}
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setShareOpen(false)} disabled={shareBusy}>Cancel</Button>
              <Button
                type="button"
                className="bg-emerald-600 hover:bg-emerald-700 text-white"
                onClick={sendOnWhatsapp}
                disabled={shareBusy || !sharePhone || sharePhone.length < 10}
                data-testid="whatsapp-send-btn"
              >
                <MessageCircle size={14} className="mr-2" />{shareBusy ? "Generating…" : "Open WhatsApp"}
              </Button>
            </DialogFooter>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
