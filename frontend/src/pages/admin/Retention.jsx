import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { toast } from "sonner";
import { useAuth } from "@/context/AuthContext";
import { PropertyPhotoField } from "@/components/retention/PropertyPhotoField";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Switch } from "@/components/ui/switch";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { MessageCircle, Users, CalendarClock, FileText, PartyPopper, Gift, Settings2, Plus, Upload, Send, Eye, Pencil, XCircle, Clock, CheckCircle2, RefreshCw, Mail, Image as ImageIcon } from "lucide-react";

const TABS = [["dashboard", "Dashboard", CalendarClock], ["customers", "Customers", Users], ["messages", "Messages", MessageCircle], ["templates", "Templates", FileText], ["festivals", "Festivals", PartyPopper], ["referrals", "Referrals", Gift], ["settings", "Settings", Settings2]];
const STATUS = { scheduled: "bg-sky-100 text-sky-800", needs_review: "bg-amber-100 text-amber-800", pending_manual: "bg-orange-100 text-orange-800", sent_manual: "bg-emerald-100 text-emerald-800", sent_api: "bg-emerald-100 text-emerald-800", delivered: "bg-emerald-200 text-emerald-900", read: "bg-emerald-200 text-emerald-900", failed: "bg-red-100 text-red-800", cancelled: "bg-muted text-muted-foreground", expired: "bg-muted text-muted-foreground", skipped_consent: "bg-muted text-muted-foreground" };
const Pill = ({ s }) => <span className={`text-[10px] uppercase tracking-widest px-2 py-0.5 rounded ${STATUS[s] || "bg-muted"}`} data-testid={`ret-status-${s}`}>{(s || "").replace(/_/g, " ")}</span>;
const err = (e) => { const d = e.response?.data?.detail; toast.error(typeof d === "string" ? d : d?.message || "Request failed"); };
const EMPTY_C = { name: "", whatsapp_mobile: "", email: "", email_enabled: true, property_name: "", property_image_url: "", flat_number: "", assigned_staff_id: "", booking_date: "", registration_date: "", possession_date: "", date_of_birth: "", marriage_anniversary: "", preferred_language: "hindi", preferred_festivals: [], consent: "not_asked", do_not_contact: false, branch: "", feedback: "", feedback_rating: null, referral_status: "not_asked", next_contact_date: "", notes: "" };

export default function Retention() {
  const { user } = useAuth();
  const [tab, setTab] = useState("dashboard");
  const manage = ["super_admin", "admin"].includes(user?.role);
  return (
    <div className="space-y-5" data-testid="retention-page">
      <div><div className="text-[10px] uppercase tracking-[0.28em] text-brand inline-flex items-center gap-1"><MessageCircle size={11} />After-sales</div><h1 className="font-display text-4xl leading-tight">WhatsApp Client Retention & Automation</h1><p className="text-sm text-muted-foreground">Consent-based lifecycle messages, festival greetings, feedback and referrals — manual Click-to-Chat today, official WhatsApp Business API when connected.</p></div>
      <div className="flex gap-1 border-b border-border overflow-x-auto">{TABS.map(([k, l, I]) => <button key={k} type="button" onClick={() => setTab(k)} className={`px-3 py-2 text-sm border-b-2 -mb-px whitespace-nowrap inline-flex items-center gap-1 ${tab === k ? "border-brand text-brand" : "border-transparent text-muted-foreground"}`} data-testid={`ret-tab-${k}`}><I size={13} />{l}</button>)}</div>
      {tab === "dashboard" && <Dashboard />}{tab === "customers" && <Customers manage={manage} />}{tab === "messages" && <Messages manage={manage} />}{tab === "templates" && <Templates manage={manage} />}{tab === "festivals" && <Festivals manage={manage} />}{tab === "referrals" && <Referrals />}{tab === "settings" && <SettingsTab manage={manage} />}
    </div>
  );
}

function Dashboard() {
  const [d, setD] = useState(null);
  const [f, setF] = useState({ date_from: "", date_to: "", property_name: "", branch: "", event: "" });
  const load = () => api.get("/retention/dashboard", { params: Object.fromEntries(Object.entries(f).filter(([, v]) => v)) }).then((r) => setD(r.data)).catch(err);
  useEffect(() => { load(); }, [f]); // eslint-disable-line react-hooks/exhaustive-deps
  const preset = (days) => { const t = new Date(); const a = t.toISOString().slice(0, 10); const b = new Date(t.getTime() + days * 86400000).toISOString().slice(0, 10); setF({ ...f, date_from: days < 0 ? b : a, date_to: days < 0 ? a : b }); };
  if (!d) return <div className="text-sm text-muted-foreground">Loading…</div>;
  const C = d.cards;
  const cards = [["Total customers", C.total_customers, `${C.consented} with consent`], ["Today's messages", C.today_scheduled], ["Tomorrow's messages", C.tomorrow_scheduled], ["Upcoming birthdays", C.upcoming_birthdays], ["Upcoming anniversaries", C.upcoming_anniversaries], ["Upcoming possessions", C.upcoming_possessions], ["Pending", C.pending], ["Sent", C.sent], ["Delivered (API)", C.delivered], ["Failed", C.failed], ["Feedback pending", C.feedback_pending], ["Referrals received", C.referrals_received], ["Referral conversions", C.referral_conversions]];
  return (
    <div className="space-y-4" data-testid="ret-dashboard">
      <div className="flex flex-wrap gap-2 items-end text-xs">
        {[["Today", 0], ["Tomorrow", 1], ["This week", 7], ["This month", 30]].map(([l, n]) => <Button key={l} size="sm" variant="outline" onClick={() => preset(n)} data-testid={`ret-filter-${l.toLowerCase().replace(" ", "-")}`}>{l}</Button>)}
        <Input type="date" className="w-36" value={f.date_from} onChange={(e) => setF({ ...f, date_from: e.target.value })} data-testid="ret-filter-from" /><Input type="date" className="w-36" value={f.date_to} onChange={(e) => setF({ ...f, date_to: e.target.value })} data-testid="ret-filter-to" />
        <Input placeholder="Property" className="w-36" value={f.property_name} onChange={(e) => setF({ ...f, property_name: e.target.value })} data-testid="ret-filter-property" /><Input placeholder="Branch" className="w-32" value={f.branch} onChange={(e) => setF({ ...f, branch: e.target.value })} data-testid="ret-filter-branch" />
        <select className="h-9 rounded-md border border-border bg-background px-2 text-sm" value={f.event} onChange={(e) => setF({ ...f, event: e.target.value })} data-testid="ret-filter-event"><option value="">All categories</option>{Object.entries(d.events).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <span className="text-muted-foreground">Range {d.range.from} → {d.range.to} (IST)</span>
      </div>
      <div className="grid gap-3 grid-cols-2 md:grid-cols-4 xl:grid-cols-7">{cards.map(([l, v, s]) => <div key={l} className="rounded-xl border border-border bg-card p-3" data-testid={`ret-card-${l.toLowerCase().replace(/[^a-z]+/g, "-")}`}><div className="text-[10px] uppercase tracking-[0.18em] text-muted-foreground">{l}</div><div className="font-display text-2xl">{v}</div>{s && <div className="text-[11px] text-muted-foreground">{s}</div>}</div>)}</div>
      <div className="grid gap-3 md:grid-cols-2">{[["Today", d.today], ["Tomorrow", d.tomorrow]].map(([l, list]) => <div key={l} className="rounded-xl border border-border bg-card p-3 text-sm"><div className="text-[10px] uppercase tracking-[0.2em] text-brand mb-2">{l}'s contacts</div>{list.length === 0 && <div className="text-xs text-muted-foreground">Nothing scheduled.</div>}{list.map((m) => <div key={m.id} className="py-1 border-t border-border flex justify-between gap-2"><span>{m.customer_name} · {m.event_label}</span><Pill s={m.status} /></div>)}</div>)}</div>
    </div>
  );
}

function CustomerDialog({ open, item, onClose, onSaved, staff, festivals, manage }) {
  const [f, setF] = useState(item || EMPTY_C);
  useEffect(() => { setF(item || EMPTY_C); }, [item, open]);
  const set = (k, v) => setF({ ...f, [k]: v });
  const save = async () => { try { const { data } = f.id ? await api.put(`/retention/customers/${f.id}`, f) : await api.post("/retention/customers", f); toast.success(f.id ? "Customer updated" : `Customer added · ${data.scheduled ?? 0} messages scheduled`); onSaved(); } catch (e) { err(e); } };
  const D = ([k, l]) => <div key={k}><Label className="text-xs">{l}</Label><Input type="date" value={f[k] || ""} onChange={(e) => set(k, e.target.value)} data-testid={`ret-c-${k}`} /></div>;
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}><DialogContent className="max-w-3xl max-h-[92vh] overflow-y-auto" data-testid="ret-customer-dialog">
      <DialogHeader><DialogTitle className="font-display text-2xl">{f.id ? "Edit customer" : "Add customer"}</DialogTitle></DialogHeader>
      <div className="grid sm:grid-cols-3 gap-3">
        <div><Label className="text-xs">Customer name *</Label><Input value={f.name} onChange={(e) => set("name", e.target.value)} data-testid="ret-c-name" /></div>
        <div><Label className="text-xs">WhatsApp mobile *</Label><Input value={f.whatsapp_mobile} onChange={(e) => set("whatsapp_mobile", e.target.value)} data-testid="ret-c-mobile" /></div>
        <div><Label className="text-xs">Email</Label><Input type="email" value={f.email || ""} onChange={(e) => set("email", e.target.value)} placeholder="customer@example.com" data-testid="ret-c-email" /><label className="mt-1 inline-flex items-center gap-1.5 text-[11px] text-muted-foreground"><input type="checkbox" checked={f.email_enabled !== false} onChange={(e) => set("email_enabled", e.target.checked)} data-testid="ret-c-email-enabled" />Also email every WhatsApp message automatically</label></div>
        <div><Label className="text-xs">Assigned staff</Label><select className="mt-1 h-9 w-full rounded-md border border-border bg-background px-2 text-sm" value={f.assigned_staff_id || ""} onChange={(e) => set("assigned_staff_id", e.target.value)} data-testid="ret-c-staff"><option value="">—</option>{staff.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></div>
        <div><Label className="text-xs">Property name</Label><Input value={f.property_name || ""} onChange={(e) => set("property_name", e.target.value)} data-testid="ret-c-property" /></div>
        <div><Label className="text-xs">Flat number</Label><Input value={f.flat_number || ""} onChange={(e) => set("flat_number", e.target.value)} data-testid="ret-c-flat" /></div>
        <div><Label className="text-xs">Branch</Label><Input value={f.branch || ""} onChange={(e) => set("branch", e.target.value)} data-testid="ret-c-branch" /></div>
        {manage && <PropertyPhotoField value={f.property_image_url || ""} onChange={(v) => set("property_image_url", v)} customerId={f.id} propertyName={f.property_name} />}
        {[["booking_date", "Booking date"], ["registration_date", "Registration date"], ["possession_date", "Possession date"], ["date_of_birth", "Date of birth"], ["marriage_anniversary", "Marriage anniversary (voluntary)"], ["next_contact_date", "Next contact date"]].map(D)}
        <div><Label className="text-xs">Preferred language</Label><select className="mt-1 h-9 w-full rounded-md border border-border bg-background px-2 text-sm" value={f.preferred_language} onChange={(e) => set("preferred_language", e.target.value)} data-testid="ret-c-lang"><option value="hindi">Hindi</option><option value="marathi">Marathi</option><option value="english">English</option></select></div>
        <div><Label className="text-xs">WhatsApp consent</Label><select className="mt-1 h-9 w-full rounded-md border border-border bg-background px-2 text-sm" value={f.consent} onChange={(e) => set("consent", e.target.value)} data-testid="ret-c-consent"><option value="not_asked">Not asked</option><option value="granted">Granted</option><option value="opted_out">Opted out</option></select></div>
        <label className="inline-flex items-center gap-2 text-sm mt-5"><input type="checkbox" checked={!!f.do_not_contact} onChange={(e) => set("do_not_contact", e.target.checked)} data-testid="ret-c-dnc" />Do Not Contact</label>
        <div className="sm:col-span-3"><Label className="text-xs">Preferred festivals</Label><div className="flex flex-wrap gap-1 mt-1">{festivals.map((x) => <button type="button" key={x} onClick={() => set("preferred_festivals", f.preferred_festivals.includes(x) ? f.preferred_festivals.filter((y) => y !== x) : [...f.preferred_festivals, x])} className={`px-2 py-0.5 rounded-full border text-xs ${f.preferred_festivals.includes(x) ? "bg-brand text-white border-brand" : "border-border"}`} data-testid={`ret-c-fest-${x.replace(/\s/g, "-")}`}>{x}</button>)}</div></div>
        <div className="sm:col-span-2"><Label className="text-xs">Customer feedback</Label><Textarea rows={2} value={f.feedback || ""} onChange={(e) => set("feedback", e.target.value)} data-testid="ret-c-feedback" /></div>
        <div><Label className="text-xs">Feedback rating (1–5)</Label><Input type="number" min={1} max={5} value={f.feedback_rating ?? ""} onChange={(e) => set("feedback_rating", e.target.value ? Number(e.target.value) : null)} data-testid="ret-c-rating" /></div>
      </div>
      <DialogFooter><Button variant="outline" onClick={onClose}>Cancel</Button><Button className="bg-brand text-white" onClick={save} data-testid="ret-c-save">Save</Button></DialogFooter>
    </DialogContent></Dialog>
  );
}

function Customers({ manage }) {
  const [list, setList] = useState([]); const [q, setQ] = useState(""); const [edit, setEdit] = useState(null); const [staff, setStaff] = useState([]); const [fests, setFests] = useState([]); const [compose, setCompose] = useState(null);
  const load = () => api.get("/retention/customers", { params: q ? { q } : {} }).then((r) => setList(r.data.items)).catch(err);
  useEffect(() => { load(); }, [q]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { api.get("/staff/eligible-for-leads").then((r) => setStaff(r.data.items || r.data || [])).catch(() => {}); api.get("/retention/festivals").then((r) => setFests(r.data.items.map((x) => x.name))).catch(() => {}); }, []);
  const importLeads = async () => { try { const { data } = await api.post("/retention/customers/import-leads"); toast.success(`${data.created} customers imported from ${data.scanned} booked leads`); load(); } catch (e) { err(e); } };
  const importFile = async (file) => { if (!file) return; const fd = new FormData(); fd.append("file", file); try { const { data } = await api.post("/retention/customers/import-file", fd, { headers: { "Content-Type": "multipart/form-data" } }); toast.success(`${data.created} imported · ${data.skipped.length} skipped`); load(); } catch (e) { err(e); } };
  const referral = async (c) => { try { await api.post(`/retention/customers/${c.id}/request-referral`); toast.success("Referral request queued (Messages tab)"); } catch (e) { err(e); } };
  return (
    <div className="space-y-3" data-testid="ret-customers">
      <div className="flex flex-wrap gap-2 items-center"><Input placeholder="Search name / mobile / property" className="w-64" value={q} onChange={(e) => setQ(e.target.value)} data-testid="ret-search" /><div className="flex-1" />
        {manage && <><Button size="sm" variant="outline" onClick={importLeads} data-testid="ret-import-leads"><RefreshCw size={13} className="mr-1" />Import booked leads</Button><label className="inline-flex"><input type="file" accept=".csv,.xlsx,.xls" className="hidden" onChange={(e) => importFile(e.target.files?.[0])} data-testid="ret-import-file" /><Button size="sm" variant="outline" asChild><span><Upload size={13} className="mr-1" />Import Excel / CSV</span></Button></label></>}
        <Button size="sm" onClick={() => setEdit({ ...EMPTY_C })} data-testid="ret-add-customer"><Plus size={13} className="mr-1" />Add customer</Button></div>
      <div className="rounded-xl border border-border bg-card divide-y divide-border text-sm">
        {list.length === 0 && <div className="py-8 text-center text-muted-foreground text-xs">No customers yet. Import booked leads or add a customer.</div>}
        {list.map((c) => <div key={c.id} className="px-3 py-2 flex flex-wrap items-center gap-2" data-testid={`ret-cust-${c.id}`}>
          <div className="min-w-0 flex-1"><div className="font-medium">{c.name} <span className="text-xs text-muted-foreground">· {c.whatsapp_mobile}{c.email ? ` · ✉ ${c.email}${c.email_enabled === false ? " (email off)" : ""}` : ""} · {c.property_name}{c.flat_number ? ` / ${c.flat_number}` : ""}</span></div>
            <div className="text-xs text-muted-foreground">Consent: <b className={c.consent === "granted" ? "text-emerald-700" : c.consent === "opted_out" ? "text-red-700" : ""}>{c.consent.replace("_", " ")}</b>{c.do_not_contact ? " · DO NOT CONTACT" : ""} · possession {c.possession_date || "—"} · last contact {c.last_contact_date || "—"} · {c.assigned_staff_name || "unassigned"}{c.feedback_rating ? ` · ${c.feedback_rating}★` : ""}</div></div>
          <Button size="sm" variant="outline" disabled={!c.can_message} onClick={() => setCompose(c)} data-testid={`ret-send-${c.id}`}><Send size={13} className="mr-1" />Send WhatsApp</Button>
          <Button size="sm" variant="ghost" disabled={!c.can_message} onClick={() => referral(c)} title="Request referral" data-testid={`ret-referral-${c.id}`}><Gift size={13} /></Button>
          <Button size="sm" variant="ghost" onClick={() => setEdit(c)} data-testid={`ret-edit-${c.id}`}><Pencil size={13} /></Button>
        </div>)}
      </div>
      <CustomerDialog open={!!edit} item={edit} onClose={() => setEdit(null)} onSaved={() => { setEdit(null); load(); }} staff={staff} festivals={fests} manage={manage} />
      <ComposeDialog cust={compose} onClose={() => setCompose(null)} />
    </div>
  );
}

function ComposeDialog({ cust, onClose }) {
  const [body, setBody] = useState("Dear {{customer_name}} Ji,\n\nRegards,\n{{company_name}}"); const [date, setDate] = useState(""); const [time, setTime] = useState("10:00"); const [img, setImg] = useState(""); const [pdf, setPdf] = useState(""); const [res, setRes] = useState(null);
  useEffect(() => { setRes(null); }, [cust]);
  const upload = async (file, kind) => { if (!file) return; const fd = new FormData(); fd.append("file", file); try { const { data } = await api.post("/retention/assets", fd, { headers: { "Content-Type": "multipart/form-data" } }); (kind === "img" ? setImg : setPdf)(data.url); } catch (e) { err(e); } };
  const submit = async (schedule) => { try { const { data } = await api.post("/retention/messages", { customer_id: cust.id, body, date: schedule ? date : "", time, image_url: img, pdf_url: pdf }); setRes(data); toast.success(schedule ? `Scheduled for ${date}` : "Ready — open WhatsApp, then mark as sent"); } catch (e) { err(e); } };
  const markSent = async () => { try { await api.post(`/retention/messages/${res.id}/action`, { action: "mark_sent" }); toast.success("Marked as sent (manual)"); onClose(); } catch (e) { err(e); } };
  if (!cust) return null;
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}><DialogContent className="max-w-xl" data-testid="ret-compose">
      <DialogHeader><DialogTitle className="font-display text-2xl">Send WhatsApp · {cust.name}</DialogTitle></DialogHeader>
      <Textarea rows={6} value={body} onChange={(e) => setBody(e.target.value)} data-testid="ret-compose-body" />
      <div className="grid grid-cols-2 gap-2 text-xs"><div><Label className="text-xs">Schedule date</Label><Input type="date" value={date} onChange={(e) => setDate(e.target.value)} data-testid="ret-compose-date" /></div><div><Label className="text-xs">Time (IST)</Label><Input type="time" value={time} onChange={(e) => setTime(e.target.value)} data-testid="ret-compose-time" /></div>
        <label className="text-xs">Send image<input type="file" accept="image/*" className="block text-xs mt-1" onChange={(e) => upload(e.target.files?.[0], "img")} data-testid="ret-compose-image" />{img && <span className="text-emerald-700">attached</span>}</label>
        <label className="text-xs">Send PDF<input type="file" accept="application/pdf" className="block text-xs mt-1" onChange={(e) => upload(e.target.files?.[0], "pdf")} data-testid="ret-compose-pdf" />{pdf && <span className="text-emerald-700">attached</span>}</label></div>
      {res && <div className="rounded-md border border-border bg-muted/30 p-2 text-xs" data-testid="ret-compose-result"><div className="font-medium mb-1">Preview</div>{res.image_url && <div className="flex items-center gap-2 mb-1"><img src={res.image_url} alt="" className="h-14 w-20 rounded object-cover border border-border" data-testid="ret-compose-photo" /><span className="text-[11px] text-muted-foreground">{res.image_source === "property" ? "Property photo attached automatically (same as the email)." : "Your image."} <a href={res.image_url} target="_blank" rel="noreferrer" className="text-brand underline">Open</a> to share it in WhatsApp.</span></div>}<pre className="whitespace-pre-wrap">{res.body}</pre>{res.email_status && <div className={`text-[11px] mt-1 ${res.email_status === "sent" ? "text-emerald-700" : "text-red-700"}`} data-testid="ret-compose-email-status">✉ {res.email_status === "sent" ? `Email sent to ${res.email_to}` : `Email failed: ${res.email_error}`}</div>}{res.status === "pending_manual" && <div className="flex gap-2 mt-2"><Button size="sm" asChild className="bg-emerald-600 text-white"><a href={res.wa_link} target="_blank" rel="noreferrer" data-testid="ret-open-wa">Open WhatsApp</a></Button><Button size="sm" variant="outline" onClick={markSent} data-testid="ret-mark-sent"><CheckCircle2 size={13} className="mr-1" />Mark as sent</Button></div>}{res.status === "scheduled" && <div className="mt-1">Scheduled · {res.date} {res.time}</div>}</div>}
      <DialogFooter className="flex-wrap gap-2"><Button variant="outline" onClick={() => submit(true)} disabled={!date} data-testid="ret-compose-schedule"><Clock size={13} className="mr-1" />Schedule message</Button><Button className="bg-brand text-white" onClick={() => submit(false)} data-testid="ret-compose-now"><Send size={13} className="mr-1" />Send now</Button></DialogFooter>
    </DialogContent></Dialog>
  );
}

function Messages({ manage }) {
  const [items, setItems] = useState([]); const [status, setStatus] = useState("scheduled,needs_review,pending_manual"); const [edit, setEdit] = useState(null);
  const load = () => api.get("/retention/messages", { params: status ? { status } : {} }).then((r) => setItems(r.data.items)).catch(err);
  useEffect(() => { load(); }, [status]); // eslint-disable-line react-hooks/exhaustive-deps
  const act = async (m, action, extra = {}) => { try { await api.post(`/retention/messages/${m.id}/action`, { action, ...extra }); toast.success(action.replace("_", " ")); setEdit(null); load(); } catch (e) { err(e); } };
  return (
    <div className="space-y-3" data-testid="ret-messages">
      <select className="h-9 rounded-md border border-border bg-background px-2 text-sm" value={status} onChange={(e) => setStatus(e.target.value)} data-testid="ret-msg-filter"><option value="scheduled,needs_review,pending_manual">Open (scheduled / review / pending)</option><option value="needs_review">Needs admin review</option><option value="pending_manual">Pending manual send</option><option value="sent_manual,sent_api,delivered,read">Sent / delivered</option><option value="failed">Failed</option><option value="cancelled,expired,skipped_consent">Cancelled / expired</option><option value="">All</option></select>
      <div className="rounded-xl border border-border bg-card divide-y divide-border text-sm">
        {items.length === 0 && <div className="py-8 text-center text-xs text-muted-foreground">No messages in this view.</div>}
        {items.map((m) => <div key={m.id} className="px-3 py-2" data-testid={`ret-msg-${m.id}`}>
          <div className="flex flex-wrap items-center gap-2"><Pill s={m.status} />{m.image_url && <a href={m.image_url} target="_blank" rel="noreferrer" title={m.image_source === "property" ? "Property photo — same as the email. Open & share it in WhatsApp with the message." : "Attached image — open & share it in WhatsApp"} className="relative shrink-0" data-testid={`ret-msg-photo-${m.id}`}><img src={m.image_url} alt="" className="h-8 w-12 rounded object-cover border border-border" /><span className="absolute -bottom-1 -right-1 rounded-full bg-brand text-white p-0.5"><ImageIcon size={9} /></span></a>}<b>{m.customer_name}</b><span className="text-xs text-muted-foreground">{m.event_label} · {m.date} {m.time}{m.channel ? ` · ${m.channel}` : ""}{m.error ? ` · ${m.error}` : ""}</span>{m.email_status && <span className={`text-[10px] uppercase tracking-widest px-2 py-0.5 rounded ${m.email_status === "sent" ? "bg-emerald-100 text-emerald-800" : "bg-red-100 text-red-800"}`} title={m.email_error || m.email_to} data-testid={`ret-email-${m.email_status}`}>✉ {m.email_status === "sent" ? "emailed" : "email failed"}</span>}<div className="flex-1" />
            <Button size="sm" variant="ghost" onClick={() => setEdit({ ...m, mode: "preview" })} data-testid={`ret-msg-preview-${m.id}`}><Eye size={13} /></Button>
            {["scheduled", "needs_review", "pending_manual"].includes(m.status) && <>
              <Button size="sm" variant="ghost" onClick={() => setEdit({ ...m, mode: "edit" })} data-testid={`ret-msg-edit-${m.id}`}><Pencil size={13} /></Button>
              <Button size="sm" variant="ghost" onClick={() => setEdit({ ...m, mode: "reschedule" })} data-testid={`ret-msg-resched-${m.id}`}><Clock size={13} /></Button>
              <Button size="sm" variant="ghost" onClick={() => act(m, "cancel")} data-testid={`ret-msg-cancel-${m.id}`}><XCircle size={13} className="text-red-600" /></Button>
              {m.status === "needs_review" && manage && <Button size="sm" variant="outline" onClick={() => act(m, "approve")} data-testid={`ret-msg-approve-${m.id}`}>Approve</Button>}
              {m.status !== "needs_review" && <><Button size="sm" asChild className="bg-emerald-600 text-white"><a href={m.wa_link} target="_blank" rel="noreferrer" data-testid={`ret-msg-wa-${m.id}`}>Open WhatsApp</a></Button><Button size="sm" variant="outline" onClick={() => act(m, "mark_sent")} data-testid={`ret-msg-sent-${m.id}`}>Mark sent</Button></>}
            </>}
            {m.status === "failed" && <Button size="sm" variant="outline" onClick={() => act(m, "retry")} data-testid={`ret-msg-retry-${m.id}`}>Retry</Button>}
          </div>
          {edit?.id === m.id && <div className="mt-2 rounded-md border border-border bg-muted/30 p-2 text-xs space-y-2">
            {edit.mode === "preview" && <><pre className="whitespace-pre-wrap" data-testid="ret-msg-preview-body">{m.body}</pre>{m.image_url && <div className="flex items-center gap-2"><img src={m.image_url} alt="" className="h-20 w-32 rounded object-cover border border-border" /><div className="text-[11px] text-muted-foreground">{m.image_source === "property" ? "Property photo (same as the email hero)." : "Attached image."} Click-to-Chat cannot attach files — <a href={m.image_url} target="_blank" rel="noreferrer" className="text-brand underline" data-testid="ret-msg-photo-open">open the photo</a>, save it, and share it in WhatsApp with this message. When the WhatsApp API is connected it is sent automatically.</div></div>}</>}
            {edit.mode === "edit" && <><Textarea rows={5} value={edit.body} onChange={(e) => setEdit({ ...edit, body: e.target.value })} data-testid="ret-msg-edit-body" /><Button size="sm" onClick={() => act(m, "edit", { body: edit.body })} data-testid="ret-msg-edit-save">Save message</Button></>}
            {edit.mode === "reschedule" && <div className="flex gap-2 items-end"><Input type="date" value={edit.date} onChange={(e) => setEdit({ ...edit, date: e.target.value })} data-testid="ret-msg-resched-date" /><Input type="time" value={edit.time || ""} onChange={(e) => setEdit({ ...edit, time: e.target.value })} /><Button size="sm" onClick={() => act(m, "reschedule", { date: edit.date, time: edit.time })} data-testid="ret-msg-resched-save">Reschedule</Button></div>}
          </div>}
        </div>)}
      </div>
    </div>
  );
}

function Templates({ manage }) {
  const [d, setD] = useState(null); const [edit, setEdit] = useState(null);
  const load = () => api.get("/retention/templates").then((r) => setD(r.data)).catch(err);
  useEffect(() => { load(); }, []);
  const [preview, setPreview] = useState(null);
  const save = async () => { try { await api.put(`/retention/templates/${edit.key}`, { name: edit.name, body: edit.body, enabled: edit.enabled !== false, api_template_name: edit.api_template_name || "", email_subject: edit.email_subject || "", email_hero_url: edit.email_hero_url || "" }); toast.success("Template saved"); setEdit(null); load(); } catch (e) { err(e); } };
  const uploadHero = async (file) => { if (!file) return; const fd = new FormData(); fd.append("file", file); try { const { data } = await api.post("/retention/assets", fd, { headers: { "Content-Type": "multipart/form-data" } }); setEdit({ ...edit, email_hero_url: data.url }); } catch (e) { err(e); } };
  const openPreview = async (t) => { try { const { data } = await api.get(`/retention/templates/${t.key}/email-preview`, { responseType: "text" }); setPreview({ name: t.name, html: data }); } catch (e) { err(e); } };
  if (!d) return null;
  return (
    <div className="space-y-3" data-testid="ret-templates">
      <div className="text-xs text-muted-foreground">Variables: {d.variables.map((v) => <code key={v} className="mr-2">{`{{${v}}}`}</code>)}</div>
      <div className="grid gap-3 md:grid-cols-2">{d.items.map((t) => <div key={t.key} className="rounded-xl border border-border bg-card p-3 text-sm" data-testid={`ret-tpl-${t.key}`}>
        <div className="flex items-center gap-2"><b>{t.name}</b>{t.enabled === false && <span className="text-[10px] text-red-700 uppercase">disabled</span>}{t.api_template_name && <span className="text-[10px] text-muted-foreground">API: {t.api_template_name}</span>}<div className="flex-1" /><Button size="sm" variant="ghost" title="Preview email" onClick={() => openPreview(t)} data-testid={`ret-tpl-preview-${t.key}`}><Mail size={13} /></Button>{manage && <Button size="sm" variant="ghost" onClick={() => setEdit({ ...t })} data-testid={`ret-tpl-edit-${t.key}`}><Pencil size={13} /></Button>}</div>
        {edit?.key === t.key ? <div className="mt-2 space-y-2"><Textarea rows={6} value={edit.body} onChange={(e) => setEdit({ ...edit, body: e.target.value })} data-testid="ret-tpl-body" />
          <div className="rounded-lg border border-dashed border-border p-2 space-y-2"><div className="text-[11px] uppercase tracking-wider text-muted-foreground">Email</div>
            <Input placeholder={`Email subject (blank = ${d.default_subject})`} value={edit.email_subject || ""} onChange={(e) => setEdit({ ...edit, email_subject: e.target.value })} data-testid="ret-tpl-email-subject" />
            <div className="flex flex-wrap items-center gap-2 text-xs"><label>Fallback hero image<input type="file" accept="image/*" className="block mt-1" onChange={(e) => uploadHero(e.target.files?.[0])} data-testid="ret-tpl-hero-file" /></label>{edit.email_hero_url && <><img src={edit.email_hero_url} alt="" className="h-10 w-16 object-cover rounded" /><Button size="sm" variant="ghost" onClick={() => setEdit({ ...edit, email_hero_url: "" })} data-testid="ret-tpl-hero-clear">Remove</Button></>}</div>
            <p className="text-[11px] text-muted-foreground">The customer's own property photo (from their lead/listing) is used first; this image is the fallback. Office addresses with Google Maps buttons are always included.</p></div>
          <div className="flex flex-wrap gap-2 items-center"><Input placeholder="Approved API template name (optional)" value={edit.api_template_name || ""} onChange={(e) => setEdit({ ...edit, api_template_name: e.target.value })} className="w-64" data-testid="ret-tpl-api" /><label className="inline-flex items-center gap-2 text-xs">Enabled<Switch checked={edit.enabled !== false} onCheckedChange={(v) => setEdit({ ...edit, enabled: v })} /></label><Button size="sm" onClick={save} data-testid="ret-tpl-save">Save</Button><Button size="sm" variant="ghost" onClick={() => setEdit(null)}>Cancel</Button></div></div> : <><pre className="mt-2 whitespace-pre-wrap text-xs text-muted-foreground">{t.body}</pre>{t.email_subject && <div className="mt-1 text-[11px] text-muted-foreground" data-testid={`ret-tpl-subject-${t.key}`}>Email subject: <i>{t.email_subject}</i></div>}</>}
      </div>)}</div>
      <Dialog open={!!preview} onOpenChange={(o) => !o && setPreview(null)}><DialogContent className="max-w-2xl" data-testid="ret-email-preview-dialog"><DialogHeader><DialogTitle className="font-display text-2xl">Email preview · {preview?.name}</DialogTitle></DialogHeader>
        {preview && <iframe title="Email preview" srcDoc={preview.html} className="w-full h-[70vh] rounded-lg border border-border bg-white" data-testid="ret-email-preview-frame" />}</DialogContent></Dialog>
    </div>
  );
}

function Festivals({ manage }) {
  const [items, setItems] = useState([]); const [edit, setEdit] = useState(null);
  const load = () => api.get("/retention/festivals").then((r) => setItems(r.data.items)).catch(err);
  useEffect(() => { load(); }, []);
  const save = async () => { if (!edit.name || !edit.date) { toast.error("Name and date are required"); return; } try { if (edit.id) await api.put(`/retention/festivals/${edit.id}`, edit); else await api.post("/retention/festivals", edit); toast.success("Festival saved"); setEdit(null); load(); } catch (e) { err(e); } };
  const remove = async (f) => { if (!window.confirm(`Remove festival "${f.name}"?`)) return; try { await api.delete(`/retention/festivals/${f.id}`); load(); } catch (e) { err(e); } };
  const upload = async (file) => { if (!file) return; const fd = new FormData(); fd.append("file", file); try { const { data } = await api.post("/retention/assets", fd, { headers: { "Content-Type": "multipart/form-data" } }); setEdit({ ...edit, image_url: data.url }); } catch (e) { err(e); } };
  return (
    <div className="space-y-3" data-testid="ret-festivals">
      {manage && <Button size="sm" onClick={() => setEdit({ name: "", date: "", message: "", image_url: "", enabled: true })} data-testid="ret-fest-add"><Plus size={13} className="mr-1" />Add custom festival</Button>}
      <div className="rounded-xl border border-border bg-card divide-y divide-border text-sm">{items.map((f) => <div key={f.id} className="px-3 py-2 flex flex-wrap items-center gap-2" data-testid={`ret-fest-${f.id}`}>{f.image_url && <img src={f.image_url} alt="" className="h-8 w-12 object-cover rounded" />}<b>{f.name}</b><span className="text-xs text-muted-foreground">{f.date || "date not set"} · {f.enabled ? "active" : "inactive"}</span><div className="flex-1" />{manage && <><Button size="sm" variant="ghost" onClick={() => setEdit({ ...f })} data-testid={`ret-fest-edit-${f.id}`}><Pencil size={13} /></Button><Button size="sm" variant="ghost" onClick={() => remove(f)} data-testid={`ret-fest-del-${f.id}`}><XCircle size={13} className="text-red-600" /></Button></>}</div>)}</div>
      <Dialog open={!!edit} onOpenChange={(o) => !o && setEdit(null)}><DialogContent data-testid="ret-fest-dialog"><DialogHeader><DialogTitle className="font-display text-2xl">Festival</DialogTitle></DialogHeader>
        {edit && <div className="grid gap-2"><Input placeholder="Festival name" value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} data-testid="ret-fest-name" /><Input type="date" value={edit.date} onChange={(e) => setEdit({ ...edit, date: e.target.value })} data-testid="ret-fest-date" /><Textarea rows={4} placeholder="Greeting message (uses {{customer_name}}, {{festival_name}}, {{company_name}}; blank = default festival template)" value={edit.message || ""} onChange={(e) => setEdit({ ...edit, message: e.target.value })} data-testid="ret-fest-msg" /><label className="text-xs">Greeting image<input type="file" accept="image/*" className="block mt-1" onChange={(e) => upload(e.target.files?.[0])} data-testid="ret-fest-img" /></label><label className="inline-flex items-center gap-2 text-sm">Active<Switch checked={edit.enabled !== false} onCheckedChange={(v) => setEdit({ ...edit, enabled: v })} data-testid="ret-fest-enabled" /></label></div>}
        <DialogFooter><Button variant="outline" onClick={() => setEdit(null)}>Cancel</Button><Button className="bg-brand text-white" onClick={save} data-testid="ret-fest-save">Save</Button></DialogFooter></DialogContent></Dialog>
    </div>
  );
}

function Referrals() {
  const [d, setD] = useState({ items: [], statuses: [] }); const [edit, setEdit] = useState(null); const [custs, setCusts] = useState([]);
  const load = () => api.get("/retention/referrals").then((r) => setD(r.data)).catch(err);
  useEffect(() => { load(); api.get("/retention/customers").then((r) => setCusts(r.data.items)).catch(() => {}); }, []);
  const save = async () => { try { if (edit.id) await api.put(`/retention/referrals/${edit.id}`, edit); else await api.post("/retention/referrals", edit); toast.success("Referral saved"); setEdit(null); load(); } catch (e) { err(e); } };
  const convert = async (r) => { try { const { data } = await api.post(`/retention/referrals/${r.id}/convert`); toast.success(data.existing ? "Linked to existing CRM lead (no duplicate)" : "Converted into a CRM lead"); load(); } catch (e) { err(e); } };
  return (
    <div className="space-y-3" data-testid="ret-referrals">
      <Button size="sm" onClick={() => setEdit({ customer_id: "", referred_name: "", referred_mobile: "", requirement: "", budget: "", assigned_staff_id: "", referral_date: "", follow_up_date: "", status: "new", notes: "" })} data-testid="ret-ref-add"><Plus size={13} className="mr-1" />Add referral</Button>
      <div className="rounded-xl border border-border bg-card divide-y divide-border text-sm">{d.items.length === 0 && <div className="py-8 text-center text-xs text-muted-foreground">No referrals yet.</div>}{d.items.map((r) => <div key={r.id} className="px-3 py-2 flex flex-wrap items-center gap-2" data-testid={`ret-ref-${r.id}`}><div className="min-w-0 flex-1"><b>{r.referred_name}</b> <span className="text-xs text-muted-foreground">{r.referred_mobile} · by {r.customer_name} · {r.requirement} · {r.budget} · {r.referral_date}{r.follow_up_date ? ` · follow-up ${r.follow_up_date}` : ""}</span></div><span className="text-[10px] uppercase tracking-widest px-2 py-0.5 rounded bg-sky-100 text-sky-800">{r.status.replace("_", " ")}</span>{r.lead_id ? <a className="text-xs text-brand underline" href={`/admin/leads/${r.lead_id}`}>CRM lead</a> : <Button size="sm" variant="outline" onClick={() => convert(r)} data-testid={`ret-ref-convert-${r.id}`}>Convert to lead</Button>}<Button size="sm" variant="ghost" onClick={() => setEdit({ ...r })} data-testid={`ret-ref-edit-${r.id}`}><Pencil size={13} /></Button></div>)}</div>
      <Dialog open={!!edit} onOpenChange={(o) => !o && setEdit(null)}><DialogContent data-testid="ret-ref-dialog"><DialogHeader><DialogTitle className="font-display text-2xl">Referral</DialogTitle></DialogHeader>
        {edit && <div className="grid sm:grid-cols-2 gap-2"><select className="h-9 rounded-md border border-border bg-background px-2 text-sm sm:col-span-2" value={edit.customer_id} onChange={(e) => setEdit({ ...edit, customer_id: e.target.value })} data-testid="ret-ref-customer"><option value="">Existing customer…</option>{custs.map((c) => <option key={c.id} value={c.id}>{c.name} · {c.whatsapp_mobile}</option>)}</select>
          <Input placeholder="Referred customer name" value={edit.referred_name} onChange={(e) => setEdit({ ...edit, referred_name: e.target.value })} data-testid="ret-ref-name" /><Input placeholder="Mobile" value={edit.referred_mobile} onChange={(e) => setEdit({ ...edit, referred_mobile: e.target.value })} data-testid="ret-ref-mobile" /><Input placeholder="Property requirement" value={edit.requirement || ""} onChange={(e) => setEdit({ ...edit, requirement: e.target.value })} data-testid="ret-ref-req" /><Input placeholder="Budget" value={edit.budget || ""} onChange={(e) => setEdit({ ...edit, budget: e.target.value })} data-testid="ret-ref-budget" /><Input type="date" value={edit.referral_date || ""} onChange={(e) => setEdit({ ...edit, referral_date: e.target.value })} /><Input type="date" value={edit.follow_up_date || ""} onChange={(e) => setEdit({ ...edit, follow_up_date: e.target.value })} data-testid="ret-ref-followup" />
          <select className="h-9 rounded-md border border-border bg-background px-2 text-sm" value={edit.status} onChange={(e) => setEdit({ ...edit, status: e.target.value })} data-testid="ret-ref-status">{d.statuses.map((s) => <option key={s} value={s}>{s.replace("_", " ")}</option>)}</select></div>}
        <DialogFooter><Button variant="outline" onClick={() => setEdit(null)}>Cancel</Button><Button className="bg-brand text-white" onClick={save} data-testid="ret-ref-save">Save</Button></DialogFooter></DialogContent></Dialog>
    </div>
  );
}

function SettingsTab({ manage }) {
  const [s, setS] = useState(null);
  const load = () => api.get("/retention/settings").then((r) => setS(r.data)).catch(err);
  useEffect(() => { load(); }, []);
  const save = async (patch) => { try { const { data } = await api.put("/retention/settings", patch); setS(data); toast.success("Settings saved"); } catch (e) { err(e); } };
  if (!s) return null;
  return (
    <div className="grid gap-4 lg:grid-cols-2" data-testid="ret-settings">
      <div className="rounded-xl border border-border bg-card p-4 space-y-3 text-sm">
        <div className="font-display text-lg">Automation</div>
        <label className="flex items-center justify-between">Automatic messaging {s.automation_enabled ? "enabled" : "disabled"}<Switch checked={s.automation_enabled} disabled={!manage} onCheckedChange={(v) => save({ automation_enabled: v })} data-testid="ret-set-auto" /></label>
        <label className="flex items-center justify-between">Pause all automated messages<Switch checked={s.paused} disabled={!manage} onCheckedChange={(v) => save({ paused: v })} data-testid="ret-set-pause" /></label>
        <label className="flex items-center justify-between">Email a copy of every message to customers who have an email<Switch checked={s.email_enabled !== false} disabled={!manage} onCheckedChange={(v) => save({ email_enabled: v })} data-testid="ret-set-email" /></label>
        <div className="grid grid-cols-2 gap-2"><div><Label className="text-xs">Sending hours start</Label><Input type="time" value={s.send_start} disabled={!manage} onChange={(e) => setS({ ...s, send_start: e.target.value })} onBlur={() => save({ send_start: s.send_start })} data-testid="ret-set-start" /></div><div><Label className="text-xs">Sending hours end</Label><Input type="time" value={s.send_end} disabled={!manage} onChange={(e) => setS({ ...s, send_end: e.target.value })} onBlur={() => save({ send_end: s.send_end })} data-testid="ret-set-end" /></div>
          <div><Label className="text-xs">Min. days between promotional messages</Label><Input type="number" min={0} value={s.min_gap_days} disabled={!manage} onChange={(e) => setS({ ...s, min_gap_days: Number(e.target.value) })} onBlur={() => save({ min_gap_days: s.min_gap_days })} data-testid="ret-set-gap" /></div><div><Label className="text-xs">Company mobile</Label><Input value={s.company_mobile} disabled={!manage} onChange={(e) => setS({ ...s, company_mobile: e.target.value })} onBlur={() => save({ company_mobile: s.company_mobile })} data-testid="ret-set-mobile" /></div></div>
        <label className="flex items-center justify-between">Referral request needs positive feedback (4★+) or staff approval<Switch checked={s.referral_requires_feedback} disabled={!manage} onCheckedChange={(v) => save({ referral_requires_feedback: v })} data-testid="ret-set-refrule" /></label>
        <p className="text-xs text-muted-foreground">Dispatcher runs every 15 minutes within sending hours. When the API is not connected, each due message becomes a Task Tracker task for the assigned staff (shown in the login popup) and is sent by Click-to-Chat; it is marked sent only when staff confirm.</p>
      </div>
      <div className="rounded-xl border border-border bg-card p-4 space-y-3 text-sm">
        <div className="font-display text-lg">WhatsApp Business API (official)</div>
        <div className="text-xs">{["token", "app_secret", "verify_token"].map((k) => <div key={k} className={s.api_status[k] ? "text-emerald-700" : "text-red-700"} data-testid={`ret-api-${k}`}>{s.api_status[k] ? "✓" : "✗"} {k === "token" ? "WHATSAPP_ACCESS_TOKEN" : k === "app_secret" ? "WHATSAPP_APP_SECRET" : "WHATSAPP_VERIFY_TOKEN"} (Secrets)</div>)}<div className={s.api_status.configured ? "text-emerald-700" : "text-amber-700"} data-testid="ret-api-configured">{s.api_status.configured ? "API sending active" : "Not configured — Click-to-Chat mode"}</div><div className="text-muted-foreground">Status webhook: {s.api_status.webhook_url}</div></div>
        <div><Label className="text-xs">Phone number ID</Label><Input value={s.api.phone_number_id} disabled={!manage} onChange={(e) => setS({ ...s, api: { ...s.api, phone_number_id: e.target.value } })} onBlur={() => save({ api: { phone_number_id: s.api.phone_number_id } })} data-testid="ret-api-phone" /></div>
        <div><Label className="text-xs">WABA ID</Label><Input value={s.api.waba_id} disabled={!manage} onChange={(e) => setS({ ...s, api: { ...s.api, waba_id: e.target.value } })} onBlur={() => save({ api: { waba_id: s.api.waba_id } })} data-testid="ret-api-waba" /></div>
        <p className="text-xs text-muted-foreground">Map approved template names per event in Templates → “Approved API template name”. Messages outside the 24-hour window require an approved template.</p>
      </div>
    </div>
  );
}
