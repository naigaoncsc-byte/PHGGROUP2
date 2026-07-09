import { useEffect, useState } from "react";
import { api, formatCurrency } from "@/lib/api";
import { ResponsiveContainer, LineChart, Line, XAxis, YAxis, Tooltip, CartesianGrid, BarChart, Bar, PieChart, Pie, Cell, Legend } from "recharts";
import { Download, TrendingUp, Users, IndianRupee, Building2, Briefcase, ShieldAlert } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/context/AuthContext";

const COLORS = ["#0F4C81", "#D4AF37", "#0C3D68", "#A8871F", "#4C87BC", "#E5C866"];

function exportCSV(rows, filename) {
  const csv = rows.map((r) => r.map((v) => `"${String(v ?? "").replace(/"/g, '""')}"`).join(",")).join("\n");
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = filename;
  document.body.appendChild(a); a.click(); document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

function StatTile({ icon: Icon, label, value, sub }) {
  return (
    <div className="rounded-xl border border-border bg-card p-5">
      <div className="flex items-center justify-between">
        <Icon className="text-brand" size={20} />
      </div>
      <div className="mt-4 font-display text-3xl leading-none">{value}</div>
      <div className="text-[10px] uppercase tracking-[0.2em] text-muted-foreground mt-2">{label}</div>
      {sub && <div className="text-xs text-foreground/70 mt-1">{sub}</div>}
    </div>
  );
}

export default function AdminReports() {
  const { user } = useAuth();
  const allowed = user && ["super_admin", "admin", "manager", "hr", "accountant"].includes(user.role);
  const [r, setR] = useState(null);

  useEffect(() => {
    if (!allowed) return;
    api.get("/reports/summary").then((x) => setR(x.data)).catch(() => setR(false));
  }, [allowed]);

  if (!allowed) return (
    <div className="rounded-xl border border-border bg-card p-10 text-center max-w-lg mx-auto">
      <ShieldAlert className="mx-auto text-destructive mb-3" size={28} />
      <div className="font-display text-2xl">Access restricted</div>
      <p className="text-muted-foreground mt-2">Reports are available to Super Admin, Admin, Manager, HR and Accountant.</p>
    </div>
  );

  if (!r) return <div className="text-muted-foreground">Loading reports…</div>;

  const revenueData = r.labels.map((l, i) => ({ month: l, revenue: r.revenue_series[i], leads: r.leads_series[i] }));
  const sourceData = Object.entries(r.sources).map(([k, v]) => ({ name: k, value: v }));
  const salesData = Object.entries(r.sales).map(([lt, s]) => ({ listing: lt, ...s }));
  const attendanceData = Object.entries(r.attendance).map(([k, v]) => ({ status: k.replace("_", " "), value: v }));

  const exportAll = () => {
    const rows = [];
    rows.push(["Property Hubs Group — Full Reports Export"]);
    rows.push(["Generated at", r.generated_at]);
    rows.push([]);
    rows.push(["Summary Totals"]);
    Object.entries(r.totals).forEach(([k, v]) => rows.push([k, v]));
    rows.push([]);
    rows.push(["Monthly Trends"]);
    rows.push(["Month", "Leads", "Revenue (INR)"]);
    r.labels.forEach((l, i) => rows.push([l, r.leads_series[i], r.revenue_series[i]]));
    rows.push([]);
    rows.push(["Lead Sources"]);
    Object.entries(r.sources).forEach(([k, v]) => rows.push([k, v]));
    rows.push([]);
    rows.push(["Sales Report (by listing type)"]);
    rows.push(["Listing Type", "Available", "Sold", "Pending", "Rented"]);
    Object.entries(r.sales).forEach(([lt, s]) => rows.push([lt, s.available, s.sold, s.pending, s.rented]));
    rows.push([]);
    rows.push(["Branch Report (Staff)"]);
    rows.push(["Branch", "Staff Count"]);
    r.branches.forEach((b) => rows.push([b.branch, b.count]));
    rows.push([]);
    rows.push(["Attendance / Staff Status"]);
    Object.entries(r.attendance).forEach(([k, v]) => rows.push([k, v]));
    exportCSV(rows, `property-hubs-reports-${new Date().toISOString().slice(0, 10)}.csv`);
  };

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="text-[10px] uppercase tracking-[0.28em] text-brand mb-1">Analytics</div>
          <h1 className="font-display text-4xl leading-tight">Reports &amp; Insights</h1>
          <p className="text-sm text-muted-foreground mt-1">Snapshot generated {new Date(r.generated_at).toLocaleString("en-IN")}</p>
        </div>
        <Button onClick={exportAll} className="bg-brand hover:bg-brand-600 text-white" data-testid="export-reports-btn">
          <Download size={14} className="mr-2" />Export all (CSV)
        </Button>
      </div>

      {/* Top stats */}
      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-4">
        <StatTile icon={IndianRupee} label="Revenue (6 mo)" value={formatCurrency(r.totals.revenue_6mo)} sub="Sold properties" />
        <StatTile icon={Users} label="Total Leads" value={r.totals.total_leads} sub={`${r.totals.converted} converted`} />
        <StatTile icon={TrendingUp} label="Conversion" value={`${r.totals.conversion_rate}%`} sub="Leads → deals" />
        <StatTile icon={Building2} label="Properties" value={r.totals.total_properties} sub="in portfolio" />
        <StatTile icon={Users} label="Customers" value={r.totals.total_customers} />
        <StatTile icon={Briefcase} label="Staff" value={r.totals.total_staff} />
      </div>

      {/* Revenue + Leads trend */}
      <div className="grid lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 rounded-xl border border-border bg-card p-6">
          <div className="text-[10px] uppercase tracking-[0.24em] text-brand">Trend · Last 6 months</div>
          <div className="font-display text-xl mb-4">Revenue &amp; Leads</div>
          <div className="h-72">
            <ResponsiveContainer>
              <LineChart data={revenueData}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.15} />
                <XAxis dataKey="month" fontSize={11} />
                <YAxis yAxisId="left" fontSize={11} />
                <YAxis yAxisId="right" orientation="right" fontSize={11} />
                <Tooltip formatter={(v, name) => (name === "revenue" ? formatCurrency(v) : v)} />
                <Legend />
                <Line yAxisId="left" type="monotone" dataKey="revenue" stroke="#0F4C81" strokeWidth={2.5} dot={{ r: 3 }} />
                <Line yAxisId="right" type="monotone" dataKey="leads" stroke="#D4AF37" strokeWidth={2.5} dot={{ r: 3 }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-border bg-card p-6">
          <div className="text-[10px] uppercase tracking-[0.24em] text-brand">Lead Report</div>
          <div className="font-display text-xl mb-4">Sources</div>
          <div className="h-72">
            {sourceData.some((s) => s.value > 0) ? (
              <ResponsiveContainer>
                <PieChart>
                  <Pie data={sourceData} dataKey="value" nameKey="name" outerRadius={90} innerRadius={45}>
                    {sourceData.map((_, i) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}
                  </Pie>
                  <Tooltip />
                  <Legend />
                </PieChart>
              </ResponsiveContainer>
            ) : <div className="h-full grid place-items-center text-sm text-muted-foreground">No leads yet</div>}
          </div>
        </div>
      </div>

      {/* Sales report */}
      <div className="rounded-xl border border-border bg-card p-6">
        <div className="flex items-center justify-between mb-4">
          <div>
            <div className="text-[10px] uppercase tracking-[0.24em] text-brand">Sales Report</div>
            <div className="font-display text-xl">Portfolio status by listing type</div>
          </div>
          <Button variant="outline" size="sm" onClick={() => {
            const rows = [["Listing Type", "Available", "Sold", "Pending", "Rented"]];
            Object.entries(r.sales).forEach(([lt, s]) => rows.push([lt, s.available, s.sold, s.pending, s.rented]));
            exportCSV(rows, "sales-report.csv");
          }} data-testid="export-sales-btn">
            <Download size={12} className="mr-1" />CSV
          </Button>
        </div>
        <div className="h-64">
          <ResponsiveContainer>
            <BarChart data={salesData}>
              <CartesianGrid strokeDasharray="3 3" opacity={0.15} />
              <XAxis dataKey="listing" fontSize={11} />
              <YAxis fontSize={11} />
              <Tooltip />
              <Legend />
              <Bar dataKey="available" stackId="a" fill="#0F4C81" />
              <Bar dataKey="pending" stackId="a" fill="#D4AF37" />
              <Bar dataKey="sold" stackId="a" fill="#A8871F" />
              <Bar dataKey="rented" stackId="a" fill="#4C87BC" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Branch & Attendance */}
      <div className="grid md:grid-cols-2 gap-6">
        <div className="rounded-xl border border-border bg-card p-6">
          <div className="flex items-center justify-between mb-4">
            <div>
              <div className="text-[10px] uppercase tracking-[0.24em] text-brand">Branch Report</div>
              <div className="font-display text-xl">Staff by branch</div>
            </div>
            <Button variant="outline" size="sm" onClick={() => {
              const rows = [["Branch", "Staff"], ...r.branches.map((b) => [b.branch, b.count])];
              exportCSV(rows, "branch-report.csv");
            }} data-testid="export-branch-btn"><Download size={12} className="mr-1" />CSV</Button>
          </div>
          {r.branches.length === 0 ? (
            <div className="text-sm text-muted-foreground py-8 text-center">No staff added yet.</div>
          ) : (
            <table className="w-full text-sm">
              <thead className="text-xs uppercase tracking-widest text-muted-foreground">
                <tr><th className="text-left py-2">Branch</th><th className="text-right py-2">Staff</th></tr>
              </thead>
              <tbody>
                {r.branches.map((b) => (
                  <tr key={b.branch} className="border-t border-border"><td className="py-2">{b.branch}</td><td className="text-right py-2 font-medium">{b.count}</td></tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        <div className="rounded-xl border border-border bg-card p-6">
          <div className="flex items-center justify-between mb-4">
            <div>
              <div className="text-[10px] uppercase tracking-[0.24em] text-brand">Attendance Report</div>
              <div className="font-display text-xl">Staff by status</div>
            </div>
            <Button variant="outline" size="sm" onClick={() => {
              const rows = [["Status", "Count"], ...Object.entries(r.attendance)];
              exportCSV(rows, "attendance-report.csv");
            }} data-testid="export-attendance-btn"><Download size={12} className="mr-1" />CSV</Button>
          </div>
          <div className="h-52">
            <ResponsiveContainer>
              <BarChart data={attendanceData} layout="vertical">
                <XAxis type="number" fontSize={11} />
                <YAxis type="category" dataKey="status" fontSize={11} width={80} />
                <Tooltip />
                <Bar dataKey="value" fill="#0F4C81" radius={[0, 6, 6, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
}
