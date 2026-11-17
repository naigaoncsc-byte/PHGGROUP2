import { useEffect, useRef, useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { ImagePlus, Upload, Trash2, Sparkles, Film, CheckSquare, Square } from "lucide-react";

export function AdAssets({ ad, onChange, canEdit, imageProvider }) {
  const fileRef = useRef(null);
  const [type, setType] = useState("photo");
  const [busy, setBusy] = useState("");
  const selected = ad.selected_asset_ids || [];
  const generating = (ad.assets || []).some((a) => a.status === "generating");
  useEffect(() => {
    if (!generating) return undefined;
    const t = setInterval(() => api.get(`/ads/drafts/${ad.id}`).then((r) => { onChange(r.data); const a = r.data.assets.find((x) => x.status === "failed" && !x._seen); if (!r.data.assets.some((x) => x.status === "generating")) toast[a ? "error" : "success"](a ? `Image generation failed: ${a.error}` : "AI image ready"); }).catch(() => {}), 4000);
    return () => clearInterval(t);
  }, [generating, ad.id]); // eslint-disable-line react-hooks/exhaustive-deps
  const call = async (label, fn) => { setBusy(label); try { const { data } = await fn(); onChange(data); } catch (e) { toast.error(formatApiError(e.response?.data?.detail)); } finally { setBusy(""); } };
  const upload = async (file) => {
    if (!file) return;
    const fd = new FormData(); fd.append("file", file); fd.append("asset_type", type); fd.append("label", file.name); fd.append("is_actual_property_photo", type === "photo" ? "true" : "false");
    await call("upload", () => api.post(`/ads/drafts/${ad.id}/assets`, fd, { headers: { "Content-Type": "multipart/form-data" } }));
    toast.success(`${type} uploaded`);
  };
  const toggle = (id) => call("select", () => api.put(`/ads/drafts/${ad.id}`, { selected_asset_ids: selected.includes(id) ? selected.filter((x) => x !== id) : [...selected, id] }));
  return (
    <div className="space-y-3" data-testid="ad-assets">
      {canEdit && <div className="flex flex-wrap items-center gap-2">
        <select value={type} onChange={(e) => setType(e.target.value)} className="h-9 rounded-md border border-border bg-background px-2 text-sm" data-testid="ad-asset-type"><option value="photo">Authorized property photo</option><option value="logo">Logo</option><option value="video">Video (MP4/MOV ≤60MB)</option></select>
        <input ref={fileRef} type="file" className="hidden" accept={type === "video" ? "video/mp4,video/quicktime" : "image/jpeg,image/png,image/webp"} onChange={(e) => upload(e.target.files?.[0])} data-testid="ad-asset-file" />
        <Button size="sm" variant="outline" onClick={() => fileRef.current?.click()} disabled={!!busy} data-testid="ad-asset-upload"><Upload size={13} className="mr-1" />{busy === "upload" ? "Uploading…" : "Upload"}</Button>
        <Button size="sm" variant="outline" onClick={() => call("import", () => api.post(`/ads/drafts/${ad.id}/assets/from-property`))} disabled={!!busy} data-testid="ad-asset-import"><ImagePlus size={13} className="mr-1" />Import CRM property photos</Button>
        <Button size="sm" variant="outline" onClick={() => call("ai", () => api.post(`/ads/drafts/${ad.id}/generate-image`, {}))} disabled={!!busy || !imageProvider || generating} title={imageProvider ? "" : "No image-generation provider configured"} data-testid="ad-asset-generate"><Sparkles size={13} className="mr-1" />{generating ? "Generating…" : "Generate AI illustrative image ($0.04)"}</Button>
      </div>}
      {generating && <div className="text-xs text-muted-foreground animate-pulse" data-testid="ad-asset-generating">Asset generation in progress (up to ~60s)… provider: Google Nano Banana. You can keep working; this list refreshes automatically.</div>}
      {ad.assets?.length === 0 && <p className="text-sm text-muted-foreground">No creative assets yet. Import the CRM property photos, upload authorized media, or generate an illustrative AI image.</p>}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {ad.assets?.map((a) => (
          <div key={a.id} className={`rounded-xl border overflow-hidden ${selected.includes(a.id) ? "border-brand ring-2 ring-brand/30" : "border-border"}`} data-testid={`ad-asset-${a.id}`}>
            {a.type === "video" ? <div className="aspect-video bg-black grid place-items-center text-white"><Film size={28} /></div>
              : a.status === "generating" ? <div className="aspect-[4/3] bg-muted grid place-items-center text-xs text-muted-foreground animate-pulse">Generating…</div>
                : a.status === "failed" ? <div className="aspect-[4/3] bg-red-50 grid place-items-center text-xs text-red-700 p-2 text-center" data-testid={`ad-asset-failed-${a.id}`}>Failed: {a.error}</div>
                  : <img src={a.url} alt={a.label} className="aspect-[4/3] w-full object-cover" />}
            <div className="p-2 text-xs space-y-1">
              <div className="font-medium truncate">{a.label}</div>
              <div className={`inline-block px-1.5 py-0.5 rounded text-[10px] uppercase tracking-wider ${a.is_ai_generated ? "bg-amber-100 text-amber-800" : a.is_actual_property_photo ? "bg-emerald-100 text-emerald-800" : "bg-muted"}`} data-testid={`ad-asset-tag-${a.id}`}>{a.is_ai_generated ? "AI-generated · illustrative, not the actual property" : a.is_actual_property_photo ? "Actual property photo" : a.type}</div>
              {a.cost_usd != null && <div className="text-muted-foreground">Generation cost ${a.cost_usd} · {a.provider}</div>}
              <div className="flex items-center justify-between pt-1">
                <button type="button" className="inline-flex items-center gap-1 text-brand disabled:opacity-50" disabled={!canEdit || (a.status && a.status !== "ready")} onClick={() => toggle(a.id)} data-testid={`ad-asset-select-${a.id}`}>{selected.includes(a.id) ? <CheckSquare size={14} /> : <Square size={14} />}{selected.includes(a.id) ? "Selected" : "Use in ad"}</button>
                {canEdit && <button type="button" className="text-muted-foreground hover:text-red-600" onClick={() => call("rm", () => api.delete(`/ads/drafts/${ad.id}/assets/${a.id}`))} data-testid={`ad-asset-remove-${a.id}`}><Trash2 size={14} /></button>}
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
