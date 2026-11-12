import { useEffect, useState } from "react";
import { api, formatCurrency } from "@/lib/api";
import { confirmDelete } from "@/lib/confirmDelete";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger, DialogFooter } from "@/components/ui/dialog";
import { Plus, Pencil, Trash2, Search, Star } from "lucide-react";
import { toast } from "sonner";
import PhoneInput, { validatePhone } from "@/components/PhoneInput";
import { SALE_RANGES, RENT_RANGES } from "@/components/listings/listingMeta";
import { X } from "lucide-react";
import { ExportImportBar } from "@/components/ExportImportBar";

const EMPTY = {
  title: "", description: "", property_type: "flat", listing_type: "sale",
  price: 0, area_sqft: 0, bedrooms: 0, bathrooms: 0, address: "", city: "", state: "", pincode: "",
  amenities: [], nearby: [], images: [], videos: [], floor_plans: [], status: "available", featured: false,
  owner_name: "", owner_mobile: "", sourcing_manager_name: "", sourcing_manager_mobile: "",
};

export default function AdminProperties() {
  const [items, setItems] = useState([]);
  const [search, setSearch] = useState("");
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY);
  const [busy, setBusy] = useState(false);

  const [filters, setFilters] = useState({ city: "all", bedrooms: "all", listing_type: "all", range: "all" });
  const [cities, setCities] = useState([]);
  const setF = (k, v) => setFilters((f) => ({ ...f, [k]: v, ...(k === "listing_type" ? { range: "all" } : {}) }));
  const ranges = filters.listing_type === "rent" ? RENT_RANGES : SALE_RANGES;
  const filtersDirty = Object.values(filters).some((v) => v !== "all");
  const load = async () => {
    const params = {};
    if (search) params.search = search;
    if (filters.city !== "all") params.city = filters.city;
    if (filters.bedrooms !== "all") params.bedrooms = filters.bedrooms;
    if (filters.listing_type !== "all") params.listing_type = filters.listing_type;
    if (filters.range !== "all") { const [lo, hi] = filters.range.split("-"); if (lo) params.min_price = lo; if (hi) params.max_price = hi; }
    const { data } = await api.get("/properties", { params });
    if (data.cities) setCities(data.cities);
    setItems(data.items || []);
  };
  useEffect(() => { load(); /* eslint-disable-next-line */ }, [filters]);

  const startNew = () => { setEditing(null); setForm(EMPTY); setOpen(true); };
  const startEdit = (p) => {
    setEditing(p);
    setForm({ ...EMPTY, ...p });
    setOpen(true);
  };

  const submit = async (e) => {
    e.preventDefault();
    // Validate mobile numbers (optional but if present must be 10 digits)
    const own = validatePhone(form.owner_mobile, { required: false });
    if (!own.ok) { setTimeout(() => toast.error(`Owner mobile: ${own.error}`), 0); return; }
    const src = validatePhone(form.sourcing_manager_mobile, { required: false });
    if (!src.ok) { setTimeout(() => toast.error(`Sourcing manager mobile: ${src.error}`), 0); return; }
    setBusy(true);
    try {
      const payload = {
        ...form,
        price: Number(form.price) || 0,
        area_sqft: Number(form.area_sqft) || 0,
        bedrooms: Number(form.bedrooms) || 0,
        bathrooms: Number(form.bathrooms) || 0,
        amenities: typeof form.amenities === "string" ? form.amenities.split(",").map((s) => s.trim()).filter(Boolean) : form.amenities,
        nearby: typeof form.nearby === "string" ? form.nearby.split(",").map((s) => s.trim()).filter(Boolean) : form.nearby,
        images: typeof form.images === "string" ? form.images.split(",").map((s) => s.trim()).filter(Boolean) : form.images,
      };
      if (editing) await api.put(`/properties/${editing.id}`, payload);
      else await api.post("/properties", payload);
      toast.success(editing ? "Property updated" : "Property created");
      setOpen(false); load();
    } catch (e) {
      toast.error(e.response?.data?.detail || "Failed to save");
    } finally { setBusy(false); }
  };

  const del = async (p) => {
    if (!(await confirmDelete("Properties", `Delete "${p.title}"?`))) return;
    try {
      await api.delete(`/properties/${p.id}`);
      toast.success("Deleted"); load();
    } catch { toast.error("Delete failed"); }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="text-[10px] uppercase tracking-[0.28em] text-brand mb-1">Inventory</div>
          <h1 className="font-display text-4xl leading-tight">Properties</h1>
        </div>
        <div className="flex gap-2 flex-wrap">
          <div className="relative flex-1 min-w-[180px]">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" size={14} />
            <Input placeholder="Search properties" value={search} onChange={(e) => setSearch(e.target.value)} onKeyDown={(e) => e.key === "Enter" && load()} className="pl-9 w-full sm:w-64" data-testid="properties-search" />
          </div>
          <Button onClick={load} variant="outline" data-testid="properties-refresh">Search</Button>
          <Button onClick={startNew} className="bg-brand text-white hover:bg-brand-600" data-testid="add-property-btn"><Plus size={14} className="mr-1" />Add property</Button>
        </div>
      </div>
      <div className="rounded-xl border border-border bg-card p-3 grid grid-cols-2 md:grid-cols-4 xl:grid-cols-5 gap-2 items-center" data-testid="property-filters">
        <Select value={filters.city} onValueChange={(v) => setF("city", v)}>
          <SelectTrigger className="h-9" data-testid="pf-location"><SelectValue placeholder="Location" /></SelectTrigger>
          <SelectContent><SelectItem value="all">All locations</SelectItem>{cities.map((c) => <SelectItem key={c} value={c}>{c}</SelectItem>)}</SelectContent>
        </Select>
        <Select value={filters.bedrooms} onValueChange={(v) => setF("bedrooms", v)}>
          <SelectTrigger className="h-9" data-testid="pf-config"><SelectValue placeholder="Configuration" /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">Any configuration</SelectItem><SelectItem value="0">1 RK / Studio</SelectItem><SelectItem value="1">1 BHK</SelectItem>
            <SelectItem value="2">2 BHK</SelectItem><SelectItem value="3">3 BHK</SelectItem><SelectItem value="4">4+ BHK</SelectItem>
          </SelectContent>
        </Select>
        <Select value={filters.listing_type} onValueChange={(v) => setF("listing_type", v)}>
          <SelectTrigger className="h-9" data-testid="pf-listing-type"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value="all">Sale, Rent & Lease</SelectItem><SelectItem value="sale">For Sale</SelectItem><SelectItem value="rent">For Rent</SelectItem><SelectItem value="lease">For Lease</SelectItem></SelectContent>
        </Select>
        <Select value={filters.range} onValueChange={(v) => setF("range", v)}>
          <SelectTrigger className="h-9" data-testid="pf-range"><SelectValue /></SelectTrigger>
          <SelectContent>{ranges.map((r) => <SelectItem key={r.value} value={r.value}>{r.label}</SelectItem>)}</SelectContent>
        </Select>
        <div className="flex items-center gap-2 text-xs text-muted-foreground col-span-2 md:col-span-4 xl:col-span-1">
          <span data-testid="pf-count">{items.length} shown</span>
          {filtersDirty && <Button variant="ghost" size="sm" className="h-8 text-xs" onClick={() => setFilters({ city: "all", bedrooms: "all", listing_type: "all", range: "all" })} data-testid="pf-clear"><X size={12} className="mr-1" />Clear</Button>}
        </div>
      </div>
      <ExportImportBar module="properties" label="Properties" />

      <div className="rounded-xl border border-border bg-card overflow-x-auto">
        <table className="w-full text-sm min-w-[760px]">
          <thead className="bg-muted/50 text-xs uppercase tracking-widest text-muted-foreground">
            <tr>
              <th className="text-left px-4 py-3">Property</th>
              <th className="text-left px-4 py-3">Type</th>
              <th className="text-left px-4 py-3">Location</th>
              <th className="text-left px-4 py-3">Price</th>
              <th className="text-left px-4 py-3">Status</th>
              <th className="text-left px-4 py-3">Featured</th>
              <th className="text-right px-4 py-3">Actions</th>
            </tr>
          </thead>
          <tbody>
            {items.length === 0 && <tr><td colSpan={7} className="text-center py-16 text-muted-foreground">{filtersDirty || search ? "No properties match these filters." : "No properties yet — create your first listing."}</td></tr>}
            {items.map((p) => (
              <tr key={p.id} className="border-t border-border hover:bg-muted/30" data-testid={`property-row-${p.id}`}>
                <td className="px-4 py-3">
                  <div className="flex items-center gap-3">
                    <img src={p.images?.[0] || "https://images.pexels.com/photos/29334668/pexels-photo-29334668.png?auto=compress&cs=tinysrgb&dpr=2&h=650&w=940"} alt="" className="w-12 h-12 rounded object-cover" />
                    <div className="max-w-xs">
                      <div className="font-medium line-clamp-1">{p.title}</div>
                      <div className="text-xs text-muted-foreground">{p.bedrooms}BHK · {p.area_sqft} sqft</div>
                    </div>
                  </div>
                </td>
                <td className="px-4 py-3"><span className="text-xs uppercase tracking-widest bg-brand-50 text-brand px-2 py-0.5 rounded">{p.property_type}</span></td>
                <td className="px-4 py-3">{p.city}</td>
                <td className="px-4 py-3 font-medium">{formatCurrency(p.price)}</td>
                <td className="px-4 py-3"><span className="text-xs uppercase tracking-widest bg-gold/15 text-gold-dark px-2 py-0.5 rounded">{p.status}</span></td>
                <td className="px-4 py-3">{p.featured ? <Star size={14} className="text-gold fill-gold" /> : "—"}</td>
                <td className="px-4 py-3 text-right">
                  <Button variant="ghost" size="sm" onClick={() => startEdit(p)} data-testid={`edit-${p.id}`}><Pencil size={14} /></Button>
                  <Button data-perm="delete" variant="ghost" size="sm" onClick={() => del(p)} data-testid={`del-${p.id}`}><Trash2 size={14} className="text-destructive" /></Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-3xl max-h-[90vh] overflow-y-auto">
          <DialogHeader><DialogTitle className="font-display text-2xl">{editing ? "Edit property" : "New property"}</DialogTitle></DialogHeader>
          <form onSubmit={submit} className="space-y-4" data-testid="property-form">
            <div className="grid md:grid-cols-2 gap-3">
              <div className="md:col-span-2"><Label>Title</Label><Input required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} data-testid="p-title" /></div>
              <div className="md:col-span-2"><Label>Description</Label><Textarea rows={3} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} data-testid="p-desc" /></div>
              <div><Label>Property Type</Label>
                <Select value={form.property_type} onValueChange={(v) => setForm({ ...form, property_type: v })}><SelectTrigger data-testid="p-ptype"><SelectValue /></SelectTrigger>
                  <SelectContent>{["flat","villa","plot","office","shop","warehouse","agricultural","residential","commercial"].map(t => <SelectItem key={t} value={t}>{t}</SelectItem>)}</SelectContent>
                </Select>
              </div>
              <div><Label>Listing Type</Label>
                <Select value={form.listing_type} onValueChange={(v) => setForm({ ...form, listing_type: v })}><SelectTrigger data-testid="p-ltype"><SelectValue /></SelectTrigger>
                  <SelectContent>{["sale","rent","lease"].map(t => <SelectItem key={t} value={t}>{t}</SelectItem>)}</SelectContent>
                </Select>
              </div>
              <div><Label>Price (₹)</Label><Input type="number" value={form.price} onChange={(e) => setForm({ ...form, price: e.target.value })} data-testid="p-price" /></div>
              <div><Label>Area (sqft)</Label><Input type="number" value={form.area_sqft} onChange={(e) => setForm({ ...form, area_sqft: e.target.value })} data-testid="p-area" /></div>
              <div><Label>Bedrooms</Label><Input type="number" value={form.bedrooms} onChange={(e) => setForm({ ...form, bedrooms: e.target.value })} /></div>
              <div><Label>Bathrooms</Label><Input type="number" value={form.bathrooms} onChange={(e) => setForm({ ...form, bathrooms: e.target.value })} /></div>
              <div className="md:col-span-2"><Label>Address</Label><Input value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} /></div>
              <div><Label>City</Label><Input required value={form.city} onChange={(e) => setForm({ ...form, city: e.target.value })} data-testid="p-city" /></div>
              <div><Label>State</Label><Input value={form.state} onChange={(e) => setForm({ ...form, state: e.target.value })} /></div>
              <div><Label>Status</Label>
                <Select value={form.status} onValueChange={(v) => setForm({ ...form, status: v })}><SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent>{["available","pending","sold","rented"].map(t => <SelectItem key={t} value={t}>{t}</SelectItem>)}</SelectContent>
                </Select>
              </div>
              <div className="flex items-center gap-3 pt-6"><Switch checked={!!form.featured} onCheckedChange={(v) => setForm({ ...form, featured: v })} data-testid="p-featured" /><Label>Featured</Label></div>

              <div className="md:col-span-2 rounded-lg border border-border bg-muted/30 p-4 mt-1">
                <div className="text-xs uppercase tracking-widest text-brand mb-3">Sourcing &amp; Ownership</div>
                <div className="grid md:grid-cols-2 gap-3">
                  <div>
                    <Label>Owner name</Label>
                    <Input value={form.owner_name} onChange={(e) => setForm({ ...form, owner_name: e.target.value })} data-testid="p-owner-name" placeholder="Property owner full name" />
                  </div>
                  <div>
                    <Label>Owner mobile <span className="text-muted-foreground text-xs">(10 digits)</span></Label>
                    <PhoneInput required={false} value={form.owner_mobile} onChange={(v) => setForm({ ...form, owner_mobile: v })} data-testid="p-owner-mobile" />
                  </div>
                  <div>
                    <Label>Sourcing manager</Label>
                    <Input value={form.sourcing_manager_name} onChange={(e) => setForm({ ...form, sourcing_manager_name: e.target.value })} data-testid="p-sourcing-name" placeholder="Internal source / broker name" />
                  </div>
                  <div>
                    <Label>Sourcing manager mobile <span className="text-muted-foreground text-xs">(10 digits)</span></Label>
                    <PhoneInput required={false} value={form.sourcing_manager_mobile} onChange={(v) => setForm({ ...form, sourcing_manager_mobile: v })} data-testid="p-sourcing-mobile" />
                  </div>
                </div>
              </div>
              <div className="md:col-span-2"><Label>Image URLs (comma separated)</Label><Textarea rows={2} value={Array.isArray(form.images) ? form.images.join(", ") : form.images} onChange={(e) => setForm({ ...form, images: e.target.value })} data-testid="p-images" /></div>
              <div className="md:col-span-2"><Label>Amenities (comma separated)</Label><Input value={Array.isArray(form.amenities) ? form.amenities.join(", ") : form.amenities} onChange={(e) => setForm({ ...form, amenities: e.target.value })} /></div>
              <div className="md:col-span-2"><Label>Nearby (comma separated)</Label><Input value={Array.isArray(form.nearby) ? form.nearby.join(", ") : form.nearby} onChange={(e) => setForm({ ...form, nearby: e.target.value })} /></div>
            </div>
            <DialogFooter><Button type="submit" disabled={busy} className="bg-brand text-white hover:bg-brand-600" data-testid="p-submit">{busy ? "Saving…" : editing ? "Update" : "Create"}</Button></DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
