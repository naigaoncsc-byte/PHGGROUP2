import { useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { PropertyPicker } from "@/components/properties/PropertyPicker";
import { Building2, CalendarClock, MapPin, Pencil, MessageSquareText, BadgeCheck } from "lucide-react";

const money = (v) => (v == null ? "" : `₹${Number(v).toLocaleString("en-IN")}`);
const STATUS_CLS = { completed: "bg-emerald-100 text-emerald-800 border-emerald-200", cancelled: "bg-red-100 text-red-700 border-red-200", no_show: "bg-amber-100 text-amber-800 border-amber-200", scheduled: "bg-brand-50 text-brand border-brand/30" };

/** Site-visit card with properties shown, update (same record), per-property feedback and "customer booked" action. */
export function SiteVisitCard({ v, leadStage, onChanged, compact = false, children }) {
  const [edit, setEdit] = useState(false);
  const [fb, setFb] = useState(null);
  const [form, setForm] = useState({});
  const [props, setProps] = useState([]);
  const status = v.status || "scheduled";
  const properties = v.properties || (v.property_address ? [{ property_id: "legacy", title: v.property_address }] : []);
  const openEdit = () => { setForm({ visit_date: v.visit_date, visit_time: v.visit_time || "", status, meeting_location: v.meeting_location || "", notes: v.notes || "", field_executive_id: v.field_executive_id || "" }); setProps(properties.filter((p) => p.property_id !== "legacy").map((p) => ({ id: p.property_id, title: p.title, unit: p.unit }))); setEdit(true); };
  const save = async () => {
    try { await api.put(`/site-visits/${v.id}`, { ...form, property_ids: props.length ? props.map((p) => p.id) : undefined }); toast.success("Site visit updated"); setEdit(false); onChanged?.(); }
    catch (e) { toast.error(formatApiError(e.response?.data?.detail)); }
  };
  const quick = async (st) => { try { await api.put(`/site-visits/${v.id}`, { status: st }); toast.success(`Marked ${st.replace("_", "-")}`); onChanged?.(); } catch (e) { toast.error(formatApiError(e.response?.data?.detail)); } };
  const sendFb = async () => {
    try { await api.post(`/site-visits/${v.id}/feedback`, fb); toast.success("Feedback saved"); setFb(null); onChanged?.(); } catch (e) { toast.error(formatApiError(e.response?.data?.detail)); }
  };
  const book = async (p) => {
    if (!window.confirm(`Customer booked "${p.title}"? The lead will move to Booked.`)) return;
    try { await api.post(`/site-visits/${v.id}/book`, { property_id: p.property_id }); toast.success("Lead moved to Booked"); onChanged?.(); } catch (e) { toast.error(formatApiError(e.response?.data?.detail)); }
  };
  const canBook = !["booking", "sale_agreement", "loan_documentation", "loan_sanction", "loan_disbursement", "key_handover"].includes(leadStage || "");
  return (
    <div className={`rounded-xl border border-border bg-card p-4 ${status === "completed" ? "opacity-90" : ""}`} data-testid={`sv-card-${v.id}`}>
      <div className="flex justify-between items-start gap-2">
        <div className="min-w-0">
          <div className="text-[11px] text-muted-foreground flex items-center gap-2"><CalendarClock size={10} />{v.visit_date} {v.visit_time || ""}{v.field_executive_name ? ` · ${v.field_executive_name}` : ""}{v.meeting_location ? <span className="inline-flex items-center gap-0.5"><MapPin size={10} />{v.meeting_location}</span> : null}</div>
          <div className="mt-2 space-y-1">
            {properties.map((p) => {
              const f = (v.feedback || []).find((x) => x.property_id === p.property_id);
              return (
                <div key={p.property_id} className="flex items-center gap-2 text-sm" data-testid={`sv-prop-${v.id}-${p.property_id}`}>
                  {p.thumbnail ? <img src={p.thumbnail} alt="" className="h-8 w-11 rounded object-cover" /> : <div className="h-8 w-11 rounded bg-muted grid place-items-center"><Building2 size={13} className="text-muted-foreground" /></div>}
                  <div className="min-w-0 flex-1"><div className="truncate font-medium">{p.title}{p.unit ? ` · ${p.unit}` : ""}{v.booked_property_id === p.property_id && <span className="ml-1 text-[10px] text-emerald-700 uppercase">booked</span>}</div><div className="text-[11px] text-muted-foreground truncate">{[p.config, p.location, money(p.price)].filter(Boolean).join(" · ")}{f ? ` · Feedback: ${f.customer_feedback || f.remarks}${f.rating ? ` (${f.rating}/5)` : ""}` : ""}</div></div>
                  {!compact && p.property_id !== "legacy" && <>
                    <Button variant="ghost" size="icon" className="h-7 w-7" title="Remarks / customer feedback" onClick={() => setFb({ property_id: p.property_id, title: p.title, remarks: f?.remarks || "", customer_feedback: f?.customer_feedback || "", rating: f?.rating || null })} data-testid={`sv-fb-${v.id}-${p.property_id}`}><MessageSquareText size={13} /></Button>
                    {canBook && <Button variant="ghost" size="icon" className="h-7 w-7 text-emerald-700" title="Customer booked this property" onClick={() => book(p)} data-testid={`sv-book-${v.id}-${p.property_id}`}><BadgeCheck size={14} /></Button>}
                  </>}
                </div>
              );
            })}
          </div>
          {v.notes && <p className="text-xs mt-2 text-muted-foreground">{v.notes}</p>}
        </div>
        <span className={`text-[10px] uppercase tracking-widest px-2 py-0.5 rounded border shrink-0 ${STATUS_CLS[status] || STATUS_CLS.scheduled}`} data-testid={`sv-status-${v.id}`}>{status.replace("_", "-")}</span>
      </div>
      {!compact && (
        <div className="flex flex-wrap items-center justify-between gap-2 mt-3">
          <div className="flex gap-1">
            {status === "scheduled" && <><Button variant="outline" size="sm" className="h-7 text-xs" onClick={() => quick("completed")} data-testid={`sv-complete-${v.id}`}>Completed</Button><Button variant="outline" size="sm" className="h-7 text-xs" onClick={() => quick("no_show")} data-testid={`sv-noshow-${v.id}`}>No-show</Button><Button variant="outline" size="sm" className="h-7 text-xs" onClick={() => quick("cancelled")} data-testid={`sv-cancel-${v.id}`}>Cancel</Button></>}
            <Button variant="ghost" size="sm" className="h-7 text-xs" onClick={openEdit} data-testid={`sv-edit-${v.id}`}><Pencil size={12} className="mr-1" />Reschedule / edit</Button>
          </div>
          <div className="flex items-center gap-1">{v.google_maps_url && <a href={v.google_maps_url} target="_blank" rel="noreferrer" className="text-xs text-brand hover:underline inline-flex items-center gap-1" data-testid={`sv-maps-${v.id}`}><MapPin size={11} />Maps</a>}{children}</div>
        </div>
      )}
      <Dialog open={edit} onOpenChange={(o) => !o && setEdit(false)}>
        <DialogContent className="max-w-xl" data-testid="sv-edit-dialog">
          <DialogHeader><DialogTitle className="font-display text-2xl">Update site visit</DialogTitle><DialogDescription>Edits this visit in place (no duplicate). Every change is recorded in the lead history.</DialogDescription></DialogHeader>
          <div className="grid grid-cols-2 gap-2">
            <Input type="date" value={form.visit_date || ""} onChange={(e) => setForm({ ...form, visit_date: e.target.value })} data-testid="sv-edit-date" />
            <Input type="time" value={form.visit_time || ""} onChange={(e) => setForm({ ...form, visit_time: e.target.value })} data-testid="sv-edit-time" />
            <select value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })} className="h-9 rounded-md border border-border bg-background px-2 text-sm" data-testid="sv-edit-status">{["scheduled", "completed", "cancelled", "no_show"].map((s) => <option key={s} value={s}>{s.replace("_", "-")}</option>)}</select>
            <Input placeholder="Meeting / pickup location" value={form.meeting_location || ""} onChange={(e) => setForm({ ...form, meeting_location: e.target.value })} data-testid="sv-edit-location" />
          </div>
          <PropertyPicker value={props} onChange={setProps} />
          <Textarea rows={2} placeholder="Visit notes" value={form.notes || ""} onChange={(e) => setForm({ ...form, notes: e.target.value })} data-testid="sv-edit-notes" />
          <Button onClick={save} data-testid="sv-edit-save">Save changes</Button>
        </DialogContent>
      </Dialog>
      <Dialog open={!!fb} onOpenChange={(o) => !o && setFb(null)}>
        <DialogContent data-testid="sv-fb-dialog">
          <DialogHeader><DialogTitle className="font-display text-2xl">Feedback · {fb?.title}</DialogTitle><DialogDescription>Executive remarks and what the customer said about this property.</DialogDescription></DialogHeader>
          <Textarea rows={2} placeholder="Executive remarks" value={fb?.remarks || ""} onChange={(e) => setFb({ ...fb, remarks: e.target.value })} data-testid="sv-fb-remarks" />
          <Textarea rows={2} placeholder="Customer feedback" value={fb?.customer_feedback || ""} onChange={(e) => setFb({ ...fb, customer_feedback: e.target.value })} data-testid="sv-fb-customer" />
          <select value={fb?.rating || ""} onChange={(e) => setFb({ ...fb, rating: e.target.value ? Number(e.target.value) : null })} className="h-9 rounded-md border border-border bg-background px-2 text-sm" data-testid="sv-fb-rating"><option value="">Rating (optional)</option>{[1, 2, 3, 4, 5].map((r) => <option key={r} value={r}>{r} / 5</option>)}</select>
          <Button onClick={sendFb} data-testid="sv-fb-save">Save feedback</Button>
        </DialogContent>
      </Dialog>
    </div>
  );
}
