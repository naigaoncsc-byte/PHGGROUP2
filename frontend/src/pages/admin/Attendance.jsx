import { useEffect, useState } from "react";
import { api, BACKEND_URL } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { CalendarCheck, Check, X, FileSpreadsheet, FileText, User, Info } from "lucide-react";
import { toast, Toaster } from "sonner";
import DatePicker from "@/components/DatePicker";
import { ExportImportBar } from "@/components/ExportImportBar";

const STATUS_STYLE = {
  present: "bg-emerald-100 text-emerald-800 border-emerald-200",
  late: "bg-amber-100 text-amber-800 border-amber-300",
  absent: "bg-red-100 text-red-700 border-red-200",
  not_marked: "bg-slate-100 text-slate-600 border-slate-200",
};

export default function AdminAttendance() {
  const today = new Date().toISOString().slice(0, 10);
  const [date, setDate] = useState(today);
  const [items, setItems] = useState([]);
  const [hoursByUser, setHoursByUser] = useState({});
  const [absentDialog, setAbsentDialog] = useState(null); // {staff_id, staff_name}
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [summary, setSummary] = useState([]);
  const [tab, setTab] = useState("daily"); // daily | summary
  const [range, setRange] = useState({ start: today, end: today });

  const load = async () => {
    const { data } = await api.get("/attendance", { params: { date } });
    setItems(data);
    try {
      const { data: hrs } = await api.get("/attendance/login-hours", { params: { date } });
      const map = {};
      (hrs || []).forEach((h) => { map[h.user_id] = h; });
      setHoursByUser(map);
    } catch { setHoursByUser({}); }
  };
  const loadSummary = async () => {
    const { data } = await api.get("/attendance/summary", { params: { start_date: range.start, end_date: range.end } });
    setSummary(data);
  };
  useEffect(() => { if (tab === "daily") load(); /* eslint-disable-next-line */ }, [date, tab]);
  useEffect(() => { if (tab === "summary") loadSummary(); /* eslint-disable-next-line */ }, [range, tab]);

  const markPresent = async (row) => {
    setBusy(true);
    try {
      await api.post("/attendance", { staff_id: row.staff_id, date, status: "present", reason: "" });
      toast.success(`${row.staff_name} marked present`);
      load();
    } catch (e) { toast.error(e.response?.data?.detail || "Failed"); }
    finally { setBusy(false); }
  };

  const openAbsent = (row) => {
    setAbsentDialog(row);
    setReason(row.status === "absent" ? row.reason || "" : "");
  };

  const saveAbsent = async () => {
    if (!reason.trim()) { toast.error("Please add a reason"); return; }
    setBusy(true);
    try {
      await api.post("/attendance", { staff_id: absentDialog.staff_id, date, status: "absent", reason: reason.trim() });
      toast.success(`${absentDialog.staff_name} marked absent`);
      setAbsentDialog(null); setReason("");
      load();
    } catch (e) { toast.error(e.response?.data?.detail || "Failed"); }
    finally { setBusy(false); }
  };

  const downloadExport = async (kind) => {
    const url = tab === "daily"
      ? `${BACKEND_URL}/api/attendance/export.${kind}?date=${date}`
      : `${BACKEND_URL}/api/attendance/export.${kind}?start_date=${range.start}&end_date=${range.end}`;
    // Use fetch with credentials because httpOnly cookies
    const res = await fetch(url, { credentials: "include" });
    if (!res.ok) { toast.error(`Export failed (${res.status})`); return; }
    const blob = await res.blob();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `attendance_${tab === "daily" ? date : range.start + "_" + range.end}.${kind === "xlsx" ? "xlsx" : "pdf"}`;
    a.click();
    URL.revokeObjectURL(a.href);
    toast.success(`${kind.toUpperCase()} downloaded`);
  };

  const presentCount = items.filter((i) => i.status === "present").length;
  const lateCount = items.filter((i) => i.status === "late").length;
  const absentCount = items.filter((i) => i.status === "absent").length;
  const unmarkedCount = items.filter((i) => i.status === "not_marked").length;

  return (
    <div className="space-y-6">
      <Toaster richColors position="top-right" />
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="text-[10px] uppercase tracking-[0.28em] text-brand mb-1 flex items-center gap-2"><CalendarCheck size={12} />HR</div>
          <h1 className="font-display text-4xl leading-tight">Staff Attendance</h1>
          <p className="text-sm text-muted-foreground mt-1">Login auto-marks present. Managers can override and add reasons for absences.</p>
        </div>
        <div className="flex gap-2 flex-wrap">
          <Button variant={tab === "daily" ? "default" : "outline"} size="sm" onClick={() => setTab("daily")} data-testid="tab-daily" className={tab === "daily" ? "bg-brand text-white hover:bg-brand-600" : ""}>Daily view</Button>
          <Button variant={tab === "summary" ? "default" : "outline"} size="sm" onClick={() => setTab("summary")} data-testid="tab-summary" className={tab === "summary" ? "bg-brand text-white hover:bg-brand-600" : ""}>Range summary</Button>
        </div>
      </div>
      <ExportImportBar module="attendance" label="Attendance" />

      {tab === "daily" ? (
        <>
          <div className="rounded-xl border border-border bg-card p-4 md:p-5 flex flex-wrap items-end justify-between gap-4">
            <div className="flex items-end gap-3 flex-wrap">
              <div>
                <Label className="text-xs">Select date</Label>
                <DatePicker value={date} onChange={setDate} testid="att-date" />
              </div>
              <div className="flex gap-2 text-xs text-muted-foreground">
                <span className="rounded-md bg-emerald-50 text-emerald-800 px-2 py-1"><strong>{presentCount}</strong> present</span>
                <span className="rounded-md bg-amber-50 text-amber-800 px-2 py-1"><strong>{lateCount}</strong> late</span>
                <span className="rounded-md bg-red-50 text-red-700 px-2 py-1"><strong>{absentCount}</strong> absent</span>
                <span className="rounded-md bg-slate-100 text-slate-600 px-2 py-1"><strong>{unmarkedCount}</strong> unmarked</span>
              </div>
            </div>
            <div className="flex gap-2">
              <Button size="sm" variant="outline" onClick={() => downloadExport("xlsx")} data-testid="att-export-xlsx"><FileSpreadsheet size={13} className="mr-1" />Excel</Button>
              <Button size="sm" variant="outline" onClick={() => downloadExport("pdf")} data-testid="att-export-pdf"><FileText size={13} className="mr-1" />PDF</Button>
            </div>
          </div>

          <div className="rounded-xl border border-border bg-card overflow-x-auto">
            <table className="w-full text-sm min-w-[760px]">
              <thead className="bg-muted/50 text-xs uppercase tracking-widest text-muted-foreground">
                <tr>
                  <th className="text-left px-4 py-3">Staff</th>
                  <th className="text-left px-4 py-3">Role</th>
                  <th className="text-left px-4 py-3">Branch</th>
                  <th className="text-left px-4 py-3">Status</th>
                  <th className="text-right px-4 py-3">Login hrs</th>
                  <th className="text-left px-4 py-3">Reason / info</th>
                  <th className="text-right px-4 py-3">Actions</th>
                </tr>
              </thead>
              <tbody>
                {items.length === 0 && <tr><td colSpan={7} className="text-center py-16 text-muted-foreground">No staff to display.</td></tr>}
                {items.map((row) => {
                  const hrs = hoursByUser[row.staff_id];
                  return (
                  <tr key={row.id || row.staff_id} className="border-t border-border hover:bg-muted/30" data-testid={`att-row-${row.staff_id}`}>
                    <td className="px-4 py-3 font-medium flex items-center gap-2"><User size={12} className="text-muted-foreground" />{row.staff_name}</td>
                    <td className="px-4 py-3 text-xs text-muted-foreground">{row.staff_role || "—"}</td>
                    <td className="px-4 py-3 text-xs">{row.staff_branch || "—"}</td>
                    <td className="px-4 py-3">
                      <span className={`text-[10px] uppercase tracking-widest border px-2 py-0.5 rounded ${STATUS_STYLE[row.status] || STATUS_STYLE.not_marked}`} data-testid={`status-${row.staff_id}`}>
                        {row.status === "not_marked" ? "not marked" : row.status}
                      </span>
                      {row.source === "auto_login" && <span className="ml-2 text-[9px] uppercase tracking-widest text-brand bg-brand-50 px-1.5 py-0.5 rounded"><Info size={9} className="inline mr-0.5" />auto</span>}
                    </td>
                    <td className="px-4 py-3 text-right text-xs" data-testid={`hours-${row.staff_id}`}>
                      {hrs ? (
                        <div>
                          <span className={`font-semibold ${hrs.hours >= 8 ? "text-emerald-700" : hrs.hours >= 4 ? "text-amber-700" : "text-slate-600"}`}>{hrs.hours}h</span>
                          {hrs.open && <span className="ml-1 inline-block w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" title="Currently logged in" />}
                          <div className="text-[9px] text-muted-foreground">{hrs.sessions} session{hrs.sessions > 1 ? "s" : ""}</div>
                        </div>
                      ) : <span className="text-muted-foreground">—</span>}
                    </td>
                    <td className="px-4 py-3 text-xs text-muted-foreground max-w-[260px]">
                      {row.status === "absent" ? (row.reason || <em>no reason</em>) : row.marked_by_name ? `by ${row.marked_by_name}` : ""}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <Button size="sm" variant={row.status === "present" ? "default" : "outline"} onClick={() => markPresent(row)} disabled={busy} className={row.status === "present" ? "bg-emerald-600 hover:bg-emerald-700 text-white h-7" : "h-7"} data-testid={`mark-present-${row.staff_id}`}>
                        <Check size={12} className="mr-0.5" />Present
                      </Button>
                      <Button size="sm" variant={row.status === "absent" ? "default" : "outline"} onClick={() => openAbsent(row)} disabled={busy} className={`ml-1 h-7 ${row.status === "absent" ? "bg-red-600 hover:bg-red-700 text-white" : ""}`} data-testid={`mark-absent-${row.staff_id}`}>
                        <X size={12} className="mr-0.5" />Absent
                      </Button>
                    </td>
                  </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </>
      ) : (
        <>
          <div className="rounded-xl border border-border bg-card p-4 md:p-5 flex flex-wrap items-end justify-between gap-4">
            <div className="flex items-end gap-3 flex-wrap">
              <div>
                <Label className="text-xs">From</Label>
                <DatePicker value={range.start} onChange={(v) => setRange({ ...range, start: v })} testid="range-start" />
              </div>
              <div>
                <Label className="text-xs">To</Label>
                <DatePicker value={range.end} onChange={(v) => setRange({ ...range, end: v })} testid="range-end" />
              </div>
            </div>
            <div className="flex gap-2">
              <Button size="sm" variant="outline" onClick={() => downloadExport("xlsx")} data-testid="sum-export-xlsx"><FileSpreadsheet size={13} className="mr-1" />Excel</Button>
              <Button size="sm" variant="outline" onClick={() => downloadExport("pdf")} data-testid="sum-export-pdf"><FileText size={13} className="mr-1" />PDF</Button>
            </div>
          </div>
          <div className="rounded-xl border border-border bg-card overflow-x-auto">
            <table className="w-full text-sm min-w-[600px]">
              <thead className="bg-muted/50 text-xs uppercase tracking-widest text-muted-foreground">
                <tr>
                  <th className="text-left px-4 py-3">Staff</th>
                  <th className="text-left px-4 py-3">Role</th>
                  <th className="text-left px-4 py-3">Branch</th>
                  <th className="text-right px-4 py-3">Present days</th>
                  <th className="text-right px-4 py-3">Absent days</th>
                </tr>
              </thead>
              <tbody>
                {summary.length === 0 && <tr><td colSpan={5} className="text-center py-16 text-muted-foreground">No data in this range.</td></tr>}
                {summary.map((r) => (
                  <tr key={r.staff_id} className="border-t border-border hover:bg-muted/30" data-testid={`sum-row-${r.staff_id}`}>
                    <td className="px-4 py-3 font-medium">{r.name}</td>
                    <td className="px-4 py-3 text-xs text-muted-foreground">{r.role}</td>
                    <td className="px-4 py-3 text-xs">{r.branch}</td>
                    <td className="px-4 py-3 text-right text-emerald-700 font-semibold">{r.present}</td>
                    <td className="px-4 py-3 text-right text-red-600 font-semibold">{r.absent}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      <Dialog open={!!absentDialog} onOpenChange={(o) => !o && setAbsentDialog(null)}>
        <DialogContent>
          <DialogHeader><DialogTitle className="font-display text-2xl">Mark absent</DialogTitle></DialogHeader>
          <div className="space-y-3">
            <div className="text-sm">Staff: <strong>{absentDialog?.staff_name}</strong> · Date: <strong>{date}</strong></div>
            <div>
              <Label>Reason <span className="text-red-600">*</span></Label>
              <Textarea rows={4} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Sick leave, personal emergency…" data-testid="absent-reason" />
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setAbsentDialog(null)}>Cancel</Button>
            <Button onClick={saveAbsent} disabled={busy || !reason.trim()} className="bg-red-600 hover:bg-red-700 text-white" data-testid="save-absent">
              Mark absent
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
