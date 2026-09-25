import { useRef, useState } from "react";
import { BACKEND_URL } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { ImagePlus, X, Star, Loader2 } from "lucide-react";
import { toast } from "sonner";

export function ListingPhotoUploader({ photos, onChange }) {
  const inputRef = useRef(null);
  const [uploading, setUploading] = useState(0);

  const upload = async (files) => {
    const list = Array.from(files || []).filter((f) => /^image\/(jpeg|png|webp)$/.test(f.type));
    if (!list.length) { toast.error("Please choose JPG, PNG or WEBP images"); return; }
    setUploading(list.length);
    const added = [];
    for (const f of list) {
      if (f.size > 8 * 1024 * 1024) { toast.error(`${f.name} is over 8 MB`); setUploading((n) => n - 1); continue; }
      const fd = new FormData(); fd.append("file", f);
      try {
        const res = await fetch(`${BACKEND_URL}/api/listings/upload`, { method: "POST", body: fd, credentials: "include" });
        if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || `Upload failed (${res.status})`);
        added.push((await res.json()).url);
      } catch (e) { toast.error(e.message); }
      setUploading((n) => n - 1);
    }
    if (added.length) onChange([...photos, ...added]);
  };

  const remove = (i) => onChange(photos.filter((_, idx) => idx !== i));
  const makeCover = (i) => onChange([photos[i], ...photos.filter((_, idx) => idx !== i)]);

  return (
    <div data-testid="listing-photo-uploader">
      <div className="grid grid-cols-3 sm:grid-cols-4 lg:grid-cols-6 gap-3">
        {photos.map((src, i) => (
          <div key={src} className="relative group aspect-[4/3] rounded-lg overflow-hidden border border-border bg-muted" data-testid={`listing-photo-${i}`}>
            <img src={src} alt="" className="w-full h-full object-cover" />
            {i === 0 && <span className="absolute top-1.5 left-1.5 text-[9px] uppercase tracking-widest bg-gold text-brand-900 px-1.5 py-0.5 rounded-full font-semibold">Cover</span>}
            <div className="absolute inset-0 bg-black/45 opacity-0 group-hover:opacity-100 transition flex items-center justify-center gap-1.5">
              {i !== 0 && <button type="button" onClick={() => makeCover(i)} className="w-7 h-7 rounded-full bg-white text-brand grid place-items-center" title="Make cover" data-testid={`listing-photo-cover-${i}`}><Star size={13} /></button>}
              <button type="button" onClick={() => remove(i)} className="w-7 h-7 rounded-full bg-white text-red-600 grid place-items-center" title="Remove" data-testid={`listing-photo-remove-${i}`}><X size={13} /></button>
            </div>
          </div>
        ))}
        <button type="button" onClick={() => inputRef.current?.click()} disabled={uploading > 0}
          className="aspect-[4/3] rounded-lg border-2 border-dashed border-border hover:border-brand hover:bg-brand-50/40 transition grid place-items-center text-muted-foreground text-xs"
          onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); upload(e.dataTransfer.files); }} data-testid="listing-photo-add-btn">
          {uploading > 0 ? <span className="flex flex-col items-center gap-1"><Loader2 size={18} className="animate-spin" />Uploading {uploading}…</span> : <span className="flex flex-col items-center gap-1"><ImagePlus size={18} />Add photos</span>}
        </button>
      </div>
      <input ref={inputRef} type="file" accept="image/jpeg,image/png,image/webp" multiple className="hidden" onChange={(e) => { upload(e.target.files); e.target.value = ""; }} data-testid="listing-photo-input" />
      <p className="text-[11px] text-muted-foreground mt-2">JPG / PNG / WEBP up to 8 MB each. First photo is the cover — hover to change.</p>
      {photos.length > 0 && <Button type="button" variant="ghost" size="sm" className="mt-1 text-xs text-red-600 h-7" onClick={() => onChange([])} data-testid="listing-photo-clear-btn">Remove all</Button>}
    </div>
  );
}
