import { useEffect, useState } from "react";
import { api, formatCurrency } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Plus, Download, Eye, Trash2, ShieldAlert, ScrollText, FileSignature, Clock, User, FileText, MessageCircle } from "lucide-react";
import { HoverCard, HoverCardContent, HoverCardTrigger } from "@/components/ui/hover-card";
import { toast, Toaster } from "sonner";
import { useAuth } from "@/context/AuthContext";
import { API } from "@/lib/api";
import PhoneInput, { validatePhone } from "@/components/PhoneInput";
import DatePicker from "@/components/DatePicker";

const TODAY = new Date().toISOString().slice(0, 10);

const EMPTY = {
  agreement_type: "sale",
  party_first_name: "", party_first_address: "", party_first_pan: "", party_first_mobile: "",
  party_second_name: "", party_second_address: "", party_second_pan: "", party_second_mobile: "",
  property_address: "", property_type: "flat", property_area_sqft: 0, property_description: "",
  consideration: 0, token_amount: 0, security_deposit: 0, duration_months: 11, possession_date: "", renewal_date: "",
  place: "Vasai, Palghar", agreement_date: TODAY, witness_1: "", witness_2: "", custom_terms: "",
  workflow_status: "new",
  agreement_value: 0, downpayment: 0, government_value: 0, stamp_duty: 0, regn_fee: 0, dhc: 0, society_trf_set: 0, other_service_chg: 0,
  documents_required: "PAN CARD / ADHAR CARD COPY\nPHOTO\nSHARE CERTIFICATE\nSOC. MAINTENANCE BILL & SOC CERTIFICATE\nELECTRICITY BILL\nPROPERTY TAX\nASSESSMENT CERTIFICATE\nLOAN OUTSTANDING STATEMENT",
};

const TYPE_LABEL = { sale: "Sale Agreement", rent: "Rental Agreement", leave_license: "Leave & License" };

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
  const allowedCreate = user && ["super_admin", "admin", "manager", "legal", "document_executive"].includes(user.role);
  const allowedView = user && ["super_admin", "admin", "manager", "legal", "document_executive", "accountant"].includes(user.role);

  const [items, setItems] = useState([]);
  const [typeFilter, setTypeFilter] = useState("all");
  const [open, setOpen] = useState(false);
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
      } else {
        const kind = shareFormat === "docx" ? "quotation_docx" : "agreement_pdf";
        res = await api.post(`/legal/agreements/${shareCtx.agreementId}/share`, { kind });
      }
      const url = res.data.share_url;
      const label = shareCtx.source === "quotation"
        ? `Hi, please find your property quotation from Property Hubs Group here:\n${url}\n\nRegards,\nProperty Hubs Group`
        : `Hi, please find your ${shareCtx.title} from Property Hubs Group here:\n${url}\n\nRegards,\nProperty Hubs Group`;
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

  useEffect(() => { load(); /* eslint-disable-next-line */ }, [typeFilter, allowedView]);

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
        consideration: Number(form.consideration) || 0,
        token_amount: Number(form.token_amount) || 0,
        security_deposit: Number(form.security_deposit) || 0,
        duration_months: Number(form.duration_months) || 11,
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
  });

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
    if (!window.confirm(`Delete agreement ${a.agreement_no}?`)) return;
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

  const isRent = form.agreement_type !== "sale";

  return (
    <div className="space-y-6">
      <Toaster position="top-right" richColors />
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
            <Button onClick={() => { setForm(EMPTY); setOpen(true); }} className="bg-brand text-white hover:bg-brand-600" data-testid="new-agreement-btn">
              <Plus size={14} className="mr-1" />New agreement
            </Button>
          )}
        </div>
      </div>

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
                <td className="px-4 py-3"><span className="text-xs uppercase tracking-widest bg-brand-50 text-brand px-2 py-0.5 rounded">{TYPE_LABEL[a.agreement_type] || a.agreement_type}</span></td>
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
                  <Button variant="ghost" size="sm" onClick={() => del(a)}><Trash2 size={14} className="text-destructive" /></Button>
                </td>
              </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-3xl max-h-[90vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle className="font-display text-2xl flex items-center gap-2"><FileSignature size={20} className="text-brand" /> New agreement</DialogTitle>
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
                  </SelectContent>
                </Select>
              </div>
              <div><Label>Agreement Date</Label><Input type="date" required value={form.agreement_date} onChange={(e) => setForm({ ...form, agreement_date: e.target.value })} data-testid="a-date" /></div>
              <div><Label>Place of execution</Label><Input required value={form.place} onChange={(e) => setForm({ ...form, place: e.target.value })} data-testid="a-place" /></div>
            </div>

            <div className="rounded-lg border border-border p-4 bg-muted/30">
              <div className="text-xs uppercase tracking-widest text-brand mb-3">Party 1 · {form.agreement_type === "sale" ? "Seller" : "Licensor / Landlord (Owner)"}</div>
              <div className="grid md:grid-cols-2 gap-3">
                <div><Label>Full name</Label><Input required value={form.party_first_name} onChange={(e) => setForm({ ...form, party_first_name: e.target.value })} data-testid="a-p1-name" /></div>
                <div><Label>Mobile <span className="text-muted-foreground text-xs">(10 digits)</span></Label><PhoneInput required={false} value={form.party_first_mobile} onChange={(v) => setForm({ ...form, party_first_mobile: v })} data-testid="a-p1-mobile" /></div>
                <div><Label>PAN (optional)</Label><Input value={form.party_first_pan} onChange={(e) => setForm({ ...form, party_first_pan: e.target.value })} data-testid="a-p1-pan" /></div>
                <div className="md:col-span-2"><Label>Address</Label><Textarea rows={2} required value={form.party_first_address} onChange={(e) => setForm({ ...form, party_first_address: e.target.value })} /></div>
              </div>
            </div>

            <div className="rounded-lg border border-border p-4 bg-muted/30">
              <div className="text-xs uppercase tracking-widest text-brand mb-3">Party 2 · {form.agreement_type === "sale" ? "Purchaser" : "Licensee / Tenant"}</div>
              <div className="grid md:grid-cols-2 gap-3">
                <div><Label>Full name</Label><Input required value={form.party_second_name} onChange={(e) => setForm({ ...form, party_second_name: e.target.value })} data-testid="a-p2-name" /></div>
                <div><Label>Mobile <span className="text-muted-foreground text-xs">(10 digits)</span></Label><PhoneInput required={false} value={form.party_second_mobile} onChange={(v) => setForm({ ...form, party_second_mobile: v })} data-testid="a-p2-mobile" /></div>
                <div><Label>PAN (optional)</Label><Input value={form.party_second_pan} onChange={(e) => setForm({ ...form, party_second_pan: e.target.value })} data-testid="a-p2-pan" /></div>
                <div className="md:col-span-2"><Label>Address</Label><Textarea rows={2} required value={form.party_second_address} onChange={(e) => setForm({ ...form, party_second_address: e.target.value })} /></div>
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
                <div><Label>Built-up Area (sqft)</Label><Input type="number" value={form.property_area_sqft} onChange={(e) => setForm({ ...form, property_area_sqft: e.target.value })} /></div>
                <div className="md:col-span-2"><Label>Description</Label><Input value={form.property_description} onChange={(e) => setForm({ ...form, property_description: e.target.value })} /></div>
              </div>
            </div>

            <div className="rounded-lg border border-border p-4">
              <div className="text-xs uppercase tracking-widest text-brand mb-3">Commercial terms</div>
              <div className="grid md:grid-cols-3 gap-3">
                <div><Label>{isRent ? "Monthly Rent (₹)" : "Sale Price (₹)"}</Label><Input type="number" required value={form.consideration} onChange={(e) => setForm({ ...form, consideration: e.target.value })} data-testid="a-consideration" /></div>
                <div><Label>Token amount (₹) <span className="text-muted-foreground text-xs">optional</span></Label><Input type="number" min={0} value={form.token_amount} onChange={(e) => setForm({ ...form, token_amount: e.target.value })} placeholder="Advance / booking token" data-testid="a-token" /></div>
                {isRent && <div><Label>Security Deposit (₹)</Label><Input type="number" value={form.security_deposit} onChange={(e) => setForm({ ...form, security_deposit: e.target.value })} /></div>}
                {isRent && <div><Label>Duration (months)</Label><Input type="number" value={form.duration_months} onChange={(e) => setForm({ ...form, duration_months: e.target.value })} /></div>}
                <div><Label>{isRent ? "Possession start" : "Possession date"}</Label><Input value={form.possession_date} onChange={(e) => setForm({ ...form, possession_date: e.target.value })} placeholder="e.g. 01-Mar-2026" /></div>
                {isRent && (
                  <div className="md:col-span-2">
                    <Label>Renewal / Expiry date <span className="text-muted-foreground text-xs">(dashboard reminder 1 month before)</span></Label>
                    <DatePicker
                      value={form.renewal_date}
                      onChange={(v) => setForm({ ...form, renewal_date: v })}
                      placeholder="Pick renewal date"
                      testid="a-renewal"
                      disablePast
                    />
                  </div>
                )}
                <div>
                  <Label>Workflow status <span className="text-muted-foreground text-xs">(forward only — cannot be reverted)</span></Label>
                  <Select value={form.workflow_status || "new"} onValueChange={(v) => setForm({ ...form, workflow_status: v })}>
                    <SelectTrigger data-testid="a-workflow-status"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      {WORKFLOW_STEPS.map((k) => <SelectItem key={k} value={k} data-testid={`a-workflow-${k}`}>{WORKFLOW_LABEL[k]}</SelectItem>)}
                    </SelectContent>
                  </Select>
                </div>
              </div>
            </div>

            <div className="grid md:grid-cols-2 gap-3">
              <div><Label>Witness 1</Label><Input value={form.witness_1} onChange={(e) => setForm({ ...form, witness_1: e.target.value })} /></div>
              <div><Label>Witness 2</Label><Input value={form.witness_2} onChange={(e) => setForm({ ...form, witness_2: e.target.value })} /></div>
            </div>

            <div className="rounded-lg border border-gold/40 bg-gold/5 p-4" data-testid="quotation-section">
              <div className="flex items-center justify-between mb-3">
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
                <div><Label className="text-xs">Government value (Rs.)</Label><Input type="number" value={form.government_value} onChange={(e) => setForm({ ...form, government_value: e.target.value })} data-testid="q-govvalue" /></div>
                <div><Label className="text-xs">Stamp duty (Rs.)</Label><Input type="number" value={form.stamp_duty} onChange={(e) => setForm({ ...form, stamp_duty: e.target.value })} data-testid="q-stampduty" /></div>
                <div><Label className="text-xs">Regn. fee (Rs.)</Label><Input type="number" value={form.regn_fee} onChange={(e) => setForm({ ...form, regn_fee: e.target.value })} data-testid="q-regnfee" /></div>
                <div><Label className="text-xs">DHC (Rs.)</Label><Input type="number" value={form.dhc} onChange={(e) => setForm({ ...form, dhc: e.target.value })} data-testid="q-dhc" /></div>
                <div><Label className="text-xs">Society trf. set (Rs.)</Label><Input type="number" value={form.society_trf_set} onChange={(e) => setForm({ ...form, society_trf_set: e.target.value })} data-testid="q-soctrf" /></div>
                <div className="md:col-span-2"><Label className="text-xs">Other & service chg (Rs.)</Label><Input type="number" value={form.other_service_chg} onChange={(e) => setForm({ ...form, other_service_chg: e.target.value })} data-testid="q-other" /></div>
              </div>
              <div className="grid gap-2 mt-3 md:grid-cols-2 items-end">
                <div>
                  <Label className="text-xs">Documents required <span className="text-muted-foreground">(one per line)</span></Label>
                  <Textarea rows={6} value={form.documents_required} onChange={(e) => setForm({ ...form, documents_required: e.target.value })} data-testid="q-docs" className="text-xs font-mono" />
                </div>
                <div className="rounded-lg bg-white p-3 border border-border">
                  <div className="text-[10px] uppercase tracking-widest text-brand mb-1">Quotation total</div>
                  <div className="font-display text-2xl text-brand">
                    ₹ {(Number(form.stamp_duty || 0) + Number(form.regn_fee || 0) + Number(form.dhc || 0) + Number(form.society_trf_set || 0) + Number(form.other_service_chg || 0)).toLocaleString("en-IN", { minimumFractionDigits: 2 })}
                  </div>
                  <div className="text-[10px] text-muted-foreground mt-1">Sum of stamp duty + regn + DHC + society + other/service</div>
                </div>
              </div>
            </div>

            <div><Label>Additional / custom clauses (optional)</Label><Textarea rows={3} value={form.custom_terms} onChange={(e) => setForm({ ...form, custom_terms: e.target.value })} placeholder="One clause per line" /></div>

            <DialogFooter className="gap-2">
              <Button type="button" variant="outline" onClick={previewPdf} disabled={busy} data-testid="a-preview"><Eye size={14} className="mr-2" />Preview</Button>
              <Button type="submit" disabled={busy} className="bg-brand text-white hover:bg-brand-600" data-testid="a-submit"><FileSignature size={14} className="mr-2" />{busy ? "Generating…" : "Generate & save"}</Button>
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
