import { Link } from "react-router-dom";
import { useEffect, useState } from "react";
import { api, formatCurrency } from "@/lib/api";
import { waLink } from "@/lib/company";
import EnquiryForm from "@/components/EnquiryForm";
import { ArrowRight, MapPin, BedDouble, Bath, Square, Shield, Award, Handshake, Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

const HERO_IMG = "https://images.unsplash.com/photo-1534655610770-dd69616f05ff?crop=entropy&cs=srgb&fm=jpg&ixid=M3w4NjA1OTV8MHwxfHNlYXJjaHwzfHxsdXh1cnklMjBoaWdocmlzZSUyMGFwYXJ0bWVudCUyMGJ1aWxkaW5nJTIwZXh0ZXJpb3J8ZW58MHx8fHwxNzgxODU2NzQ4fDA&ixlib=rb-4.1.0&q=85";

export default function Home() {
  const [featured, setFeatured] = useState([]);
  const [q, setQ] = useState({ listing_type: "sale", city: "", search: "" });

  useEffect(() => {
    api.get("/properties", { params: { featured: true, limit: 6 } })
      .then((r) => setFeatured(r.data.items || []))
      .catch(() => setFeatured([]));
  }, []);

  const submitSearch = (e) => {
    e.preventDefault();
    const p = new URLSearchParams();
    if (q.listing_type) p.set("listing_type", q.listing_type);
    if (q.city) p.set("city", q.city);
    if (q.search) p.set("search", q.search);
    window.location.href = `/buy?${p.toString()}`;
  };

  return (
    <div>
      {/* HERO */}
      <section className="relative min-h-[92vh] flex items-end grain overflow-hidden -mt-16 pt-16">
        <img src={HERO_IMG} alt="" className="absolute inset-0 w-full h-full object-cover" />
        <div className="absolute inset-0 bg-gradient-to-r from-[#06213E]/90 via-[#0F4C81]/60 to-transparent" />
        <div className="absolute inset-0 bg-gradient-to-t from-[#06213E] via-transparent to-transparent" />
        <div className="relative z-10 max-w-7xl mx-auto px-5 lg:px-10 py-24 lg:py-32 w-full text-white">
          <div className="text-[10px] uppercase tracking-[0.36em] text-gold-light mb-6" data-testid="hero-eyebrow">Est. 2012 · India's Trusted Property Advisor</div>
          <h1 className="font-display text-5xl sm:text-6xl lg:text-7xl leading-[0.95] max-w-4xl">
            Where addresses<br/>become <span className="italic text-gold-light">signatures.</span>
          </h1>
          <p className="mt-6 max-w-xl text-white/75 text-lg leading-relaxed">
            A boutique brokerage curating the finest homes, commercial spaces and land parcels — matched
            with an end-to-end concierge for buyers, sellers and investors.
          </p>

          {/* Search */}
          <form onSubmit={submitSearch} className="mt-10 glass rounded-xl p-3 flex flex-col md:flex-row gap-2 max-w-3xl" data-testid="hero-search">
            <Select value={q.listing_type} onValueChange={(v) => setQ({ ...q, listing_type: v })}>
              <SelectTrigger className="md:w-36 bg-white/95 text-foreground border-0" data-testid="hero-listing-type"><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="sale">Buy</SelectItem>
                <SelectItem value="rent">Rent</SelectItem>
                <SelectItem value="lease">Lease</SelectItem>
              </SelectContent>
            </Select>
            <Input placeholder="City" value={q.city} onChange={(e) => setQ({ ...q, city: e.target.value })} className="md:w-40 bg-white/95 text-foreground border-0" data-testid="hero-city" />
            <Input placeholder="Search by title, address, keyword…" value={q.search} onChange={(e) => setQ({ ...q, search: e.target.value })} className="flex-1 bg-white/95 text-foreground border-0" data-testid="hero-search-input" />
            <Button type="submit" className="bg-gold hover:bg-gold-dark text-brand-900 rounded-lg px-6" data-testid="hero-search-btn"><Search size={16} className="mr-2" />Search</Button>
          </form>

          <div className="mt-14 grid grid-cols-2 sm:grid-cols-4 gap-6 max-w-3xl">
            {[["1.2k+", "Homes Sold"], ["₹8,400 Cr", "Transactions"], ["12", "Branches"], ["96%", "Client Retention"]].map(([n, l]) => (
              <div key={l}>
                <div className="font-display text-3xl lg:text-4xl">{n}</div>
                <div className="text-xs uppercase tracking-[0.24em] text-white/60 mt-1">{l}</div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* PILLARS */}
      <section className="max-w-7xl mx-auto px-5 lg:px-10 py-24 lg:py-32">
        <div className="grid lg:grid-cols-12 gap-10">
          <div className="lg:col-span-5">
            <div className="text-[10px] uppercase tracking-[0.32em] text-brand mb-4">Why Property Hubs</div>
            <h2 className="font-display text-4xl lg:text-5xl leading-tight">A single, seamless bridge between you and your next address.</h2>
          </div>
          <div className="lg:col-span-7 grid sm:grid-cols-3 gap-5">
            {[
              { icon: Shield, t: "RERA Compliant", d: "Every listing verified with legal due diligence and title clarity." },
              { icon: Award, t: "Handpicked Inventory", d: "Only the top 8% of available inventory ever reaches our shortlist." },
              { icon: Handshake, t: "End-to-End Advisory", d: "From negotiation to registration and post-possession — we stay." },
            ].map(({ icon: Icon, t, d }) => (
              <div key={t} className="rounded-xl border border-border p-6 bg-card hover-lift" data-testid={`pillar-${t.replace(/ /g, "-").toLowerCase()}`}>
                <Icon className="text-brand" size={22} />
                <div className="font-display text-2xl mt-4">{t}</div>
                <p className="text-sm text-muted-foreground mt-2 leading-relaxed">{d}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* FEATURED */}
      <section className="bg-[hsl(var(--muted))] py-24">
        <div className="max-w-7xl mx-auto px-5 lg:px-10">
          <div className="flex items-end justify-between mb-10">
            <div>
              <div className="text-[10px] uppercase tracking-[0.32em] text-brand mb-3">Featured Signatures</div>
              <h2 className="font-display text-4xl lg:text-5xl leading-tight">A curated collection.</h2>
            </div>
            <Link to="/buy" className="hidden sm:inline-flex items-center gap-2 text-brand font-medium" data-testid="view-all-featured">View all <ArrowRight size={16} /></Link>
          </div>
          <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-6">
            {featured.length === 0 && Array.from({ length: 3 }).map((_, i) => (
              <div key={i} className="h-80 rounded-xl bg-card border border-border animate-pulse" />
            ))}
            {featured.map((p) => (
              <PropertyCard key={p.id} p={p} />
            ))}
          </div>
        </div>
      </section>

      {/* ENQUIRY */}
      <section className="max-w-7xl mx-auto px-5 lg:px-10 py-24" id="enquiry">
        <div className="grid lg:grid-cols-12 gap-10 items-start">
          <div className="lg:col-span-5">
            <div className="text-[10px] uppercase tracking-[0.32em] text-brand mb-4">Send an enquiry</div>
            <h2 className="font-display text-4xl lg:text-5xl leading-tight">Speak with an advisor from our Vasai head office.</h2>
            <p className="mt-6 text-muted-foreground leading-relaxed max-w-md">Share a few details and we'll curate a private shortlist for you — from residential apartments in Naigaon &amp; Vasai to commercial plots and investment opportunities.</p>
            <ul className="mt-6 space-y-3 text-sm">
              <li className="flex items-center gap-2"><span className="w-1.5 h-1.5 rounded-full bg-gold" /> Verified inventory only</li>
              <li className="flex items-center gap-2"><span className="w-1.5 h-1.5 rounded-full bg-gold" /> Site visits at your convenience</li>
              <li className="flex items-center gap-2"><span className="w-1.5 h-1.5 rounded-full bg-gold" /> End-to-end legal &amp; loan support</li>
            </ul>
          </div>
          <div className="lg:col-span-7">
            <EnquiryForm testIdPrefix="home-enq" title="Get a curated shortlist" subtitle="Free consultation. No obligation." />
          </div>
        </div>
      </section>

      {/* CTA */}
      <section className="max-w-7xl mx-auto px-5 lg:px-10 py-24">
        <div className="brand-gradient grain rounded-2xl overflow-hidden relative">
          <div className="relative z-10 p-10 lg:p-16 grid lg:grid-cols-2 gap-10 items-center text-white">
            <div>
              <div className="text-[10px] uppercase tracking-[0.32em] text-gold-light mb-4">Ready to list?</div>
              <h2 className="font-display text-4xl lg:text-5xl leading-tight">List your property with the advisors India's most discerning owners trust.</h2>
            </div>
            <div className="lg:pl-10">
              <p className="text-white/75 leading-relaxed">Get a valuation report, marketing plan and buyer shortlist within 48 hours — with zero listing fees.</p>
              <div className="mt-6 flex flex-wrap gap-3">
                <Link to="/contact"><Button className="bg-gold text-brand-900 hover:bg-gold-light rounded-full px-6" data-testid="cta-list-property">Get valuation</Button></Link>
                <a href={waLink()} target="_blank" rel="noreferrer"><Button variant="outline" className="border-white/40 text-white bg-white/10 hover:bg-white/20 rounded-full px-6" data-testid="cta-whatsapp">Chat on WhatsApp</Button></a>
              </div>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}

export function PropertyCard({ p }) {
  return (
    <Link to={`/property/${p.id}`} className="group block rounded-xl overflow-hidden bg-card border border-border hover-lift" data-testid={`property-card-${p.id}`}>
      <div className="relative aspect-[4/3] overflow-hidden bg-muted">
        <img src={p.images?.[0] || "https://images.pexels.com/photos/29334668/pexels-photo-29334668.png?auto=compress&cs=tinysrgb&dpr=2&h=650&w=940"} alt={p.title} className="w-full h-full object-cover group-hover:scale-105 transition duration-700" />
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
