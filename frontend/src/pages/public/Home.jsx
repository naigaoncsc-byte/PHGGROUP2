import { Link } from "react-router-dom";
import { useEffect, useState } from "react";
import axios from "axios";
import { API, formatCurrency } from "@/lib/api";
import { waLink } from "@/lib/company";
import EnquiryForm from "@/components/EnquiryForm";
import {
  ArrowRight, MapPin, BedDouble, Bath, Square, Shield, Award, Handshake, Search,
  Sparkles, Scale, FileText, Home as HomeIcon, Building2, KeyRound, ShieldCheck, TrendingUp,
  PenLine, Banknote, Calculator, Instagram, Facebook, Youtube, Linkedin, Phone, Mail,
  Check, Star,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Badge } from "@/components/ui/badge";

const ICONS = { Sparkles, Scale, Handshake, FileText, Home: HomeIcon, Building2, KeyRound, ShieldCheck, TrendingUp, PenLine, Banknote, Calculator };
const publicApi = axios.create({ baseURL: API });

const STATUS_LABEL = { available: "Available", sold: "Sold", reserved: "Reserved", coming_soon: "Coming Soon" };

export default function Home() {
  const [data, setData] = useState(null);
  const [q, setQ] = useState({ listing_type: "sale", city: "", search: "" });

  useEffect(() => {
    publicApi.get("/public/homepage")
      .then((r) => setData(r.data))
      .catch(() => setData({ site: {}, featured_flats: [], services: [], branches: [], documents: [] }));
  }, []);

  const site = data?.site || {};
  const featured = data?.featured_flats || [];
  const services = data?.services || [];
  const branches = data?.branches || [];
  const documents = data?.documents || [];

  const submitSearch = (e) => {
    e.preventDefault();
    const p = new URLSearchParams();
    if (q.listing_type === "rent") p.set("purpose", "rent");
    const text = (q.city || q.search || "").trim();
    if (text) p.set("q", text);
    window.location.href = `/properties?${p.toString()}`;
  };

  return (
    <div>
      {/* HERO */}
      <section className="relative min-h-[92vh] flex items-end grain overflow-hidden -mt-16 pt-16" data-testid="public-hero">
        {site.hero_image_url && <img src={site.hero_image_url} alt="" className="absolute inset-0 w-full h-full object-cover" />}
        <div className="absolute inset-0 bg-gradient-to-r from-[#06213E]/90 via-[#0F4C81]/60 to-transparent" />
        <div className="absolute inset-0 bg-gradient-to-t from-[#06213E] via-transparent to-transparent" />
        <div className="relative z-10 max-w-7xl mx-auto px-5 lg:px-10 py-24 lg:py-32 w-full text-white">
          {site.hero_eyebrow && (
            <div className="text-[10px] uppercase tracking-[0.36em] text-gold-light mb-6" data-testid="hero-eyebrow">{site.hero_eyebrow}</div>
          )}
          <h1 className="font-display text-5xl sm:text-6xl lg:text-7xl leading-[0.95] max-w-4xl">
            {site.hero_title_line1 || "Where addresses"}<br />
            {site.hero_title_line2 && <span className="italic text-gold-light">{site.hero_title_line2}</span>}
          </h1>
          {site.hero_subtitle && (
            <p className="mt-6 max-w-xl text-white/75 text-lg leading-relaxed">{site.hero_subtitle}</p>
          )}

          {/* Search */}
          <form onSubmit={submitSearch} className="mt-10 glass rounded-xl p-3 flex flex-col md:flex-row gap-2 max-w-3xl" data-testid="hero-search">
            <Select value={q.listing_type} onValueChange={(v) => setQ({ ...q, listing_type: v })}>
              <SelectTrigger className="md:w-36 bg-white/95 text-foreground border-0" data-testid="hero-listing-type"><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="sale">Buy</SelectItem>
                <SelectItem value="rent">Rent</SelectItem>
              </SelectContent>
            </Select>
            <Input placeholder="Location / City" value={q.city} onChange={(e) => setQ({ ...q, city: e.target.value })} className="md:w-40 bg-white/95 text-foreground border-0" data-testid="hero-city" />
            <Input placeholder="Search by title, address, keyword…" value={q.search} onChange={(e) => setQ({ ...q, search: e.target.value })} className="flex-1 bg-white/95 text-foreground border-0" data-testid="hero-search-input" />
            <Button type="submit" className="bg-gold hover:bg-gold-dark text-brand-900 rounded-lg px-6" data-testid="hero-search-btn"><Search size={16} className="mr-2" />Search</Button>
          </form>

          {Array.isArray(site.stats) && site.stats.length > 0 && (
            <div className="mt-14 grid grid-cols-2 sm:grid-cols-4 gap-6 max-w-3xl">
              {site.stats.map((s, i) => (
                <div key={i}>
                  <div className="font-display text-3xl lg:text-4xl">{s.value}</div>
                  <div className="text-xs uppercase tracking-[0.24em] text-white/60 mt-1">{s.label}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      </section>

      {/* PILLARS / ABOUT */}
      <section className="max-w-7xl mx-auto px-5 lg:px-10 py-24 lg:py-32">
        <div className="grid lg:grid-cols-12 gap-10">
          <div className="lg:col-span-5">
            <div className="text-[10px] uppercase tracking-[0.32em] text-brand mb-4">Why Property Hubs</div>
            <h2 className="font-display text-4xl lg:text-5xl leading-tight">{site.about_title || "A single, seamless bridge between you and your next address."}</h2>
            {site.about_body && <p className="mt-6 text-muted-foreground leading-relaxed">{site.about_body}</p>}
          </div>
          <div className="lg:col-span-7 grid sm:grid-cols-3 gap-5">
            {[
              { icon: Shield, t: "RERA Compliant", d: "Every listing verified with legal due diligence and title clarity." },
              { icon: Award, t: "Handpicked Inventory", d: "Only the top 8% of available inventory ever reaches our shortlist." },
              { icon: Handshake, t: "End-to-End Advisory", d: "From negotiation to registration and post-possession — we stay." },
            ].map(({ icon: Icon, t, d }) => (
              <div key={t} className="rounded-xl border border-border p-6 bg-card hover-lift">
                <Icon className="text-brand" size={22} />
                <div className="font-display text-2xl mt-4">{t}</div>
                <p className="text-sm text-muted-foreground mt-2 leading-relaxed">{d}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* FEATURED FLATS */}
      {featured.length > 0 && (
        <section className="bg-[hsl(var(--muted))] py-24" data-testid="section-featured">
          <div className="max-w-7xl mx-auto px-5 lg:px-10">
            <div className="flex items-end justify-between mb-10 flex-wrap gap-3">
              <div>
                <div className="text-[10px] uppercase tracking-[0.32em] text-brand mb-3">{site.featured_title || "Featured Signatures"}</div>
                <h2 className="font-display text-4xl lg:text-5xl leading-tight">{site.featured_subtitle || "A curated collection."}</h2>
              </div>
              <Link to="/properties" className="inline-flex items-center gap-2 text-brand font-medium">
                View all <ArrowRight size={16} />
              </Link>
            </div>
            <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-6">
              {featured.map((f) => <FlatCard key={f.id} f={f} />)}
            </div>
          </div>
        </section>
      )}

      {/* SERVICES */}
      {services.length > 0 && (
        <section className="max-w-7xl mx-auto px-5 lg:px-10 py-24" data-testid="section-services">
          <div className="text-center mb-14">
            <div className="text-[10px] uppercase tracking-[0.32em] text-brand mb-3">{site.services_title || "Our Services"}</div>
            <h2 className="font-display text-4xl lg:text-5xl leading-tight max-w-3xl mx-auto">{site.services_subtitle || "Every step of the property journey — handled."}</h2>
          </div>
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-5">
            {services.map((s) => {
              const Icon = ICONS[s.icon] || Sparkles;
              return (
                <div key={s.id} className="rounded-xl border border-border bg-card p-6 hover-lift group" data-testid={`service-${s.id}`}>
                  <div className="w-11 h-11 rounded-lg bg-brand/10 text-brand grid place-items-center group-hover:bg-brand group-hover:text-white transition"><Icon size={20} /></div>
                  <div className="font-display text-xl mt-4">{s.title}</div>
                  {s.category && <div className="text-[10px] uppercase tracking-[0.24em] text-brand mt-1">{s.category}</div>}
                  {s.short_description && <p className="text-sm text-muted-foreground mt-3 leading-relaxed">{s.short_description}</p>}
                  {s.price_note && <div className="text-xs mt-3 font-semibold text-gold-dark">{s.price_note}</div>}
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* DOCUMENTS */}
      {documents.length > 0 && (
        <section className="bg-gradient-to-br from-[#FFF5F0] via-white to-[#FFF0E5] py-24" data-testid="section-documents">
          <div className="max-w-7xl mx-auto px-5 lg:px-10">
            <div className="mb-10 max-w-2xl">
              <div className="text-[10px] uppercase tracking-[0.32em] text-brand mb-3">{site.documents_title || "Documents You'll Need"}</div>
              <h2 className="font-display text-4xl lg:text-5xl leading-tight">{site.documents_subtitle || "A quick reference for common property transactions."}</h2>
            </div>
            <div className="grid md:grid-cols-2 gap-5">
              {documents.map((d) => (
                <div key={d.id} className="rounded-xl border border-orange-100 bg-white p-6 shadow-sm" data-testid={`doc-${d.id}`}>
                  <div className="flex items-center gap-2 flex-wrap">
                    <FileText size={16} className="text-brand" />
                    <div className="font-display text-xl">{d.title}</div>
                    {d.category && <Badge variant="outline" className="text-[10px]">{d.category}</Badge>}
                  </div>
                  {d.description && <p className="text-sm text-muted-foreground mt-2">{d.description}</p>}
                  {d.items?.length > 0 && (
                    <ul className="mt-4 space-y-1.5 text-sm">
                      {d.items.map((it, i) => (
                        <li key={i} className="flex gap-2 items-start"><Check size={14} className="text-emerald-600 mt-0.5 shrink-0" /><span>{it}</span></li>
                      ))}
                    </ul>
                  )}
                </div>
              ))}
            </div>
          </div>
        </section>
      )}

      {/* BRANCHES */}
      {branches.length > 0 && (
        <section className="max-w-7xl mx-auto px-5 lg:px-10 py-24" data-testid="section-branches">
          <div className="mb-10 max-w-2xl">
            <div className="text-[10px] uppercase tracking-[0.32em] text-brand mb-3">{site.branches_title || "Visit a Branch"}</div>
            <h2 className="font-display text-4xl lg:text-5xl leading-tight">{site.branches_subtitle || "Walk in, we're happy to help."}</h2>
          </div>
          <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-5">
            {branches.map((b) => (
              <div key={b.id} className="rounded-xl border border-border bg-card p-6 hover-lift" data-testid={`branch-${b.id}`}>
                <div className="flex items-center gap-2 flex-wrap">
                  <div className="font-display text-xl">{b.name}</div>
                  {b.is_head_office && <Badge className="bg-gold text-brand-900 text-[10px]"><Star size={10} className="mr-1" />HEAD OFFICE</Badge>}
                </div>
                <div className="mt-3 space-y-1.5 text-sm text-muted-foreground">
                  {(b.address_line1 || b.city) && (
                    <div className="flex gap-2"><MapPin size={14} className="mt-0.5 shrink-0 text-brand" />
                      <span>{[b.address_line1, b.address_line2, b.city, b.state, b.pincode].filter(Boolean).join(", ")}</span>
                    </div>
                  )}
                  {b.phone && <div className="flex items-center gap-2"><Phone size={14} className="text-brand" />{b.phone}</div>}
                  {b.email && <div className="flex items-center gap-2"><Mail size={14} className="text-brand" />{b.email}</div>}
                </div>
                {b.map_link && (
                  <a href={b.map_link} target="_blank" rel="noreferrer" className="mt-4 inline-flex items-center gap-1 text-sm text-brand font-medium hover:underline">
                    Get directions <ArrowRight size={14} />
                  </a>
                )}
              </div>
            ))}
          </div>
        </section>
      )}

      {/* ENQUIRY */}
      <section className="max-w-7xl mx-auto px-5 lg:px-10 py-24" id="enquiry">
        <div className="grid lg:grid-cols-12 gap-10 items-start">
          <div className="lg:col-span-5">
            <div className="text-[10px] uppercase tracking-[0.32em] text-brand mb-4">Send an enquiry</div>
            <h2 className="font-display text-4xl lg:text-5xl leading-tight">Speak with an advisor.</h2>
            <p className="mt-6 text-muted-foreground leading-relaxed max-w-md">Share a few details and we'll curate a private shortlist for you — from residential apartments to commercial plots and investment opportunities.</p>
            <ul className="mt-6 space-y-3 text-sm">
              <li className="flex items-center gap-2"><span className="w-1.5 h-1.5 rounded-full bg-gold" /> Verified inventory only</li>
              <li className="flex items-center gap-2"><span className="w-1.5 h-1.5 rounded-full bg-gold" /> Site visits at your convenience</li>
              <li className="flex items-center gap-2"><span className="w-1.5 h-1.5 rounded-full bg-gold" /> End-to-end legal &amp; loan support</li>
            </ul>
            {(site.instagram_url || site.facebook_url || site.youtube_url || site.linkedin_url) && (
              <div className="mt-8 flex gap-3">
                {site.instagram_url && <a href={site.instagram_url} target="_blank" rel="noreferrer" className="w-10 h-10 rounded-full border border-border grid place-items-center hover:bg-brand hover:text-white transition"><Instagram size={16} /></a>}
                {site.facebook_url && <a href={site.facebook_url} target="_blank" rel="noreferrer" className="w-10 h-10 rounded-full border border-border grid place-items-center hover:bg-brand hover:text-white transition"><Facebook size={16} /></a>}
                {site.youtube_url && <a href={site.youtube_url} target="_blank" rel="noreferrer" className="w-10 h-10 rounded-full border border-border grid place-items-center hover:bg-brand hover:text-white transition"><Youtube size={16} /></a>}
                {site.linkedin_url && <a href={site.linkedin_url} target="_blank" rel="noreferrer" className="w-10 h-10 rounded-full border border-border grid place-items-center hover:bg-brand hover:text-white transition"><Linkedin size={16} /></a>}
              </div>
            )}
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
              <h2 className="font-display text-4xl lg:text-5xl leading-tight">{site.cta_title || "List your property with advisors India's most discerning owners trust."}</h2>
            </div>
            <div className="lg:pl-10">
              {site.cta_body && <p className="text-white/75 leading-relaxed">{site.cta_body}</p>}
              <div className="mt-6 flex flex-wrap gap-3">
                <Link to="/contact"><Button className="bg-gold text-brand-900 hover:bg-gold-light rounded-full px-6">Get valuation</Button></Link>
                <a href={site.whatsapp_number ? `https://wa.me/${site.whatsapp_number.replace(/[^0-9]/g, "")}` : waLink()} target="_blank" rel="noreferrer">
                  <Button variant="outline" className="border-white/40 text-white bg-white/10 hover:bg-white/20 rounded-full px-6">Chat on WhatsApp</Button>
                </a>
              </div>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}

function FlatCard({ f }) {
  return (
    <Link to={f.property_type ? `/properties/${f.id}` : "/properties"} className="group block rounded-xl overflow-hidden bg-card border border-border hover-lift" data-testid={`flat-card-${f.id}`}>
      <div className="relative aspect-[4/3] overflow-hidden bg-muted">
        {f.images?.[0] ? (
          <img src={f.images[0]} alt={f.title} className="w-full h-full object-cover group-hover:scale-105 transition duration-700" />
        ) : (
          <div className="w-full h-full grid place-items-center text-muted-foreground">No image</div>
        )}
        <div className="absolute top-3 left-3 flex gap-2 flex-wrap">
          {f.is_featured && <span className="text-[10px] uppercase tracking-[0.2em] bg-gold text-brand-900 px-2.5 py-1 rounded-full font-semibold">Signature</span>}
          <span className="text-[10px] uppercase tracking-[0.2em] bg-white/90 text-brand px-2.5 py-1 rounded-full font-semibold">For {f.listing_type === "sale" ? "Sale" : f.listing_type === "rent" ? "Rent" : "Lease"}</span>
          {f.status && f.status !== "available" && <span className="text-[10px] uppercase tracking-[0.2em] bg-black/70 text-white px-2.5 py-1 rounded-full font-semibold">{STATUS_LABEL[f.status]}</span>}
        </div>
      </div>
      <div className="p-5">
        {(f.location || f.city) && (
          <div className="text-xs text-muted-foreground flex items-center gap-1"><MapPin size={12} />{[f.location, f.city].filter(Boolean).join(", ")}</div>
        )}
        <div className="font-display text-xl mt-1.5 line-clamp-1">{f.title}</div>
        <div className="mt-3 flex items-center gap-4 text-xs text-muted-foreground">
          {f.bhk && <span className="flex items-center gap-1"><BedDouble size={14} />{f.bhk}</span>}
          {f.carpet_area ? <span className="flex items-center gap-1"><Square size={14} />{Number(f.carpet_area).toLocaleString("en-IN")} sqft</span> : null}
        </div>
        <div className="mt-4 flex items-end justify-between">
          <div>
            <div className="text-[10px] uppercase tracking-widest text-muted-foreground">{f.price_label || (f.listing_type === "sale" ? "Ask" : "Rent")}</div>
            <div className="font-display text-2xl text-brand">{formatCurrency(f.price)}{f.listing_type !== "sale" && <span className="text-xs text-muted-foreground">/mo</span>}</div>
          </div>
          <span className="text-brand font-medium text-sm inline-flex items-center gap-1 opacity-0 group-hover:opacity-100 transition">Details <ArrowRight size={14} /></span>
        </div>
      </div>
    </Link>
  );
}
