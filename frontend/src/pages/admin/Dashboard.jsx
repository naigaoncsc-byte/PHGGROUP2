import { useEffect, useState } from "react";
import { api, formatCurrency } from "@/lib/api";
import { Building2, Users, UserCircle2, TrendingUp, Briefcase, ArrowUpRight, CalendarClock, IndianRupee } from "lucide-react";
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, PieChart, Pie, Cell, CartesianGrid } from "recharts";

export default function Dashboard() {
  const [s, setS] = useState(null);
  useEffect(() => { api.get("/dashboard/stats").then((r) => setS(r.data)); }, []);
  if (!s) return <div className="text-muted-foreground">Loading dashboard…</div>;

  const cards = [
    { icon: Building2, label: "Total Properties", value: s.total_properties, sub: `${s.active_listings} active`, testid: "stat-properties" },
    { icon: Users, label: "Total Leads", value: s.total_leads, sub: `${s.today_leads} today`, testid: "stat-leads" },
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

      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-4">
        {cards.map((c) => (
          <div key={c.label} className="rounded-xl border border-border bg-card p-5 hover-lift" data-testid={c.testid}>
            <div className="flex items-start justify-between">
              <c.icon className="text-brand" size={20} />
              <ArrowUpRight className="text-muted-foreground" size={14} />
            </div>
            <div className="mt-4 font-display text-3xl leading-none">{c.value}</div>
            <div className="text-[10px] uppercase tracking-[0.2em] text-muted-foreground mt-2">{c.label}</div>
            <div className="text-xs text-foreground/70 mt-1">{c.sub}</div>
          </div>
        ))}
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
          <table className="w-full text-sm">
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
        )}
      </div>
    </div>
  );
}
