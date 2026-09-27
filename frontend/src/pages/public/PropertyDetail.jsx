import { useEffect, useState } from "react";
import { useParams, Link } from "react-router-dom";
import { api, formatCurrency } from "@/lib/api";
import { COMPANY, telLink, waLink } from "@/lib/company";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { toast, Toaster } from "sonner";
import { MapPin, BedDouble, Bath, Square, Phone, MessageCircle, CalendarClock, CheckCircle2, ArrowLeft } from "lucide-react";
import PhoneInput from "@/components/PhoneInput";

export default function PropertyDetail() {
  const { id } = useParams();
  const [p, setP] = useState(null);
  const [active, setActive] = useState(0);
  const [form, setForm] = useState({ name: "", email: "", phone: "", message: "", visit_date: "" });
  const [submitting, setSubmitting] = useState(false);
  const [submitted, setSubmitted] = useState(false);

  useEffect(() => {
    api.get(`/properties/${id}`).then((r) => setP(r.data)).catch(() => setP(false));
  }, [id]);

  const submit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      await api.post("/inquiries", { ...form, property_id: id, property_title: p?.title });
      toast.success("Enquiry received — an advisor will reach you shortly.");
      setSubmitted(true);
    } catch {
      toast.error("Unable to submit. Please try again.");
    } finally { setSubmitting(false); }
  };

  if (p === null) return <div className="min-h-[60vh] grid place-items-center text-muted-foreground">Loading…</div>;
  if (p === false) return <div className="min-h-[60vh] grid place-items-center">Property not found.</div>;

  const images = p.images?.length ? p.images : ["https://images.pexels.com/photos/29334668/pexels-photo-29334668.png?auto=compress&cs=tinysrgb&dpr=2&h=650&w=940"];
  const mapSrc = `https://www.google.com/maps?q=${encodeURIComponent(p.address + ", " + p.city)}&output=embed`;

  return (
    <div>
      <Toaster position="top-right" richColors />
      <div className="max-w-7xl mx-auto px-5 lg:px-10 pt-6">
        <Link to="/buy" className="inline-flex items-center gap-2 text-sm text-muted-foreground hover:text-brand" data-testid="back-to-list"><ArrowLeft size={14} />Back to listings</Link>
      </div>

      <section className="max-w-7xl mx-auto px-5 lg:px-10 pt-6 pb-10">
        <div className="grid lg:grid-cols-3 gap-3">
          <div className="lg:col-span-2 aspect-[4/3] rounded-xl overflow-hidden bg-muted">
            <img src={images[active]} alt="" className="w-full h-full object-cover" data-testid="gallery-main" />
          </div>
          <div className="grid grid-cols-3 lg:grid-cols-2 gap-3">
            {images.slice(0, 4).map((src, i) => (
              <button key={i} onClick={() => setActive(i)} data-testid={`gallery-thumb-${i}`} className={`aspect-[4/3] rounded-lg overflow-hidden border-2 ${active === i ? "border-brand" : "border-transparent"}`}>
                <img src={src} alt="" className="w-full h-full object-cover" />
              </button>
            ))}
          </div>
        </div>
      </section>

      <section className="max-w-7xl mx-auto px-5 lg:px-10 pb-24 grid lg:grid-cols-3 gap-10">
        <div className="lg:col-span-2">
          <div className="text-xs text-muted-foreground flex items-center gap-1.5"><MapPin size={12} /> {p.address}, {p.city}, {p.state} {p.pincode}</div>
          <h1 className="font-display text-4xl lg:text-5xl leading-tight mt-2">{p.title}</h1>
          <div className="mt-4 flex flex-wrap gap-6 text-sm text-muted-foreground">
            {p.bedrooms > 0 && <span className="flex items-center gap-2"><BedDouble size={16} className="text-brand" />{p.bedrooms} Bedrooms</span>}
            {p.bathrooms > 0 && <span className="flex items-center gap-2"><Bath size={16} className="text-brand" />{p.bathrooms} Bathrooms</span>}
            {p.area_sqft && <span className="flex items-center gap-2"><Square size={16} className="text-brand" />{p.area_sqft.toLocaleString("en-IN")} sqft</span>}
            <span className="uppercase text-xs tracking-widest bg-brand-50 text-brand px-3 py-1 rounded-full">{p.property_type}</span>
            <span className="uppercase text-xs tracking-widest bg-gold/15 text-gold-dark px-3 py-1 rounded-full">For {p.listing_type}</span>
          </div>

          <div className="mt-8">
            <div className="text-xs uppercase tracking-[0.28em] text-brand mb-3">About this property</div>
            <p className="text-foreground/85 leading-relaxed whitespace-pre-line">{p.description}</p>
          </div>

          {p.amenities?.length > 0 && (
            <div className="mt-10">
              <div className="text-xs uppercase tracking-[0.28em] text-brand mb-4">Amenities</div>
              <div className="grid sm:grid-cols-2 gap-2.5">
                {p.amenities.map((a) => (
                  <div key={a} className="flex items-center gap-2 text-sm"><CheckCircle2 size={14} className="text-gold" />{a}</div>
                ))}
              </div>
            </div>
          )}

          {p.nearby?.length > 0 && (
            <div className="mt-10">
              <div className="text-xs uppercase tracking-[0.28em] text-brand mb-4">Nearby</div>
              <div className="grid sm:grid-cols-2 gap-2.5">
                {p.nearby.map((a) => (
                  <div key={a} className="flex items-center gap-2 text-sm"><MapPin size={14} className="text-brand" />{a}</div>
                ))}
              </div>
            </div>
          )}

          <div className="mt-10">
            <div className="text-xs uppercase tracking-[0.28em] text-brand mb-3">Location</div>
            <div className="aspect-[16/9] rounded-xl overflow-hidden border border-border">
              <iframe title="map" src={mapSrc} className="w-full h-full" loading="lazy" />
            </div>
          </div>
        </div>

        {/* Sticky sidebar */}
        <aside className="lg:sticky lg:top-24 h-fit">
          <div className="rounded-xl border border-border bg-card p-6 shadow-[0_20px_40px_rgba(15,76,129,0.08)]">
            <div className="text-[10px] uppercase tracking-[0.24em] text-muted-foreground">{p.listing_type === "sale" ? "Asking price" : "Monthly"}</div>
            <div className="font-display text-4xl text-brand mt-1">{formatCurrency(p.price)}</div>

            <div className="mt-5 flex gap-2">
              <a href={telLink()} className="flex-1"><Button className="w-full bg-brand hover:bg-brand-600 text-white" data-testid="call-btn"><Phone size={14} className="mr-2" />Call</Button></a>
              <a href={waLink("Interested in: " + p.title)} target="_blank" rel="noreferrer" className="flex-1">
                <Button className="w-full bg-[#25D366] hover:bg-[#1EBE58] text-white" data-testid="whatsapp-btn"><MessageCircle size={14} className="mr-2" />WhatsApp</Button>
              </a>
            </div>

            <div className="my-6 h-px bg-border" />

            {submitted ? (
              <div className="text-center py-6" data-testid="inquiry-success">
                <CheckCircle2 className="mx-auto text-gold" size={32} />
                <div className="font-display text-xl mt-2">Enquiry sent</div>
                <p className="text-sm text-muted-foreground mt-1">An advisor will contact you shortly.</p>
              </div>
            ) : (
              <form onSubmit={submit} className="space-y-3" data-testid="inquiry-form">
                <div className="font-display text-xl">Schedule a visit</div>
                <div>
                  <Label htmlFor="i-name" className="text-xs">Full name</Label>
                  <Input id="i-name" required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} data-testid="inquiry-name" />
                </div>
                <div>
                  <Label htmlFor="i-phone" className="text-xs">Phone</Label>
                  <PhoneInput id="i-phone" required value={form.phone} onChange={(v) => setForm({ ...form, phone: v })} data-testid="inquiry-phone" />
                </div>
                <div>
                  <Label htmlFor="i-email" className="text-xs">Email</Label>
                  <Input id="i-email" type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} data-testid="inquiry-email" />
                </div>
                <div>
                  <Label htmlFor="i-date" className="text-xs">Preferred visit date</Label>
                  <Input id="i-date" type="date" value={form.visit_date} onChange={(e) => setForm({ ...form, visit_date: e.target.value })} data-testid="inquiry-date" />
                </div>
                <div>
                  <Label htmlFor="i-msg" className="text-xs">Message</Label>
                  <Textarea id="i-msg" rows={3} value={form.message} onChange={(e) => setForm({ ...form, message: e.target.value })} data-testid="inquiry-message" />
                </div>
                <Button type="submit" disabled={submitting} className="w-full bg-brand text-white hover:bg-brand-600" data-testid="submit-inquiry"><CalendarClock size={14} className="mr-2" />{submitting ? "Sending…" : "Send enquiry"}</Button>
              </form>
            )}
          </div>
        </aside>
      </section>
    </div>
  );
}
