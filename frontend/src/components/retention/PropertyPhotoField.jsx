import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Image as ImageIcon, Upload, X, Check, Eye } from "lucide-react";

export function PropertyPhotoField({ value, onChange, customerId, propertyName }) {
  const [pick, setPick] = useState(false);
  const [preview, setPreview] = useState(null);
  const upload = async (file) => {
    if (!file) return;
    const fd = new FormData(); fd.append("file", file);
    try { const { data } = await api.post("/retention/assets", fd, { headers: { "Content-Type": "multipart/form-data" } }); onChange(data.url); toast.success("Photo uploaded"); }
    catch (e) { toast.error(e.response?.data?.detail || "Upload failed"); }
  };
  const openPreview = async () => {
    try { const { data } = await api.get(`/retention/customers/${customerId}/email-preview`, { params: { event: "possession" }, responseType: "text" }); setPreview(data); }
    catch (e) { toast.error(e.response?.data?.detail || "Could not load preview"); }
  };
  return (
    <div className="sm:col-span-3 rounded-lg border border-dashed border-border p-3" data-testid="ret-c-photo-block">
      <div className="flex flex-wrap items-center gap-3">
        <div className="h-16 w-24 rounded-md bg-muted overflow-hidden flex items-center justify-center shrink-0" data-testid="ret-c-photo-thumb">
          {value ? <img src={value} alt="" className="h-full w-full object-cover" /> : <ImageIcon size={18} className="text-muted-foreground" />}
        </div>
        <div className="flex-1 min-w-[200px]">
          <div className="text-xs font-medium">Property photo for emails</div>
          <div className="text-[11px] text-muted-foreground" data-testid="ret-c-photo-mode">{value ? "Admin-picked photo — used in every retention email to this customer." : "Automatic: photo of the property linked to their lead, else a title match on the property name, else the template image."}</div>
        </div>
        <div className="flex flex-wrap gap-1.5">
          <Button type="button" size="sm" variant="outline" onClick={() => setPick(true)} data-testid="ret-c-photo-pick"><ImageIcon size={13} className="mr-1" />Pick from properties</Button>
          <label className="inline-flex"><input type="file" accept="image/*" className="hidden" onChange={(e) => upload(e.target.files?.[0])} data-testid="ret-c-photo-upload" /><Button type="button" size="sm" variant="outline" asChild><span><Upload size={13} className="mr-1" />Upload</span></Button></label>
          {value && <Button type="button" size="sm" variant="ghost" onClick={() => onChange("")} data-testid="ret-c-photo-clear"><X size={13} className="mr-1" />Use automatic</Button>}
          {customerId && <Button type="button" size="sm" variant="ghost" onClick={openPreview} title="Preview the email with the saved photo" data-testid="ret-c-photo-preview"><Eye size={13} className="mr-1" />Email preview</Button>}
        </div>
      </div>
      <PhotoPickerDialog open={pick} onClose={() => setPick(false)} initialQuery={propertyName} onPick={(url) => { onChange(url); setPick(false); }} />
      <Dialog open={!!preview} onOpenChange={(o) => !o && setPreview(null)}><DialogContent className="max-w-2xl" data-testid="ret-c-email-preview-dialog"><DialogHeader><DialogTitle className="font-display text-2xl">Email preview (saved data)</DialogTitle></DialogHeader>
        {preview && <iframe title="Customer email preview" srcDoc={preview} className="w-full h-[70vh] rounded-lg border border-border bg-white" data-testid="ret-c-email-preview-frame" />}</DialogContent></Dialog>
    </div>
  );
}

function PhotoPickerDialog({ open, onClose, onPick, initialQuery }) {
  const [q, setQ] = useState("");
  const [items, setItems] = useState(null);
  const [sel, setSel] = useState("");
  useEffect(() => { if (open) { setQ(initialQuery || ""); setSel(""); } }, [open, initialQuery]);
  useEffect(() => {
    if (!open) return;
    const t = setTimeout(() => api.get("/retention/property-photos", { params: q ? { q } : {} }).then((r) => setItems(r.data.items)).catch(() => setItems([])), 250);
    return () => clearTimeout(t);
  }, [q, open]);
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}><DialogContent className="max-w-3xl max-h-[90vh] overflow-y-auto" data-testid="ret-photo-picker">
      <DialogHeader><DialogTitle className="font-display text-2xl">Pick the property photo</DialogTitle></DialogHeader>
      <Input placeholder="Search property / listing title" value={q} onChange={(e) => setQ(e.target.value)} data-testid="ret-photo-picker-search" />
      {items === null && <div className="text-xs text-muted-foreground py-6 text-center">Loading…</div>}
      {items && items.length === 0 && <div className="text-xs text-muted-foreground py-6 text-center" data-testid="ret-photo-picker-empty">No properties with photos match. Try another name or upload a photo instead.</div>}
      <div className="space-y-4">{(items || []).map((it) => (
        <div key={`${it.source}-${it.id}`} data-testid={`ret-photo-group-${it.id}`}>
          <div className="text-xs font-medium">{it.title} <span className="text-muted-foreground font-normal">· {it.subtitle || it.source}</span></div>
          <div className="mt-1 grid grid-cols-3 sm:grid-cols-5 gap-2">{it.photos.map((p, i) => (
            <button type="button" key={p} onClick={() => setSel(p)} className={`relative aspect-[4/3] rounded-md overflow-hidden border-2 ${sel === p ? "border-brand" : "border-transparent"}`} data-testid={`ret-photo-${it.id}-${i}`}>
              <img src={p} alt="" className="h-full w-full object-cover" loading="lazy" />{sel === p && <span className="absolute top-1 right-1 rounded-full bg-brand text-white p-0.5"><Check size={12} /></span>}
            </button>))}</div>
        </div>))}</div>
      <div className="flex justify-end gap-2 pt-2"><Button variant="outline" onClick={onClose}>Cancel</Button><Button className="bg-brand text-white" disabled={!sel} onClick={() => onPick(sel)} data-testid="ret-photo-picker-use">Use this photo</Button></div>
    </DialogContent></Dialog>
  );
}
