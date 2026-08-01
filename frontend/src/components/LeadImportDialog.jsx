import { useState } from "react";
import { api, API, formatApiError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { Upload, FileSpreadsheet, Download, CheckCircle2, Loader2 } from "lucide-react";
import { toast } from "sonner";

/**
 * LeadImportDialog — bulk import leads from XLSX/CSV.
 * Uses POST /api/leads/import (multipart file + skip_duplicates + default_source).
 */
export default function LeadImportDialog({ open, onOpenChange, onImported }) {
  const [file, setFile] = useState(null);
  const [skipDup, setSkipDup] = useState(true);
  const [defaultSource, setDefaultSource] = useState("import");
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);

  const reset = () => { setFile(null); setResult(null); };

  const submit = async () => {
    if (!file) { toast.error("Please pick an XLSX or CSV file"); return; }
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("skip_duplicates", String(skipDup));
      fd.append("default_source", defaultSource);
      const { data } = await api.post("/leads/import", fd);
      setResult(data);
      toast.success(`Imported ${data.imported} leads`);
      onImported?.(data);
    } catch (e) {
      toast.error(formatApiError(e.response?.data?.detail) || "Import failed");
    } finally { setBusy(false); }
  };

  return (
    <Dialog open={open} onOpenChange={(v) => { if (!v) reset(); onOpenChange?.(v); }}>
      <DialogContent className="max-w-lg" data-testid="lead-import-dialog">
        <DialogHeader>
          <DialogTitle className="font-display text-2xl flex items-center gap-2">
            <FileSpreadsheet size={20} className="text-brand" /> Import leads
          </DialogTitle>
          <p className="text-xs text-muted-foreground mt-1">Upload an Excel (.xlsx) or CSV with columns: name, phone, email, source, interest, budget, city, stage, temperature, notes.</p>
        </DialogHeader>

        <div className="space-y-3">
          <div>
            <Label className="text-xs">Excel / CSV file</Label>
            <Input
              type="file"
              accept=".xlsx,.csv"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              data-testid="lead-import-file"
            />
          </div>
          <div>
            <Label className="text-xs">Default source (used if the row has no source column)</Label>
            <Input value={defaultSource} onChange={(e) => setDefaultSource(e.target.value)} placeholder="import / facebook / website / …" data-testid="lead-import-source" />
          </div>
          <div className="flex items-center gap-3 py-1">
            <Switch checked={skipDup} onCheckedChange={setSkipDup} data-testid="lead-import-dedupe" />
            <Label className="cursor-pointer">Skip rows whose phone already exists</Label>
          </div>

          <a
            href={`${API}/leads/import/template.csv`}
            className="inline-flex items-center gap-1 text-xs text-brand hover:underline"
            data-testid="lead-import-template"
          >
            <Download size={12} /> Download CSV template
          </a>

          {result && (
            <div className="rounded-md bg-emerald-50 border border-emerald-200 p-3 text-sm text-emerald-900" data-testid="lead-import-result">
              <div className="flex items-center gap-2 font-medium"><CheckCircle2 size={14} /> {result.imported} imported · {result.skipped} skipped</div>
              {result.errors?.length > 0 && (
                <details className="mt-2 text-xs">
                  <summary className="cursor-pointer">Show {result.errors.length} skipped row{result.errors.length !== 1 ? "s" : ""}</summary>
                  <ul className="mt-1 space-y-0.5">
                    {result.errors.map((e, i) => (
                      <li key={i}>Row {e.row}: {e.reason}</li>
                    ))}
                  </ul>
                </details>
              )}
            </div>
          )}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange?.(false)} disabled={busy}>Close</Button>
          <Button onClick={submit} disabled={busy || !file} className="bg-brand text-white hover:bg-brand-600" data-testid="lead-import-submit">
            {busy ? <Loader2 size={14} className="mr-2 animate-spin" /> : <Upload size={14} className="mr-2" />}
            {busy ? "Importing…" : "Import"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
