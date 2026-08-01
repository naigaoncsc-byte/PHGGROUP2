import { useEffect, useState } from "react";
import { api, formatCurrency } from "@/lib/api";
import { Building2, Users, UserCircle2, TrendingUp, Briefcase, ArrowUpRight, CalendarClock, IndianRupee, BellRing, Phone, FileClock, ScrollText, ListChecks, Video, MapPin, ArrowRight } from "lucide-react";
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, PieChart, Pie, Cell, CartesianGrid } from "recharts";
import WhatsAppTemplateSender from "@/components/WhatsAppTemplateSender";
import { Link } from "react-router-dom";

export default function Dashboard() {
  const [s, setS] = useState(null);
  const [reminders, setReminders] = useState([]);
  const [renewals, setRenewals] = useState([]);
  const [tasks, setTasks] = useState([]);
  const [meetings, setMeetings] = useState([]);
  useEffect(() => {
    api.get("/dashboard/stats").then((r) => setS(r.data));
    api.get("/leads/reminders/upcoming", { params: { days: 1 } }).then((r) => setReminders(r.data)).catch(() => setReminders([]));
    api.get("/legal/agreements/upcoming-renewals", { params: { days: 30 } })
      .then((r) => setRenewals(r.data?.items || []))
      .catch(() => setRenewals([]));
    api.get("/tasks", { params: { status: "open" } }).then((r) => setTasks((r.data || []).slice(0, 5))).catch(() => setTasks([]));
    api.get("/schedules").then((r) => setMeetings((r.data?.meetings || []).slice(0, 5))).catch(() => setMeetings([]));
  }, []);
  if (!s) return <div className="text-muted-foreground">Loading dashboard…</div>;

  const cards = [
    { icon: Building2, label: "Total Properties", value: s.total_properties, sub: `${s.active_listings} active`, testid: "stat-properties" },
    { icon: Users, label: "Total Leads", value: s.total_leads, sub: `${s.today_leads} today`, testid: "stat-leads" },
    { icon: BellRing, label: "Follow-ups Due", value: s.followups_upcoming ?? reminders.length, sub: "next 24 hours", testid: "stat-followups", highlight: (s.followups_upcoming ?? reminders.length) > 0 },
    { icon: FileClock, label: "Renewals Due", value: s.upcoming_renewals ?? renewals.length, sub: "next 30 days", testid: "stat-renewals", highlight: (s.upcoming_renewals ?? renewals.length) > 0 },
    { icon: UserCircle2, label: "Customers", value: s.total_customers, sub: "buyers, tenants, investors", testid: "stat-customers" },
    { icon: Briefcase, label: "Staff", value: s.total_staff, sub: "on payroll", testid: "stat-staff" },
    { icon: TrendingUp, label: "Converted Leads", value: s.converted_leads, sub: "lifetime", testid: "stat-conv" },
    { icon: IndianRupee, label: "Revenue Booked", value: formatCurrency(s.monthly_revenue), sub: "closed deals", testid: "stat-rev" },
  ];

  const pipeData = Object.entries(s.pipeline || {}).map(([k, v]) => ({ stage: k.replace("_", " "), count: v }));
  const typeData = Object.entries(s.property_types || {}).map(([k, v]) => ({ name: k, value: v }));
  const COLORS = ["#0F4C81", "#D4AF37", "#0C3D68", "#A8871F", "#4C87BC", "#E5C866", "#062035", "#83AED4"];

  return (
    <div className="space-y-8">
      <div>
        <div className="text-[10px] uppercase tracking-[0.28em] text-brand mb-1">Overview</div>
        <h1 className="font-display text-4xl leading-tight">Command dashboard</h1>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-7 gap-4">
        {cards.map((c) => (
          <div key={c.label} className={`rounded-xl border p-5 hover-lift ${c.highlight ? "border-gold bg-gold/5" : "border-border bg-card"}`} data-testid={c.testid}>
            <div className="flex items-start justify-between">
              <c.icon className={c.highlight ? "text-gold-dark" : "text-brand"} size={20} />
              <ArrowUpRight className="text-muted-foreground" size={14} />
            </div>
            <div className="mt-4 font-display text-3xl leading-none">{c.value}</div>
            <div className="text-[10px] uppercase tracking-[0.2em] text-muted-foreground mt-2">{c.label}</div>
            <div className="text-xs text-foreground/70 mt-1">{c.sub}</div>
          </div>
        ))}
      </div>

      {renewals.length > 0 && (
        <div className="rounded-xl border-2 border-brand bg-brand-50/40 p-4 md:p-6 overflow-hidden" data-testid="renewals-panel">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-lg bg-brand text-white grid place-items-center"><FileClock size={18} /></div>
              <div>
                <div className="text-[10px] uppercase tracking-[0.24em] text-brand">Agreement Renewals · next 30 days</div>
                <div className="font-display text-xl">Rent / Leave &amp; License expiring soon</div>
              </div>
            </div>
            <span className="text-xs uppercase tracking-widest bg-brand text-white px-3 py-1 rounded-full font-semibold" data-testid="renewals-count">{renewals.length} pending</span>
          </div>
          <div className="grid md:grid-cols-2 gap-3 min-w-0">
            {renewals.map((r) => {
              const typeLabel = r.agreement_type === "rent" ? "Rent" : "Leave & License";
              const days = r.days_left;
              const badge = r.is_overdue
                ? { label: `Expired ${Math.abs(days)}d ago`, cls: "bg-red-100 text-red-700 border border-red-200" }
                : days <= 7
                  ? { label: `${days}d left`, cls: "bg-red-100 text-red-700 border border-red-200" }
                  : days <= 30
                    ? { label: `${days}d left`, cls: "bg-amber-100 text-amber-800 border border-amber-200" }
                    : { label: `${days}d left`, cls: "bg-emerald-100 text-emerald-800 border border-emerald-200" };
              return (
                <Link
                  to="/admin/legal"
                  key={r.id}
                  className="rounded-lg bg-card border border-border p-4 flex items-start justify-between gap-3 hover:border-brand transition"
                  data-testid={`renewal-${r.id}`}
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <ScrollText size={13} className="text-brand shrink-0" />
                      <div className="font-medium truncate">{r.agreement_no}</div>
                      <span className="text-[10px] uppercase tracking-widest bg-brand-50 text-brand px-1.5 py-0.5 rounded shrink-0">{typeLabel}</span>
                    </div>
                    <div className="text-xs text-muted-foreground truncate mt-1">
                      {r.party_first_name} ↔ {r.party_second_name}
                    </div>
                    <div className="text-xs text-muted-foreground truncate mt-0.5">{r.property_address}</div>
                  </div>
                  <div className="shrink-0 flex flex-col items-end gap-1">
                    <span className={`text-[10px] px-2 py-0.5 rounded font-semibold ${badge.cls}`}>{badge.label}</span>
                    <span className="text-[10px] text-muted-foreground">Renew: {r.renewal_date}</span>
                    {r.party_second_mobile && (
                      <button
                        type="button"
                        onClick={(e) => { e.preventDefault(); e.stopPropagation(); window.location.href = `tel:${r.party_second_mobile}`; }}
                        className="text-brand hover:text-brand-600"
                        data-testid={`renewal-call-${r.id}`}
                        aria-label="Call tenant"
                      >
                        <Phone size={14} />
                      </button>
                    )}
                  </div>
                </Link>
              );
            })}
          </div>
        </div>
      )}

      {reminders.length > 0 && (
        <div className="rounded-xl border-2 border-gold bg-gold/5 p-4 md:p-6 overflow-hidden" data-testid="reminders-panel">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-lg bg-gold text-brand-900 grid place-items-center animate-pulse"><BellRing size={18} /></div>
              <div>
                <div className="text-[10px] uppercase tracking-[0.24em] text-gold-dark">Reminder · action needed</div>
                <div className="font-display text-xl">Follow-ups in the next 24 hours</div>
              </div>
            </div>
            <span className="text-xs uppercase tracking-widest bg-gold text-brand-900 px-3 py-1 rounded-full font-semibold">{reminders.length} pending</span>
          </div>
          <div className="grid md:grid-cols-2 gap-3 min-w-0">
            {reminders.map((l) => {
              const isToday = l.follow_up_date === new Date().toISOString().slice(0, 10);
              return (
                <div key={l.id} className="rounded-lg bg-card border border-border p-4 flex items-start justify-between gap-3" data-testid={`reminder-${l.id}`}>
                  <div className="min-w-0">
                    <div className="font-medium truncate">{l.name}</div>
                    <div className="text-xs text-muted-foreground truncate mt-0.5">{l.interest || "—"}</div>
                    <div className="text-[10px] uppercase tracking-widest text-gold-dark font-semibold mt-2">
                      {isToday ? "Call today" : "Call tomorrow"} · {l.follow_up_date}
                    </div>
                  </div>
                  <div className="shrink-0 flex flex-col items-end gap-1">
                    <a href={`tel:${l.phone}`} className="text-brand hover:text-brand-600" data-testid={`reminder-call-${l.id}`}><Phone size={16} /></a>
                    <WhatsAppTemplateSender lead={l} size="sm" variant="ghost" label="" testId={`reminder-wa-${l.id}`} />
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      <div className="grid lg:grid-cols-2 gap-6" data-testid="dashboard-productivity">
        <div className="rounded-xl border border-border bg-card p-4 md:p-6" data-testid="widget-my-tasks">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-3">
              <div className="w-9 h-9 rounded-lg bg-brand text-white grid place-items-center"><ListChecks size={16} /></div>
              <div>
                <div className="text-[10px] uppercase tracking-[0.24em] text-brand">Productivity</div>
                <div className="font-display text-lg">Open tasks</div>
              </div>
            </div>
            <Link to="/admin/tasks" className="text-xs text-brand hover:text-brand-600 flex items-center gap-1 font-semibold" data-testid="tasks-view-all">View all <ArrowRight size={12} /></Link>
          </div>
          {tasks.length === 0 ? (
            <div className="py-8 text-center text-sm text-muted-foreground">No open tasks. Enjoy the calm.</div>
          ) : (
            <ul className="space-y-2">
              {tasks.map((t) => (
                <li key={t.id} className={`flex items-start gap-2 p-2 rounded-md hover:bg-muted/40 ${t.is_overdue ? "bg-red-50/50" : ""}`} data-testid={`widget-task-${t.id}`}>
                  <div className={`w-1.5 h-1.5 mt-2 rounded-full shrink-0 ${t.priority === "high" ? "bg-red-500" : t.priority === "medium" ? "bg-amber-500" : "bg-sky-500"}`} />
                  <div className="flex-1 min-w-0">
                    <div className="text-sm font-medium truncate">{t.title}</div>
                    <div className="text-[10px] text-muted-foreground flex items-center gap-2 mt-0.5">
                      {t.due_date && <span className="flex items-center gap-0.5"><CalendarClock size={10} />{t.due_date}</span>}
                      {t.is_overdue && <span className="text-red-600 font-semibold uppercase tracking-widest">Overdue</span>}
                    </div>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
        <div className="rounded-xl border border-border bg-card p-4 md:p-6" data-testid="widget-meetings">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-3">
              <div className="w-9 h-9 rounded-lg bg-gold text-brand-900 grid place-items-center"><Video size={16} /></div>
              <div>
                <div className="text-[10px] uppercase tracking-[0.24em] text-gold-dark">Schedule</div>
                <div className="font-display text-lg">Upcoming meetings</div>
              </div>
            </div>
            <Link to="/admin/meetings" className="text-xs text-brand hover:text-brand-600 flex items-center gap-1 font-semibold" data-testid="meetings-view-all">View all <ArrowRight size={12} /></Link>
          </div>
          {meetings.length === 0 ? (
            <div className="py-8 text-center text-sm text-muted-foreground">No meetings scheduled yet.</div>
          ) : (
            <ul className="space-y-2">
              {meetings.map((m) => (
                <li key={m.id} className="flex items-start gap-2 p-2 rounded-md hover:bg-muted/40" data-testid={`widget-meeting-${m.id}`}>
                  <div className="w-1.5 h-1.5 mt-2 rounded-full bg-gold shrink-0" />
                  <div className="flex-1 min-w-0">
                    <div className="text-sm font-medium truncate">{m.title}</div>
                    <div className="text-[10px] text-muted-foreground flex items-center gap-2 mt-0.5">
                      <span className="flex items-center gap-0.5"><CalendarClock size={10} />{m.date}{m.time && ` · ${m.time}`}</span>
                      {m.location && <span className="flex items-center gap-0.5 truncate"><MapPin size={10} />{m.location}</span>}
                    </div>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      <div className="grid lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 rounded-xl border border-border bg-card p-6" data-testid="chart-pipeline">
          <div className="flex items-center justify-between mb-4">
            <div>
              <div className="text-[10px] uppercase tracking-[0.24em] text-brand">Lead Pipeline</div>
              <div className="font-display text-xl">Conversion funnel</div>
            </div>
          </div>
          <div className="h-64">
            <ResponsiveContainer>
              <BarChart data={pipeData}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.15} />
                <XAxis dataKey="stage" fontSize={11} />
                <YAxis fontSize={11} />
                <Tooltip />
                <Bar dataKey="count" fill="#0F4C81" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
        <div className="rounded-xl border border-border bg-card p-6" data-testid="chart-types">
          <div className="text-[10px] uppercase tracking-[0.24em] text-brand">Portfolio Mix</div>
          <div className="font-display text-xl">Property types</div>
          <div className="h-64">
            {typeData.length > 0 ? (
              <ResponsiveContainer>
                <PieChart>
                  <Pie data={typeData} dataKey="value" nameKey="name" outerRadius={80} innerRadius={40}>
                    {typeData.map((_, i) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            ) : <div className="text-sm text-muted-foreground grid place-items-center h-full">No data yet</div>}
          </div>
        </div>
      </div>

      <div className="rounded-xl border border-border bg-card overflow-hidden" data-testid="recent-leads-panel">
        <div className="p-6 flex items-center justify-between border-b border-border">
          <div>
            <div className="text-[10px] uppercase tracking-[0.24em] text-brand">Recent activity</div>
            <div className="font-display text-xl">Latest leads</div>
          </div>
          <CalendarClock className="text-muted-foreground" size={18} />
        </div>
        {s.recent_leads?.length === 0 ? (
          <div className="p-10 text-center text-muted-foreground">No leads yet — inquiries from your public website will show up here.</div>
        ) : (
          <div className="overflow-x-auto">
          <table className="w-full text-sm min-w-[680px]">
            <thead className="bg-muted/50 text-xs uppercase tracking-widest text-muted-foreground">
              <tr>
                <th className="text-left px-6 py-3">Name</th>
                <th className="text-left px-6 py-3">Phone</th>
                <th className="text-left px-6 py-3">Source</th>
                <th className="text-left px-6 py-3">Interest</th>
                <th className="text-left px-6 py-3">Stage</th>
              </tr>
            </thead>
            <tbody>
              {s.recent_leads?.map((l) => (
                <tr key={l.id} className="border-t border-border">
                  <td className="px-6 py-3 font-medium">{l.name}</td>
                  <td className="px-6 py-3 text-muted-foreground">{l.phone}</td>
                  <td className="px-6 py-3"><span className="text-xs uppercase tracking-widest bg-brand-50 text-brand px-2 py-0.5 rounded">{l.source}</span></td>
                  <td className="px-6 py-3 text-muted-foreground truncate max-w-xs">{l.interest || "—"}</td>
                  <td className="px-6 py-3"><span className="text-xs uppercase tracking-widest bg-gold/15 text-gold-dark px-2 py-0.5 rounded">{l.stage}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
          </div>
        )}
      </div>
    </div>
  );
}
