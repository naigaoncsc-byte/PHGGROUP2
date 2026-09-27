import { useEffect, useState } from "react";
import { useParams, Link } from "react-router-dom";
import { api, formatCurrency } from "@/lib/api";
import { telLink, waLink } from "@/lib/company";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { toast, Toaster } from "sonner";
import { MapPin, Square, Phone, MessageCircle, CalendarClock, CheckCircle2, ArrowLeft, Building2, Layers, Car, Sofa, KeyRound, LayoutGrid, ShieldCheck, PlayCircle } from "lucide-react";
import { ListingCard } from "@/components/listings/ListingCard";
import { TYPE_LABEL, FURNISHING, POSSESSION, labelOf, FALLBACK_IMG, toYoutubeEmbed } from "@/components/listings/listingMeta";
import PhoneInput from "@/components/PhoneInput";

const Spec = ({ icon: Icon, label, value }) => value ? (
  <div className="rounded-lg border border-border bg-card p-3" data-testid={`spec-${label.toLowerCase().replace(/[^a-z]+/g, "-")}`}>
    <div className="text-[10px] uppercase tracking-widest text-muted-foreground flex items-center gap-1"><Icon size={11} />{label}</div>
    <div className="text-sm font-medium mt-1">{value}</div>
  </div>
) : null;

export default function ListingDetail() {
  const { id } = useParams();
  const [p, setP] = useState(null);
  const [active, setActive] = useState(0);
  const [form, setForm] = useState({ name: "", email: "", phone: "", message: "", visit_date: "" });
  const [submitting, setSubmitting] = useState(false);
  const [submitted, setSubmitted] = useState(false);

  useEffect(() => { setActive(0); api.get(`/public/listings/${id}`).then((r) => setP(r.data)).catch(() => setP(false)); window.scrollTo(0, 0); }, [id]);

  const submit = async (e) => {
    e.preventDefault(); setSubmitting(true);
    try { await api.post("/inquiries", { ...form, email: form.email.trim() || null, visit_date: form.visit_date || null, property_id: id, property_title: p?.title }); toast.success("Enquiry received — an advisor will reach you shortly."); setSubmitted(true); }
    catch { toast.error("Unable to submit. Please try again."); } finally { setSubmitting(false); }
  };

  if (p === null) return <div className="min-h-[60vh] grid place-items-center text-muted-foreground">Loading…</div>;
  if (p === false) return (
    <div className="min-h-[60vh] grid place-items-center text-center px-5" data-testid="listing-not-found">
      <div><div className="font-display text-3xl">This property is no longer available.</div><Link to="/properties" className="text-brand text-sm mt-3 inline-block">Browse all properties →</Link></div>
    </div>
  );

  const images = p.photos?.length ? p.photos : [FALLBACK_IMG];
  const rent = p.purpose === "rent";
  const embed = toYoutubeEmbed(p.video_link);
  const mapSrc = `https://www.google.com/maps?q=${encodeURIComponent([p.address, p.location, p.city].filter(Boolean).join(", "))}&output=embed`;

  return (
    <div data-testid="listing-detail-page">
      <Toaster position="top-right" richColors />
      <div className="max-w-7xl mx-auto px-5 lg:px-10 pt-6">
        <Link to={`/properties${rent ? "?purpose=rent" : ""}`} className="inline-flex items-center gap-2 text-sm text-muted-foreground hover:text-brand" data-testid="back-to-listings"><ArrowLeft size={14} />Back to properties</Link>
      </div>

      <section className="max-w-7xl mx-auto px-5 lg:px-10 pt-6 pb-10">
        <div className="grid lg:grid-cols-3 gap-3">
          <div className="lg:col-span-2 aspect-[4/3] rounded-xl overflow-hidden bg-muted"><img src={images[active]} alt="" className="w-full h-full object-cover" data-testid="gallery-main" /></div>
          {images.length > 1 && (
            <div className="grid grid-cols-4 lg:grid-cols-2 gap-3 content-start">
              {images.slice(0, 8).map((src, i) => (
                <button key={i} onClick={() => setActive(i)} data-testid={`gallery-thumb-${i}`} className={`aspect-[4/3] rounded-lg overflow-hidden border-2 ${active === i ? "border-brand" : "border-transparent"}`}><img src={src} alt="" className="w-full h-full object-cover" /></button>
              ))}
            </div>
          )}
        </div>
      </section>

      <section className="max-w-7xl mx-auto px-5 lg:px-10 pb-24 grid lg:grid-cols-3 gap-10">
        <div className="lg:col-span-2">
          <div className="flex flex-wrap gap-2 text-[10px] uppercase tracking-widest">
            <span className="bg-brand-50 text-brand px-3 py-1 rounded-full">{TYPE_LABEL[p.property_type]}</span>
            <span className="bg-gold/15 text-gold-dark px-3 py-1 rounded-full">{rent ? "For Rent" : "For Sale"}</span>
            {p.featured && <span className="bg-gold text-brand-900 px-3 py-1 rounded-full">Featured</span>}
            {p.listing_code && <span className="border border-border px-3 py-1 rounded-full text-muted-foreground">{p.listing_code}</span>}
          </div>
          <h1 className="font-display text-4xl lg:text-5xl leading-tight mt-3" data-testid="listing-title">{p.title}</h1>
          <div className="text-sm text-muted-foreground flex items-center gap-1.5 mt-2" data-testid="listing-location"><MapPin size={14} className="text-brand" />{[p.address, p.location, p.city].filter(Boolean).join(", ")}</div>
          {(p.project_name || p.builder_name) && <div className="text-sm mt-1 flex items-center gap-1.5"><Building2 size={14} className="text-brand" />{[p.project_name, p.builder_name && `by ${p.builder_name}`].filter(Boolean).join(" · ")}</div>}

          <div className="mt-8 grid grid-cols-2 sm:grid-cols-3 gap-3" data-testid="listing-specs">
            <Spec icon={LayoutGrid} label="Configuration" value={p.configuration} />
            <Spec icon={Square} label="Carpet area" value={p.carpet_area ? `${Number(p.carpet_area).toLocaleString("en-IN")} sq ft` : ""} />
            <Spec icon={Layers} label="Floor" value={p.floor ? `${p.floor}${p.total_floors ? ` of ${p.total_floors}` : ""}` : ""} />
            <Spec icon={Sofa} label="Furnishing" value={labelOf(FURNISHING, p.furnishing)} />
            <Spec icon={Car} label="Parking" value={p.parking} />
            <Spec icon={KeyRound} label="Possession" value={labelOf(POSSESSION, p.possession_status)} />
          </div>

          {p.description && <div className="mt-10"><div className="text-xs uppercase tracking-[0.28em] text-brand mb-3">About this property</div><p className="text-foreground/85 leading-relaxed whitespace-pre-line" data-testid="listing-description">{p.description}</p></div>}

          {p.amenities?.length > 0 && (
            <div className="mt-10"><div className="text-xs uppercase tracking-[0.28em] text-brand mb-4">Amenities</div>
              <div className="grid sm:grid-cols-2 gap-2.5" data-testid="listing-amenities">{p.amenities.map((a) => <div key={a} className="flex items-center gap-2 text-sm"><CheckCircle2 size={14} className="text-gold" />{a}</div>)}</div>
            </div>
          )}

          {embed && <div className="mt-10"><div className="text-xs uppercase tracking-[0.28em] text-brand mb-3 flex items-center gap-1.5"><PlayCircle size={12} />Video tour</div><div className="aspect-video rounded-xl overflow-hidden border border-border"><iframe title="video" src={embed} className="w-full h-full" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture" allowFullScreen /></div></div>}
          {!embed && p.video_link && <a href={p.video_link} target="_blank" rel="noreferrer" className="mt-8 inline-flex items-center gap-2 text-brand text-sm" data-testid="listing-video-link"><PlayCircle size={16} />Watch video tour</a>}

          {(p.address || p.city) && <div className="mt-10"><div className="text-xs uppercase tracking-[0.28em] text-brand mb-3">Location</div><div className="aspect-[16/9] rounded-xl overflow-hidden border border-border"><iframe title="map" src={mapSrc} className="w-full h-full" loading="lazy" /></div></div>}
          {p.rera_number && <div className="mt-8 text-xs text-muted-foreground flex items-center gap-1.5" data-testid="listing-rera"><ShieldCheck size={13} className="text-brand" />MahaRERA Registration No: <span className="font-medium text-foreground">{p.rera_number}</span></div>}
        </div>

        <aside className="lg:sticky lg:top-24 h-fit">
          <div className="rounded-xl border border-border bg-card p-6 shadow-[0_20px_40px_rgba(15,76,129,0.08)]">
            <div className="text-[10px] uppercase tracking-[0.24em] text-muted-foreground">{rent ? "Monthly rent" : "Asking price"}</div>
            <div className="font-display text-4xl text-brand mt-1" data-testid="listing-price">{formatCurrency(p.price)}{rent && <span className="text-sm text-muted-foreground"> /month</span>}</div>
            {p.maintenance_charges ? <div className="text-xs text-muted-foreground mt-1" data-testid="listing-maintenance">+ ₹{Number(p.maintenance_charges).toLocaleString("en-IN")} /month maintenance</div> : null}
            <div className="mt-5 flex gap-2">
              <a href={telLink()} className="flex-1"><Button className="w-full bg-brand hover:bg-brand-600 text-white" data-testid="call-btn"><Phone size={14} className="mr-2" />Call</Button></a>
              <a href={waLink(`Interested in: ${p.title} (${p.listing_code || ""})`)} target="_blank" rel="noreferrer" className="flex-1"><Button className="w-full bg-[#25D366] hover:bg-[#1EBE58] text-white" data-testid="whatsapp-btn"><MessageCircle size={14} className="mr-2" />WhatsApp</Button></a>
            </div>
            <div className="my-6 h-px bg-border" />
            {submitted ? (
              <div className="text-center py-6" data-testid="inquiry-success"><CheckCircle2 className="mx-auto text-gold" size={32} /><div className="font-display text-xl mt-2">Enquiry sent</div><p className="text-sm text-muted-foreground mt-1">An advisor will contact you shortly.</p></div>
            ) : (
              <form onSubmit={submit} className="space-y-3" data-testid="inquiry-form">
                <div className="font-display text-xl">Schedule a visit</div>
                <div><Label htmlFor="i-name" className="text-xs">Full name</Label><Input id="i-name" required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} data-testid="inquiry-name" /></div>
                <div><Label htmlFor="i-phone" className="text-xs">Phone</Label><PhoneInput id="i-phone" required value={form.phone} onChange={(v) => setForm({ ...form, phone: v })} data-testid="inquiry-phone" /></div>
                <div><Label htmlFor="i-email" className="text-xs">Email</Label><Input id="i-email" type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} data-testid="inquiry-email" /></div>
                <div><Label htmlFor="i-date" className="text-xs">Preferred visit date</Label><Input id="i-date" type="date" value={form.visit_date} onChange={(e) => setForm({ ...form, visit_date: e.target.value })} data-testid="inquiry-date" /></div>
                <div><Label htmlFor="i-msg" className="text-xs">Message</Label><Textarea id="i-msg" rows={3} value={form.message} onChange={(e) => setForm({ ...form, message: e.target.value })} data-testid="inquiry-message" /></div>
                <Button type="submit" disabled={submitting} className="w-full bg-brand text-white hover:bg-brand-600" data-testid="submit-inquiry"><CalendarClock size={14} className="mr-2" />{submitting ? "Sending…" : "Send enquiry"}</Button>
              </form>
            )}
          </div>
        </aside>
      </section>

      {p.similar?.length > 0 && (
        <section className="bg-[hsl(var(--muted))] py-20" data-testid="similar-listings">
          <div className="max-w-7xl mx-auto px-5 lg:px-10">
            <div className="text-[10px] uppercase tracking-[0.32em] text-brand mb-3">You may also like</div>
            <h2 className="font-display text-3xl lg:text-4xl mb-8">Similar properties</h2>
            <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-6">{p.similar.map((s) => <ListingCard key={s.id} p={s} />)}</div>
          </div>
        </section>
      )}
    </div>
  );
}
