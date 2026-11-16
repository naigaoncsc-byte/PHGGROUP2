import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/lib/api";
import { Input } from "@/components/ui/input";
import { Search, X, Building2, Plus } from "lucide-react";

const money = (v) => (v == null ? "" : `₹${Number(v).toLocaleString("en-IN")}`);

/** Searchable multi-select connected to Properties (inventory) + Website Listings. */
export function PropertyPicker({ value = [], onChange, canCreate }) {
  const [q, setQ] = useState("");
  const [config, setConfig] = useState("");
  const [purpose, setPurpose] = useState("");
  const [items, setItems] = useState([]);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    if (!open) return;
    const h = setTimeout(() => api.get("/property-search", { params: { q, config: config || undefined, purpose: purpose || undefined, limit: 15 } }).then((r) => setItems(r.data.items)).catch(() => setItems([])), 250);
    return () => clearTimeout(h);
  }, [q, config, purpose, open]);
  const add = (p) => { if (!value.find((x) => x.id === p.id)) onChange([...value, p]); };
  return (
    <div className="space-y-2" data-testid="property-picker">
      <div className="flex flex-wrap gap-1.5">
        {value.map((p) => (
          <span key={p.id} className="inline-flex items-center gap-1 rounded-full bg-brand/10 text-brand px-2.5 py-1 text-xs" data-testid={`pp-selected-${p.id}`}>{p.title}{p.unit ? ` · ${p.unit}` : ""}<button type="button" onClick={() => onChange(value.filter((x) => x.id !== p.id))} data-testid={`pp-remove-${p.id}`}><X size={12} /></button></span>
        ))}
        {value.length === 0 && <span className="text-xs text-muted-foreground">No property selected yet (at least one is required).</span>}
      </div>
      <div className="flex gap-2">
        <div className="relative flex-1"><Search size={13} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-muted-foreground" /><Input value={q} onFocus={() => setOpen(true)} onChange={(e) => { setQ(e.target.value); setOpen(true); }} placeholder="Search project, location, property ID, unit…" className="pl-8" data-testid="pp-search" /></div>
        <select value={config} onChange={(e) => { setConfig(e.target.value); setOpen(true); }} className="h-9 rounded-md border border-border bg-background px-2 text-xs" data-testid="pp-config"><option value="">Any BHK</option>{["1 BHK", "2 BHK", "3 BHK", "4 BHK", "5 BHK"].map((c) => <option key={c} value={c}>{c}</option>)}</select>
        <select value={purpose} onChange={(e) => { setPurpose(e.target.value); setOpen(true); }} className="h-9 rounded-md border border-border bg-background px-2 text-xs" data-testid="pp-purpose"><option value="">Sale / Rent</option><option value="sale">Sale</option><option value="rent">Rent</option></select>
      </div>
      {open && (
        <div className="rounded-md border border-border bg-popover shadow-lg max-h-60 overflow-y-auto" data-testid="pp-results">
          {items.length === 0 && (
            <div className="px-3 py-3 text-xs text-muted-foreground flex items-center justify-between">No matching property.{canCreate && <Link to="/admin/properties" className="inline-flex items-center gap-1 text-brand" data-testid="pp-add-property"><Plus size={12} />Add Property</Link>}</div>
          )}
          {items.map((p) => (
            <button key={p.id} type="button" onClick={() => { add(p); setOpen(false); setQ(""); }} className="w-full flex items-center gap-3 px-3 py-2 text-left text-sm hover:bg-muted border-b border-border last:border-0" data-testid={`pp-option-${p.id}`}>
              {p.thumbnail ? <img src={p.thumbnail} alt="" className="h-10 w-14 rounded object-cover shrink-0" /> : <div className="h-10 w-14 rounded bg-muted grid place-items-center shrink-0"><Building2 size={16} className="text-muted-foreground" /></div>}
              <div className="min-w-0 flex-1"><div className="font-medium truncate">{p.title}{p.unit ? <span className="text-muted-foreground"> · Unit {p.unit}</span> : ""}</div><div className="text-xs text-muted-foreground truncate">{p.location} · {p.config} · {p.purpose}{p.code ? ` · ${p.code}` : ""}</div></div>
              <div className="text-xs font-medium shrink-0">{money(p.price)}</div>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
