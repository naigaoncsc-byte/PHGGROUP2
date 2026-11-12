import { useEffect, useMemo, useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { confirmDelete } from "@/lib/confirmDelete";
import WhatsAppTemplateSender from "@/components/WhatsAppTemplateSender";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { Checkbox } from "@/components/ui/checkbox";
import { Plus, Pencil, Trash2, User, PhoneCall, ExternalLink, Users, MessageSquare, Zap } from "lucide-react";
import { toast } from "sonner";
import { Link } from "react-router-dom";
import DatePicker from "@/components/DatePicker";
import PhoneInput, { validatePhone } from "@/components/PhoneInput";
import CallHistoryDialog from "@/components/CallHistoryDialog";
import { ExportImportBar } from "@/components/ExportImportBar";
import { useAuth } from "@/context/AuthContext";

const ASSIGNER_ROLES = ["super_admin", "admin", "senior_manager", "manager", "team_leader"];

const EMPTY = { name: "", email: "", phone: "", source: "manual", interest: "", deal_type: "sale", property_nature: "new", stage: "new", temperature: "warm", notes: "", follow_up_date: "", assigned_to: "", assigned_to_name: "", dob: "", anniversary_date: "", city: "", property_type: "" };
const STAGES = ["new", "contacted", "follow_up", "site_visit", "booking", "sale_agreement", "loan_documentation", "loan_sanction", "loan_disbursement", "key_handover", "lost"];
const SOURCES = ["website", "manual", "facebook", "meta", "instagram", "whatsapp", "email"];
const TEMPS = ["cold", "warm", "hot"];
const TEMP_STYLE = {
  cold: "bg-sky-100 text-sky-700 border-sky-200",
  warm: "bg-amber-100 text-amber-800 border-amber-200",
  hot: "bg-red-100 text-red-700 border-red-200",
};
const TEMP_ICON = { cold: "❄", warm: "◐", hot: "🔥" };

export default function AdminLeads() {
  const [items, setItems] = useState([]);
  const [stage, setStage] = useState("all");
  const [temperature, setTemperature] = useState("all");
  const [source, setSource] = useState("all");
  const [dealType, setDealType] = useState("all");
  const [propertyNature, setPropertyNature] = useState("all");
  const [aging, setAging] = useState("all");
  const [search, setSearch] = useState("");
  const [eligibleStaff, setEligibleStaff] = useState([]);
  const { user: me } = useAuth();
  const canAssign = ASSIGNER_ROLES.includes(me?.role);
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY);
  const leadType = form.assigned_to && form.assigned_to !== me?.id ? "manager_assigned" : "self";
  const [busy, setBusy] = useState(false);
  const [callHistoryLead, setCallHistoryLead] = useState(null);
  const [selected, setSelected] = useState(new Set());
  const [bulkStage, setBulkStage] = useState("");
  const [bulkStaff, setBulkStaff] = useState("");
  const [bulkMsgOpen, setBulkMsgOpen] = useState(false);
  const [bulkMsgBody, setBulkMsgBody] = useState("");
  const [bulkChannel, setBulkChannel] = useState("whatsapp");

  const load = async () => {
    const params = {};
    if (stage !== "all") params.stage = stage;
    if (source !== "all") params.source = source;
    if (search.trim()) params.search = search.trim();
    const { data } = await api.get("/leads", { params });
    let list = temperature === "all" ? data : data.filter((l) => (l.temperature || "warm") === temperature);
    if (dealType !== "all") list = list.filter((l) => (l.deal_type || "sale") === dealType);
    if (propertyNature !== "all") list = list.filter((l) => (l.deal_type || "sale") === "sale" && (l.property_nature || "") === propertyNature);
    if (aging !== "all") {
      list = list.filter((l) => {
        const d = l.aging_days || 0;
        if (aging === "0-3") return d <= 3;
        if (aging === "4-7") return d > 3 && d <= 7;
        if (aging === "8-15") return d > 7 && d <= 15;
        if (aging === "16-30") return d > 15 && d <= 30;
        if (aging === "30+") return d > 30;
        return true;
      });
    }
    setItems(list);
    setSelected(new Set());
  };

  useEffect(() => {
    api.get("/staff/eligible-for-leads").then((r) => setEligibleStaff(r.data.items || [])).catch(() => setEligibleStaff([]));
  }, []);
  useEffect(() => {
    const t = setTimeout(load, search ? 300 : 0);
    return () => clearTimeout(t);
    /* eslint-disable-next-line */
  }, [stage, source, temperature, dealType, propertyNature, aging, search]);

  const agingBadge = (d) => {
    d = d ?? 0;
    if (d <= 3) return { cls: "bg-emerald-100 text-emerald-800 border-emerald-200", label: `${d}d` };
    if (d <= 7) return { cls: "bg-sky-100 text-sky-800 border-sky-200", label: `${d}d` };
    if (d <= 15) return { cls: "bg-amber-100 text-amber-800 border-amber-200", label: `${d}d` };
    if (d <= 30) return { cls: "bg-orange-100 text-orange-800 border-orange-200", label: `${d}d` };
    return { cls: "bg-red-100 text-red-700 border-red-200 font-semibold", label: `${d}d` };
  };

  const toggleSelect = (id) => {
    setSelected((s) => {
      const n = new Set(s);
      if (n.has(id)) n.delete(id); else n.add(id);
      return n;
    });
  };
  const toggleSelectAll = () => {
    setSelected((s) => (s.size === items.length ? new Set() : new Set(items.map((l) => l.id))));
  };

  const doBulkAssign = async () => {
    if (!bulkStaff || selected.size === 0) return;
    const s = eligibleStaff.find((x) => x.id === bulkStaff);
    if (!s) return;
    await api.post("/leads/bulk-assign", { lead_ids: [...selected], assigned_to: s.id, assigned_to_name: s.name });
    toast.success(`Assigned ${selected.size} lead(s) to ${s.name}`);
    setBulkStaff(""); load();
  };
  const doBulkStatus = async () => {
    if (!bulkStage || selected.size === 0) return;
    await api.post("/leads/bulk-status", { lead_ids: [...selected], stage: bulkStage });
    toast.success(`Updated stage on ${selected.size} lead(s)`);
    setBulkStage(""); load();
  };
  const doBulkMessage = async () => {
    if (!bulkMsgBody.trim() || selected.size === 0) return;
    await api.post("/leads/bulk-message", { lead_ids: [...selected], channel: bulkChannel, body: bulkMsgBody });
    toast.success(`Broadcast logged to ${selected.size} lead(s)`);
    setBulkMsgOpen(false); setBulkMsgBody("");
  };

  const submit = async (e) => {
    e.preventDefault();
    const chk = validatePhone(form.phone, { required: true });
    if (!chk.ok) { toast.error(chk.error); return; }
    setBusy(true);
    try {
      const payload = { ...form };
      if (!payload.email) delete payload.email;
      if (!payload.follow_up_date) delete payload.follow_up_date;
      // Attach staff name for display when assigning
      if (payload.assigned_to) {
        const s = eligibleStaff.find((x) => x.id === payload.assigned_to);
        payload.assigned_to_name = s?.name || "";
      } else {
        payload.assigned_to_name = "";
      }
      if (editing) await api.put(`/leads/${editing.id}`, payload);
      else {
        try { await api.post("/leads", payload); }
        catch (err) {
          if (err.response?.status === 409 && err.response?.data?.detail?.code === "DUPLICATE_PHONE") {
            const d = err.response.data.detail;
            if (window.confirm(`${d.message}\n\nExisting: ${d.existing_lead_name} (${d.existing_lead_code})\n\nCreate anyway?`)) {
              await api.post("/leads?force=1", payload);
            } else {
              setBusy(false);
              return;
            }
          } else throw err;
        }
      }
      toast.success("Saved"); setOpen(false); load();
    } catch (e) { toast.error(formatApiError(e.response?.data?.detail) || "Failed"); }
    finally { setBusy(false); }
  };

  const startNew = () => { setEditing(null); setForm(EMPTY); setOpen(true); };
  const startEdit = (l) => { setEditing(l); setForm({ ...EMPTY, ...l }); setOpen(true); };
  const del = async (l) => {
    if (!(await confirmDelete("Leads", `Delete lead ${l.name}?`))) return;
    try { await api.delete(`/leads/${l.id}`); toast.success("Deleted"); load(); } catch { toast.error("Failed"); }
  };

  const stageColor = (s) => {
    const map = { new: "bg-brand-50 text-brand", contacted: "bg-blue-100 text-blue-800", qualified: "bg-emerald-100 text-emerald-800", site_visit: "bg-amber-100 text-amber-800", negotiation: "bg-purple-100 text-purple-800", converted: "bg-gold/20 text-gold-dark", lost: "bg-red-100 text-red-700" };
    return map[s] || "bg-muted text-muted-foreground";
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="text-[10px] uppercase tracking-[0.28em] text-brand mb-1">CRM</div>
          <h1 className="font-display text-4xl leading-tight">Lead Pipeline</h1>
        </div>
        <div className="flex gap-2 flex-wrap">
          <Select value={stage} onValueChange={setStage}>
            <SelectTrigger className="w-40" data-testid="lead-stage-filter"><SelectValue placeholder="All stages" /></SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All stages</SelectItem>
              {STAGES.map(s => <SelectItem key={s} value={s}>{s.replace("_", " ")}</SelectItem>)}
            </SelectContent>
          </Select>
          <Select value={temperature} onValueChange={setTemperature}>
            <SelectTrigger className="w-36" data-testid="lead-temp-filter"><SelectValue placeholder="Temperature" /></SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All temps</SelectItem>
              {TEMPS.map(t => <SelectItem key={t} value={t}>{TEMP_ICON[t]} {t}</SelectItem>)}
            </SelectContent>
          </Select>
          <Select value={source} onValueChange={setSource}>
            <SelectTrigger className="w-36" data-testid="lead-source-filter"><SelectValue placeholder="Source" /></SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All sources</SelectItem>
              {SOURCES.map(s => <SelectItem key={s} value={s}>{s}</SelectItem>)}
            </SelectContent>
          </Select>
          <Select value={dealType} onValueChange={setDealType}>
            <SelectTrigger className="w-32" data-testid="lead-deal-filter"><SelectValue placeholder="Deal" /></SelectTrigger>
            <SelectContent>
              <SelectItem value="all" data-testid="deal-filter-all">All deals</SelectItem>
              <SelectItem value="sale" data-testid="deal-filter-sale">Sale</SelectItem>
              <SelectItem value="rent" data-testid="deal-filter-rent">Rent</SelectItem>
              <SelectItem value="lease" data-testid="deal-filter-lease">Lease</SelectItem>
            </SelectContent>
          </Select>
          <Select value={propertyNature} onValueChange={setPropertyNature}>
            <SelectTrigger className="w-40" data-testid="lead-nature-filter"><SelectValue placeholder="Nature" /></SelectTrigger>
            <SelectContent>
              <SelectItem value="all" data-testid="nature-filter-all">All nature</SelectItem>
              <SelectItem value="new" data-testid="nature-filter-new">New (sale only)</SelectItem>
              <SelectItem value="resale" data-testid="nature-filter-resale">Resale (sale only)</SelectItem>
            </SelectContent>
          </Select>
          <Select value={aging} onValueChange={setAging}>
            <SelectTrigger className="w-32" data-testid="lead-aging-filter"><SelectValue placeholder="Age" /></SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All ages</SelectItem>
              <SelectItem value="0-3">0-3 days</SelectItem>
              <SelectItem value="4-7">4-7 days</SelectItem>
              <SelectItem value="8-15">8-15 days</SelectItem>
              <SelectItem value="16-30">16-30 days</SelectItem>
              <SelectItem value="30+">30+ days</SelectItem>
            </SelectContent>
          </Select>
          <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search name / phone / code…" className="w-56" data-testid="lead-search" />
          <Button onClick={startNew} className="bg-brand text-white hover:bg-brand-600" data-testid="add-lead-btn"><Plus size={14} className="mr-1" />Add lead</Button>
        </div>
      </div>
      <ExportImportBar module="leads" label="Leads" />

      {selected.size > 0 && (
        <div className="rounded-xl border-2 border-brand bg-brand-50/40 p-3 md:p-4 flex flex-wrap items-center gap-2" data-testid="bulk-toolbar">
          <div className="text-sm font-semibold flex items-center gap-2"><Users size={14} className="text-brand" />{selected.size} selected</div>
          <div className="h-6 w-px bg-border mx-1" />
          <Select value={bulkStaff} onValueChange={setBulkStaff}>
            <SelectTrigger className="w-52 h-8 text-xs" data-testid="bulk-staff-select"><SelectValue placeholder="Bulk assign to…" /></SelectTrigger>
            <SelectContent>{eligibleStaff.map((s) => <SelectItem key={s.id} value={s.id}>{s.name}</SelectItem>)}</SelectContent>
          </Select>
          <Button size="sm" onClick={doBulkAssign} disabled={!bulkStaff} className="h-8" data-testid="bulk-assign-btn">Assign</Button>
          <div className="h-6 w-px bg-border mx-1" />
          <Select value={bulkStage} onValueChange={setBulkStage}>
            <SelectTrigger className="w-40 h-8 text-xs" data-testid="bulk-stage-select"><SelectValue placeholder="Bulk stage…" /></SelectTrigger>
            <SelectContent>{STAGES.map((s) => <SelectItem key={s} value={s}>{s.replace("_", " ")}</SelectItem>)}</SelectContent>
          </Select>
          <Button size="sm" onClick={doBulkStatus} disabled={!bulkStage} className="h-8" data-testid="bulk-status-btn">Update stage</Button>
          <div className="h-6 w-px bg-border mx-1" />
          <Button size="sm" onClick={() => setBulkMsgOpen(true)} className="h-8" data-testid="bulk-message-btn"><MessageSquare size={12} className="mr-1" />Broadcast…</Button>
          <Button size="sm" variant="outline" onClick={() => setSelected(new Set())} className="h-8 ml-auto">Clear</Button>
        </div>
      )}

      <div className="rounded-xl border border-border bg-card overflow-x-auto">
        <table className="w-full text-sm min-w-[960px]">
          <thead className="bg-muted/50 text-xs uppercase tracking-widest text-muted-foreground">
            <tr>
              <th className="px-3 py-3 w-8"><Checkbox checked={items.length > 0 && selected.size === items.length} onCheckedChange={toggleSelectAll} data-testid="select-all-leads" /></th>
              <th className="text-left px-4 py-3">Code</th>
              <th className="text-left px-4 py-3">Name</th>
              <th className="text-left px-4 py-3">Age</th>
              <th className="text-left px-4 py-3">Phone</th>
              <th className="text-left px-4 py-3">Source</th>
              <th className="text-left px-4 py-3">Temp</th>
              <th className="text-left px-4 py-3">Interest</th>
              <th className="text-left px-4 py-3">Assigned to</th>
              <th className="text-left px-4 py-3">Stage</th>
              <th className="text-left px-4 py-3">Follow-up</th>
              <th className="text-right px-4 py-3">Actions</th>
            </tr>
          </thead>
          <tbody>
            {items.length === 0 && <tr><td colSpan={12} className="text-center py-16 text-muted-foreground">No leads yet.</td></tr>}
            {items.map((l) => {
              const isTomorrow = l.follow_up_date && (() => {
                const t = new Date(); t.setDate(t.getDate() + 1);
                return l.follow_up_date === t.toISOString().slice(0, 10);
              })();
              const isToday = l.follow_up_date === new Date().toISOString().slice(0, 10);
              const isOverdue = l.follow_up_date && l.follow_up_date < new Date().toISOString().slice(0, 10) && !["converted","lost"].includes(l.stage);
              const ab = agingBadge(l.aging_days);
              return (
              <tr key={l.id} className="border-t border-border hover:bg-muted/30" data-testid={`lead-row-${l.id}`}>
                <td className="px-3 py-3"><Checkbox checked={selected.has(l.id)} onCheckedChange={() => toggleSelect(l.id)} data-testid={`select-lead-${l.id}`} /></td>
                <td className="px-4 py-3 font-mono text-xs">
                  <Link to={`/admin/leads/${l.id}`} className="text-brand hover:underline flex items-center gap-1" data-testid={`lead-code-${l.id}`}>
                    {l.lead_code || "—"}<ExternalLink size={10} />
                  </Link>
                </td>
                <td className="px-4 py-3 font-medium">
                  <Link to={`/admin/leads/${l.id}`} className="hover:text-brand hover:underline">{l.name}</Link>
                </td>
                <td className="px-4 py-3">
                  <span className={`text-[10px] uppercase tracking-widest border px-1.5 py-0.5 rounded ${ab.cls}`} data-testid={`aging-${l.id}`}>{ab.label}</span>
                </td>
                <td className="px-4 py-3 text-muted-foreground">{l.phone}</td>
                <td className="px-4 py-3"><span className="text-xs uppercase tracking-widest bg-brand-50 text-brand px-2 py-0.5 rounded">{l.source}</span></td>
                <td className="px-4 py-3">
                  <span className={`text-xs uppercase tracking-widest border px-2 py-0.5 rounded ${TEMP_STYLE[l.temperature || "warm"]}`}>
                    {TEMP_ICON[l.temperature || "warm"]} {l.temperature || "warm"}
                  </span>
                </td>
                <td className="px-4 py-3 max-w-xs">
                  <div className="flex flex-wrap items-center gap-1">
                    {l.deal_type && (
                      <span className="text-[10px] uppercase tracking-widest bg-brand text-white px-1.5 py-0.5 rounded" data-testid={`lead-deal-${l.id}`}>
                        {l.deal_type}
                      </span>
                    )}
                    {l.deal_type === "sale" && l.property_nature && (
                      <span className={`text-[10px] uppercase tracking-widest px-1.5 py-0.5 rounded border ${l.property_nature === "new" ? "bg-emerald-50 text-emerald-700 border-emerald-200" : "bg-amber-50 text-amber-800 border-amber-200"}`} data-testid={`lead-nature-${l.id}`}>
                        {l.property_nature === "new" ? "New" : "Resale"}
                      </span>
                    )}
                    {l.interest && <span className="text-xs text-foreground/80 truncate">{l.interest}</span>}
                  </div>
                </td>
                <td className="px-4 py-3 text-xs">
                  {l.assigned_to_name ? (
                    <div className="space-y-0.5">
                      <span className="inline-flex items-center gap-1 bg-brand-50 text-brand px-2 py-0.5 rounded">
                        <User size={11} />{l.assigned_to_name}
                      </span>
                      <div className="text-[10px] text-muted-foreground" data-testid={`lead-type-${l.id}`}>{l.assignment_type === "manager_assigned" ? `Assigned by ${l.assigned_by_name || "manager"}` : l.assignment_type === "self" ? "Self generated" : ""}</div>
                    </div>
                  ) : <span className="text-muted-foreground">Unassigned</span>}
                </td>
                <td className="px-4 py-3"><span className={`text-xs uppercase tracking-widest px-2 py-0.5 rounded ${stageColor(l.stage)}`}>{l.stage}</span></td>
                <td className="px-4 py-3 text-xs">
                  {l.follow_up_date ? (
                    <span className={`px-2 py-0.5 rounded font-medium ${
                      isOverdue ? "bg-red-100 text-red-700" :
                      isToday ? "bg-gold/25 text-gold-dark" :
                      isTomorrow ? "bg-amber-100 text-amber-800" :
                      "bg-muted text-muted-foreground"
                    }`}>
                      {isOverdue ? "OVERDUE · " : isToday ? "TODAY · " : isTomorrow ? "TOMORROW · " : ""}
                      {l.follow_up_date}
                    </span>
                  ) : <span className="text-muted-foreground">—</span>}
                </td>
                <td className="px-4 py-3 text-right">
                  <Button variant="ghost" size="sm" onClick={() => setCallHistoryLead(l)} data-testid={`lead-calls-${l.id}`} title="Call history"><PhoneCall size={14} className="text-brand" /></Button>
                  <WhatsAppTemplateSender lead={l} testId={`lead-wa-${l.id}`} label="" size="sm" />
                  <Button variant="ghost" size="sm" onClick={() => startEdit(l)}><Pencil size={14} /></Button>
                  <Button data-perm="delete" variant="ghost" size="sm" onClick={() => del(l)} data-testid={`lead-delete-${l.id}`}><Trash2 size={14} className="text-destructive" /></Button>
                </td>
              </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogHeader><DialogTitle className="font-display text-2xl">{editing ? "Edit lead" : "New lead"}</DialogTitle></DialogHeader>
          <form onSubmit={submit} className="space-y-3" data-testid="lead-form">
            <div><Label>Name</Label><Input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} data-testid="l-name" /></div>
            <div className="grid grid-cols-2 gap-3">
              <div><Label>Phone</Label><PhoneInput required value={form.phone} onChange={(v) => setForm({ ...form, phone: v })} data-testid="l-phone" /></div>
              <div><Label>Email</Label><Input type="email" value={form.email || ""} onChange={(e) => setForm({ ...form, email: e.target.value })} /></div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div><Label>Source</Label>
                <Select value={form.source} onValueChange={(v) => setForm({ ...form, source: v })}><SelectTrigger data-testid="l-source"><SelectValue /></SelectTrigger>
                  <SelectContent>{SOURCES.map(s => <SelectItem key={s} value={s}>{s}</SelectItem>)}</SelectContent>
                </Select>
              </div>
              <div><Label>Stage</Label>
                <Select value={form.stage} onValueChange={(v) => setForm({ ...form, stage: v })}><SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent>{STAGES.map(s => <SelectItem key={s} value={s}>{s.replace("_", " ")}</SelectItem>)}</SelectContent>
                </Select>
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <Label>Temperature</Label>
                <Select value={form.temperature || "warm"} onValueChange={(v) => setForm({ ...form, temperature: v })}>
                  <SelectTrigger data-testid="l-temp"><SelectValue /></SelectTrigger>
                  <SelectContent>{TEMPS.map(t => <SelectItem key={t} value={t}>{TEMP_ICON[t]} {t}</SelectItem>)}</SelectContent>
                </Select>
              </div>
              <div>
                <Label>Lead ownership</Label>
                <div className="flex rounded-md border border-border overflow-hidden text-xs" data-testid="l-lead-type">
                  <button type="button" onClick={() => setForm({ ...form, assigned_to: "" })} className={`flex-1 px-2 py-2 ${leadType === "self" ? "bg-emerald-600 text-white" : "bg-background hover:bg-muted"}`} data-testid="l-type-self">Self Generated</button>
                  <button type="button" disabled={!canAssign} title={canAssign ? "" : "Only managers can assign leads"} onClick={() => { const s = eligibleStaff.find((x) => x.id !== me?.id); if (s) setForm({ ...form, assigned_to: s.id }); else toast.error("No staff reports to you yet"); }} className={`flex-1 px-2 py-2 ${leadType === "manager_assigned" ? "bg-brand text-white" : "bg-background hover:bg-muted disabled:opacity-50"}`} data-testid="l-type-assigned">Manager Assigned</button>
                </div>
                <p className="text-[11px] text-muted-foreground mt-1">{leadType === "self" ? `Owner: you (${me?.name}). Visible to you, your reporting manager and above.` : "Choose the staff member below. Visible to them, you, your seniors and Admin."}</p>
              </div>
              <div>
                <Label>Assign to <span className="text-muted-foreground text-xs">({canAssign ? "your reporting team" : "self only"})</span></Label>
                <Select value={form.assigned_to || "__self__"} onValueChange={(v) => setForm({ ...form, assigned_to: v === "__self__" ? "" : v })} disabled={!canAssign}>
                  <SelectTrigger data-testid="l-assigned"><SelectValue placeholder="Myself" /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="__self__">— Myself ({me?.name}) —</SelectItem>
                    {eligibleStaff.filter((s) => s.id !== me?.id).map((s) => (
                      <SelectItem key={s.id} value={s.id}>{s.name} · {String(s.role || "").replace(/_/g, " ")}{s.branch ? ` (${s.branch})` : ""}</SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            </div>
            <div><Label>Interest / Property</Label><Input value={form.interest} onChange={(e) => setForm({ ...form, interest: e.target.value })} /></div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <Label>Deal type</Label>
                <Select
                  value={form.deal_type || "sale"}
                  onValueChange={(v) => setForm({ ...form, deal_type: v, property_nature: v === "sale" ? (form.property_nature || "new") : "" })}
                >
                  <SelectTrigger data-testid="l-deal-type"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="sale" data-testid="l-deal-sale">Sale</SelectItem>
                    <SelectItem value="rent" data-testid="l-deal-rent">Rent</SelectItem>
                    <SelectItem value="lease" data-testid="l-deal-lease">Lease</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div>
                <Label>Property nature {form.deal_type !== "sale" && <span className="text-muted-foreground text-xs">(sale only)</span>}</Label>
                <Select
                  value={form.property_nature || "new"}
                  onValueChange={(v) => setForm({ ...form, property_nature: v })}
                  disabled={form.deal_type !== "sale"}
                >
                  <SelectTrigger data-testid="l-property-nature"><SelectValue placeholder="—" /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="new" data-testid="l-nature-new">New Sale Property</SelectItem>
                    <SelectItem value="resale" data-testid="l-nature-resale">Resale Property</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <Label>Date of birth <span className="text-muted-foreground text-xs">(for birthday alerts)</span></Label>
                <DatePicker value={form.dob || ""} onChange={(v) => setForm({ ...form, dob: v })} placeholder="DOB" testid="l-dob" />
              </div>
              <div>
                <Label>Anniversary <span className="text-muted-foreground text-xs">(optional)</span></Label>
                <DatePicker value={form.anniversary_date || ""} onChange={(v) => setForm({ ...form, anniversary_date: v })} placeholder="Anniversary" testid="l-anniv" />
              </div>
            </div>
            <div>
              <Label>Follow-up date <span className="text-muted-foreground text-xs">(a reminder is highlighted 1 day before)</span></Label>
              <DatePicker
                value={form.follow_up_date || ""}
                onChange={(v) => setForm({ ...form, follow_up_date: v })}
                placeholder="Pick a follow-up date"
                testid="l-followup"
              />
            </div>
            <div><Label>Notes</Label><Textarea rows={3} value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} /></div>
            <DialogFooter><Button type="submit" disabled={busy} className="bg-brand text-white hover:bg-brand-600" data-testid="l-submit">{busy ? "Saving…" : editing ? "Update" : "Create"}</Button></DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={bulkMsgOpen} onOpenChange={setBulkMsgOpen}>
        <DialogContent>
          <DialogHeader><DialogTitle className="font-display text-2xl">Broadcast to {selected.size} lead(s)</DialogTitle></DialogHeader>
          <div className="space-y-3">
            <div>
              <Label>Channel</Label>
              <Select value={bulkChannel} onValueChange={setBulkChannel}>
                <SelectTrigger data-testid="bulk-channel"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="whatsapp">WhatsApp</SelectItem>
                  <SelectItem value="sms">SMS</SelectItem>
                  <SelectItem value="email">Email</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div><Label>Message</Label><Textarea rows={6} value={bulkMsgBody} onChange={(e) => setBulkMsgBody(e.target.value)} data-testid="bulk-msg-body" placeholder="Hi {name}, quick update from Property Hub…" /></div>
            <p className="text-xs text-muted-foreground flex items-center gap-1"><Zap size={11} className="text-brand" />This logs the broadcast into each lead's communication history and auto-touches New → Contacted.</p>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setBulkMsgOpen(false)}>Cancel</Button>
            <Button onClick={doBulkMessage} disabled={!bulkMsgBody.trim()} className="bg-brand text-white hover:bg-brand-600" data-testid="bulk-msg-send">Send broadcast</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <CallHistoryDialog
        open={!!callHistoryLead}
        onOpenChange={(v) => { if (!v) setCallHistoryLead(null); }}
        entityType="lead"
        entityId={callHistoryLead?.id}
        entityName={callHistoryLead?.name}
      />
    </div>
  );
}
