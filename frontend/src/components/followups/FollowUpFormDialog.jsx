import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter, DialogDescription } from "@/components/ui/dialog";
import DatePicker from "@/components/DatePicker";
import { toast } from "sonner";
import { Search, Phone } from "lucide-react";
import { FU_STATUSES, FU_STATUS_META, FU_TYPES, EMPTY_FU } from "./fuMeta";
import PhoneInput from "@/components/PhoneInput";
import { PropertyPicker } from "@/components/properties/PropertyPicker";

const EMPTY_SV = { visit_date: "", visit_time: "", field_executive_id: "", property_ids: [], meeting_location: "", notes: "", status: "scheduled" };

export function FollowUpFormDialog({ open, onClose, followUp, meta, lead, onSaved }) {
  const [form, setForm] = useState(EMPTY_FU);
  const [leadQ, setLeadQ] = useState("");
  const [leads, setLeads] = useState([]);
  const [pickedLead, setPickedLead] = useState(null);
  const [busy, setBusy] = useState(false);
  const [opts, setOpts] = useState(null);
  const [sv, setSv] = useState(EMPTY_SV);
  const [svProps, setSvProps] = useState([]);
  const [existingVisit, setExistingVisit] = useState(null);
  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }));
  useEffect(() => { if (open && !opts) api.get("/followup-options").then((r) => setOpts(r.data)).catch(() => {}); }, [open, opts]);
  useEffect(() => {
    if (!open || form.stage !== "site_visit" || !form.lead_id || followUp) { setExistingVisit(null); return; }
    api.get("/site-visits", { params: { lead_id: form.lead_id, status: "scheduled" } }).then((r) => setExistingVisit((r.data || [])[0] || null)).catch(() => setExistingVisit(null));
  }, [open, form.stage, form.lead_id, followUp]);

  useEffect(() => {
    if (!open) return;
    if (followUp) {
      setForm({ ...EMPTY_FU, ...followUp });
      setPickedLead({ id: followUp.lead_id, name: followUp.lead_name, lead_code: followUp.lead_code, phone: followUp.phone });
    } else {
      const l = lead || null;
      setPickedLead(l);
      setForm({ ...EMPTY_FU, lead_id: l?.id || "", phone: l?.phone || "", stage: l?.stage && l.stage !== "new" ? l.stage : "follow_up",
        assigned_to: l?.assigned_to || meta.me.id, assigned_to_name: l?.assigned_to_name || meta.me.name, follow_up_date: meta.today_ist });
    }
    setLeadQ(""); setLeads([]); setSv(EMPTY_SV); setSvProps([]);
  }, [open, followUp, lead, meta]);

  useEffect(() => {
    if (!open || followUp || lead || leadQ.trim().length < 2) { setLeads([]); return; }
    const h = setTimeout(() => api.get("/leads", { params: { search: leadQ.trim() } }).then((r) => setLeads((Array.isArray(r.data) ? r.data : r.data.items || []).slice(0, 8))).catch(() => setLeads([])), 250);
    return () => clearTimeout(h);
  }, [leadQ, open, followUp, lead]);

  const pickLead = (l) => {
    setPickedLead(l); setLeads([]); setLeadQ("");
    setForm((f) => ({ ...f, lead_id: l.id, phone: l.phone || "", stage: l.stage && l.stage !== "new" ? l.stage : f.stage,
      assigned_to: l.assigned_to || f.assigned_to, assigned_to_name: l.assigned_to_name || f.assigned_to_name }));
  };

  const save = async () => {
    if (!form.lead_id) { toast.error("Select a customer / lead"); return; }
    if (!form.follow_up_date) { toast.error("Follow-up date is required"); return; }
    const needVisit = form.stage === "site_visit" && !followUp && !existingVisit;
    if (needVisit && (!sv.visit_date || svProps.length === 0)) { toast.error("Site visit date and at least one property are required"); return; }
    setBusy(true);
    try {
      const staff = meta.staff.find((s) => s.id === form.assigned_to);
      const payload = { ...form, assigned_to_name: staff?.name || form.assigned_to_name, site_visit: needVisit ? { ...sv, property_ids: svProps.map((p) => p.id) } : null, site_visit_id: existingVisit?.id || form.site_visit_id || "" };
      const r = followUp ? await api.put(`/follow-ups/${followUp.id}`, payload) : await api.post("/follow-ups", payload);
      toast.success(followUp ? "Follow-up updated" : "Follow-up added");
      onSaved?.(r.data); onClose();
    } catch (e) { toast.error(e.response?.data?.detail || "Save failed"); }
    finally { setBusy(false); }
  };

  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-2xl max-h-[92vh] overflow-y-auto" data-testid="fu-form-dialog">
        <DialogHeader>
          <DialogTitle className="font-display text-2xl">{followUp ? "Edit follow-up" : "New follow-up"}</DialogTitle>
          <DialogDescription>The selected Lead Stage updates the lead and is recorded in history (previous → new, by whom, when). Ownership is never changed here. Times are IST.</DialogDescription>
        </DialogHeader>
        <div className="grid gap-4 md:grid-cols-2">
          <div className="md:col-span-2 relative">
            <Label className="text-xs">Customer / Lead *</Label>
            {pickedLead ? (
              <div className="flex items-center justify-between rounded-md border border-border bg-muted/40 px-3 py-2 text-sm" data-testid="fu-lead-picked">
                <div><span className="font-medium">{pickedLead.name}</span> <span className="text-muted-foreground text-xs">{pickedLead.lead_code || ""}</span></div>
                {!followUp && !lead && <button type="button" className="text-xs text-brand" onClick={() => { setPickedLead(null); set("lead_id", ""); }} data-testid="fu-lead-change">Change</button>}
              </div>
            ) : (
              <>
                <div className="relative"><Search size={13} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-muted-foreground" /><Input value={leadQ} onChange={(e) => setLeadQ(e.target.value)} placeholder="Search by name, phone or lead code…" className="pl-8" data-testid="fu-lead-search" autoFocus /></div>
                {leads.length > 0 && (
                  <div className="absolute z-20 mt-1 w-full rounded-md border border-border bg-popover shadow-lg max-h-52 overflow-y-auto">
                    {leads.map((l) => <button key={l.id} type="button" onClick={() => pickLead(l)} className="w-full text-left px-3 py-2 text-sm hover:bg-muted flex justify-between" data-testid={`fu-lead-option-${l.id}`}><span>{l.name} <span className="text-muted-foreground text-xs">{l.lead_code}</span></span><span className="text-xs text-muted-foreground">{l.phone} · {l.stage?.replace(/_/g, " ")}</span></button>)}
                  </div>
                )}
              </>
            )}
          </div>
          <div><Label className="text-xs">Phone number</Label><div className="relative"><Phone size={13} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-muted-foreground" /><PhoneInput required={false} value={form.phone} onChange={(v) => set("phone", v)} className="pl-8" data-testid="fu-phone" /></div></div>
          <div><Label className="text-xs">Lead Stage {pickedLead?.stage && <span className="text-muted-foreground">(current: {(opts?.stages || meta.stages).find((s) => s.value === pickedLead.stage)?.label || pickedLead.stage})</span>}</Label>
            <Select value={form.stage} onValueChange={(v) => set("stage", v)}><SelectTrigger data-testid="fu-stage"><SelectValue /></SelectTrigger>
              <SelectContent>{(opts?.stages || meta.stages).map((s) => <SelectItem key={s.value} value={s.value} data-testid={`fu-stage-${s.value}`}>{s.label}</SelectItem>)}</SelectContent></Select>
          </div>
          <div><Label className="text-xs">Contact method</Label>
            <Select value={form.contact_method || ""} onValueChange={(v) => set("contact_method", v)}><SelectTrigger data-testid="fu-contact-method"><SelectValue placeholder="How was the customer contacted?" /></SelectTrigger>
              <SelectContent>{(opts?.contact_methods || ["Normal Call", "WhatsApp Call", "WhatsApp Message", "Meeting"]).map((m) => <SelectItem key={m} value={m}>{m}</SelectItem>)}</SelectContent></Select>
          </div>
          <div><Label className="text-xs">Call / contact outcome</Label>
            <Select value={form.outcome || ""} onValueChange={(v) => set("outcome", v)}><SelectTrigger data-testid="fu-outcome"><SelectValue placeholder="Outcome" /></SelectTrigger>
              <SelectContent>{(opts?.outcomes || []).map((o) => <SelectItem key={o.value} value={o.value}>{o.label}{opts?.qualifying?.includes(o.value) ? " ✓" : ""}</SelectItem>)}</SelectContent></Select>
            <p className="text-[11px] text-muted-foreground mt-1">✓ = qualifying contact (resets the auto-transfer timer). A stage change or future appointment alone does not.</p>
          </div>
          <div><Label className="text-xs">Contact date &amp; time</Label><Input type="datetime-local" value={form.contact_at || ""} onChange={(e) => set("contact_at", e.target.value)} data-testid="fu-contact-at" /></div>
          <div><Label className="text-xs">Assign person</Label>
            <Select value={form.assigned_to} onValueChange={(v) => set("assigned_to", v)} disabled={!meta.can_manage}><SelectTrigger data-testid="fu-assignee"><SelectValue placeholder="Staff member" /></SelectTrigger>
              <SelectContent>{meta.staff.map((s) => <SelectItem key={s.id} value={s.id}>{s.name} <span className="text-xs text-muted-foreground">· {s.role.replace(/_/g, " ")}</span></SelectItem>)}</SelectContent></Select>
            {!meta.can_manage && <p className="text-[11px] text-muted-foreground mt-1">Only admins can assign to others.</p>}
          </div>
          <div><Label className="text-xs">Priority</Label>
            <Select value={form.priority} onValueChange={(v) => set("priority", v)}><SelectTrigger data-testid="fu-priority"><SelectValue /></SelectTrigger>
              <SelectContent>{["High", "Medium", "Low"].map((p) => <SelectItem key={p} value={p}>{p}</SelectItem>)}</SelectContent></Select>
          </div>
          <div><Label className="text-xs">Follow-up date *</Label><DatePicker value={form.follow_up_date} onChange={(v) => set("follow_up_date", v)} testid="fu-date" /></div>
          <div><Label className="text-xs">Follow-up time</Label><Input type="time" value={form.follow_up_time} onChange={(e) => set("follow_up_time", e.target.value)} data-testid="fu-time" /></div>
          <div><Label className="text-xs">Type</Label>
            <Select value={form.type} onValueChange={(v) => set("type", v)}><SelectTrigger data-testid="fu-type"><SelectValue /></SelectTrigger>
              <SelectContent>{FU_TYPES.map((t) => <SelectItem key={t} value={t}>{t}</SelectItem>)}</SelectContent></Select>
          </div>
          <div><Label className="text-xs">Status</Label>
            <Select value={form.status} onValueChange={(v) => set("status", v)}><SelectTrigger data-testid="fu-status"><SelectValue /></SelectTrigger>
              <SelectContent>{FU_STATUSES.map((s) => <SelectItem key={s} value={s}>{FU_STATUS_META[s].label}</SelectItem>)}</SelectContent></Select>
          </div>
          <div className="md:col-span-2"><Label className="text-xs">Conversation details</Label><Textarea rows={3} value={form.conversation} onChange={(e) => set("conversation", e.target.value)} placeholder="What was discussed with the customer…" data-testid="fu-conversation" /></div>
          <div className="md:col-span-2"><Label className="text-xs">Next action</Label><Input value={form.next_action} onChange={(e) => set("next_action", e.target.value)} placeholder="e.g. Share brochure, schedule site visit" data-testid="fu-next-action" /></div>
          <div><Label className="text-xs">Next follow-up date</Label><DatePicker value={form.next_follow_up_date} onChange={(v) => set("next_follow_up_date", v)} testid="fu-next-date" /></div>
          <div><Label className="text-xs">Next follow-up time</Label><Input type="time" value={form.next_follow_up_time} onChange={(e) => set("next_follow_up_time", e.target.value)} data-testid="fu-next-time" /></div>
          {form.stage === "site_visit" && !followUp && (
            <div className="md:col-span-2 rounded-xl border border-violet-200 bg-violet-50/40 p-3 space-y-3" data-testid="fu-site-visit-section">
              <div className="text-[10px] uppercase tracking-[0.24em] text-violet-700">Site visit · required</div>
              {existingVisit ? (
                <div className="text-sm" data-testid="fu-existing-visit">A visit is already scheduled on <b>{existingVisit.visit_date} {existingVisit.visit_time}</b> ({(existingVisit.properties || []).map((p) => p.title).join(", ") || existingVisit.property_address}). This follow-up will link to it — edit the visit from the Site Visits page.</div>
              ) : (
                <>
                  <div className="grid gap-3 md:grid-cols-2">
                    <div><Label className="text-xs">Visit date *</Label><DatePicker value={sv.visit_date} onChange={(v) => setSv({ ...sv, visit_date: v })} testid="sv-date" /></div>
                    <div><Label className="text-xs">Visit time</Label><Input type="time" value={sv.visit_time} onChange={(e) => setSv({ ...sv, visit_time: e.target.value })} data-testid="sv-time" /></div>
                    <div><Label className="text-xs">Assigned field executive</Label>
                      <Select value={sv.field_executive_id} onValueChange={(v) => setSv({ ...sv, field_executive_id: v })}><SelectTrigger data-testid="sv-fe"><SelectValue placeholder="Select executive" /></SelectTrigger>
                        <SelectContent>{(opts?.field_executives || []).map((f) => <SelectItem key={f.id} value={f.id}>{f.name} <span className="text-xs text-muted-foreground">· {f.role.replace(/_/g, " ")}</span></SelectItem>)}</SelectContent></Select></div>
                    <div><Label className="text-xs">Visit status</Label>
                      <Select value={sv.status} onValueChange={(v) => setSv({ ...sv, status: v })}><SelectTrigger data-testid="sv-status"><SelectValue /></SelectTrigger>
                        <SelectContent>{(opts?.sv_statuses || ["scheduled"]).map((st) => <SelectItem key={st} value={st}>{st.replace("_", "-")}</SelectItem>)}</SelectContent></Select></div>
                    <div className="md:col-span-2"><Label className="text-xs">Meeting / pickup location</Label><Input value={sv.meeting_location} onChange={(e) => setSv({ ...sv, meeting_location: e.target.value })} placeholder="e.g. Virar station west gate" data-testid="sv-location" /></div>
                  </div>
                  <div><Label className="text-xs">Properties to be shown *</Label><PropertyPicker value={svProps} onChange={setSvProps} canCreate={!!opts?.can_create_property} /></div>
                  <div><Label className="text-xs">Visit notes</Label><Textarea rows={2} value={sv.notes} onChange={(e) => setSv({ ...sv, notes: e.target.value })} data-testid="sv-notes" /></div>
                </>
              )}
            </div>
          )}
        </div>
        <DialogFooter className="gap-2">
          <Button variant="outline" onClick={onClose} data-testid="fu-cancel">Cancel</Button>
          <Button onClick={save} disabled={busy} className="bg-brand hover:bg-brand-600 text-white" data-testid="fu-submit">{busy ? "Saving…" : followUp ? "Save changes" : "Add follow-up"}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
