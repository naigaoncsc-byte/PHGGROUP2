import { useEffect, useState, useRef } from "react";
import { api } from "@/lib/api";
import { confirmDelete } from "@/lib/confirmDelete";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Switch } from "@/components/ui/switch";
import { Select, SelectTrigger, SelectValue, SelectContent, SelectItem } from "@/components/ui/select";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { Badge } from "@/components/ui/badge";
import { Plus, Pencil, Trash2, Home, Upload, X, Star, ImageOff } from "lucide-react";
import { toast } from "sonner";

const MAX_IMAGES = 12;
const MAX_IMAGE_BYTES = 1024 * 1024; // 1 MB

const EMPTY = {
  title: "", subtitle: "", project_name: "", builder_name: "", location: "", city: "",
  address: "", map_link: "", price: "", price_label: "Starting at",
  bhk: "", carpet_area: "", built_up_area: "", floor: "", facing: "", furnishing: "unfurnished",
  listing_type: "sale", status: "available", rera_number: "", possession: "",
  description: "", amenities: [], highlights: [], images: [],
  is_featured: false, is_active: true, display_order: 0,
};

const STATUS_LABEL = { available: "Available", sold: "Sold", reserved: "Reserved", coming_soon: "Coming Soon" };
const STATUS_STYLE = {
  available: "bg-emerald-100 text-emerald-700",
  sold: "bg-red-100 text-red-700",
  reserved: "bg-amber-100 text-amber-800",
  coming_soon: "bg-sky-100 text-sky-700",
};

const readFileAsDataUri = (file) => new Promise((resolve, reject) => {
  const r = new FileReader();
  r.onload = () => resolve(r.result);
  r.onerror = () => reject(new Error("Read failed"));
  r.readAsDataURL(file);
});

export default function Flats({ canEdit }) {
  const [items, setItems] = useState([]);
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY);
  const [amenity, setAmenity] = useState("");
  const [highlight, setHighlight] = useState("");
  const [busy, setBusy] = useState(false);
  const fileRef = useRef(null);

  const load = async () => {
    try { const { data } = await api.get("/website/flats", { params: { limit: 200 } }); setItems(data || []); }
    catch { setItems([]); }
  };
  useEffect(() => { load(); }, []);

  const openNew = () => { setEditing(null); setForm(EMPTY); setOpen(true); };
  const openEdit = (f) => {
    setEditing(f);
    setForm({ ...EMPTY, ...f, amenities: f.amenities || [], highlights: f.highlights || [], images: f.images || [] });
    setOpen(true);
  };

  const onFiles = async (e) => {
    const files = Array.from(e.target.files || []);
    if (!files.length) return;
    if ((form.images.length + files.length) > MAX_IMAGES) {
      toast.error(`Max ${MAX_IMAGES} images per flat`);
      return;
    }
    const added = [];
    for (const f of files) {
      if (f.size > MAX_IMAGE_BYTES) { toast.error(`${f.name} > 1 MB, skipped`); continue; }
      if (!/^image\//.test(f.type)) { toast.error(`${f.name} is not an image`); continue; }
      try { added.push(await readFileAsDataUri(f)); } catch { toast.error(`Failed to read ${f.name}`); }
    }
    setForm((prev) => ({ ...prev, images: [...prev.images, ...added] }));
    if (fileRef.current) fileRef.current.value = "";
  };
  const removeImage = (idx) => setForm({ ...form, images: form.images.filter((_, i) => i !== idx) });
  const setCover = (idx) => {
    const imgs = [...form.images];
    const [img] = imgs.splice(idx, 1);
    imgs.unshift(img);
    setForm({ ...form, images: imgs });
  };

  const addAmenity = () => { const v = amenity.trim(); if (!v) return; setForm({ ...form, amenities: [...form.amenities, v] }); setAmenity(""); };
  const addHighlight = () => { const v = highlight.trim(); if (!v) return; setForm({ ...form, highlights: [...form.highlights, v] }); setHighlight(""); };

  const save = async (e) => {
    e.preventDefault();
    if (!form.title.trim()) return toast.error("Title is required");
    setBusy(true);
    try {
      const payload = {
        ...form,
        price: Number(form.price) || 0,
        carpet_area: Number(form.carpet_area) || 0,
        built_up_area: Number(form.built_up_area) || 0,
        display_order: Number(form.display_order) || 0,
      };
      if (editing) await api.patch(`/website/flats/${editing.id}`, payload);
      else await api.post("/website/flats", payload);
      toast.success("Saved"); setOpen(false); load();
    } catch (e) { toast.error(e.response?.data?.detail || "Save failed"); }
    finally { setBusy(false); }
  };

  const del = async (f) => {
    if (!(await confirmDelete("Website Flats", `Delete "${f.title}"?`))) return;
    try { await api.delete(`/website/flats/${f.id}`); toast.success("Deleted"); load(); }
    catch { toast.error("Delete failed"); }
  };

  const fmt = (n) => n >= 10000000 ? `₹${(n / 10000000).toFixed(2)} Cr` : n >= 100000 ? `₹${(n / 100000).toFixed(2)} L` : `₹${(Number(n) || 0).toLocaleString("en-IN")}`;

  return (
    <div className="space-y-4">
      <div className="flex justify-between items-center flex-wrap gap-2">
        <div className="text-sm text-muted-foreground">{items.length} flat{items.length !== 1 && "s"} · shown on public website</div>
        {canEdit && <Button onClick={openNew} data-testid="flats-add-btn"><Plus size={16} className="mr-2" />Add Flat</Button>}
      </div>

      <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
        {items.map((f) => (
          <div key={f.id} className="rounded-xl border border-border bg-card overflow-hidden hover-lift" data-testid={`flat-card-${f.id}`}>
            <div className="relative aspect-[4/3] bg-muted">
              {f.images?.[0] ? (
                <img src={f.images[0]} alt={f.title} className="w-full h-full object-cover" />
              ) : (
                <div className="w-full h-full flex items-center justify-center text-muted-foreground/50"><ImageOff size={40} /></div>
              )}
              <div className="absolute top-2 left-2 flex gap-1.5">
                {f.is_featured && <Badge className="bg-gold text-brand-900 text-[10px]"><Star size={10} className="mr-1" />FEATURED</Badge>}
                <Badge className={`${STATUS_STYLE[f.status] || ""} text-[10px]`}>{STATUS_LABEL[f.status] || f.status}</Badge>
              </div>
              {!f.is_active && (
                <div className="absolute inset-0 bg-black/40 flex items-center justify-center">
                  <Badge variant="outline" className="bg-white/90">Inactive</Badge>
                </div>
              )}
            </div>
            <div className="p-4">
              <div className="flex justify-between items-start gap-2">
                <div className="flex-1 min-w-0">
                  <div className="font-display text-lg leading-tight line-clamp-1">{f.title}</div>
                  {f.location && <div className="text-xs text-muted-foreground line-clamp-1">{f.location}</div>}
                </div>
                {canEdit && (
                  <div className="flex gap-1 shrink-0">
                    <Button size="icon" variant="ghost" onClick={() => openEdit(f)} data-testid={`flat-edit-${f.id}`}><Pencil size={14} /></Button>
                    <Button data-perm="delete" size="icon" variant="ghost" onClick={() => del(f)} className="text-destructive" data-testid={`flat-del-${f.id}`}><Trash2 size={14} /></Button>
                  </div>
                )}
              </div>
              <div className="mt-2 flex justify-between items-end">
                <div>
                  {f.bhk && <div className="text-xs text-muted-foreground">{f.bhk}{f.carpet_area ? ` · ${f.carpet_area} sqft` : ""}</div>}
                  <div className="font-display text-xl text-brand">{fmt(f.price)}</div>
                </div>
              </div>
            </div>
          </div>
        ))}
        {items.length === 0 && (
          <div className="col-span-full text-center py-16 text-muted-foreground border border-dashed rounded-xl">
            <Home className="mx-auto mb-3 opacity-30" size={40} />
            No flats yet. Add your first listing.
          </div>
        )}
      </div>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-3xl max-h-[92vh] overflow-y-auto">
          <DialogHeader><DialogTitle>{editing ? "Edit flat" : "New flat"}</DialogTitle></DialogHeader>
          <form onSubmit={save} className="space-y-4">
            <div className="grid sm:grid-cols-2 gap-3">
              <F label="Title *" className="sm:col-span-2"><Input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} required placeholder="2 BHK in Sunshine Heights" data-testid="flat-title" /></F>
              <F label="Subtitle"><Input value={form.subtitle} onChange={(e) => setForm({ ...form, subtitle: e.target.value })} placeholder="Sea-facing • Modular kitchen" /></F>
              <F label="Project"><Input value={form.project_name} onChange={(e) => setForm({ ...form, project_name: e.target.value })} /></F>
              <F label="Builder"><Input value={form.builder_name} onChange={(e) => setForm({ ...form, builder_name: e.target.value })} /></F>
              <F label="Location / area"><Input value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} placeholder="Naigaon East" /></F>
              <F label="City"><Input value={form.city} onChange={(e) => setForm({ ...form, city: e.target.value })} placeholder="Mumbai" /></F>
              <F label="Full address" className="sm:col-span-2"><Input value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} /></F>
              <F label="Map link" className="sm:col-span-2"><Input value={form.map_link} onChange={(e) => setForm({ ...form, map_link: e.target.value })} placeholder="https://maps.google.com/…" /></F>

              <F label="Price (₹)"><Input type="number" value={form.price} onChange={(e) => setForm({ ...form, price: e.target.value })} data-testid="flat-price" /></F>
              <F label="Price label"><Input value={form.price_label} onChange={(e) => setForm({ ...form, price_label: e.target.value })} placeholder="Starting at" /></F>
              <F label="BHK"><Input value={form.bhk} onChange={(e) => setForm({ ...form, bhk: e.target.value })} placeholder="2 BHK" /></F>
              <F label="Carpet area (sqft)"><Input type="number" value={form.carpet_area} onChange={(e) => setForm({ ...form, carpet_area: e.target.value })} /></F>
              <F label="Built-up area (sqft)"><Input type="number" value={form.built_up_area} onChange={(e) => setForm({ ...form, built_up_area: e.target.value })} /></F>
              <F label="Floor"><Input value={form.floor} onChange={(e) => setForm({ ...form, floor: e.target.value })} placeholder="7 of 14" /></F>
              <F label="Facing"><Input value={form.facing} onChange={(e) => setForm({ ...form, facing: e.target.value })} placeholder="East" /></F>
              <F label="Furnishing">
                <Select value={form.furnishing} onValueChange={(v) => setForm({ ...form, furnishing: v })}>
                  <SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="unfurnished">Unfurnished</SelectItem>
                    <SelectItem value="semi_furnished">Semi-furnished</SelectItem>
                    <SelectItem value="fully_furnished">Fully furnished</SelectItem>
                  </SelectContent>
                </Select>
              </F>
              <F label="Listing type">
                <Select value={form.listing_type} onValueChange={(v) => setForm({ ...form, listing_type: v })}>
                  <SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="sale">Sale</SelectItem>
                    <SelectItem value="rent">Rent</SelectItem>
                    <SelectItem value="lease">Lease</SelectItem>
                  </SelectContent>
                </Select>
              </F>
              <F label="Status">
                <Select value={form.status} onValueChange={(v) => setForm({ ...form, status: v })}>
                  <SelectTrigger data-testid="flat-status"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    {Object.entries(STATUS_LABEL).map(([k, v]) => <SelectItem key={k} value={k}>{v}</SelectItem>)}
                  </SelectContent>
                </Select>
              </F>
              <F label="RERA number"><Input value={form.rera_number} onChange={(e) => setForm({ ...form, rera_number: e.target.value })} /></F>
              <F label="Possession"><Input value={form.possession} onChange={(e) => setForm({ ...form, possession: e.target.value })} placeholder="Ready / Dec 2026" /></F>
              <F label="Display order"><Input type="number" value={form.display_order} onChange={(e) => setForm({ ...form, display_order: e.target.value })} /></F>
            </div>

            <F label="Description"><Textarea rows={3} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></F>

            <div>
              <Label className="text-xs text-muted-foreground mb-2 block">Amenities</Label>
              <div className="flex gap-2 mb-2">
                <Input value={amenity} onChange={(e) => setAmenity(e.target.value)} placeholder="Gym, Pool, 24×7 security…" onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), addAmenity())} />
                <Button type="button" onClick={addAmenity}>Add</Button>
              </div>
              <div className="flex flex-wrap gap-2">
                {(form.amenities || []).map((a, i) => (
                  <Badge key={i} variant="outline" className="gap-1">{a} <button type="button" onClick={() => setForm({ ...form, amenities: form.amenities.filter((_, j) => j !== i) })}><X size={11} /></button></Badge>
                ))}
              </div>
            </div>

            <div>
              <Label className="text-xs text-muted-foreground mb-2 block">Highlights</Label>
              <div className="flex gap-2 mb-2">
                <Input value={highlight} onChange={(e) => setHighlight(e.target.value)} placeholder="Vaastu compliant" onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), addHighlight())} />
                <Button type="button" onClick={addHighlight}>Add</Button>
              </div>
              <div className="flex flex-wrap gap-2">
                {(form.highlights || []).map((h, i) => (
                  <Badge key={i} variant="outline" className="gap-1">{h} <button type="button" onClick={() => setForm({ ...form, highlights: form.highlights.filter((_, j) => j !== i) })}><X size={11} /></button></Badge>
                ))}
              </div>
            </div>

            <div>
              <Label className="text-xs text-muted-foreground mb-2 block">Images ({form.images.length}/{MAX_IMAGES}, ≤1 MB each) — first image is the cover</Label>
              <input ref={fileRef} type="file" accept="image/*" multiple onChange={onFiles} className="hidden" id="flat-image-upload" data-testid="flat-image-input" />
              <label htmlFor="flat-image-upload" className="inline-flex items-center gap-2 px-3 py-2 rounded-md border border-dashed border-brand text-brand text-sm cursor-pointer hover:bg-brand/5">
                <Upload size={14} /> Upload images
              </label>
              <div className="mt-3 grid grid-cols-3 sm:grid-cols-4 gap-2">
                {form.images.map((im, i) => (
                  <div key={i} className="relative group rounded-md overflow-hidden border border-border aspect-square bg-muted">
                    <img src={im} alt="" className="w-full h-full object-cover" />
                    <div className="absolute inset-0 bg-black/50 opacity-0 group-hover:opacity-100 flex items-center justify-center gap-1 transition">
                      {i !== 0 && <button type="button" onClick={() => setCover(i)} className="text-white text-[10px] bg-brand rounded px-2 py-1">Cover</button>}
                      <button type="button" onClick={() => removeImage(i)} className="text-white bg-destructive rounded p-1"><X size={12} /></button>
                    </div>
                    {i === 0 && <div className="absolute top-1 left-1 text-[9px] bg-gold text-brand-900 rounded px-1.5 py-0.5 font-bold">COVER</div>}
                  </div>
                ))}
              </div>
            </div>

            <div className="flex flex-wrap gap-4 pt-2">
              <label className="flex items-center gap-2 text-sm cursor-pointer">
                <Switch checked={form.is_featured} onCheckedChange={(v) => setForm({ ...form, is_featured: v })} data-testid="flat-featured" />
                Featured on homepage
              </label>
              <label className="flex items-center gap-2 text-sm cursor-pointer">
                <Switch checked={form.is_active} onCheckedChange={(v) => setForm({ ...form, is_active: v })} data-testid="flat-active" />
                Active (visible on website)
              </label>
            </div>

            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setOpen(false)}>Cancel</Button>
              <Button type="submit" disabled={busy} data-testid="flat-save">{busy ? "Saving…" : "Save"}</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}

function F({ label, children, className = "" }) {
  return (
    <div className={className}>
      <Label className="text-xs text-muted-foreground mb-1 block">{label}</Label>
      {children}
    </div>
  );
}
