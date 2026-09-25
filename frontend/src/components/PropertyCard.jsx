import { Link } from "react-router-dom";
import { formatCurrency } from "@/lib/api";
import { ArrowRight, MapPin, BedDouble, Bath, Square } from "lucide-react";

const FALLBACK_IMG = "https://images.pexels.com/photos/29334668/pexels-photo-29334668.png?auto=compress&cs=tinysrgb&dpr=2&h=650&w=940";

export function PropertyCard({ p }) {
  return (
    <Link to={`/property/${p.id}`} className="group block rounded-xl overflow-hidden bg-card border border-border hover-lift" data-testid={`property-card-${p.id}`}>
      <div className="relative aspect-[4/3] overflow-hidden bg-muted">
        <img src={p.images?.[0] || FALLBACK_IMG} alt={p.title} className="w-full h-full object-cover group-hover:scale-105 transition duration-700" />
        <div className="absolute top-3 left-3 flex gap-2">
          {p.featured && <span className="text-[10px] uppercase tracking-[0.2em] bg-gold text-brand-900 px-2.5 py-1 rounded-full font-semibold">Signature</span>}
          <span className="text-[10px] uppercase tracking-[0.2em] bg-white/90 text-brand px-2.5 py-1 rounded-full font-semibold">For {p.listing_type === "sale" ? "Sale" : p.listing_type === "rent" ? "Rent" : "Lease"}</span>
        </div>
      </div>
      <div className="p-5">
        <div className="text-xs text-muted-foreground flex items-center gap-1"><MapPin size={12} />{p.city}, {p.state}</div>
        <div className="font-display text-xl mt-1.5 line-clamp-1">{p.title}</div>
        <div className="mt-3 flex items-center gap-4 text-xs text-muted-foreground">
          {p.bedrooms ? <span className="flex items-center gap-1"><BedDouble size={14} />{p.bedrooms} Bed</span> : null}
          {p.bathrooms ? <span className="flex items-center gap-1"><Bath size={14} />{p.bathrooms} Bath</span> : null}
          {p.area_sqft ? <span className="flex items-center gap-1"><Square size={14} />{p.area_sqft.toLocaleString("en-IN")} sqft</span> : null}
        </div>
        <div className="mt-4 flex items-end justify-between">
          <div>
            <div className="text-[10px] uppercase tracking-widest text-muted-foreground">{p.listing_type === "sale" ? "Ask" : "Rent"}</div>
            <div className="font-display text-2xl text-brand">{formatCurrency(p.price)}{p.listing_type !== "sale" && <span className="text-xs text-muted-foreground">/mo</span>}</div>
          </div>
          <div className="text-brand font-medium text-sm inline-flex items-center gap-1 opacity-0 group-hover:opacity-100 transition">Details <ArrowRight size={14} /></div>
        </div>
      </div>
    </Link>
  );
}
