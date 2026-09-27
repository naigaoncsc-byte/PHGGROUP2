import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "@/lib/api";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Search, MapPin, SearchX, X, SlidersHorizontal } from "lucide-react";
import { ListingCard } from "@/components/listings/ListingCard";
import { LISTING_TYPES, SALE_RANGES, RENT_RANGES, CONFIGURATIONS } from "@/components/listings/listingMeta";

const read = (sp) => ({ q: sp.get("q") || "", purpose: sp.get("purpose") || "sale", type: sp.get("type") || "all", config: sp.get("config") || "all", range: sp.get("range") || "all", sort: sp.get("sort") || "newest" });

export default function PropertiesSearch() {
  const [sp, setSp] = useSearchParams();
  const [f, setF] = useState(() => read(sp));
  const [q, setQ] = useState(f.q);
  const [data, setData] = useState({ items: [], total: 0, cities: [] });
  const [loading, setLoading] = useState(true);

  useEffect(() => { const n = read(sp); setF(n); setQ(n.q); }, [sp]);

  useEffect(() => {
    setLoading(true);
    const params = { purpose: f.purpose, sort: f.sort, limit: 60 };
    if (f.q) params.q = f.q;
    if (f.type !== "all") params.property_type = f.type;
    if (f.config !== "all") params.configuration = f.config;
    if (f.range !== "all") { const [lo, hi] = f.range.split("-"); if (lo) params.min_price = lo; if (hi) params.max_price = hi; }
    api.get("/public/listings", { params }).then((r) => setData(r.data)).catch(() => setData({ items: [], total: 0, cities: [] })).finally(() => setLoading(false));
  }, [f]);

  const apply = (patch) => {
    const n = { ...f, q, ...patch };
    if (patch.purpose && patch.purpose !== f.purpose) n.range = "all";
    const next = new URLSearchParams();
    if (n.q) next.set("q", n.q);
    if (n.purpose !== "sale") next.set("purpose", n.purpose);
    if (n.type !== "all") next.set("type", n.type);
    if (n.config !== "all") next.set("config", n.config);
    if (n.range !== "all") next.set("range", n.range);
    if (n.sort !== "newest") next.set("sort", n.sort);
    setSp(next);
  };
  const clear = () => { setQ(""); setSp(new URLSearchParams()); };
  const ranges = f.purpose === "rent" ? RENT_RANGES : SALE_RANGES;
  const active = useMemo(() => [f.q && `“${f.q}”`, f.type !== "all" && LISTING_TYPES.find((t) => t.value === f.type)?.label, f.config !== "all" && CONFIGURATIONS.find((c) => c.value === f.config)?.label, f.range !== "all" && ranges.find((r) => r.value === f.range)?.label].filter(Boolean), [f, ranges]);

  return (
    <div data-testid="properties-search-page">
      <section className="brand-gradient grain text-white pt-14 pb-24 lg:pt-20 lg:pb-28">
        <div className="max-w-7xl mx-auto px-5 lg:px-10">
          <div className="text-[10px] uppercase tracking-[0.32em] text-gold-light mb-4">Find your next address</div>
          <h1 className="font-display text-4xl sm:text-5xl lg:text-6xl leading-[0.95] max-w-3xl">{f.purpose === "rent" ? "Homes & spaces to rent." : "Properties worth owning."}</h1>

          <form onSubmit={(e) => { e.preventDefault(); apply({}); }} className="mt-10 glass rounded-2xl p-3 max-w-4xl" data-testid="listing-search-form">
            <div className="flex rounded-xl overflow-hidden border border-white/30 w-fit mb-3" data-testid="purpose-toggle">
              {[["sale", "Buy"], ["rent", "Rent"]].map(([v, l]) => (
                <button key={v} type="button" onClick={() => apply({ purpose: v })} className={`px-6 py-2 text-sm font-semibold transition ${f.purpose === v ? "bg-gold text-brand-900" : "bg-white/10 text-white hover:bg-white/20"}`} data-testid={`purpose-${v}`}>{l}</button>
              ))}
            </div>
            <div className="flex flex-col md:flex-row gap-2">
              <div className="relative flex-1">
                <MapPin size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-brand" />
                <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by location, area or city — e.g. Andheri, Vasai, Mumbai" className="pl-10 h-12 bg-white/95 text-foreground border-0 text-base" list="listing-cities" data-testid="listing-search-input" />
                <datalist id="listing-cities">{data.cities.map((c) => <option key={c} value={c} />)}</datalist>
              </div>
              <Select value={f.type} onValueChange={(v) => apply({ type: v })}>
                <SelectTrigger className="md:w-36 h-12 bg-white/95 text-foreground border-0" data-testid="filter-type"><SelectValue /></SelectTrigger>
                <SelectContent><SelectItem value="all">All types</SelectItem>{LISTING_TYPES.map((t) => <SelectItem key={t.value} value={t.value}>{t.label}</SelectItem>)}</SelectContent>
              </Select>
              <Select value={f.config} onValueChange={(v) => apply({ config: v })}>
                <SelectTrigger className="md:w-44 h-12 bg-white/95 text-foreground border-0" data-testid="filter-config"><SelectValue /></SelectTrigger>
                <SelectContent>{CONFIGURATIONS.map((c) => <SelectItem key={c.value} value={c.value}>{c.label}</SelectItem>)}</SelectContent>
              </Select>
              <Select value={f.range} onValueChange={(v) => apply({ range: v })}>
                <SelectTrigger className="md:w-48 h-12 bg-white/95 text-foreground border-0" data-testid="filter-range"><SelectValue /></SelectTrigger>
                <SelectContent>{ranges.map((r) => <SelectItem key={r.value} value={r.value}>{r.label}</SelectItem>)}</SelectContent>
              </Select>
              <Button type="submit" className="h-12 bg-gold hover:bg-gold-dark text-brand-900 rounded-lg px-7 text-base" data-testid="listing-search-btn"><Search size={16} className="mr-2" />Search</Button>
            </div>
          </form>
        </div>
      </section>

      <section className="max-w-7xl mx-auto px-5 lg:px-10 -mt-10 relative z-10 pb-24">
        <div className="glass rounded-xl px-4 py-3 flex flex-wrap items-center gap-2 shadow-[0_20px_40px_rgba(15,76,129,0.12)]" data-testid="results-bar">
          <SlidersHorizontal size={14} className="text-brand" />
          <span className="text-sm font-medium" data-testid="results-count">{loading ? "Searching…" : `${data.total} ${data.total === 1 ? "property" : "properties"} ${f.purpose === "rent" ? "for rent" : "for sale"}`}</span>
          {active.map((a) => <span key={a} className="text-xs bg-brand-50 text-brand rounded-full px-2.5 py-1">{a}</span>)}
          {(active.length > 0 || f.purpose !== "sale") && <button type="button" onClick={clear} className="text-xs text-muted-foreground hover:text-brand inline-flex items-center gap-1" data-testid="clear-filters-btn"><X size={12} />Clear filters</button>}
          <div className="ml-auto">
            <Select value={f.sort} onValueChange={(v) => apply({ sort: v })}>
              <SelectTrigger className="h-8 text-xs w-40 bg-white/80" data-testid="sort-select"><SelectValue /></SelectTrigger>
              <SelectContent><SelectItem value="newest">Newest first</SelectItem><SelectItem value="price_asc">Price: low to high</SelectItem><SelectItem value="price_desc">Price: high to low</SelectItem></SelectContent>
            </Select>
          </div>
        </div>

        <div className="mt-8">
          {loading ? (
            <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-6">{Array.from({ length: 6 }).map((_, i) => <div key={i} className="h-80 rounded-xl bg-card border border-border animate-pulse" />)}</div>
          ) : data.items.length === 0 ? (
            <div className="text-center py-20 rounded-xl border border-dashed border-border bg-card" data-testid="no-results">
              <SearchX size={36} className="mx-auto text-brand/60" />
              <div className="font-display text-3xl mt-4">No properties found</div>
              <p className="text-muted-foreground mt-2 max-w-md mx-auto">We couldn't find any {f.purpose === "rent" ? "rentals" : "properties for sale"}{f.q ? ` in “${f.q}”` : ""} matching your filters. Try another location or broaden your search.</p>
              <Button onClick={clear} className="mt-6 bg-brand hover:bg-brand-600 text-white rounded-full px-6" data-testid="no-results-clear-btn"><X size={14} className="mr-2" />Clear filters</Button>
            </div>
          ) : (
            <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-6" data-testid="listing-results">{data.items.map((p) => <ListingCard key={p.id} p={p} />)}</div>
          )}
        </div>
      </section>
    </div>
  );
}
