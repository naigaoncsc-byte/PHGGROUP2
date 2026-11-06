import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, formatCurrency, BACKEND_URL } from "@/lib/api";
import { ResponsiveContainer, LineChart, Line, XAxis, YAxis, Tooltip, CartesianGrid, BarChart, Bar, PieChart, Pie, Cell, Legend } from "recharts";
import { Download, TrendingUp, Users, IndianRupee, Building2, Briefcase, ShieldAlert, UserCheck, FileSpreadsheet, Upload, DatabaseBackup } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import DateRangePicker from "@/components/DateRangePicker";
import LeadImportDialog from "@/components/LeadImportDialog";
import CustomerImportDialog from "@/components/CustomerImportDialog";
import { useAuth } from "@/context/AuthContext";
import { ExportImportBar } from "@/components/ExportImportBar";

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
  const allowed = user && ["super_admin", "admin", "senior_manager", "manager", "hr", "accountant"].includes(user.role);
  const [r, setR] = useState(null);

  const [staffReport, setStaffReport] = useState(null);
  const [roleFilter, setRoleFilter] = useState("all");
  const [branchFilter, setBranchFilter] = useState("all");
  const [dateRange, setDateRange] = useState({ start: "", end: "" });
  const [leadImportOpen, setLeadImportOpen] = useState(false);
  const [customerImportOpen, setCustomerImportOpen] = useState(false);
  const [monthlySales, setMonthlySales] = useState([]);
  const [missedFu, setMissedFu] = useState([]);
  const [leadsReport, setLeadsReport] = useState([]);
  const [leadFilter, setLeadFilter] = useState({ stage: "all", source: "all", assigned_to: "all" });
  const [assignees, setAssignees] = useState([]);

  useEffect(() => {
    if (!allowed) return;
    api.get("/reports/summary").then((x) => setR(x.data)).catch(() => setR(false));
    api.get("/reports/monthly-sales", { params: { months: 6 } }).then((x) => setMonthlySales(x.data || [])).catch(() => setMonthlySales([]));
    api.get("/reports/missed-followups").then((x) => setMissedFu(x.data || [])).catch(() => setMissedFu([]));
    api.get("/staff/eligible-for-leads").then((x) => setAssignees(x.data.items || [])).catch(() => setAssignees([]));
  }, [allowed]);

  useEffect(() => {
    if (!allowed) return;
    const params = {};
    if (leadFilter.stage !== "all") params.stage = leadFilter.stage;
    if (leadFilter.source !== "all") params.source = leadFilter.source;
    if (leadFilter.assigned_to !== "all") params.assigned_to = leadFilter.assigned_to;
    api.get("/reports/leads", { params }).then((x) => setLeadsReport(x.data || [])).catch(() => setLeadsReport([]));
  }, [allowed, leadFilter]);

  useEffect(() => {
    if (!allowed) return;
    const params = {};
    if (roleFilter !== "all") params.role = roleFilter;
    if (branchFilter !== "all") params.branch = branchFilter;
    if (dateRange.start) params.start_date = dateRange.start;
    if (dateRange.end) params.end_date = dateRange.end;
    api.get("/reports/staff", { params }).then((x) => setStaffReport(x.data)).catch(() => setStaffReport(null));
  }, [allowed, roleFilter, branchFilter, dateRange.start, dateRange.end]);

  const exportStaffExcel = () => {
    const params = new URLSearchParams();
    if (roleFilter !== "all") params.set("role", roleFilter);
    if (branchFilter !== "all") params.set("branch", branchFilter);
    if (dateRange.start) params.set("start_date", dateRange.start);
    if (dateRange.end) params.set("end_date", dateRange.end);
    // Cookie-based auth; open in same tab to let browser send cookies
    window.open(`${BACKEND_URL}/api/reports/staff/export?${params.toString()}`, "_blank");
  };

  const exportAllData = () => {
    window.open(`${BACKEND_URL}/api/reports/export-all`, "_blank");
  };

  const isSuperOrAdmin = user?.role === "super_admin" || user?.role === "admin";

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
    rows.push(["Property Hub Group — Full Reports Export"]);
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
      <ExportImportBar module="reports" label="Reports" importable={false} />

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

      {/* Staff-wise performance report */}
      <div className="rounded-xl border border-border bg-card p-6" data-testid="staff-report-section">
        <div className="flex flex-wrap items-end justify-between gap-3 mb-4">
          <div>
            <div className="text-[10px] uppercase tracking-[0.24em] text-brand flex items-center gap-2"><UserCheck size={12} />Staff Report</div>
            <div className="font-display text-xl">Per-person performance</div>
            <p className="text-xs text-muted-foreground mt-1">Every staff member — Admin, Manager, Sales Executive, Telecaller — with lead volume, site visits, conversions and pending follow-ups. Filter by date, branch and role.</p>
          </div>
          <div className="flex gap-2 flex-wrap">
            <DateRangePicker value={dateRange} onChange={setDateRange} testid="staff-date-range" />
            <Select value={branchFilter} onValueChange={setBranchFilter}>
              <SelectTrigger className="w-44" data-testid="staff-branch-filter"><SelectValue placeholder="All branches" /></SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All branches</SelectItem>
                {(staffReport?.branches_available || []).map((b) => (
                  <SelectItem key={b} value={b}>{b}</SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Select value={roleFilter} onValueChange={setRoleFilter}>
              <SelectTrigger className="w-44" data-testid="staff-role-filter"><SelectValue placeholder="All roles" /></SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All staff roles</SelectItem>
                {(staffReport?.roles_available || []).filter((r) => r !== "customer").map((rr) => (
                  <SelectItem key={rr} value={rr}>{rr.replace(/_/g, " ")}</SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Button variant="outline" size="sm" onClick={() => {
              if (!staffReport) return;
              const rows = [["Name", "Email", "Role", "Branch", "Leads", "Hot", "Site Visits", "Active Pipeline", "Converted", "Lost", "Conversion %", "Follow-ups Due"]];
              staffReport.rows.forEach((s) => rows.push([s.name, s.email || "", s.role, s.branch, s.total_leads, s.hot_leads, s.site_visits, s.active_pipeline, s.converted, s.lost, s.conversion_rate, s.followups_upcoming]));
              exportCSV(rows, "staff-report.csv");
            }} data-testid="export-staff-csv-btn"><Download size={12} className="mr-1" />CSV</Button>
            <Button variant="outline" size="sm" onClick={exportStaffExcel} data-testid="export-staff-excel-btn" className="border-emerald-500/40 text-emerald-700 hover:bg-emerald-50">
              <FileSpreadsheet size={12} className="mr-1" />Excel
            </Button>
          </div>
        </div>

        {!staffReport ? (
          <div className="text-sm text-muted-foreground py-8 text-center">Loading staff data…</div>
        ) : staffReport.rows.length === 0 ? (
          <div className="text-sm text-muted-foreground py-8 text-center">No staff match this filter.</div>
        ) : (
          <>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4">
              <div className="rounded-lg border border-border p-3 bg-muted/30"><div className="text-[10px] uppercase tracking-widest text-muted-foreground">Staff</div><div className="font-display text-2xl">{staffReport.totals.staff}</div></div>
              <div className="rounded-lg border border-border p-3 bg-muted/30"><div className="text-[10px] uppercase tracking-widest text-muted-foreground">Assigned leads</div><div className="font-display text-2xl">{staffReport.totals.active_leads}</div></div>
              <div className="rounded-lg border border-border p-3 bg-muted/30"><div className="text-[10px] uppercase tracking-widest text-muted-foreground">Conversion rate</div><div className="font-display text-2xl">{staffReport.totals.overall_conversion}%</div></div>
              <div className="rounded-lg border border-border p-3 bg-muted/30"><div className="text-[10px] uppercase tracking-widest text-muted-foreground">Unassigned</div><div className="font-display text-2xl text-amber-600">{staffReport.totals.unassigned_leads}</div></div>
            </div>

            <div className="overflow-x-auto -mx-4 md:-mx-6">
              <table className="w-full text-sm min-w-[900px]">
                <thead className="text-xs uppercase tracking-widest text-muted-foreground border-b border-border">
                  <tr>
                    <th className="text-left px-6 py-2">Name</th>
                    <th className="text-left px-3 py-2">Role</th>
                    <th className="text-left px-3 py-2">Branch</th>
                    <th className="text-right px-3 py-2">Leads</th>
                    <th className="text-right px-3 py-2">🔥 Hot</th>
                    <th className="text-right px-3 py-2">Site Visits</th>
                    <th className="text-right px-3 py-2">Active</th>
                    <th className="text-right px-3 py-2">Converted</th>
                    <th className="text-right px-3 py-2">Lost</th>
                    <th className="text-right px-3 py-2">Conv %</th>
                    <th className="text-right px-6 py-2">Follow-ups</th>
                  </tr>
                </thead>
                <tbody>
                  {staffReport.rows.map((s) => (
                    <tr key={s.id} className="border-b border-border/60 hover:bg-muted/30" data-testid={`staff-row-${s.id}`}>
                      <td className="px-6 py-2 font-medium">{s.name}<div className="text-xs text-muted-foreground">{s.email}</div></td>
                      <td className="px-3 py-2"><span className="text-xs uppercase tracking-widest bg-brand-50 text-brand px-2 py-0.5 rounded">{String(s.role || "").replace(/_/g, " ")}</span></td>
                      <td className="px-3 py-2 text-muted-foreground">{s.branch || "—"}</td>
                      <td className="px-3 py-2 text-right font-medium">{s.total_leads}</td>
                      <td className="px-3 py-2 text-right">{s.hot_leads}</td>
                      <td className="px-3 py-2 text-right">{s.site_visits}</td>
                      <td className="px-3 py-2 text-right text-brand">{s.active_pipeline}</td>
                      <td className="px-3 py-2 text-right text-emerald-700 font-medium">{s.converted}</td>
                      <td className="px-3 py-2 text-right text-muted-foreground">{s.lost}</td>
                      <td className="px-3 py-2 text-right">
                        <span className={`text-xs font-semibold px-2 py-0.5 rounded ${
                          s.conversion_rate >= 30 ? "bg-emerald-100 text-emerald-800" :
                          s.conversion_rate >= 10 ? "bg-amber-100 text-amber-800" :
                          "bg-muted text-muted-foreground"
                        }`}>{s.conversion_rate}%</span>
                      </td>
                      <td className="px-6 py-2 text-right">
                        {s.followups_upcoming > 0 ? <span className="text-xs bg-gold/20 text-gold-dark px-2 py-0.5 rounded font-medium">{s.followups_upcoming}</span> : <span className="text-muted-foreground">—</span>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>

      {/* Data Backup & Import (Super Admin & Admin only) */}
      {isSuperOrAdmin && (
        <div className="rounded-xl border border-border bg-card p-4 md:p-6 overflow-hidden" data-testid="data-backup-card">
          <div className="flex items-center gap-2 mb-1">
            <DatabaseBackup size={14} className="text-brand" />
            <div className="text-[10px] uppercase tracking-[0.24em] text-brand">Backup &amp; Import</div>
          </div>
          <div className="font-display text-xl">Data export &amp; import</div>
          <p className="text-xs text-muted-foreground mt-1 mb-4">
            Download a full workbook backup (leads, customers, properties, staff, agreements, call history) or bulk-import fresh contacts from Excel/CSV.
          </p>

          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
            <button
              type="button"
              onClick={exportAllData}
              className="text-left rounded-lg border-2 border-brand bg-brand-50/40 p-4 hover:border-brand-600 hover:bg-brand-50 transition"
              data-testid="export-all-btn"
            >
              <div className="flex items-center gap-2">
                <div className="w-9 h-9 rounded-lg bg-brand text-white grid place-items-center"><Download size={16} /></div>
                <div className="font-medium">Export all data</div>
              </div>
              <p className="text-xs text-muted-foreground mt-2">Multi-sheet Excel file with everything. Great for weekly backups or handing over to accountants.</p>
            </button>

            <button
              type="button"
              onClick={() => setLeadImportOpen(true)}
              className="text-left rounded-lg border border-border bg-card p-4 hover:border-brand hover:bg-brand-50/40 transition"
              data-testid="import-leads-btn"
            >
              <div className="flex items-center gap-2">
                <div className="w-9 h-9 rounded-lg bg-emerald-100 text-emerald-700 grid place-items-center"><Upload size={16} /></div>
                <div className="font-medium">Import leads</div>
              </div>
              <p className="text-xs text-muted-foreground mt-2">Upload Excel or CSV. Auto-skips duplicates by phone number.</p>
            </button>

            <button
              type="button"
              onClick={() => setCustomerImportOpen(true)}
              className="text-left rounded-lg border border-border bg-card p-4 hover:border-brand hover:bg-brand-50/40 transition"
              data-testid="import-customers-btn-reports"
            >
              <div className="flex items-center gap-2">
                <div className="w-9 h-9 rounded-lg bg-sky-100 text-sky-700 grid place-items-center"><Upload size={16} /></div>
                <div className="font-medium">Import customers</div>
              </div>
              <p className="text-xs text-muted-foreground mt-2">Bulk-load buyers, sellers or tenants from Excel/CSV or a Google Sheet URL.</p>
            </button>
          </div>
        </div>
      )}

      <LeadImportDialog open={leadImportOpen} onOpenChange={setLeadImportOpen} onImported={() => {}} />
      <CustomerImportDialog open={customerImportOpen} onOpenChange={setCustomerImportOpen} onImported={() => {}} />

      <div className="grid lg:grid-cols-3 gap-6 mt-6">
        <div className="lg:col-span-2 rounded-xl border border-border bg-card p-4 md:p-6" data-testid="monthly-sales-chart">
          <div className="flex items-center justify-between mb-3">
            <div>
              <div className="text-[10px] uppercase tracking-[0.24em] text-brand">Sales trend</div>
              <div className="font-display text-lg">Monthly conversions (last 6 months)</div>
            </div>
          </div>
          <div className="h-64">
            {monthlySales.length > 0 ? (
              <ResponsiveContainer>
                <LineChart data={monthlySales}>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.15} />
                  <XAxis dataKey="month" fontSize={11} />
                  <YAxis fontSize={11} />
                  <Tooltip />
                  <Line type="monotone" dataKey="converted" stroke="#0F4C81" strokeWidth={2.5} dot={{ r: 5, fill: "#D4AF37", strokeWidth: 2, stroke: "#0F4C81" }} />
                </LineChart>
              </ResponsiveContainer>
            ) : <div className="text-sm text-muted-foreground grid place-items-center h-full">No data yet.</div>}
          </div>
        </div>
        <div className="rounded-xl border-2 border-red-200 bg-red-50/40 p-4 md:p-6" data-testid="missed-followups-panel">
          <div className="text-[10px] uppercase tracking-[0.24em] text-red-700 mb-1">Overdue</div>
          <div className="font-display text-lg mb-3">Missed follow-ups <span className="text-xs bg-red-100 text-red-700 px-2 py-0.5 rounded ml-1">{missedFu.length}</span></div>
          {missedFu.length === 0 ? (
            <p className="text-xs text-muted-foreground">Nothing missed — great work!</p>
          ) : (
            <ul className="space-y-1.5 max-h-72 overflow-y-auto pr-1">
              {missedFu.slice(0, 20).map((f) => (
                <li key={f.id} className="text-xs bg-white rounded-md px-2 py-1.5" data-testid={`missed-fu-${f.id}`}>
                  <div className="font-medium truncate">{f.title}</div>
                  <div className="text-[10px] text-muted-foreground flex flex-wrap gap-1 mt-0.5">
                    <span>{f.due_date}</span>·<span>{f.priority}</span>·<span className="text-brand">{f.lead_code || f.lead_name}</span>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      {/* ---------- Lead-wise Report ---------- */}
      <div className="rounded-xl border border-border bg-card p-4 md:p-6 mt-6" data-testid="lead-wise-report">
        <div className="flex flex-wrap items-end justify-between gap-3 mb-4">
          <div>
            <div className="text-[10px] uppercase tracking-[0.24em] text-brand mb-1">CRM Analytics</div>
            <div className="font-display text-xl">Lead-wise report <span className="text-xs bg-brand-50 text-brand px-2 py-0.5 rounded ml-1">{leadsReport.length}</span></div>
            <p className="text-xs text-muted-foreground mt-1">Per-lead activity — follow-ups, site visits, comms, aging, last activity.</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Select value={leadFilter.stage} onValueChange={(v) => setLeadFilter({ ...leadFilter, stage: v })}>
              <SelectTrigger className="w-36" data-testid="lr-stage-filter"><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All stages</SelectItem>
                {["new","contacted","follow_up","site_visit","booking","sale_agreement","loan_documentation","loan_sanction","loan_disbursement","key_handover","lost"].map(s => <SelectItem key={s} value={s}>{s.replace(/_/g," ")}</SelectItem>)}
              </SelectContent>
            </Select>
            <Select value={leadFilter.source} onValueChange={(v) => setLeadFilter({ ...leadFilter, source: v })}>
              <SelectTrigger className="w-36" data-testid="lr-source-filter"><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All sources</SelectItem>
                {["website","manual","facebook","meta","instagram","whatsapp","email"].map(s => <SelectItem key={s} value={s}>{s}</SelectItem>)}
              </SelectContent>
            </Select>
            <Select value={leadFilter.assigned_to} onValueChange={(v) => setLeadFilter({ ...leadFilter, assigned_to: v })}>
              <SelectTrigger className="w-40" data-testid="lr-staff-filter"><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All staff</SelectItem>
                {assignees.map(s => <SelectItem key={s.id} value={s.id}>{s.name}</SelectItem>)}
              </SelectContent>
            </Select>
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                const rows = [["Code","Name","Phone","Stage","Temp","Source","Deal","Assigned","Age (d)","FU total","FU pending","FU overdue","Site visits","SVs done","Comms","Last activity"]];
                leadsReport.forEach(l => rows.push([l.lead_code, l.name, l.phone, l.stage, l.temperature, l.source, l.deal_type, l.assigned_to_name, l.aging_days, l.follow_ups, l.follow_ups_pending, l.follow_ups_overdue, l.site_visits, l.site_visits_done, l.communications, l.last_activity_title || ""]));
                exportCSV(rows, "lead-wise-report.csv");
              }}
              data-testid="lr-export-btn"
            >
              <Download size={12} className="mr-1" />Export CSV
            </Button>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-sm min-w-[1100px]">
            <thead className="text-[10px] uppercase tracking-widest text-muted-foreground bg-muted/50">
              <tr>
                <th className="text-left px-3 py-2">Code</th>
                <th className="text-left px-3 py-2">Lead</th>
                <th className="text-left px-3 py-2">Stage</th>
                <th className="text-left px-3 py-2">Source</th>
                <th className="text-left px-3 py-2">Assigned</th>
                <th className="text-right px-3 py-2">Age</th>
                <th className="text-right px-3 py-2" title="Follow-ups: total / pending / overdue">FU (T/P/O)</th>
                <th className="text-right px-3 py-2" title="Site visits: total / completed">SV (T/C)</th>
                <th className="text-right px-3 py-2">Comms</th>
                <th className="text-left px-3 py-2">Last activity</th>
              </tr>
            </thead>
            <tbody>
              {leadsReport.length === 0 && (
                <tr><td colSpan={10} className="text-center py-12 text-muted-foreground">No leads match these filters.</td></tr>
              )}
              {leadsReport.map((l) => {
                const stageCls = {
                  new: "bg-sky-100 text-sky-700",
                  contacted: "bg-amber-100 text-amber-800",
                  qualified: "bg-purple-100 text-purple-800",
                  site_visit: "bg-brand-50 text-brand",
                  negotiation: "bg-orange-100 text-orange-800",
                  converted: "bg-emerald-100 text-emerald-800",
                  lost: "bg-red-100 text-red-700",
                }[l.stage] || "bg-muted text-foreground";
                return (
                  <tr key={l.id} className="border-t border-border hover:bg-muted/30" data-testid={`lr-row-${l.id}`}>
                    <td className="px-3 py-2 font-mono text-xs">
                      <Link to={`/admin/leads/${l.id}`} className="text-brand hover:underline">{l.lead_code || "—"}</Link>
                    </td>
                    <td className="px-3 py-2">
                      <div className="font-medium">{l.name}</div>
                      <div className="text-[10px] text-muted-foreground">{l.phone}</div>
                    </td>
                    <td className="px-3 py-2"><span className={`text-[10px] uppercase tracking-widest px-1.5 py-0.5 rounded ${stageCls}`}>{l.stage}</span></td>
                    <td className="px-3 py-2 text-xs text-muted-foreground">{l.source}</td>
                    <td className="px-3 py-2 text-xs">{l.assigned_to_name}</td>
                    <td className="px-3 py-2 text-right font-medium">{l.aging_days}d</td>
                    <td className="px-3 py-2 text-right text-xs">
                      <span className="font-medium">{l.follow_ups}</span>
                      <span className="text-muted-foreground"> / {l.follow_ups_pending}</span>
                      {l.follow_ups_overdue > 0 && <span className="text-red-600 font-semibold"> / {l.follow_ups_overdue}</span>}
                    </td>
                    <td className="px-3 py-2 text-right text-xs">
                      <span className="font-medium">{l.site_visits}</span>
                      <span className="text-muted-foreground"> / {l.site_visits_done}</span>
                    </td>
                    <td className="px-3 py-2 text-right text-xs">{l.communications}</td>
                    <td className="px-3 py-2 text-xs text-muted-foreground truncate max-w-[220px]">
                      {l.last_activity_title || <span className="italic">no activity</span>}
                      {l.last_activity_at && <div className="text-[9px]">{new Date(l.last_activity_at).toLocaleDateString()}</div>}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

    </div>
  );
}
