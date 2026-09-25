import { useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import { api } from "@/lib/api";
import { PropertyCard } from "@/components/PropertyCard";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Button } from "@/components/ui/button";
import { SlidersHorizontal } from "lucide-react";

export default function PropertyList({ defaultListing = "sale", title, subtitle }) {
  const loc = useLocation();
  const initial = new URLSearchParams(loc.search);
  const [filters, setFilters] = useState({
    listing_type: initial.get("listing_type") || defaultListing,
    property_type: initial.get("property_type") || "all",
    city: initial.get("city") || "",
    search: initial.get("search") || "",
  });
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);

  const load = async () => {
    setLoading(true);
    try {
      const params = { ...filters };
      if (params.property_type === "all") delete params.property_type;
      const { data } = await api.get("/properties", { params });
      setItems(data.items || []);
    } finally { setLoading(false); }
  };

  useEffect(() => { load(); /* eslint-disable-next-line */ }, []);

  return (
    <div>
      <section className="brand-gradient grain text-white py-16 lg:py-24">
        <div className="max-w-7xl mx-auto px-5 lg:px-10">
          <div className="text-[10px] uppercase tracking-[0.32em] text-gold-light mb-4">{title || "Explore"}</div>
          <h1 className="font-display text-4xl sm:text-5xl lg:text-6xl leading-[0.95] max-w-3xl">{subtitle || "Homes, offices and land — for a discerning few."}</h1>
        </div>
      </section>

      <section className="max-w-7xl mx-auto px-5 lg:px-10 -mt-10 relative z-10">
        <div className="glass rounded-xl p-4 grid grid-cols-2 lg:grid-cols-5 gap-3 items-center shadow-[0_20px_40px_rgba(15,76,129,0.12)]" data-testid="property-filters">
          <Select value={filters.listing_type} onValueChange={(v) => setFilters({ ...filters, listing_type: v })}>
            <SelectTrigger data-testid="filter-listing-type"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="sale">For Sale</SelectItem>
              <SelectItem value="rent">For Rent</SelectItem>
              <SelectItem value="lease">For Lease</SelectItem>
            </SelectContent>
          </Select>
          <Select value={filters.property_type} onValueChange={(v) => setFilters({ ...filters, property_type: v })}>
            <SelectTrigger data-testid="filter-property-type"><SelectValue placeholder="Type" /></SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All types</SelectItem>
              <SelectItem value="flat">Flat</SelectItem>
              <SelectItem value="villa">Villa</SelectItem>
              <SelectItem value="plot">Plot</SelectItem>
              <SelectItem value="office">Office</SelectItem>
              <SelectItem value="shop">Shop</SelectItem>
              <SelectItem value="warehouse">Warehouse</SelectItem>
              <SelectItem value="agricultural">Agricultural</SelectItem>
              <SelectItem value="commercial">Commercial</SelectItem>
              <SelectItem value="residential">Residential</SelectItem>
            </SelectContent>
          </Select>
          <Input placeholder="City" value={filters.city} onChange={(e) => setFilters({ ...filters, city: e.target.value })} data-testid="filter-city" />
          <Input placeholder="Keyword" value={filters.search} onChange={(e) => setFilters({ ...filters, search: e.target.value })} className="col-span-2 lg:col-span-1" data-testid="filter-search" />
          <Button onClick={load} className="bg-brand hover:bg-brand-600 text-white" data-testid="apply-filters-btn"><SlidersHorizontal size={14} className="mr-2" />Apply</Button>
        </div>
      </section>

      <section className="max-w-7xl mx-auto px-5 lg:px-10 py-14">
        {loading ? (
          <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-6">
            {Array.from({ length: 6 }).map((_, i) => <div key={i} className="h-80 rounded-xl bg-card border border-border animate-pulse" />)}
          </div>
        ) : items.length === 0 ? (
          <div className="text-center py-24">
            <div className="font-display text-3xl mb-2">No properties match your filters</div>
            <p className="text-muted-foreground">Try broadening your search — or reach out to our advisors directly.</p>
          </div>
        ) : (
          <>
            <div className="text-sm text-muted-foreground mb-6">{items.length} properties</div>
            <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-6">
              {items.map((p) => <PropertyCard key={p.id} p={p} />)}
            </div>
          </>
        )}
      </section>
    </div>
  );
}
