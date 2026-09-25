import { Link } from "react-router-dom";
import { formatCurrency } from "@/lib/api";
import { MapPin, Square, LayoutGrid, ArrowRight } from "lucide-react";
import { TYPE_LABEL, FALLBACK_IMG } from "./listingMeta";

export function ListingCard({ p }) {
  const rent = p.purpose === "rent";
  return (
    <Link to={`/properties/${p.id}`} className="group flex flex-col rounded-xl overflow-hidden bg-card border border-border hover-lift" data-testid={`listing-card-${p.id}`}>
      <div className="relative aspect-[4/3] overflow-hidden bg-muted">
        <img src={p.photos?.[0] || FALLBACK_IMG} alt={p.title} loading="lazy" className="w-full h-full object-cover group-hover:scale-105 transition duration-700" />
        <div className="absolute top-3 left-3 flex gap-2 flex-wrap">
          {p.featured && <span className="text-[10px] uppercase tracking-[0.2em] bg-gold text-brand-900 px-2.5 py-1 rounded-full font-semibold">Featured</span>}
          <span className={`text-[10px] uppercase tracking-[0.2em] px-2.5 py-1 rounded-full font-semibold ${rent ? "bg-violet-600 text-white" : "bg-white/90 text-brand"}`}>{rent ? "For Rent" : "For Sale"}</span>
        </div>
        <span className="absolute bottom-3 left-3 text-[10px] uppercase tracking-[0.2em] bg-black/60 text-white px-2.5 py-1 rounded-full">{TYPE_LABEL[p.property_type] || p.property_type}</span>
      </div>
      <div className="p-5 flex flex-col flex-1">
        <div className="text-xs text-muted-foreground flex items-center gap-1"><MapPin size={12} />{[p.location, p.city].filter(Boolean).join(", ") || "—"}</div>
        <div className="font-display text-xl mt-1.5 line-clamp-2 leading-snug">{p.title}</div>
        <div className="mt-3 flex items-center gap-4 text-xs text-muted-foreground">
          {p.configuration && <span className="flex items-center gap-1"><LayoutGrid size={13} />{p.configuration}</span>}
          {p.carpet_area ? <span className="flex items-center gap-1"><Square size={13} />{Number(p.carpet_area).toLocaleString("en-IN")} sqft</span> : null}
        </div>
        <div className="mt-auto pt-4 flex items-end justify-between gap-3">
          <div>
            <div className="text-[10px] uppercase tracking-widest text-muted-foreground">{rent ? "Monthly rent" : "Asking price"}</div>
            <div className="font-display text-2xl text-brand" data-testid={`listing-card-price-${p.id}`}>{formatCurrency(p.price)}{rent && <span className="text-xs text-muted-foreground">/mo</span>}</div>
          </div>
          <span className="inline-flex items-center gap-1 text-xs font-semibold text-brand border border-brand/30 rounded-full px-3 py-1.5 group-hover:bg-brand group-hover:text-white transition" data-testid={`listing-card-view-${p.id}`}>View Details <ArrowRight size={12} /></span>
        </div>
      </div>
    </Link>
  );
}
