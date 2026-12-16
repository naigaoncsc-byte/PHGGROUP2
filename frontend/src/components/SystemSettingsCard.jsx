import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { confirmDelete } from "@/lib/confirmDelete";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { Megaphone, Plus, Trash2, Eye, EyeOff, Clock, TimerReset } from "lucide-react";
import { toast } from "sonner";
import { useAuth } from "@/context/AuthContext";

export default function SystemSettingsCard() {
  const { user } = useAuth();
  const isSuperAdmin = user?.role === "super_admin";
  const canEditSettings = ["super_admin", "admin"].includes(user?.role);
  const [notices, setNotices] = useState([]);
  const [dlgOpen, setDlgOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState({ title: "", body: "", active: true });
  const [cutoff, setCutoff] = useState("10:00");
  const [savingCutoff, setSavingCutoff] = useState(false);
  const [autoT, setAutoT] = useState(null);
  const [routing, setRouting] = useState(null);
  const [staffPool, setStaffPool] = useState([]);
  const saveRouting = async (patch) => {
    try { const { data } = await api.put("/settings/lead-routing", patch); setRouting(data); toast.success("Lead routing saved"); } catch (e) { toast.error(e.response?.data?.detail || "Could not save"); }
  };
  const saveAutoT = async (patch) => {
    const next = { ...autoT, ...patch };
    try { const { data } = await api.put("/settings/lead-auto-transfer", { enabled: next.enabled, minutes: next.minutes, target: next.target || "manager" }); setAutoT(data); toast.success(data.enabled ? `Auto-transfer ON · ${data.minutes} min` : "Auto-transfer OFF"); }
    catch (e) { toast.error(e.response?.data?.detail || "Save failed"); }
  };

  const load = async () => {
    if (isSuperAdmin) {
      try { const { data } = await api.get("/notices"); setNotices(data); } catch { setNotices([]); }
    }
    try { const { data } = await api.get("/settings/system"); setCutoff(data.late_cutoff_time || "10:00"); } catch {}
    if (canEditSettings) { try { const { data } = await api.get("/settings/lead-auto-transfer"); setAutoT(data); } catch {} }
    if (canEditSettings) { try { const [{ data }, s] = await Promise.all([api.get("/settings/lead-routing"), api.get("/staff/eligible-for-leads")]); setRouting(data); setStaffPool(s.data.items || s.data || []); } catch {} }
  };
  useEffect(() => { load(); /* eslint-disable-next-line */ }, []);

  const openNew = () => { setEditing(null); setForm({ title: "", body: "", active: true }); setDlgOpen(true); };
  const openEdit = (n) => { setEditing(n); setForm({ title: n.title, body: n.body, active: n.active }); setDlgOpen(true); };

  const submitNotice = async (e) => {
    e.preventDefault();
    if (!form.title.trim() || !form.body.trim()) { toast.error("Title and body required"); return; }
    try {
      if (editing) await api.patch(`/notices/${editing.id}`, form);
      else await api.post("/notices", form);
      toast.success(editing ? "Notice updated" : "Notice published");
      setDlgOpen(false);
      load();
    } catch (e) { toast.error(e.response?.data?.detail || "Failed"); }
  };

  const del = async (n) => {
    if (!(await confirmDelete("Notices", `Delete notice "${n.title}"?`))) return;
    await api.delete(`/notices/${n.id}`);
    toast.success("Deleted"); load();
  };

  const saveCutoff = async () => {
    setSavingCutoff(true);
    try {
      await api.patch("/settings/system", { late_cutoff_time: cutoff });
      toast.success(`Late cutoff set to ${cutoff} IST`);
    } catch (e) { toast.error(e.response?.data?.detail || "Failed"); }
    finally { setSavingCutoff(false); }
  };

  return (
    <div className="grid md:grid-cols-2 gap-6">
      {/* Notice publisher */}
      {isSuperAdmin && (
        <div className="rounded-xl border border-border bg-card p-6" data-testid="notices-card">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <Megaphone size={16} className="text-gold-dark" />
              <div className="text-[10px] uppercase tracking-[0.24em] text-brand">Important notice</div>
            </div>
            <Button size="sm" onClick={openNew} className="bg-brand text-white hover:bg-brand-600" data-testid="new-notice-btn"><Plus size={12} className="mr-1" />New</Button>
          </div>
          <p className="text-xs text-muted-foreground mb-3">Publish a notice that pops up on every user's first screen after login. Only one notice is active at a time.</p>
          {notices.length === 0 ? (
            <div className="rounded-lg border border-dashed border-border p-6 text-center text-sm text-muted-foreground">No notices yet.</div>
          ) : (
            <ul className="space-y-2">
              {notices.map((n) => (
                <li key={n.id} className={`rounded-lg border p-3 flex items-start gap-2 ${n.active ? "border-gold bg-gold/5" : "border-border bg-muted/30"}`} data-testid={`notice-${n.id}`}>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="font-medium text-sm truncate">{n.title}</span>
                      {n.active && <span className="text-[9px] uppercase tracking-widest bg-gold text-brand-900 px-1.5 py-0.5 rounded">Active</span>}
                    </div>
                    <p className="text-xs text-muted-foreground line-clamp-2 mt-0.5">{n.body}</p>
                  </div>
                  <Button variant="ghost" size="sm" onClick={() => openEdit(n)}>{n.active ? <Eye size={13} /> : <EyeOff size={13} />}</Button>
                  <Button data-perm="delete" variant="ghost" size="sm" onClick={() => del(n)}><Trash2 size={13} className="text-destructive" /></Button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {/* Late cutoff */}
      {canEditSettings && (
        <div className="rounded-xl border border-border bg-card p-6" data-testid="late-cutoff-card">
          <div className="flex items-center gap-2 mb-3">
            <Clock size={16} className="text-brand" />
            <div className="text-[10px] uppercase tracking-[0.24em] text-brand">Attendance</div>
          </div>
          <div className="font-display text-lg mb-1">Late cutoff time (IST)</div>
          <p className="text-xs text-muted-foreground mb-4">Staff logging in after this time are auto-marked <strong className="text-amber-800">late</strong> instead of present. Format HH:MM in 24-hour IST.</p>
          <div className="flex gap-2 items-center">
            <Input type="time" value={cutoff} onChange={(e) => setCutoff(e.target.value)} className="w-40" data-testid="cutoff-input" />
            <Button onClick={saveCutoff} disabled={savingCutoff} className="bg-brand text-white hover:bg-brand-600" data-testid="cutoff-save">{savingCutoff ? "Saving…" : "Save"}</Button>
          </div>
        </div>
      )}

      {canEditSettings && autoT && (
        <div className="rounded-xl border border-border bg-card p-5" data-testid="auto-transfer-card">
          <div className="flex items-center gap-2 text-[10px] uppercase tracking-[0.24em] text-brand mb-1"><TimerReset size={12} />Lead auto-transfer</div>
          <div className="font-display text-lg mb-1">Automatic lead transfer timer</div>
          <p className="text-xs text-muted-foreground mb-4">If the assigned employee makes no <strong>qualifying contact</strong> (answered call, meeting, customer reply) within the window after assignment, the lead moves to their reporting manager (or the Admin pool). Stage changes and future appointments do not count. Applies only to leads assigned after switching on.</p>
          <div className="flex flex-wrap items-center gap-3">
            <label className="inline-flex items-center gap-2 text-sm"><input type="checkbox" className="h-4 w-4" checked={!!autoT.enabled} onChange={(e) => saveAutoT({ enabled: e.target.checked })} data-testid="auto-transfer-enabled" />{autoT.enabled ? "ON" : "OFF"}</label>
            <select value={autoT.minutes} onChange={(e) => saveAutoT({ minutes: Number(e.target.value) })} className="h-9 rounded-md border border-border bg-background px-2 text-sm" data-testid="auto-transfer-minutes"><option value={5}>5 minutes</option><option value={10}>10 minutes</option><option value={15}>15 minutes</option><option value={30}>30 minutes</option><option value={60}>1 hour</option></select>
            <select value={autoT.target || "manager"} onChange={(e) => saveAutoT({ target: e.target.value })} className="h-9 rounded-md border border-border bg-background px-2 text-sm" data-testid="auto-transfer-target"><option value="manager">To reporting manager</option><option value="unassign">To Admin pool (unassign)</option></select>
            <span className="text-xs text-muted-foreground">Transfers today: {autoT.transfers_today ?? 0}{autoT.last_run_at ? ` · last check ${new Date(autoT.last_run_at).toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit" })}` : ""}</span>
          </div>
        </div>
      )}

      {canEditSettings && routing && (
        <div className="rounded-xl border border-border bg-card p-5" data-testid="lead-routing-card">
          <div className="flex items-center gap-2 text-[10px] uppercase tracking-[0.24em] text-brand mb-1"><TimerReset size={12} />Lead routing · round robin</div>
          <div className="font-display text-lg mb-1">Auto-assign new Meta &amp; website leads to on-duty staff</div>
          <p className="text-xs text-muted-foreground mb-4">Each new lead goes to the pool member who is <strong>logged in right now</strong> and received a routed lead longest ago, so someone always gets the beep. If nobody is on duty it goes to the fallback assignee, otherwise it stays in the Admin pool (Admins get the alert).</p>
          <div className="flex flex-wrap items-center gap-3">
            <label className="inline-flex items-center gap-2 text-sm"><input type="checkbox" className="h-4 w-4" checked={!!routing.round_robin_enabled} onChange={(e) => saveRouting({ round_robin_enabled: e.target.checked })} data-testid="routing-enabled" />{routing.round_robin_enabled ? "ON" : "OFF"}</label>
            {[["sales_executive", "Sales executives"], ["telecaller", "Telecallers"], ["team_leader", "Team leaders"], ["reception", "Reception"]].map(([k, l]) => (
              <label key={k} className="inline-flex items-center gap-1 text-xs"><input type="checkbox" checked={routing.pool_roles.includes(k)} onChange={(e) => saveRouting({ pool_roles: e.target.checked ? [...routing.pool_roles, k] : routing.pool_roles.filter((x) => x !== k) })} data-testid={`routing-role-${k}`} />{l}</label>
            ))}
            {[["meta", "Meta leads"], ["website", "Website leads"]].map(([k, l]) => (
              <label key={k} className="inline-flex items-center gap-1 text-xs"><input type="checkbox" checked={routing.sources.includes(k)} onChange={(e) => saveRouting({ sources: e.target.checked ? [...routing.sources, k] : routing.sources.filter((x) => x !== k) })} data-testid={`routing-source-${k}`} />{l}</label>
            ))}
            <select value={routing.fallback_assignee_id || ""} onChange={(e) => saveRouting({ fallback_assignee_id: e.target.value })} className="h-9 rounded-md border border-border bg-background px-2 text-sm" data-testid="routing-fallback"><option value="">Fallback: Admin pool (unassigned)</option>{staffPool.map((u) => <option key={u.id} value={u.id}>Fallback: {u.name}</option>)}</select>
            <select value={routing.miss_minutes} onChange={(e) => saveRouting({ miss_minutes: Number(e.target.value) })} className="h-9 rounded-md border border-border bg-background px-2 text-sm" data-testid="routing-miss"><option value={5}>Miss after 5 min</option><option value={10}>Miss after 10 min</option><option value={15}>Miss after 15 min</option><option value={30}>Miss after 30 min</option><option value={60}>Miss after 1 hour</option></select>
            <label className="inline-flex items-center gap-2 text-sm"><input type="checkbox" className="h-4 w-4" checked={routing.escalation_enabled !== false} onChange={(e) => saveRouting({ escalation_enabled: e.target.checked })} data-testid="routing-escalation" />Escalate missed leads to the logged-in reporting manager (beep)</label>
            <label className="inline-flex items-center gap-2 text-sm"><input type="checkbox" className="h-4 w-4" checked={!!routing.require_attendance} onChange={(e) => saveRouting({ require_attendance: e.target.checked })} data-testid="routing-attendance" />Only staff checked in on Attendance today</label>
            <label className="inline-flex items-center gap-2 text-sm"><input type="checkbox" className="h-4 w-4" checked={!!routing.escalation_transfer_enabled} onChange={(e) => saveRouting({ escalation_transfer_enabled: e.target.checked })} data-testid="routing-esc-transfer" />Move the lead to the online manager after</label>
            <select value={routing.escalation_transfer_after || 2} disabled={!routing.escalation_transfer_enabled} onChange={(e) => saveRouting({ escalation_transfer_after: Number(e.target.value) })} className="h-9 rounded-md border border-border bg-background px-2 text-sm" data-testid="routing-esc-after"><option value={1}>1 miss in a day</option><option value={2}>2 misses in a day</option><option value={3}>3 misses in a day</option></select>
          </div>
          <div className="mt-3 text-xs text-muted-foreground" data-testid="routing-on-duty">On duty now ({routing.on_duty.length}): {routing.on_duty.length ? routing.on_duty.map((u) => u.name).join(", ") : "nobody from the pool is logged in"} · routed today: {routing.routed_today} · escalated today: {routing.escalated_today}{routing.require_attendance && routing.logged_in_not_checked_in?.length ? <span className="text-amber-700"> · logged in but not checked in (skipped): {routing.logged_in_not_checked_in.map((u) => u.name).join(", ")}</span> : null}</div>
          <div className="mt-3 flex flex-wrap items-center gap-3 border-t border-border pt-3" data-testid="weekly-report-row">
            <label className="inline-flex items-center gap-2 text-sm"><input type="checkbox" className="h-4 w-4" checked={routing.weekly_report_enabled !== false} onChange={(e) => saveRouting({ weekly_report_enabled: e.target.checked })} data-testid="routing-weekly" />Email the weekly Excel report every Monday 09:00 IST</label>
            <Button size="sm" variant="outline" onClick={async () => { try { const { data } = await api.post("/lead-response-report/send-weekly"); data.sent ? toast.success(`Report sent to ${data.recipients} admin${data.recipients === 1 ? "" : "s"}`) : toast.error(`Not sent: ${data.reason}`); const r = await api.get("/settings/lead-routing"); setRouting(r.data); } catch (e) { toast.error(e.response?.data?.detail || "Could not send"); } }} data-testid="routing-weekly-send">Send now</Button>
            <input className="h-9 min-w-[320px] flex-1 rounded-md border border-border bg-background px-2 text-sm" defaultValue={(routing.weekly_report_recipients || []).join(", ")} key={(routing.weekly_report_recipients || []).join(",")} placeholder="Recipient emails, comma separated" onBlur={(e) => { const list = e.target.value.split(/[,\s]+/).map((x) => x.trim()).filter(Boolean); if (list.join(",") !== (routing.weekly_report_recipients || []).join(",")) saveRouting({ weekly_report_recipients: list }); }} data-testid="routing-weekly-recipients" />
            <span className="text-[11px] text-muted-foreground">{routing.weekly_report_last_sent_at ? ` · last sent ${new Date(routing.weekly_report_last_sent_at).toLocaleString("en-IN", { timeZone: "Asia/Kolkata" })}` : ""}{routing.weekly_report_last_status && routing.weekly_report_last_status !== "sent" ? ` · ${routing.weekly_report_last_status}` : ""}</span>
            <div className="basis-full flex flex-wrap items-center gap-2 mt-1" data-testid="routing-daily-health-row">
              <label className="inline-flex items-center gap-2 text-sm"><input type="checkbox" className="h-4 w-4" checked={routing.daily_health_enabled !== false} onChange={(e) => saveRouting({ daily_health_enabled: e.target.checked })} data-testid="routing-daily-health" />Morning push-health email daily 08:30 IST (staff without phone · unreached leads · missed follow-ups)</label>
              <Button size="sm" variant="outline" onClick={async () => { try { const { data } = await api.post("/push/health-report/send-now"); data.sent ? toast.success(`Health email sent to ${data.recipients} admin${data.recipients === 1 ? "" : "s"} · ${data.counts.no_phone} without phone, ${data.counts.unreached} unreached, ${data.counts.missed_followups} missed follow-ups`) : toast.error(`Not sent: ${data.reason}`); const r = await api.get("/settings/lead-routing"); setRouting(r.data); } catch (e) { toast.error(e.response?.data?.detail || "Could not send"); } }} data-testid="routing-daily-health-send">Send now</Button>
              <span className="text-[11px] text-muted-foreground">{routing.daily_health_last_sent_at ? `last sent ${new Date(routing.daily_health_last_sent_at).toLocaleString("en-IN", { timeZone: "Asia/Kolkata" })}` : "uses the same recipient list"}{routing.daily_health_last_status && routing.daily_health_last_status !== "sent" ? ` · ${routing.daily_health_last_status}` : ""}</span>
            </div>
            <div className="basis-full flex flex-wrap items-center gap-2 mt-1" data-testid="routing-staff-overdue-row">
              <label className="inline-flex items-center gap-2 text-sm"><input type="checkbox" className="h-4 w-4" checked={routing.staff_overdue_push_enabled !== false} onChange={(e) => saveRouting({ staff_overdue_push_enabled: e.target.checked })} data-testid="routing-staff-overdue" />Morning phone push to each staff member with their own overdue follow-ups, daily 09:00 IST</label>
              <Button size="sm" variant="outline" onClick={async () => { try { const { data } = await api.post("/push/overdue-followups/send-now"); data.staff_with_overdue ? toast.success(`Pushed to ${data.staff_delivered} of ${data.staff_with_overdue} staff (${data.followups} overdue follow-ups)`) : toast.info(data.reason); const r = await api.get("/settings/lead-routing"); setRouting(r.data); } catch (e) { toast.error(e.response?.data?.detail || "Could not send"); } }} data-testid="routing-staff-overdue-send">Send now</Button>
              <span className="text-[11px] text-muted-foreground">{routing.staff_overdue_push_last?.at ? `last run ${new Date(routing.staff_overdue_push_last.at).toLocaleString("en-IN", { timeZone: "Asia/Kolkata" })} · ${routing.staff_overdue_push_last.staff_delivered}/${routing.staff_overdue_push_last.staff_with_overdue} staff reached` : "only staff with phone alerts on receive it"}</span>
            </div>
            <div className="basis-full flex flex-wrap items-center gap-2 mt-1" data-testid="routing-noon-check-row">
              <label className="inline-flex items-center gap-2 text-sm"><input type="checkbox" className="h-4 w-4" checked={routing.noon_check_enabled !== false} onChange={(e) => saveRouting({ noon_check_enabled: e.target.checked })} data-testid="routing-noon-check" />Noon check 12:30 IST — push managers &amp; admins the staff who still have overdue follow-ups</label>
              <Button size="sm" variant="outline" onClick={async () => { try { const { data } = await api.post("/push/noon-check/send-now"); data.managers ? toast.success(`Noon check pushed to ${data.delivered} of ${data.managers} managers · ${data.staff_overdue} staff / ${data.followups} overdue`) : toast.info(data.reason); const r = await api.get("/settings/lead-routing"); setRouting(r.data); } catch (e) { toast.error(e.response?.data?.detail || "Could not send"); } }} data-testid="routing-noon-check-send">Send now</Button>
              <span className="text-[11px] text-muted-foreground">{routing.noon_check_last?.at ? `last run ${new Date(routing.noon_check_last.at).toLocaleString("en-IN", { timeZone: "Asia/Kolkata" })} · ${routing.noon_check_last.delivered}/${routing.noon_check_last.managers} managers reached · ${routing.noon_check_last.staff_overdue} staff with overdue` : "each manager sees only their own team"}</span>
            </div>
          </div>
          <p className="mt-2 text-[11px] text-muted-foreground">When a lead alert gets no call / WhatsApp / open within the miss window, the assignee's reporting manager who is <strong>currently logged in</strong> (walking up the chain) gets a beep; if no manager is online, Admins get it. Ownership of the lead is unchanged — the auto-transfer timer above handles reassignment.</p>
        </div>
      )}

      <Dialog open={dlgOpen} onOpenChange={setDlgOpen}>
        <DialogContent>
          <DialogHeader><DialogTitle className="font-display text-2xl">{editing ? "Edit notice" : "New notice"}</DialogTitle></DialogHeader>
          <form onSubmit={submitNotice} className="space-y-3">
            <div><Label>Title</Label><Input required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} data-testid="n-title" placeholder="e.g. Office closed on Aug 15" /></div>
            <div><Label>Message</Label><Textarea required rows={5} value={form.body} onChange={(e) => setForm({ ...form, body: e.target.value })} data-testid="n-body" placeholder="Details staff will see on login…" /></div>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={form.active} onChange={(e) => setForm({ ...form, active: e.target.checked })} data-testid="n-active" />
              Show as active notice (deactivates any other active notice)
            </label>
            <DialogFooter>
              <Button variant="outline" type="button" onClick={() => setDlgOpen(false)}>Cancel</Button>
              <Button type="submit" className="bg-brand text-white hover:bg-brand-600" data-testid="n-submit">{editing ? "Update" : "Publish"}</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
