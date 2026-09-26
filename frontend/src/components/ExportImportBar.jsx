import { useState } from "react";
import { useAuth } from "@/context/AuthContext";
import { BACKEND_URL } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import DatePicker from "@/components/DatePicker";
import { FileSpreadsheet, Upload, Database, CheckCircle2, AlertTriangle } from "lucide-react";
import { toast } from "sonner";

const PERIODS = [["month", "This month"], ["quarter", "This quarter"], ["year", "This year"], ["custom", "Custom dates"], ["all", "All time"]];

export function ExportImportBar({ module, label, importable = true, compact = false }) {
  const { user } = useAuth();
  const [period, setPeriod] = useState("month");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [busy, setBusy] = useState("");
  const [result, setResult] = useState(null);
  if (user?.role !== "super_admin") return null;

  const doExport = async () => {
    const p = new URLSearchParams({ module, period });
    if (period === "custom") { if (!from || !to) { toast.error("Pick both From and To dates"); return; } p.set("date_from", from); p.set("date_to", to); }
    setBusy("export");
    try {
      const res = await fetch(`${BACKEND_URL}/api/data/export.xlsx?${p}`, { credentials: "include" });
      if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || "Export failed");
      const a = document.createElement("a"); a.href = URL.createObjectURL(await res.blob());
      a.download = `${module}_${period}${period === "custom" ? `_${from}_${to}` : ""}.xlsx`; a.click(); URL.revokeObjectURL(a.href);
      toast.success(`${label || module} exported`);
    } catch (e) { toast.error(e.message); } finally { setBusy(""); }
  };

  const doImport = async (file) => {
    if (!file) return; setBusy("import");
    const fd = new FormData(); fd.append("file", file);
    try {
      const res = await fetch(`${BACKEND_URL}/api/data/import?module=${module}`, { method: "POST", body: fd, credentials: "include" });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Import failed");
      setResult(data);
      toast.success(`Imported: ${data.created} new · ${data.updated} updated${data.error_count ? ` · ${data.error_count} skipped` : ""}`);
      window.dispatchEvent(new CustomEvent("dx-imported", { detail: { module } }));
    } catch (e) { toast.error(e.message); } finally { setBusy(""); }
  };

  return (
    <>
      <div className={`rounded-xl border border-border bg-gradient-to-br from-brand-50/50 to-gold/10 flex flex-wrap items-end gap-3 ${compact ? "p-3" : "p-4"}`} data-testid={`dx-bar-${module}`}>
        <div className="mr-1"><div className="text-[10px] uppercase tracking-[0.24em] text-brand flex items-center gap-1"><Database size={11} />Export / Import</div><div className="text-xs text-muted-foreground">{label || module} · Super Admin only · Excel</div></div>
        <div><Label className="text-xs">Period</Label>
          <Select value={period} onValueChange={setPeriod}><SelectTrigger className="w-40 h-9" data-testid={`dx-period-${module}`}><SelectValue /></SelectTrigger>
            <SelectContent>{PERIODS.map(([v, l]) => <SelectItem key={v} value={v}>{l}</SelectItem>)}</SelectContent></Select></div>
        {period === "custom" && <>
          <div><Label className="text-xs">From</Label><DatePicker value={from} onChange={setFrom} testid={`dx-from-${module}`} className="h-9" /></div>
          <div><Label className="text-xs">To</Label><DatePicker value={to} onChange={setTo} testid={`dx-to-${module}`} className="h-9" /></div>
        </>}
        <Button size="sm" variant="outline" className="h-9" onClick={doExport} disabled={!!busy} data-testid={`dx-export-${module}`}><FileSpreadsheet size={13} className="mr-1" />{busy === "export" ? "Exporting…" : "Export Excel"}</Button>
        {importable && (
          <label className="ml-auto">
            <input type="file" accept=".xlsx,.csv" className="hidden" onChange={(e) => { doImport(e.target.files?.[0]); e.target.value = ""; }} data-testid={`dx-import-${module}`} />
            <span className={`inline-flex items-center h-9 px-3 rounded-md border border-border bg-card text-sm cursor-pointer hover:bg-muted ${busy ? "opacity-60 pointer-events-none" : ""}`}><Upload size={13} className="mr-1" />{busy === "import" ? "Importing…" : "Import Excel / CSV"}</span>
          </label>
        )}
      </div>
      <Dialog open={!!result} onOpenChange={(o) => !o && setResult(null)}>
        <DialogContent className="max-w-lg" data-testid="dx-import-result">
          <DialogHeader><DialogTitle className="font-display text-2xl">Import summary</DialogTitle><DialogDescription>{label || module}</DialogDescription></DialogHeader>
          <div className="grid grid-cols-3 gap-2 text-center">
            <div className="rounded-lg bg-emerald-50 border border-emerald-200 p-3"><div className="font-display text-3xl text-emerald-700" data-testid="dx-result-created">{result?.created}</div><div className="text-[10px] uppercase tracking-widest">New</div></div>
            <div className="rounded-lg bg-sky-50 border border-sky-200 p-3"><div className="font-display text-3xl text-sky-700" data-testid="dx-result-updated">{result?.updated}</div><div className="text-[10px] uppercase tracking-widest">Updated</div></div>
            <div className="rounded-lg bg-red-50 border border-red-200 p-3"><div className="font-display text-3xl text-red-700" data-testid="dx-result-errors">{result?.error_count}</div><div className="text-[10px] uppercase tracking-widest">Skipped</div></div>
          </div>
          {result?.sheets?.length > 1 && <div className="text-xs text-muted-foreground">{result.sheets.map((s) => <div key={s.sheet}>{s.sheet}: {s.created} new, {s.updated} updated</div>)}</div>}
          {result?.errors?.length > 0 ? (
            <div className="max-h-48 overflow-y-auto rounded-md border border-border p-2 text-xs space-y-1">{result.errors.map((e, i) => <div key={i} className="flex gap-1.5"><AlertTriangle size={12} className="text-amber-600 shrink-0 mt-0.5" />{e}</div>)}</div>
          ) : <div className="text-xs text-emerald-700 flex items-center gap-1"><CheckCircle2 size={12} />All rows processed.</div>}
        </DialogContent>
      </Dialog>
    </>
  );
}
