import { useCallback, useEffect, useRef, useState } from "react";
import { useLocation } from "react-router-dom";
import { api } from "@/lib/api";
import { Dialog, DialogContent, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Button } from "@/components/ui/button";
import { CalendarCheck, RefreshCw, Sun, Sunrise, Inbox } from "lucide-react";
import { AgendaItem } from "./AgendaItem";
import { AGENDA_SEEN_KEY, OPEN_AGENDA_EVENT, TODAY_SECTIONS, TOMORROW_SECTIONS, fmtLongDate } from "./agendaMeta";

const EMPTY = { today: {}, tomorrow: {}, counts: { today: 0, tomorrow: 0, total: 0, today_open: 0, today_completed: 0, overdue: 0, pending: 0 }, staff: [], is_admin: false };

function Section({ sec, items, onChanged, onClose }) {
  if (!items?.length) return null;
  return (
    <section data-testid={`agenda-section-${sec.key}`}>
      <div className="flex items-baseline justify-between mb-2">
        <h4 className={`text-[11px] uppercase tracking-[0.2em] font-semibold ${sec.danger ? "text-red-600" : "text-brand"}`}>{sec.label} <span className="ml-1 text-muted-foreground font-normal normal-case tracking-normal">({items.length})</span></h4>
        {sec.hint && <span className="text-[10px] text-muted-foreground hidden sm:inline">{sec.hint}</span>}
      </div>
      <div className="space-y-2">{items.map((it) => <AgendaItem key={it.key} item={it} onChanged={onChanged} onClose={onClose} />)}</div>
    </section>
  );
}

function Stat({ label, value, cls, testid }) {
  return <div className={`rounded-md px-3 py-2 ${cls}`} data-testid={testid}><div className="text-xl font-semibold leading-none">{value}</div><div className="text-[10px] uppercase tracking-widest mt-1 opacity-80">{label}</div></div>;
}

export function DailyAgendaPopup({ user, onCount }) {
  const [open, setOpen] = useState(false);
  const [data, setData] = useState(EMPTY);
  const [staff, setStaff] = useState("all");
  const [showSnoozed, setShowSnoozed] = useState(false);
  const [loading, setLoading] = useState(false);
  const location = useLocation();
  const timer = useRef(null);

  const load = useCallback(async (sid = staff, snoozed = showSnoozed) => {
    if (!user || user === false) return;
    setLoading(true);
    try {
      const filtered = sid && sid !== "all";
      const { data: d } = await api.get("/daily-agenda", { params: { ...(filtered ? { staff_id: sid } : {}), ...(snoozed ? { include_snoozed: true } : {}) } });
      setData(d);
      if (!filtered) onCount?.(d.counts);
    } catch { /* keep last */ } finally { setLoading(false); }
  }, [user, staff, showSnoozed, onCount]);

  // Auto-open once per login session (after the admin notice, if any); reopen via dashboard/header event
  useEffect(() => {
    if (!user || user === false) return;
    const h = () => setOpen(true);
    const auto = () => {
      if (sessionStorage.getItem(AGENDA_SEEN_KEY(user.id))) return;
      sessionStorage.setItem(AGENDA_SEEN_KEY(user.id), "1");
      setOpen(true);
    };
    window.addEventListener(OPEN_AGENDA_EVENT, h);
    if (window.__noticeDone) auto();
    else window.addEventListener("notice-popup-done", auto);
    return () => { window.removeEventListener(OPEN_AGENDA_EVENT, h); window.removeEventListener("notice-popup-done", auto); };
  }, [user]);

  useEffect(() => { load(); }, [load, location.pathname]);

  // Live refresh: every 30s while open, every 2 min in the background
  useEffect(() => {
    clearInterval(timer.current);
    timer.current = setInterval(() => load(), open ? 30000 : 120000);
    return () => clearInterval(timer.current);
  }, [open, load]);

  const c = data.counts || EMPTY.counts;
  const sections = (tab) => (tab === "today" ? TODAY_SECTIONS : TOMORROW_SECTIONS).map((s) => ({ s, items: (data[tab] || {})[s.key] || [] }));
  const empty = (tab) => sections(tab).every((x) => !x.items.length);
  const close = () => setOpen(false);

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogContent className="max-w-3xl p-0 gap-0 overflow-hidden flex flex-col max-h-[92vh]" data-testid="daily-agenda-popup">
        <div className="bg-[#06213E] text-white px-5 py-4 sm:px-6">
          <div className="flex items-start justify-between gap-3 pr-8">
            <div>
              <div className="text-[10px] uppercase tracking-[0.28em] text-gold-light inline-flex items-center gap-1.5"><CalendarCheck size={12} />Daily Reminder</div>
              <DialogTitle className="font-display text-xl sm:text-2xl leading-tight mt-1" data-testid="agenda-title">Hello {user?.name?.split(" ")[0]}, here's your agenda</DialogTitle>
              <DialogDescription className="text-white/60 text-xs mt-0.5" data-testid="agenda-date">{fmtLongDate(data.today_ist)} · Asia/Kolkata</DialogDescription>
            </div>
            <Button variant="ghost" size="icon" className="text-white/70 hover:text-white hover:bg-white/10 shrink-0" onClick={() => load()} data-testid="agenda-refresh"><RefreshCw size={15} className={loading ? "animate-spin" : ""} /></Button>
          </div>
          <div className="grid grid-cols-3 sm:grid-cols-5 gap-2 mt-4">
            <Stat label="Total" value={c.total} cls="bg-white/10 text-white" testid="agenda-count-total" />
            <Stat label="Today" value={c.today} cls="bg-gold text-brand-900" testid="agenda-count-today" />
            <Stat label="Tomorrow" value={c.tomorrow} cls="bg-white/10 text-white" testid="agenda-count-tomorrow" />
            <Stat label="Overdue" value={c.overdue} cls="bg-red-500/90 text-white" testid="agenda-count-overdue" />
            <Stat label="Done today" value={c.today_completed} cls="bg-emerald-500/90 text-white" testid="agenda-count-completed" />
          </div>
          {data.is_admin && (
            <div className="mt-3 flex items-center gap-2">
              <span className="text-[10px] uppercase tracking-widest text-white/60">Staff</span>
              <Select value={staff} onValueChange={(v) => { setStaff(v); load(v); }}>
                <SelectTrigger className="h-8 w-[220px] bg-white/10 border-white/20 text-white text-xs" data-testid="agenda-staff-filter"><SelectValue placeholder="All staff" /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All staff</SelectItem>
                  {(data.staff || []).map((s) => <SelectItem key={s.id} value={s.id} data-testid={`agenda-staff-opt-${s.id}`}>{s.name} <span className="text-muted-foreground">· {s.role.replace(/_/g, " ")}</span></SelectItem>)}
                </SelectContent>
              </Select>
            </div>
          )}
        </div>

        <Tabs defaultValue="today" className="flex-1 min-h-0 flex flex-col">
          <TabsList className="mx-4 sm:mx-6 mt-3 grid grid-cols-2 w-auto">
            <TabsTrigger value="today" className="gap-1.5 data-[state=active]:bg-brand data-[state=active]:text-white" data-testid="agenda-tab-today"><Sun size={14} />Today <span className="ml-1 text-[10px] rounded-full bg-black/10 px-1.5">{c.today}</span></TabsTrigger>
            <TabsTrigger value="tomorrow" className="gap-1.5 data-[state=active]:bg-brand data-[state=active]:text-white" data-testid="agenda-tab-tomorrow"><Sunrise size={14} />Tomorrow <span className="ml-1 text-[10px] rounded-full bg-black/10 px-1.5">{c.tomorrow}</span></TabsTrigger>
          </TabsList>
          {["today", "tomorrow"].map((tab) => (
            <TabsContent key={tab} value={tab} className="flex-1 min-h-0 overflow-y-auto px-4 sm:px-6 py-4 space-y-5 mt-0" data-testid={`agenda-panel-${tab}`}>
              {empty(tab) ? (
                <div className="py-14 text-center text-muted-foreground" data-testid={`agenda-empty-${tab}`}>
                  <Inbox size={34} className="mx-auto mb-3 opacity-40" />
                  <div className="font-medium text-foreground">{tab === "today" && c.snoozed > 0 && !showSnoozed ? "All items snoozed" : "No Tasks Scheduled"}</div>
                  <div className="text-xs mt-1">{tab === "today" && c.snoozed > 0 && !showSnoozed ? <>{c.snoozed} snoozed item{c.snoozed === 1 ? "" : "s"} hidden · <button type="button" className="underline text-brand" onClick={() => { setShowSnoozed(true); load(staff, true); }} data-testid="agenda-empty-show-snoozed">show them</button></> : <>Nothing on the list for {tab}. Enjoy the breathing room.</>}</div>
                </div>
              ) : sections(tab).map(({ s, items }) => <Section key={s.key} sec={s} items={items} onChanged={() => load()} onClose={close} />)}
            </TabsContent>
          ))}
        </Tabs>

        <div className="border-t border-border px-4 sm:px-6 py-3 flex items-center justify-between gap-2 bg-muted/40">
          <span className="text-[11px] text-muted-foreground flex items-center gap-2 flex-wrap">
            <span className="hidden sm:inline">Overdue in red · completed in green · pending in orange</span>
            {(c.snoozed > 0 || showSnoozed) && <button type="button" onClick={() => { setShowSnoozed(!showSnoozed); load(staff, !showSnoozed); }} className="underline text-brand" data-testid="agenda-toggle-snoozed">{showSnoozed ? "Hide snoozed" : `${c.snoozed} snoozed · show`}</button>}
          </span>
          <Button onClick={close} className="bg-brand text-white hover:bg-brand-600" data-testid="agenda-close">Continue to CRM</Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
