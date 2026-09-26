import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Database } from "lucide-react";
import { Toaster } from "sonner";
import { ExportImportBar } from "@/components/ExportImportBar";

export default function DataCentre() {
  const [modules, setModules] = useState([]);
  useEffect(() => { api.get("/data/modules").then((r) => setModules(r.data.modules || [])).catch(() => setModules([])); }, []);
  return (
    <div className="space-y-5" data-testid="data-centre-page">
      <Toaster richColors position="top-right" />
      <div>
        <div className="text-[10px] uppercase tracking-[0.28em] text-brand mb-1 flex items-center gap-1.5"><Database size={12} />Super Admin</div>
        <h1 className="font-display text-3xl md:text-4xl leading-tight">Data Centre</h1>
        <p className="text-sm text-muted-foreground mt-1 max-w-2xl">Export any module to Excel by month, quarter, year or a custom date range. Import the same file back — rows with a matching ID or unique key (lead code, phone, staff email, listing code, bill no…) are updated; new rows are added. Reports are export-only.</p>
      </div>
      <div className="grid gap-3">
        {modules.map((m) => (
          <div key={m.key} data-testid={`dx-module-${m.key}`}>
            <ExportImportBar module={m.key} label={m.label} importable={m.importable} compact />
            {m.sheets.length > 1 && <div className="text-[11px] text-muted-foreground px-1 mt-1">Sheets: {m.sheets.join(" · ")}</div>}
          </div>
        ))}
      </div>
    </div>
  );
}
