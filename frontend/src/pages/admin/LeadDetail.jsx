import { useEffect, useState } from "react";
import { useParams, Link, useNavigate } from "react-router-dom";
import { api } from "@/lib/api";
import { AddEmailPrompt } from "@/components/leads/AddEmailPrompt";
import { confirmDelete } from "@/lib/confirmDelete";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter, DialogTrigger } from "@/components/ui/dialog";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { CommButtons } from "@/components/comms/CommButtons";
import { CommHistory } from "@/components/comms/CommHistory";
import { ArrowLeft, Phone, MessageSquare, Mail, MapPin, MailCheck, MailX, RefreshCw, Plus, Calendar as CalendarIcon, Activity, User, ExternalLink, CheckCircle2, Trash2, FileText, Cake, Heart } from "lucide-react";
import { toast } from "sonner";
import DatePicker from "@/components/DatePicker";
import LeadJourney from "@/components/LeadJourney";
import { FollowUpFormDialog } from "@/components/followups/FollowUpFormDialog";
import { FollowUpHistoryDialog } from "@/components/followups/FollowUpHistoryDialog";
import { LeadActivity } from "@/components/leads/LeadActivity";
import { LeadAiCard } from "@/components/leads/LeadAiCard";
import { SiteVisitCard } from "@/components/sitevisits/SiteVisitCard";
import { FU_STATUS_META, STAGE_COLOR, fmtD, fmtT } from "@/components/followups/fuMeta";

const PRIORITY_STYLE = {
  High: "bg-red-100 text-red-700 border-red-200",
  Medium: "bg-amber-100 text-amber-800 border-amber-200",
  Low: "bg-sky-100 text-sky-700 border-sky-200",
};
const CHANNEL_ICON = { call: Phone, whatsapp: MessageSquare, sms: MessageSquare, email: Mail, note: FileText };
const EVENT_STYLE = {
  created: "bg-emerald-500",
  status: "bg-brand",
  assigned: "bg-purple-500",
  followup: "bg-amber-500",
  site_visit: "bg-sky-500",
  comm: "bg-slate-500",
  bulk: "bg-rose-500",
};

export default function AdminLeadDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [lead, setLead] = useState(null);
  const [resending, setResending] = useState(false);
  const [commKey, setCommKey] = useState(0);
  const [tab, setTab] = useState("overview");
  const [followUps, setFollowUps] = useState([]);
  const [siteVisits, setSiteVisits] = useState([]);
  const [comms, setComms] = useState([]);
  const [commCount, setCommCount] = useState(0);
  const [timeline, setTimeline] = useState([]);

  // Dialog states
  const [fuOpen, setFuOpen] = useState(false);
  const [fuEditing, setFuEditing] = useState(null);
  const [fuHistory, setFuHistory] = useState(null);
  const [fuMeta, setFuMeta] = useState(null);
  const [svOpen, setSvOpen] = useState(false);
  const [svForm, setSvForm] = useState({ visit_date: "", visit_time: "", property_address: "", notes: "" });
  const [commOpen, setCommOpen] = useState(false);
  const [commForm, setCommForm] = useState({ channel: "call", direction: "out", subject: "", body: "" });

  const loadAll = async () => {
    try {
      const [detail, fu, sv, cm, tl, cl] = await Promise.all([
        api.get(`/leads/${id}/detail`),
        api.get(`/follow-ups`, { params: { lead_id: id, scope: "all" } }),
        api.get(`/site-visits`, { params: { lead_id: id } }),
        api.get(`/leads/${id}/communications`),
        api.get(`/leads/${id}/timeline`),
        api.get(`/comms`, { params: { lead_id: id } }).catch(() => ({ data: { items: [] } })),
      ]);
      setLead(detail.data);
      setFollowUps((fu.data.items || []).slice().sort((a, b) => ((b.follow_up_date || "") + (b.follow_up_time || "")).localeCompare((a.follow_up_date || "") + (a.follow_up_time || ""))));
      setSiteVisits(sv.data);
      setComms(cm.data);
      setCommCount((cl.data.items || []).length + cm.data.length);
      setTimeline(tl.data);
    } catch (e) {
      toast.error(e.response?.status === 403 ? "Access denied: this lead belongs to another team" : "Could not load lead");
      navigate("/admin/leads");
    }
  };
  useEffect(() => { loadAll(); api.get("/follow-ups/meta").then((r) => setFuMeta(r.data)).catch(() => {}); /* eslint-disable-next-line */ }, [id]);

  const completeFu = async (f) => {
    await api.patch(`/follow-ups/${f.id}/complete`);
    toast.success("Marked complete"); loadAll();
  };
  const delFu = async (f) => {
    if (!(await confirmDelete("Lead", "Delete follow-up?"))) return;
    await api.delete(`/follow-ups/${f.id}`); loadAll();
  };

  const createSv = async (e) => {
    e.preventDefault();
    if (!svForm.visit_date || !svForm.property_address) { toast.error("Date and address required"); return; }
    await api.post("/site-visits", { ...svForm, lead_id: id });
    toast.success("Site visit scheduled");
    setSvOpen(false); setSvForm({ visit_date: "", visit_time: "", property_address: "", notes: "" });
    loadAll();
  };
  const completeSv = async (v) => {
    await api.patch(`/site-visits/${v.id}/complete`);
    toast.success("Visit completed"); loadAll();
  };
  const delSv = async (v) => {
    if (!(await confirmDelete("Lead", "Delete site visit?"))) return;
    await api.delete(`/site-visits/${v.id}`); loadAll();
  };

  const createComm = async (e) => {
    e.preventDefault();
    if (!commForm.body.trim()) { toast.error("Message body required"); return; }
    await api.post(`/leads/${id}/communications`, { ...commForm, lead_id: id });
    toast.success("Logged"); setCommOpen(false);
    setCommForm({ channel: "call", direction: "out", subject: "", body: "" });
    loadAll();
  };

  if (!lead) return <div className="text-muted-foreground">Loading…</div>;

  const agingBadge = (() => {
    const d = lead.aging_days ?? 0;
    if (d <= 3) return { cls: "bg-emerald-100 text-emerald-800", label: `${d} days old` };
    if (d <= 7) return { cls: "bg-sky-100 text-sky-800", label: `${d} days old` };
    if (d <= 15) return { cls: "bg-amber-100 text-amber-800", label: `${d} days old` };
    if (d <= 30) return { cls: "bg-orange-100 text-orange-800", label: `${d} days old` };
    return { cls: "bg-red-100 text-red-700 font-semibold", label: `${d} days old` };
  })();

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <Link to="/admin/leads" className="text-xs text-muted-foreground hover:text-brand flex items-center gap-1 mb-2" data-testid="back-to-leads">
            <ArrowLeft size={12} />Back to leads
          </Link>
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="font-display text-3xl md:text-4xl leading-tight">{lead.name}</h1>
            <span className="text-xs font-mono bg-brand-50 text-brand px-2 py-1 rounded" data-testid="lead-detail-code">{lead.lead_code}</span>
            <span className={`text-xs px-2 py-1 rounded ${agingBadge.cls}`}>{agingBadge.label}</span>
          </div>
          <div className="flex flex-wrap items-center gap-3 mt-2 text-sm text-muted-foreground">
            <a href={`tel:${lead.phone}`} className="flex items-center gap-1 hover:text-brand" data-testid="detail-call"><Phone size={13} />{lead.phone}</a>
            {lead.email && <a href={`mailto:${lead.email}`} className="flex items-center gap-1 hover:text-brand" data-testid="detail-email"><Mail size={13} />{lead.email}</a>}
            {!lead.email && <AddEmailPrompt lead={lead} onDone={(data) => { setLead((l) => ({ ...l, ...data })); loadAll(); }} />}
            {lead.email && (
              <span className="inline-flex items-center gap-1.5" data-testid="receipt-status">
                {lead.receipt_email_status === "sent" ? (
                  <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 px-2 py-0.5 text-[11px]" title={lead.receipt_email_at ? `Sent ${new Date(lead.receipt_email_at).toLocaleString("en-IN", { timeZone: "Asia/Kolkata" })}` : ""} data-testid="receipt-status-sent"><MailCheck size={12} />Receipt sent</span>
                ) : lead.receipt_email_status ? (
                  <span className="inline-flex items-center gap-1 rounded-full bg-red-50 text-red-700 border border-red-200 px-2 py-0.5 text-[11px]" title={lead.receipt_email_status} data-testid="receipt-status-failed"><MailX size={12} />Receipt failed</span>
                ) : (
                  <span className="inline-flex items-center gap-1 rounded-full bg-muted text-muted-foreground border border-border px-2 py-0.5 text-[11px]" data-testid="receipt-status-none"><Mail size={12} />No receipt sent</span>
                )}
                {lead.can_resend_receipt && (
                  <button type="button" disabled={resending} onClick={async () => { setResending(true); try { const { data } = await api.post(`/leads/${lead.id}/receipt-email`); setLead((l) => ({ ...l, ...data })); data.receipt_email_status === "sent" ? toast.success(`Receipt re-sent to ${lead.email}`) : toast.error(data.receipt_email_status || "Could not send"); loadAll(); } catch (e) { toast.error(e.response?.data?.detail || "Could not send"); } finally { setResending(false); } }} className="inline-flex items-center gap-1 text-[11px] text-brand hover:underline disabled:opacity-50" data-testid="receipt-resend"><RefreshCw size={11} className={resending ? "animate-spin" : ""} />{lead.receipt_email_status ? "Resend" : "Send receipt"}</button>
                )}
              </span>
            )}
            <a href={`https://wa.me/91${lead.phone}`} target="_blank" rel="noreferrer" className="flex items-center gap-1 hover:text-green-600" data-testid="detail-whatsapp"><MessageSquare size={13} />WhatsApp</a>
            <CommButtons lead={{ id: lead.id, name: lead.name, phone: lead.phone }} onLogged={() => { setCommKey((k) => k + 1); loadAll(); }} />
            <Link to={`/admin/chat?lead=${lead.id}`} className="flex items-center gap-1 rounded-full border border-brand/30 bg-brand-50 text-brand px-2.5 py-0.5 text-xs font-medium hover:bg-brand hover:text-white transition-colors" data-testid="detail-discuss"><MessageSquare size={12} />Discuss with team</Link>
          </div>
        </div>
        <div className="grid grid-cols-4 gap-2 text-center">
          <StatChip icon={CalendarIcon} label="Follow-ups" value={lead.counts?.follow_ups || 0} />
          <StatChip icon={MapPin} label="Site visits" value={lead.counts?.site_visits || 0} />
          <StatChip icon={MessageSquare} label="Comms" value={commCount} />
          <StatChip icon={Activity} label="Timeline" value={lead.counts?.timeline || 0} />
        </div>
      </div>

      <Tabs value={tab} onValueChange={setTab}>
        <TabsList data-testid="lead-tabs" className="flex w-full justify-start overflow-x-auto h-auto">
          <TabsTrigger value="overview" data-testid="tab-overview">Overview</TabsTrigger>
          <TabsTrigger value="activity" data-testid="tab-activity">History</TabsTrigger>
          <TabsTrigger value="journey" data-testid="tab-journey">Journey</TabsTrigger>
          <TabsTrigger value="follow-ups" data-testid="tab-follow-ups">Follow-ups ({followUps.length})</TabsTrigger>
          <TabsTrigger value="visits" data-testid="tab-visits">Site Visits ({siteVisits.length})</TabsTrigger>
          <TabsTrigger value="comms" data-testid="tab-comms">Comms ({commCount})</TabsTrigger>
          <TabsTrigger value="timeline" data-testid="tab-timeline">Timeline ({timeline.length})</TabsTrigger>
        </TabsList>

        <TabsContent value="overview" className="mt-6">
          <div className="grid md:grid-cols-3 gap-4">
            <Card title="Lead info">
              <Row k="Stage"><span className="uppercase tracking-widest text-xs bg-gold/15 text-gold-dark px-2 py-0.5 rounded">{lead.stage}</span></Row>
              <Row k="Temperature">{lead.temperature || "warm"}</Row>
              <Row k="Source">{lead.source}</Row>
              <Row k="Deal type"><span className="uppercase text-[10px] bg-brand text-white px-1.5 py-0.5 rounded">{lead.deal_type || "sale"}</span></Row>
              {lead.deal_type === "sale" && lead.property_nature && <Row k="Nature">{lead.property_nature === "new" ? "New sale" : "Resale"}</Row>}
              <Row k="Interest">{lead.interest || "—"}</Row>
              <Row k="Assigned to">{lead.assigned_to_name || "Unassigned"}</Row>
            </Card>
            <Card title="Contact">
              <Row k="Phone">{lead.phone}</Row>
              <Row k="Email">{lead.email || "—"}</Row>
              <Row k="City">{lead.city || "—"}</Row>
              <Row k="DOB"><span className="flex items-center gap-1">{lead.dob ? <><Cake size={11} />{lead.dob}</> : "—"}</span></Row>
              <Row k="Anniversary"><span className="flex items-center gap-1">{lead.anniversary_date ? <><Heart size={11} />{lead.anniversary_date}</> : "—"}</span></Row>
            </Card>
            <Card title="Notes">
              <div className="text-sm whitespace-pre-wrap min-h-[80px]">{lead.notes || <span className="text-muted-foreground">No notes yet.</span>}</div>
            </Card>
          </div>
          <div className="mt-4 rounded-xl border border-border bg-card p-5" data-testid="lead-ownership-card">
            <div className="text-[10px] uppercase tracking-[0.24em] text-brand mb-3">Ownership &amp; access</div>
            <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-x-6 gap-y-2 text-sm">
              <Row k="Lead type"><span className={`text-[10px] uppercase tracking-widest px-1.5 py-0.5 rounded ${lead.assignment_type === "manager_assigned" ? "bg-brand text-white" : "bg-emerald-100 text-emerald-800"}`} data-testid="lead-assignment-type">{lead.assignment_type === "manager_assigned" ? "Manager assigned" : lead.assignment_type === "self" ? "Self generated" : "Unassigned"}</span></Row>
              <Row k="Current owner"><span data-testid="lead-owner">{lead.assigned_to_name || "—"}</span></Row>
              <Row k="Assigned by">{lead.assigned_by_name || "—"}</Row>
              <Row k="Reporting manager">{lead.reporting_manager_name || "—"}</Row>
              <Row k="Team">{lead.team_name || "—"}</Row>
              <Row k="Created by">{lead.created_by_name || "—"}</Row>
              <Row k="Created">{lead.created_at ? new Date(lead.created_at).toLocaleString("en-IN", { timeZone: "Asia/Kolkata" }) : "—"}</Row>
              <Row k="Updated">{lead.updated_at ? new Date(lead.updated_at).toLocaleString("en-IN", { timeZone: "Asia/Kolkata" }) : "—"}</Row>
            </div>
            {(lead.reassignment_history || []).length > 0 && (
              <div className="mt-4" data-testid="lead-reassignment-history">
                <div className="text-[10px] uppercase tracking-widest text-muted-foreground mb-1.5">Reassignment history</div>
                <ol className="space-y-1 text-xs">
                  {[...lead.reassignment_history].reverse().map((h, i) => (
                    <li key={i} className="flex flex-wrap gap-x-2 border-l-2 border-brand/40 pl-2">
                      <span className="font-medium">{h.from_name || "Unassigned"} → {h.to_name}</span>
                      <span className="text-muted-foreground">by {h.by_name} · {new Date(h.at).toLocaleString("en-IN", { timeZone: "Asia/Kolkata" })}{h.reason ? ` · ${h.reason}` : ""}</span>
                    </li>
                  ))}
                </ol>
              </div>
            )}
          </div>
        </TabsContent>

        <TabsContent value="journey" className="mt-6">
          <LeadJourney leadId={id} onAdvanced={loadAll} />
        </TabsContent>


        <TabsContent value="follow-ups" className="mt-6">
          <div className="flex justify-between items-center mb-3">
            <div className="font-semibold">Follow-up & conversation history <span className="text-xs text-muted-foreground font-normal">(latest first)</span></div>
            <Button size="sm" onClick={() => { setFuEditing(null); setFuOpen(true); }} className="bg-brand text-white hover:bg-brand-600" data-testid="add-followup-btn"><Plus size={12} className="mr-1" />Follow-up</Button>
          </div>
          {followUps.length === 0 ? <Empty text="No follow-ups yet." /> :
            <div className="space-y-2">
              {followUps.map((f) => (
                <div key={f.id} className={`rounded-lg border p-3 ${f.status === "completed" ? "opacity-70 bg-muted/30" : f.is_overdue ? "bg-red-50/60 border-red-200" : "bg-card"}`} data-testid={`fu-${f.id}`}>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className={`text-[10px] uppercase tracking-widest border px-1.5 py-0.5 rounded ${PRIORITY_STYLE[f.priority] || ""}`}>{f.priority}</span>
                    <span className={`text-[10px] uppercase tracking-widest px-1.5 py-0.5 rounded ${STAGE_COLOR[f.stage] || "bg-muted"}`}>{fuMeta?.stages.find((s) => s.value === f.stage)?.label || f.stage}</span>
                    <span className={`text-[10px] border rounded-full px-2 py-0.5 ${f.is_overdue ? FU_STATUS_META.missed.chip : FU_STATUS_META[f.status]?.chip}`}>{f.is_overdue ? "Overdue" : FU_STATUS_META[f.status]?.label}</span>
                    <span className={`text-xs font-medium ${f.is_overdue ? "text-red-600" : ""}`}>{fmtD(f.follow_up_date)} {fmtT(f.follow_up_time)}</span>
                    <span className="text-xs text-muted-foreground inline-flex items-center gap-1"><User size={10} />{f.assigned_to_name || "—"}</span>
                    <div className="ml-auto flex items-center gap-0.5">
                      {f.status !== "completed" && <Button variant="ghost" size="sm" className="h-7 w-7 p-0" onClick={() => completeFu(f)} data-testid={`fu-done-${f.id}`}><CheckCircle2 size={14} className="text-emerald-600" /></Button>}
                      <Button variant="ghost" size="sm" className="h-7 w-7 p-0" onClick={() => { setFuEditing(f); setFuOpen(true); }} data-testid={`fu-edit-${f.id}`}><Activity size={13} /></Button>
                      <Button variant="ghost" size="sm" className="h-7 w-7 p-0" onClick={() => setFuHistory(f)} data-testid={`fu-hist-${f.id}`}><FileText size={13} /></Button>
                      <Button data-perm="delete" variant="ghost" size="sm" className="h-7 w-7 p-0" onClick={() => delFu(f)}><Trash2 size={13} className="text-destructive" /></Button>
                    </div>
                  </div>
                  {f.conversation && <p className="text-sm mt-2 whitespace-pre-line">{f.conversation}</p>}
                  <div className="text-[11px] text-muted-foreground mt-1.5 flex flex-wrap gap-x-3">
                    {f.next_action && <span>Next: {f.next_action}{f.next_follow_up_date ? ` · ${fmtD(f.next_follow_up_date)} ${fmtT(f.next_follow_up_time)}` : ""}</span>}
                    <span>{f.type} · by {f.created_by_name || "—"}</span>
                    {f.completed_by_name && <span>· completed by {f.completed_by_name}</span>}
                  </div>
                </div>
              ))}
            </div>
          }
        </TabsContent>

        <TabsContent value="visits" className="mt-6">
          <div className="flex justify-between items-center mb-3">
            <div className="font-semibold">Site visits</div>
            <Button size="sm" onClick={() => setSvOpen(true)} className="bg-brand text-white hover:bg-brand-600" data-testid="add-visit-btn"><Plus size={12} className="mr-1" />Schedule visit</Button>
          </div>
          {siteVisits.length === 0 ? <Empty text="No site visits yet." /> :
            <div className="space-y-3">{siteVisits.map((v) => <SiteVisitCard key={v.id} v={v} leadStage={lead.stage} onChanged={loadAll} />)}</div>}
        </TabsContent>

        <TabsContent value="activity" className="mt-6"><LeadAiCard lead={lead} onRefreshed={loadAll} /><LeadActivity leadId={id} refreshKey={`${followUps.length}-${siteVisits.length}-${lead.stage}-${commKey}`} /></TabsContent>

        <TabsContent value="comms" className="mt-6">
          <div className="mb-6" data-testid="lead-comm-history"><div className="text-[10px] uppercase tracking-[0.24em] text-brand mb-2">Calls, WhatsApp &amp; SMS activity</div><CommHistory leadId={lead.id} refreshKey={commKey} /></div>
          <div className="flex justify-between items-center mb-3">
            <div className="font-semibold">Communication log</div>
            <Button size="sm" onClick={() => setCommOpen(true)} className="bg-brand text-white hover:bg-brand-600" data-testid="add-comm-btn"><Plus size={12} className="mr-1" />Log comm</Button>
          </div>
          {comms.length === 0 ? <Empty text="No communications logged." /> :
            <div className="space-y-2">
              {comms.map((c) => {
                const Icon = CHANNEL_ICON[c.channel] || MessageSquare;
                return (
                  <div key={c.id} className="rounded-lg border border-border bg-card p-3 flex gap-3" data-testid={`comm-${c.id}`}>
                    <Icon size={16} className="text-brand mt-0.5 shrink-0" />
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 text-[10px] uppercase tracking-widest text-muted-foreground">
                        <span className="text-brand font-semibold">{c.channel}</span>·
                        <span>{c.direction === "in" ? "Inbound" : "Outbound"}</span>·
                        <span>{c.at ? new Date(c.at).toLocaleString() : ""}</span>
                        {c.by_name && <>·<span>by {c.by_name}</span></>}
                      </div>
                      {c.subject && <div className="font-medium text-sm mt-1">{c.subject}</div>}
                      <div className="text-sm whitespace-pre-wrap mt-0.5">{c.body}</div>
                    </div>
                  </div>
                );
              })}
            </div>
          }
        </TabsContent>

        <TabsContent value="timeline" className="mt-6">
          <ol className="relative border-l border-border ml-3 space-y-4">
            {timeline.length === 0 && <Empty text="No activity yet." />}
            {timeline.map((t) => (
              <li key={t.id} className="ml-6" data-testid={`tl-${t.id}`}>
                <span className={`absolute -left-[7px] w-3.5 h-3.5 rounded-full border-2 border-white ${EVENT_STYLE[t.event_type] || "bg-slate-400"}`} />
                <div className="text-sm font-medium">{t.title}</div>
                {t.detail && <div className="text-xs text-muted-foreground mt-0.5">{t.detail}</div>}
                <div className="text-[10px] text-muted-foreground mt-1 flex items-center gap-1">
                  <User size={9} />{t.by_name || "—"}<span className="mx-1">·</span>{t.at ? new Date(t.at).toLocaleString() : ""}
                </div>
              </li>
            ))}
          </ol>
        </TabsContent>
      </Tabs>

      {/* Dialogs */}
      {fuMeta && <FollowUpFormDialog open={fuOpen} onClose={() => setFuOpen(false)} followUp={fuEditing} meta={fuMeta} lead={lead} onSaved={loadAll} />}
      <FollowUpHistoryDialog followUp={fuHistory} onClose={() => setFuHistory(null)} />

      <Dialog open={svOpen} onOpenChange={setSvOpen}>
        <DialogContent>
          <DialogHeader><DialogTitle className="font-display text-2xl">Schedule site visit</DialogTitle></DialogHeader>
          <form onSubmit={createSv} className="space-y-3">
            <div><Label>Property address</Label><Input required value={svForm.property_address} onChange={(e) => setSvForm({ ...svForm, property_address: e.target.value })} data-testid="sv-address" placeholder="Google Maps link auto-generated from this" /></div>
            <div className="grid grid-cols-2 gap-3">
              <div><Label>Visit date</Label><DatePicker value={svForm.visit_date} onChange={(v) => setSvForm({ ...svForm, visit_date: v })} testid="sv-date" /></div>
              <div><Label>Time</Label><Input type="time" value={svForm.visit_time} onChange={(e) => setSvForm({ ...svForm, visit_time: e.target.value })} /></div>
            </div>
            <div><Label>Notes</Label><Textarea rows={2} value={svForm.notes} onChange={(e) => setSvForm({ ...svForm, notes: e.target.value })} /></div>
            <DialogFooter><Button type="submit" className="bg-brand text-white hover:bg-brand-600" data-testid="sv-submit">Save</Button></DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={commOpen} onOpenChange={setCommOpen}>
        <DialogContent>
          <DialogHeader><DialogTitle className="font-display text-2xl">Log communication</DialogTitle></DialogHeader>
          <form onSubmit={createComm} className="space-y-3">
            <div className="grid grid-cols-2 gap-3">
              <div><Label>Channel</Label>
                <Select value={commForm.channel} onValueChange={(v) => setCommForm({ ...commForm, channel: v })}>
                  <SelectTrigger data-testid="comm-channel"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="call">Call</SelectItem>
                    <SelectItem value="whatsapp">WhatsApp</SelectItem>
                    <SelectItem value="sms">SMS</SelectItem>
                    <SelectItem value="email">Email</SelectItem>
                    <SelectItem value="note">Note</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div><Label>Direction</Label>
                <Select value={commForm.direction} onValueChange={(v) => setCommForm({ ...commForm, direction: v })}>
                  <SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="out">Outbound</SelectItem>
                    <SelectItem value="in">Inbound</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>
            <div><Label>Subject (optional)</Label><Input value={commForm.subject} onChange={(e) => setCommForm({ ...commForm, subject: e.target.value })} /></div>
            <div><Label>Body / summary</Label><Textarea rows={4} required value={commForm.body} onChange={(e) => setCommForm({ ...commForm, body: e.target.value })} data-testid="comm-body" /></div>
            <DialogFooter><Button type="submit" className="bg-brand text-white hover:bg-brand-600" data-testid="comm-submit">Log</Button></DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}

function StatChip({ icon: Icon, label, value }) {
  return (
    <div className="rounded-lg border border-border bg-card px-3 py-2">
      <Icon size={12} className="text-brand mx-auto" />
      <div className="font-display text-xl leading-none mt-1">{value}</div>
      <div className="text-[9px] uppercase tracking-widest text-muted-foreground mt-1">{label}</div>
    </div>
  );
}

function Card({ title, children }) {
  return (
    <div className="rounded-xl border border-border bg-card p-4">
      <div className="text-[10px] uppercase tracking-[0.24em] text-brand mb-3">{title}</div>
      <div className="space-y-2">{children}</div>
    </div>
  );
}

function Row({ k, children }) {
  return (
    <div className="flex justify-between gap-3 text-sm">
      <span className="text-muted-foreground">{k}</span>
      <span className="text-right">{children}</span>
    </div>
  );
}

function Empty({ text }) {
  return <div className="rounded-xl border border-border bg-card p-10 text-center text-sm text-muted-foreground">{text}</div>;
}
