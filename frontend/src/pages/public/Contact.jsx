import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { COMPANY, telLink, waLink } from "@/lib/company";
import { Phone, Mail, MapPin, Navigation, MessageCircle, CheckCircle2 } from "lucide-react";
import { toast, Toaster } from "sonner";
import PhoneInput from "@/components/PhoneInput";

export default function Contact() {
  const [form, setForm] = useState({ name: "", email: "", phone: "", message: "" });
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);
  const submit = async (e) => {
    e.preventDefault(); setBusy(true);
    try {
      await api.post("/inquiries", { ...form, property_title: "General enquiry" });
      toast.success("Thanks! We'll be in touch shortly.");
      setDone(true);
    } catch { toast.error("Please try again."); }
    finally { setBusy(false); }
  };
  return (
    <div>
      <Toaster position="top-right" richColors />
      <section className="brand-gradient grain text-white py-20">
        <div className="max-w-7xl mx-auto px-5 lg:px-10">
          <div className="text-[10px] uppercase tracking-[0.32em] text-gold-light mb-4">Contact</div>
          <h1 className="font-display text-5xl lg:text-6xl leading-[0.95] max-w-3xl">Let's find the right address, together.</h1>
        </div>
      </section>
      <section className="max-w-7xl mx-auto px-5 lg:px-10 py-24 grid lg:grid-cols-2 gap-16">
        <div>
          <div className="text-[10px] uppercase tracking-[0.32em] text-brand mb-3">Reach us</div>
          <h2 className="font-display text-3xl">A conversation is always the first step.</h2>
          <div className="mt-8 space-y-5">
            <div className="flex items-start gap-4"><div className="w-10 h-10 rounded-md bg-brand-50 text-brand grid place-items-center"><Phone size={16} /></div><div><div className="text-xs uppercase tracking-widest text-muted-foreground">Call</div><a href={telLink()} className="font-display text-xl">{COMPANY.phone}</a></div></div>
            <div className="flex items-start gap-4"><div className="w-10 h-10 rounded-md bg-brand-50 text-brand grid place-items-center"><MessageCircle size={16} /></div><div><div className="text-xs uppercase tracking-widest text-muted-foreground">WhatsApp</div><a href={waLink()} className="font-display text-xl" target="_blank" rel="noreferrer">Chat instantly</a></div></div>
            <div className="flex items-start gap-4"><div className="w-10 h-10 rounded-md bg-brand-50 text-brand grid place-items-center"><Mail size={16} /></div><div><div className="text-xs uppercase tracking-widest text-muted-foreground">Email</div><a href={`mailto:${COMPANY.email}`} className="font-display text-xl">{COMPANY.email}</a></div></div>
            {COMPANY.offices.map((o) => (
              <div key={o.name} className="flex items-start gap-4" data-testid={`contact-office-${o.name.split(" ")[0].toLowerCase()}`}><div className="w-10 h-10 rounded-md bg-brand-50 text-brand grid place-items-center"><MapPin size={16} /></div><div><div className="text-xs uppercase tracking-widest text-muted-foreground">{o.name}</div><div className="text-base">{o.line1},<br/>{o.line2},<br/>{o.line3}</div><div className="flex flex-wrap items-center gap-3 mt-1"><a href={`tel:+${o.phoneRaw}`} className="text-sm text-brand font-medium">{o.phone}</a><a href={o.mapsUrl} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 rounded-full bg-brand text-white px-3 py-1 text-xs font-medium hover:bg-brand/90 transition-colors" data-testid={`contact-map-${o.name.split(" ")[0].toLowerCase()}`}><Navigation size={12} /> Navigate with Google Maps</a></div></div></div>
            ))}
          </div>
        </div>
        <div className="rounded-xl border border-border bg-card p-8">
          {done ? (
            <div className="text-center py-14"><CheckCircle2 className="mx-auto text-gold" size={40} /><div className="font-display text-3xl mt-3">Message received</div><p className="text-muted-foreground mt-2">An advisor will call you within one business hour.</p></div>
          ) : (
            <form onSubmit={submit} className="space-y-4" data-testid="contact-form">
              <div className="font-display text-2xl">Send us a message</div>
              <div><Label>Name</Label><Input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} data-testid="contact-name" /></div>
              <div className="grid grid-cols-2 gap-3">
                <div><Label>Phone</Label><PhoneInput required value={form.phone} onChange={(v) => setForm({ ...form, phone: v })} data-testid="contact-phone" /></div>
                <div><Label>Email</Label><Input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} data-testid="contact-email" /></div>
              </div>
              <div><Label>Message</Label><Textarea rows={4} value={form.message} onChange={(e) => setForm({ ...form, message: e.target.value })} data-testid="contact-message" /></div>
              <Button type="submit" disabled={busy} className="w-full bg-brand text-white hover:bg-brand-600" data-testid="submit-contact">{busy ? "Sending…" : "Send message"}</Button>
            </form>
          )}
        </div>
      </section>
    </div>
  );
}
