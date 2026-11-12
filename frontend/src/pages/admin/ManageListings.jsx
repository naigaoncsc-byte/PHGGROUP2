import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, formatCurrency } from "@/lib/api";
import { confirmDelete } from "@/lib/confirmDelete";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter, DialogDescription } from "@/components/ui/dialog";
import { Plus, Search, Pencil, Globe, EyeOff, Archive, Trash2, ExternalLink, IndianRupee, Star, RotateCcw } from "lucide-react";
import { toast } from "sonner";
import { LISTING_TYPES, TYPE_LABEL, STATUS_META, FALLBACK_IMG } from "@/components/listings/listingMeta";
import { ExportImportBar } from "@/components/ExportImportBar";

const TABS = ["all", "published", "draft", "unpublished", "archived"];

export default function ManageListings() {
  const navigate = useNavigate();
  const [meta, setMeta] = useState(null);
  const [items, setItems] = useState([]);
  const [counts, setCounts] = useState({});
  const [tab, setTab] = useState("all");
  const [filters, setFilters] = useState({ q: "", purpose: "all", property_type: "all" });
  const [loading, setLoading] = useState(true);
  const [priceEdit, setPriceEdit] = useState(null);
  const [price, setPrice] = useState("");

  useEffect(() => { api.get("/listings/meta").then((r) => setMeta(r.data)).catch(() => toast.error("Could not load settings")); }, []);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params = { status: tab };
      if (filters.q) params.q = filters.q;
      if (filters.purpose !== "all") params.purpose = filters.purpose;
      if (filters.property_type !== "all") params.property_type = filters.property_type;
      const { data } = await api.get("/listings", { params });
      setItems(data.items || []); setCounts(data.counts || {});
    } catch (e) { toast.error(e.response?.data?.detail || "Failed to load"); }
    finally { setLoading(false); }
  }, [tab, filters]);

  useEffect(() => { const h = setTimeout(load, filters.q ? 300 : 0); return () => clearTimeout(h); }, [load, filters.q]);

  const act = async (fn, msg) => { try { await fn(); toast.success(msg); load(); } catch (e) { toast.error(e.response?.data?.detail || "Action failed"); } };
  const setStatus = (p, status, msg) => act(() => api.patch(`/listings/${p.id}/status`, { status }), msg);
  const remove = async (p) => { if (await confirmDelete("Website Listings", `Permanently delete "${p.title}"?`)) act(() => api.delete(`/listings/${p.id}`), "Deleted"); };
  const savePrice = () => act(async () => {
    const { id, created_at, updated_at, created_by, created_by_name, updated_by, updated_by_name, listing_code, status, published_at, ...rest } = priceEdit;
    await api.put(`/listings/${id}`, { ...rest, price: Number(price) || 0 }); setPriceEdit(null);
  }, "Price updated — live on website");

  if (!meta) return <div className="p-6 text-sm text-muted-foreground">Loading…</div>;
  if (!meta.can_view) return <div className="p-6 text-sm text-muted-foreground" data-testid="listings-forbidden">You don't have permission to manage properties.</div>;

  return (
    <div className="space-y-5" data-testid="manage-listings-page">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="text-[10px] uppercase tracking-[0.32em] text-brand">Website inventory</div>
          <h1 className="font-display text-3xl md:text-4xl leading-tight">Manage Properties</h1>
          <p className="text-sm text-muted-foreground mt-1">Only <b>Published</b> properties appear on the public website.</p>
        </div>
        <div className="flex gap-2">
          <a href="/properties" target="_blank" rel="noreferrer"><Button variant="outline" size="sm" data-testid="view-public-listings-btn"><ExternalLink size={14} className="mr-1.5" />Public page</Button></a>
          {meta.can_create && <Link to="/admin/listings/new"><Button size="sm" className="bg-brand hover:bg-brand-600 text-white" data-testid="add-listing-btn"><Plus size={14} className="mr-1.5" />Add Property</Button></Link>}
        </div>
      </div>
      <ExportImportBar module="listings" label="Website Listings" />

      <div className="flex gap-1 overflow-x-auto pb-1" data-testid="listing-status-tabs">
        {TABS.map((s) => (
          <button key={s} type="button" onClick={() => setTab(s)} className={`shrink-0 rounded-full px-3.5 py-1.5 text-xs font-medium border transition ${tab === s ? "bg-brand text-white border-brand" : "bg-card border-border hover:bg-muted"}`} data-testid={`listing-tab-${s}`}>
            {s === "all" ? "All" : STATUS_META[s].label} <span className="opacity-70">({counts[s] ?? 0})</span>
          </button>
        ))}
      </div>

      <div className="rounded-xl border border-border bg-card p-3 grid grid-cols-2 md:grid-cols-4 gap-2" data-testid="listing-filters">
        <div className="relative col-span-2">
          <Search size={13} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-muted-foreground" />
          <Input value={filters.q} onChange={(e) => setFilters({ ...filters, q: e.target.value })} placeholder="Search title, project, builder, location, city, code…" className="pl-8 h-9" data-testid="listing-search-input" />
        </div>
        <Select value={filters.purpose} onValueChange={(v) => setFilters({ ...filters, purpose: v })}>
          <SelectTrigger className="h-9" data-testid="listing-filter-purpose"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value="all">Sale & Rent</SelectItem><SelectItem value="sale">For Sale</SelectItem><SelectItem value="rent">For Rent</SelectItem></SelectContent>
        </Select>
        <Select value={filters.property_type} onValueChange={(v) => setFilters({ ...filters, property_type: v })}>
          <SelectTrigger className="h-9" data-testid="listing-filter-type"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value="all">All types</SelectItem>{LISTING_TYPES.map((t) => <SelectItem key={t.value} value={t.value}>{t.label}</SelectItem>)}</SelectContent>
        </Select>
      </div>

      <div className={`rounded-xl border border-border bg-card overflow-x-auto ${loading ? "opacity-60" : ""}`}>
        <table className="w-full text-sm min-w-[900px]" data-testid="listings-table">
          <thead className="bg-muted/50 text-[11px] uppercase tracking-widest text-muted-foreground">
            <tr><th className="text-left px-3 py-3">Property</th><th className="text-left px-3 py-3">Type · Purpose</th><th className="text-left px-3 py-3">Location</th><th className="text-left px-3 py-3">Price / Rent</th><th className="text-left px-3 py-3">Status</th><th className="text-left px-3 py-3">Updated</th><th className="text-right px-3 py-3">Actions</th></tr>
          </thead>
          <tbody>
            {items.length === 0 && <tr><td colSpan={7} className="text-center py-14 text-muted-foreground" data-testid="listings-empty">No properties here yet.</td></tr>}
            {items.map((p) => (
              <tr key={p.id} className="border-t border-border hover:bg-muted/30" data-testid={`listing-row-${p.id}`}>
                <td className="px-3 py-2">
                  <div className="flex items-center gap-3">
                    <img src={p.photos?.[0] || FALLBACK_IMG} alt="" className="w-14 h-11 rounded object-cover bg-muted shrink-0" />
                    <div className="min-w-0">
                      <div className="font-medium truncate max-w-[260px] flex items-center gap-1">{p.featured && <Star size={11} className="text-gold fill-gold shrink-0" />}{p.title}</div>
                      <div className="text-[11px] text-muted-foreground">{p.listing_code}{p.project_name ? ` · ${p.project_name}` : ""}</div>
                    </div>
                  </div>
                </td>
                <td className="px-3 py-2 text-xs">{TYPE_LABEL[p.property_type]} · <span className={p.purpose === "rent" ? "text-violet-700" : "text-brand"}>{p.purpose === "rent" ? "Rent" : "Sale"}</span></td>
                <td className="px-3 py-2 text-xs">{[p.location, p.city].filter(Boolean).join(", ") || "—"}</td>
                <td className="px-3 py-2">
                  <button type="button" onClick={() => { setPriceEdit(p); setPrice(p.price || ""); }} className="group inline-flex items-center gap-1 font-display text-lg text-brand hover:underline" title="Change price" data-testid={`listing-price-${p.id}`}>
                    {formatCurrency(p.price)}{p.purpose === "rent" && <span className="text-[10px] text-muted-foreground">/mo</span>}<Pencil size={11} className="opacity-0 group-hover:opacity-100" />
                  </button>
                </td>
                <td className="px-3 py-2"><span className={`text-xs border rounded-full px-2 py-0.5 ${STATUS_META[p.status]?.chip}`} data-testid={`listing-status-${p.id}`}>{STATUS_META[p.status]?.label}</span></td>
                <td className="px-3 py-2 text-xs text-muted-foreground">{(p.updated_at || p.created_at || "").slice(0, 10).split("-").reverse().join("-")}<div>{p.updated_by_name || p.created_by_name}</div></td>
                <td className="px-3 py-2">
                  <div className="flex items-center justify-end gap-0.5">
                    {p.status === "published" && <a href={`/properties/${p.id}`} target="_blank" rel="noreferrer"><Button size="icon" variant="ghost" className="h-7 w-7" title="View on website" data-testid={`listing-view-${p.id}`}><ExternalLink size={13} /></Button></a>}
                    {(meta.can_edit || (meta.can_create && p.created_by === meta.me.id && p.status === "draft")) && <Button size="icon" variant="ghost" className="h-7 w-7" onClick={() => navigate(`/admin/listings/${p.id}/edit`)} title="Edit" data-testid={`listing-edit-${p.id}`}><Pencil size={13} /></Button>}
                    {meta.can_edit && p.status !== "published" && p.status !== "archived" && <Button size="icon" variant="ghost" className="h-7 w-7 text-emerald-700" onClick={() => setStatus(p, "published", "Published — live on website")} title="Publish" data-testid={`listing-publish-${p.id}`}><Globe size={13} /></Button>}
                    {meta.can_edit && p.status === "published" && <Button size="icon" variant="ghost" className="h-7 w-7 text-amber-700" onClick={() => setStatus(p, "unpublished", "Unpublished — hidden from website")} title="Unpublish" data-testid={`listing-unpublish-${p.id}`}><EyeOff size={13} /></Button>}
                    {meta.can_archive && p.status !== "archived" && <Button size="icon" variant="ghost" className="h-7 w-7" onClick={() => setStatus(p, "archived", "Archived")} title="Archive" data-testid={`listing-archive-${p.id}`}><Archive size={13} /></Button>}
                    {meta.can_edit && p.status === "archived" && <Button size="icon" variant="ghost" className="h-7 w-7" onClick={() => setStatus(p, "draft", "Restored to drafts")} title="Restore" data-testid={`listing-restore-${p.id}`}><RotateCcw size={13} /></Button>}
                    {meta.me.role === "super_admin" && <Button data-perm="delete" size="icon" variant="ghost" className="h-7 w-7 text-red-600" onClick={() => remove(p)} title="Delete permanently" data-testid={`listing-delete-${p.id}`}><Trash2 size={13} /></Button>}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <Dialog open={!!priceEdit} onOpenChange={(o) => !o && setPriceEdit(null)}>
        <DialogContent className="max-w-sm" data-testid="price-dialog">
          <DialogHeader><DialogTitle className="font-display text-2xl">Change {priceEdit?.purpose === "rent" ? "monthly rent" : "asking price"}</DialogTitle><DialogDescription className="line-clamp-1">{priceEdit?.title}</DialogDescription></DialogHeader>
          <Label className="text-xs">Amount (₹)</Label>
          <div className="relative"><IndianRupee size={14} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-muted-foreground" /><Input type="number" min="0" value={price} onChange={(e) => setPrice(e.target.value)} className="pl-8" autoFocus data-testid="price-input" /></div>
          <div className="text-xs text-muted-foreground">= {formatCurrency(Number(price) || 0)}</div>
          <DialogFooter><Button variant="outline" onClick={() => setPriceEdit(null)}>Cancel</Button><Button className="bg-brand hover:bg-brand-600 text-white" onClick={savePrice} data-testid="price-save-btn">Update</Button></DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
