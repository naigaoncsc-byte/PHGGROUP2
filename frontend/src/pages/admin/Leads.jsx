import { useEffect, useState } from "react";
import { api, formatApiError } from "@/lib/api";
import WhatsAppTemplateSender from "@/components/WhatsAppTemplateSender";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { Plus, Pencil, Trash2, User, PhoneCall } from "lucide-react";
import { toast, Toaster } from "sonner";
import DatePicker from "@/components/DatePicker";
import PhoneInput, { validatePhone } from "@/components/PhoneInput";
import CallHistoryDialog from "@/components/CallHistoryDialog";

const EMPTY = { name: "", email: "", phone: "", source: "manual", interest: "", deal_type: "sale", property_nature: "new", stage: "new", temperature: "warm", notes: "", follow_up_date: "", assigned_to: "", assigned_to_name: "" };
const STAGES = ["new", "contacted", "qualified", "site_visit", "negotiation", "converted", "lost"];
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
  const [eligibleStaff, setEligibleStaff] = useState([]);
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY);
  const [busy, setBusy] = useState(false);
  const [callHistoryLead, setCallHistoryLead] = useState(null);

  const load = async () => {
    const params = {};
    if (stage !== "all") params.stage = stage;
    if (source !== "all") params.source = source;
    const { data } = await api.get("/leads", { params });
    let list = temperature === "all" ? data : data.filter((l) => (l.temperature || "warm") === temperature);
    if (dealType !== "all") list = list.filter((l) => (l.deal_type || "sale") === dealType);
    if (propertyNature !== "all") list = list.filter((l) => (l.deal_type || "sale") === "sale" && (l.property_nature || "") === propertyNature);
    setItems(list);
  };

  useEffect(() => {
    api.get("/staff/eligible-for-leads").then((r) => setEligibleStaff(r.data.items || [])).catch(() => setEligibleStaff([]));
  }, []);
  useEffect(() => { load(); /* eslint-disable-next-line */ }, [stage, source, temperature, dealType, propertyNature]);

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
      else await api.post("/leads", payload);
      toast.success("Saved"); setOpen(false); load();
    } catch (e) { toast.error(formatApiError(e.response?.data?.detail) || "Failed"); }
    finally { setBusy(false); }
  };

  const startNew = () => { setEditing(null); setForm(EMPTY); setOpen(true); };
  const startEdit = (l) => { setEditing(l); setForm({ ...EMPTY, ...l }); setOpen(true); };
  const del = async (l) => {
    if (!window.confirm(`Delete lead ${l.name}?`)) return;
    try { await api.delete(`/leads/${l.id}`); toast.success("Deleted"); load(); } catch { toast.error("Failed"); }
  };

  const stageColor = (s) => {
    const map = { new: "bg-brand-50 text-brand", contacted: "bg-blue-100 text-blue-800", qualified: "bg-emerald-100 text-emerald-800", site_visit: "bg-amber-100 text-amber-800", negotiation: "bg-purple-100 text-purple-800", converted: "bg-gold/20 text-gold-dark", lost: "bg-red-100 text-red-700" };
    return map[s] || "bg-muted text-muted-foreground";
  };

  return (
    <div className="space-y-6">
      <Toaster position="top-right" richColors />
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
          <Button onClick={startNew} className="bg-brand text-white hover:bg-brand-600" data-testid="add-lead-btn"><Plus size={14} className="mr-1" />Add lead</Button>
        </div>
      </div>

      <div className="rounded-xl border border-border bg-card overflow-x-auto">
        <table className="w-full text-sm min-w-[860px]">
          <thead className="bg-muted/50 text-xs uppercase tracking-widest text-muted-foreground">
            <tr>
              <th className="text-left px-4 py-3">Name</th>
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
            {items.length === 0 && <tr><td colSpan={9} className="text-center py-16 text-muted-foreground">No leads yet.</td></tr>}
            {items.map((l) => {
              const isTomorrow = l.follow_up_date && (() => {
                const t = new Date(); t.setDate(t.getDate() + 1);
                return l.follow_up_date === t.toISOString().slice(0, 10);
              })();
              const isToday = l.follow_up_date === new Date().toISOString().slice(0, 10);
              const isOverdue = l.follow_up_date && l.follow_up_date < new Date().toISOString().slice(0, 10) && !["converted","lost"].includes(l.stage);
              return (
              <tr key={l.id} className="border-t border-border hover:bg-muted/30" data-testid={`lead-row-${l.id}`}>
                <td className="px-4 py-3 font-medium">{l.name}</td>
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
                    <span className="inline-flex items-center gap-1 bg-brand-50 text-brand px-2 py-0.5 rounded">
                      <User size={11} />{l.assigned_to_name}
                    </span>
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
                  <Button variant="ghost" size="sm" onClick={() => del(l)}><Trash2 size={14} className="text-destructive" /></Button>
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
                <Label>Assign to <span className="text-muted-foreground text-xs">(eligible staff only)</span></Label>
                <Select value={form.assigned_to || "__unassigned__"} onValueChange={(v) => setForm({ ...form, assigned_to: v === "__unassigned__" ? "" : v })}>
                  <SelectTrigger data-testid="l-assigned"><SelectValue placeholder="Unassigned" /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="__unassigned__">— Unassigned —</SelectItem>
                    {eligibleStaff.map((s) => (
                      <SelectItem key={s.id} value={s.id}>{s.name} · {String(s.role || "").replace("_", " ")}{s.branch ? ` (${s.branch})` : ""}</SelectItem>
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
