import { useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { Calendar as CalIcon, ChevronLeft, ChevronRight, Phone, Mail, Flame, AlertTriangle, User as UserIcon, ShieldAlert } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useAuth } from "@/context/AuthContext";
import { Link } from "react-router-dom";

const STAGE_COLOR = {
  new: "bg-brand-50 text-brand border-brand/30",
  contacted: "bg-blue-100 text-blue-800 border-blue-200",
  qualified: "bg-emerald-100 text-emerald-800 border-emerald-200",
  site_visit: "bg-amber-100 text-amber-800 border-amber-200",
  negotiation: "bg-purple-100 text-purple-800 border-purple-200",
  converted: "bg-gold/20 text-gold-dark border-gold/40",
  lost: "bg-red-100 text-red-700 border-red-200",
};
const TEMP_DOT = { cold: "bg-sky-400", warm: "bg-amber-400", hot: "bg-red-500" };

function pad(n) { return String(n).padStart(2, "0"); }
function isoDate(d) { return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`; }
function daysInMonth(y, m) { return new Date(y, m + 1, 0).getDate(); }
function monthLabel(y, m) {
  return new Date(y, m, 1).toLocaleString("en-IN", { month: "long", year: "numeric" });
}

export default function AdminCalendar() {
  const { user } = useAuth();
  const now = new Date();
  const [year, setYear] = useState(now.getFullYear());
  const [month, setMonth] = useState(now.getMonth());
  const [assignedTo, setAssignedTo] = useState("all");
  const [staffOptions, setStaffOptions] = useState([]);
  const [data, setData] = useState({ events: [], by_date: {}, today: isoDate(new Date()), total: 0 });
  const [selectedDate, setSelectedDate] = useState(null);
  const [loading, setLoading] = useState(false);

  // Staff list (only visible to managers+)
  useEffect(() => {
    if (!user) return;
    if (["super_admin", "admin", "senior_manager", "manager", "hr", "accountant"].includes(user.role)) {
      api.get("/staff/eligible-for-leads").then((r) => setStaffOptions(r.data.items || [])).catch(() => {});
    }
  }, [user]);

  const range = useMemo(() => {
    const first = `${year}-${pad(month + 1)}-01`;
    const last = `${year}-${pad(month + 1)}-${pad(daysInMonth(year, month))}`;
    return { start: first, end: last };
  }, [year, month]);

  useEffect(() => {
    setLoading(true);
    const params = { start: range.start, end: range.end };
    if (assignedTo !== "all") params.assigned_to = assignedTo;
    api.get("/calendar/followups", { params })
      .then((r) => setData(r.data))
      .catch(() => setData({ events: [], by_date: {}, today: isoDate(new Date()), total: 0 }))
      .finally(() => setLoading(false));
  }, [range.start, range.end, assignedTo]);

  const gotoPrev = () => {
    if (month === 0) { setYear((y) => y - 1); setMonth(11); } else { setMonth((m) => m - 1); }
    setSelectedDate(null);
  };
  const gotoNext = () => {
    if (month === 11) { setYear((y) => y + 1); setMonth(0); } else { setMonth((m) => m + 1); }
    setSelectedDate(null);
  };
  const gotoToday = () => {
    const d = new Date();
    setYear(d.getFullYear()); setMonth(d.getMonth());
    setSelectedDate(isoDate(d));
  };

  // Build the calendar grid — 6 rows × 7 cols
  const gridDays = useMemo(() => {
    const firstDay = new Date(year, month, 1);
    const startWeekDay = firstDay.getDay(); // Sun=0
    const total = daysInMonth(year, month);
    const cells = [];
    // Leading blank days from prev month
    for (let i = 0; i < startWeekDay; i++) {
      const d = new Date(year, month, 1 - (startWeekDay - i));
      cells.push({ date: d, iso: isoDate(d), outside: true });
    }
    for (let i = 1; i <= total; i++) {
      const d = new Date(year, month, i);
      cells.push({ date: d, iso: isoDate(d), outside: false });
    }
    // Trailing days to fill 6 rows
    while (cells.length % 7 !== 0 || cells.length < 42) {
      const last = cells[cells.length - 1].date;
      const d = new Date(last); d.setDate(last.getDate() + 1);
      cells.push({ date: d, iso: isoDate(d), outside: d.getMonth() !== month });
    }
    return cells;
  }, [year, month]);

  const today = isoDate(new Date());
  const selectedEvents = selectedDate ? (data.by_date[selectedDate] || []) : [];

  if (user === undefined) return null;
  if (!user) return (
    <div className="rounded-xl border border-border bg-card p-10 text-center max-w-lg mx-auto">
      <ShieldAlert className="mx-auto text-destructive mb-3" size={28} />
      <div className="font-display text-2xl">Sign in required</div>
    </div>
  );

  // Aggregate metrics for the month
  const monthEvents = data.events || [];
  const overdueCount = monthEvents.filter((e) => e.is_overdue).length;
  const hotCount = monthEvents.filter((e) => e.temperature === "hot").length;
  const todayCount = (data.by_date[today] || []).length;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="text-[10px] uppercase tracking-[0.28em] text-brand mb-1 flex items-center gap-2"><CalIcon size={12} />Schedule</div>
          <h1 className="font-display text-4xl leading-tight">Follow-up Calendar</h1>
          <p className="text-sm text-muted-foreground mt-1">Every lead follow-up on one glass. Click a date to see who&apos;s on the hook.</p>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          {["super_admin", "admin", "senior_manager", "manager", "hr", "accountant"].includes(user.role) && (
            <Select value={assignedTo} onValueChange={setAssignedTo}>
              <SelectTrigger className="w-56" data-testid="cal-assignee-filter"><SelectValue placeholder="All staff" /></SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All staff</SelectItem>
                {staffOptions.map((s) => (
                  <SelectItem key={s.id} value={s.id}>{s.name} · {String(s.role || "").replace("_", " ")}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          )}
          <Button variant="outline" size="sm" onClick={gotoToday} data-testid="cal-today-btn">Today</Button>
        </div>
      </div>

      {/* KPI tiles */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div className="rounded-xl border border-border bg-card p-4">
          <div className="text-[10px] uppercase tracking-widest text-muted-foreground">This month</div>
          <div className="font-display text-3xl mt-1">{monthEvents.length}</div>
          <div className="text-xs text-muted-foreground mt-1">Total follow-ups</div>
        </div>
        <div className="rounded-xl border border-border bg-card p-4">
          <div className="text-[10px] uppercase tracking-widest text-muted-foreground">Today</div>
          <div className="font-display text-3xl mt-1 text-brand">{todayCount}</div>
          <div className="text-xs text-muted-foreground mt-1">Scheduled today</div>
        </div>
        <div className="rounded-xl border border-border bg-card p-4">
          <div className="text-[10px] uppercase tracking-widest text-muted-foreground">Hot leads</div>
          <div className="font-display text-3xl mt-1 text-red-600">{hotCount}</div>
          <div className="text-xs text-muted-foreground mt-1"><Flame size={11} className="inline" /> High priority</div>
        </div>
        <div className="rounded-xl border border-border bg-card p-4">
          <div className="text-[10px] uppercase tracking-widest text-muted-foreground">Overdue</div>
          <div className="font-display text-3xl mt-1 text-amber-600">{overdueCount}</div>
          <div className="text-xs text-muted-foreground mt-1"><AlertTriangle size={11} className="inline" /> Missed follow-ups</div>
        </div>
      </div>

      <div className="grid lg:grid-cols-3 gap-6">
        {/* Calendar grid */}
        <div className="lg:col-span-2 rounded-xl border border-border bg-card p-4 md:p-6" data-testid="calendar-grid">
          <div className="flex items-center justify-between mb-4">
            <Button variant="ghost" size="icon" onClick={gotoPrev} data-testid="cal-prev-btn"><ChevronLeft size={18} /></Button>
            <div className="font-display text-2xl">{monthLabel(year, month)}</div>
            <Button variant="ghost" size="icon" onClick={gotoNext} data-testid="cal-next-btn"><ChevronRight size={18} /></Button>
          </div>
          <div className="grid grid-cols-7 text-[10px] uppercase tracking-widest text-muted-foreground border-b border-border pb-2">
            {["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].map((d) => (
              <div key={d} className="text-center py-1">{d}</div>
            ))}
          </div>
          <div className="grid grid-cols-7 gap-1 mt-2">
            {gridDays.map((c) => {
              const events = data.by_date[c.iso] || [];
              const isToday = c.iso === today;
              const isSelected = c.iso === selectedDate;
              const hasHot = events.some((e) => e.temperature === "hot");
              return (
                <button
                  type="button"
                  key={c.iso + (c.outside ? "-o" : "")}
                  onClick={() => setSelectedDate(c.iso)}
                  className={`aspect-square rounded-lg border p-1.5 text-left flex flex-col transition
                    ${c.outside ? "bg-muted/30 border-transparent text-muted-foreground/60" : "border-border hover:border-brand hover:bg-brand/5"}
                    ${isToday ? "ring-2 ring-brand ring-offset-1" : ""}
                    ${isSelected ? "bg-brand/10 border-brand" : ""}
                  `}
                  data-testid={`cal-cell-${c.iso}`}
                >
                  <div className={`text-xs font-semibold ${isToday ? "text-brand" : ""}`}>{c.date.getDate()}</div>
                  {events.length > 0 && !c.outside && (
                    <div className="mt-auto flex items-center justify-between">
                      <div className="flex items-center gap-0.5">
                        {events.slice(0, 3).map((e, i) => (
                          <span key={i} className={`w-1.5 h-1.5 rounded-full ${TEMP_DOT[e.temperature] || "bg-muted"}`} />
                        ))}
                      </div>
                      <span className={`text-[10px] font-semibold ${hasHot ? "text-red-600" : "text-brand"}`}>{events.length}</span>
                    </div>
                  )}
                </button>
              );
            })}
          </div>
        </div>

        {/* Right panel — selected day details or upcoming */}
        <div className="rounded-xl border border-border bg-card p-6 min-h-[400px]" data-testid="calendar-details">
          <div className="flex items-center justify-between mb-4">
            <div>
              <div className="text-[10px] uppercase tracking-[0.24em] text-brand">Day view</div>
              <div className="font-display text-xl">
                {selectedDate ? new Date(selectedDate).toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long" }) : "Upcoming 7 days"}
              </div>
            </div>
            {selectedDate && (
              <Button variant="ghost" size="sm" onClick={() => setSelectedDate(null)}>Clear</Button>
            )}
          </div>

          {loading && <div className="text-sm text-muted-foreground py-10 text-center">Loading…</div>}

          {!loading && (
            <div className="space-y-3">
              {(selectedDate ? selectedEvents : monthEvents.filter((e) => e.date >= today).slice(0, 20)).map((ev) => (
                <div key={ev.id + ev.date} className={`rounded-lg border p-3 ${ev.is_overdue ? "border-red-300 bg-red-50/50" : "border-border"}`} data-testid={`cal-event-${ev.id}`}>
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2">
                        <span className={`w-2 h-2 rounded-full ${TEMP_DOT[ev.temperature] || "bg-muted"}`} />
                        <Link to="/admin/leads" className="font-medium hover:text-brand truncate">{ev.name}</Link>
                        {ev.is_overdue && <span className="text-[10px] uppercase tracking-widest text-red-600 font-semibold">Overdue</span>}
                      </div>
                      <div className="text-xs text-muted-foreground mt-1 truncate">{ev.interest || "General inquiry"}</div>
                      <div className="flex items-center gap-3 mt-2 text-xs text-muted-foreground">
                        {ev.phone && (
                          <a href={`tel:${ev.phone}`} className="hover:text-brand flex items-center gap-1"><Phone size={11} /> {ev.phone}</a>
                        )}
                        {ev.email && (
                          <a href={`mailto:${ev.email}`} className="hover:text-brand flex items-center gap-1"><Mail size={11} /> {ev.email}</a>
                        )}
                      </div>
                    </div>
                    <div className="text-right shrink-0">
                      <span className={`text-[10px] font-semibold px-2 py-0.5 rounded border ${STAGE_COLOR[ev.stage] || "bg-muted"}`}>
                        {String(ev.stage || "").replace(/_/g, " ")}
                      </span>
                      {!selectedDate && (
                        <div className="text-[10px] text-muted-foreground mt-1">{new Date(ev.date).toLocaleDateString("en-IN", { day: "2-digit", month: "short" })}</div>
                      )}
                      {ev.assigned_to_name && (
                        <div className="text-[10px] text-muted-foreground mt-1 flex items-center gap-1 justify-end"><UserIcon size={10} />{ev.assigned_to_name}</div>
                      )}
                    </div>
                  </div>
                </div>
              ))}
              {(selectedDate ? selectedEvents : monthEvents).length === 0 && (
                <div className="text-sm text-muted-foreground py-10 text-center border border-dashed border-border rounded-lg">
                  {selectedDate ? "No follow-ups on this day." : "No follow-ups scheduled this month."}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
