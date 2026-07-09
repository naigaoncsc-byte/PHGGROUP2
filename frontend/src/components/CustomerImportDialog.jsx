import { useState } from "react";
import { api, API, formatApiError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Upload, FileSpreadsheet, Link2, Download, CheckCircle2 } from "lucide-react";
import { toast } from "sonner";

export default function CustomerImportDialog({ open, onOpenChange, onImported }) {
  const [tab, setTab] = useState("file");
  const [file, setFile] = useState(null);
  const [sourceUrl, setSourceUrl] = useState("");
  const [defaultType, setDefaultType] = useState("buyer");
  const [skipDup, setSkipDup] = useState(true);
  const [preview, setPreview] = useState(null);
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);

  const reset = () => { setFile(null); setSourceUrl(""); setPreview(null); setResult(null); };

  const runPreview = async () => {
    setBusy(true); setResult(null);
    try {
      const fd = new FormData();
      if (tab === "file" && file) fd.append("file", file);
      if (tab === "gsheet" && sourceUrl) fd.append("source_url", sourceUrl);
      const { data } = await api.post("/customers/import/preview", fd);
      setPreview(data);
    } catch (e) {
      toast.error(formatApiError(e.response?.data?.detail) || "Preview failed");
    } finally { setBusy(false); }
  };

  const runImport = async () => {
    setBusy(true);
    try {
      const fd = new FormData();
      if (tab === "file" && file) fd.append("file", file);
      if (tab === "gsheet" && sourceUrl) fd.append("source_url", sourceUrl);
      fd.append("default_customer_type", defaultType);
      fd.append("skip_duplicates", String(skipDup));
      const { data } = await api.post("/customers/import", fd);
      setResult(data);
      onImported && onImported(data);
      toast.success(`${data.imported} customers imported${data.skipped ? ` · ${data.skipped} skipped` : ""}`);
    } catch (e) {
      toast.error(formatApiError(e.response?.data?.detail) || "Import failed");
    } finally { setBusy(false); }
  };

  const downloadTemplate = () => window.open(`${API}/customers/import/template.csv`, "_blank");

  return (
    <Dialog open={open} onOpenChange={(v) => { onOpenChange(v); if (!v) reset(); }}>
      <DialogContent className="max-w-2xl">
        <DialogHeader>
          <DialogTitle className="font-display text-2xl flex items-center gap-2"><FileSpreadsheet size={20} className="text-brand" /> Import customers</DialogTitle>
        </DialogHeader>

        {result ? (
          <div className="text-center py-8 space-y-3" data-testid="import-result">
            <CheckCircle2 className="mx-auto text-emerald-500" size={40} />
            <div className="font-display text-2xl">Import complete</div>
            <div className="flex justify-center gap-4 text-sm">
              <span className="rounded-md bg-emerald-100 text-emerald-800 px-3 py-1"><b>{result.imported}</b> imported</span>
              <span className="rounded-md bg-muted text-muted-foreground px-3 py-1"><b>{result.skipped}</b> skipped</span>
              <span className="rounded-md bg-brand-50 text-brand px-3 py-1"><b>{result.total_rows}</b> rows scanned</span>
            </div>
            {result.errors?.length > 0 && (
              <div className="text-left rounded-lg border border-border p-3 bg-muted/40 max-h-40 overflow-y-auto">
                <div className="text-[10px] uppercase tracking-widest text-muted-foreground mb-1">Skipped rows</div>
                {result.errors.map((e, i) => (
                  <div key={i} className="text-xs">Row {e.row}: {e.reason}</div>
                ))}
              </div>
            )}
            <Button onClick={() => { reset(); }} variant="outline" data-testid="import-another">Import another file</Button>
          </div>
        ) : (
          <div className="space-y-4">
            <Tabs value={tab} onValueChange={setTab}>
              <TabsList className="w-full grid grid-cols-2" data-testid="import-tabs">
                <TabsTrigger value="file" data-testid="tab-file"><Upload size={14} className="mr-2" />Upload Excel / CSV</TabsTrigger>
                <TabsTrigger value="gsheet" data-testid="tab-gsheet"><Link2 size={14} className="mr-2" />Google Sheet URL</TabsTrigger>
              </TabsList>
              <TabsContent value="file" className="mt-4 space-y-3">
                <Label>Choose a .xlsx or .csv file</Label>
                <Input type="file" accept=".xlsx,.xls,.csv" onChange={(e) => { setFile(e.target.files?.[0] || null); setPreview(null); }} data-testid="import-file" />
                <div className="flex items-center justify-between text-xs text-muted-foreground">
                  <span>Recognised headers: name, phone, email, customer_type, city, address, notes (many aliases supported).</span>
                  <button type="button" onClick={downloadTemplate} className="inline-flex items-center gap-1 text-brand hover:underline" data-testid="download-template">
                    <Download size={12} />Sample template
                  </button>
                </div>
              </TabsContent>
              <TabsContent value="gsheet" className="mt-4 space-y-3">
                <Label>Google Sheet share URL</Label>
                <Input placeholder="https://docs.google.com/spreadsheets/d/…" value={sourceUrl} onChange={(e) => { setSourceUrl(e.target.value); setPreview(null); }} data-testid="import-gsheet-url" />
                <p className="text-xs text-muted-foreground">Set the sheet sharing to <b>&ldquo;Anyone with the link · Viewer&rdquo;</b>. The first row must contain column headers.</p>
              </TabsContent>
            </Tabs>

            <div className="grid grid-cols-2 gap-4 pt-2 border-t border-border">
              <div>
                <Label className="text-xs">Default customer type (when column missing)</Label>
                <Select value={defaultType} onValueChange={setDefaultType}>
                  <SelectTrigger data-testid="import-default-type"><SelectValue /></SelectTrigger>
                  <SelectContent>{["buyer","seller","tenant","investor","owner"].map((t) => <SelectItem key={t} value={t}>{t}</SelectItem>)}</SelectContent>
                </Select>
              </div>
              <div className="flex items-center gap-3 pt-6">
                <Switch checked={skipDup} onCheckedChange={setSkipDup} data-testid="import-skip-dup" />
                <Label className="cursor-pointer">Skip duplicate phone numbers</Label>
              </div>
            </div>

            {preview && (
              <div className="rounded-lg border border-border p-3 bg-muted/30" data-testid="import-preview">
                <div className="text-[10px] uppercase tracking-widest text-brand mb-2">Preview · {preview.total_rows} rows · format {preview.format}</div>
                <div className="text-xs mb-2"><b>Recognised columns:</b> {preview.recognised_columns.join(", ") || "—"}</div>
                <table className="w-full text-xs">
                  <thead className="text-muted-foreground uppercase tracking-widest">
                    <tr><th className="text-left py-1">Name</th><th className="text-left py-1">Phone</th><th className="text-left py-1">Email</th><th className="text-left py-1">Type</th><th className="text-left py-1">City</th></tr>
                  </thead>
                  <tbody>
                    {preview.sample.slice(0, 5).map((s, i) => (
                      <tr key={i} className="border-t border-border">
                        <td className="py-1">{s.name || "—"}</td>
                        <td className="py-1">{s.phone || "—"}</td>
                        <td className="py-1">{s.email || "—"}</td>
                        <td className="py-1">{s.customer_type || defaultType}</td>
                        <td className="py-1">{s.city || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            <DialogFooter className="gap-2">
              <Button variant="outline" onClick={runPreview} disabled={busy || (tab === "file" ? !file : !sourceUrl)} data-testid="preview-btn">
                {busy ? "Loading…" : "Preview rows"}
              </Button>
              <Button onClick={runImport} disabled={busy || (tab === "file" ? !file : !sourceUrl)} className="bg-brand text-white hover:bg-brand-600" data-testid="import-btn">
                <Upload size={14} className="mr-2" />{busy ? "Importing…" : "Import now"}
              </Button>
            </DialogFooter>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
