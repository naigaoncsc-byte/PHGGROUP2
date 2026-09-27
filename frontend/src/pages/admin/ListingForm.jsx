import { useEffect, useState } from "react";
import { useNavigate, useParams, Link } from "react-router-dom";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Switch } from "@/components/ui/switch";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { ArrowLeft, Save, Globe, EyeOff, IndianRupee } from "lucide-react";
import { toast, Toaster } from "sonner";
import { ListingPhotoUploader } from "@/components/listings/ListingPhotoUploader";
import { LISTING_TYPES, FURNISHING, POSSESSION, EMPTY_LISTING, STATUS_META, CONFIG_SUGGESTIONS } from "@/components/listings/listingMeta";

const Field = ({ label, children, hint, className = "" }) => (
  <div className={className}><Label className="text-xs">{label}</Label>{children}{hint && <p className="text-[11px] text-muted-foreground mt-1">{hint}</p>}</div>
);
const Section = ({ title, sub, children }) => (
  <section className="rounded-xl border border-border bg-card p-5 md:p-6">
    <div className="mb-4"><div className="text-[10px] uppercase tracking-[0.28em] text-brand">{title}</div>{sub && <p className="text-xs text-muted-foreground mt-1">{sub}</p>}</div>
    <div className="grid gap-4 md:grid-cols-2">{children}</div>
  </section>
);

export default function ListingForm() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [form, setForm] = useState(EMPTY_LISTING);
  const [meta, setMeta] = useState(null);
  const [existing, setExisting] = useState(null);
  const [busy, setBusy] = useState("");
  const [amenText, setAmenText] = useState("");
  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }));

  useEffect(() => {
    api.get("/listings/meta").then((r) => setMeta(r.data)).catch(() => toast.error("Could not load settings"));
    if (id) api.get(`/listings/${id}`).then((r) => { setExisting(r.data); setForm({ ...EMPTY_LISTING, ...r.data, carpet_area: r.data.carpet_area ?? "", maintenance_charges: r.data.maintenance_charges ?? "" }); setAmenText((r.data.amenities || []).join(", ")); }).catch(() => { toast.error("Listing not found"); navigate("/admin/listings"); });
  }, [id, navigate]);

  const payload = () => ({
    ...form, carpet_area: form.carpet_area === "" ? null : Number(form.carpet_area), price: Number(form.price) || 0,
    maintenance_charges: form.maintenance_charges === "" ? null : Number(form.maintenance_charges),
    amenities: amenText.split(",").map((s) => s.trim()).filter(Boolean),
  });

  const save = async (publish) => {
    if (!form.title.trim()) { toast.error("Property title is required"); return; }
    if (publish && !(Number(form.price) > 0)) { toast.error(form.purpose === "rent" ? "Enter the monthly rent before publishing" : "Enter the asking price before publishing"); return; }
    setBusy(publish ? "publish" : "draft");
    try {
      const q = publish === null ? "" : `?publish=${publish}`;
      const r = id ? await api.put(`/listings/${id}${q}`, payload()) : await api.post(`/listings${q}`, payload());
      toast.success(publish ? "Property published — it's live on the website" : id ? "Changes saved" : "Saved as draft");
      navigate("/admin/listings", { state: { highlight: r.data.id } });
    } catch (e) { toast.error(e.response?.data?.detail || "Save failed"); }
    finally { setBusy(""); }
  };

  if (!meta || (id && !existing)) return <div className="text-sm text-muted-foreground p-6">Loading…</div>;
  const isRent = form.purpose === "rent";
  const st = existing?.status;

  return (
    <div className="space-y-5 max-w-5xl" data-testid="listing-form-page">
      <Toaster richColors position="top-right" />
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link to="/admin/listings" className="text-xs text-muted-foreground hover:text-brand inline-flex items-center gap-1" data-testid="listing-back-link"><ArrowLeft size={12} />Manage Properties</Link>
          <h1 className="font-display text-3xl md:text-4xl leading-tight mt-1">{id ? "Edit Property" : "Add Property"}</h1>
          {existing && <div className="text-xs text-muted-foreground mt-1 flex items-center gap-2">{existing.listing_code} · <span className={`border rounded-full px-2 py-0.5 ${STATUS_META[st]?.chip}`}>{STATUS_META[st]?.label}</span></div>}
        </div>
      </div>

      <Section title="Basic details" sub="What is being listed and for what purpose.">
        <Field label="Property title *" className="md:col-span-2"><Input value={form.title} onChange={(e) => set("title", e.target.value)} placeholder="e.g. 2 BHK Sea-facing Flat in Ocean Heights" data-testid="lf-title" /></Field>
        <Field label="Property type">
          <Select value={form.property_type} onValueChange={(v) => set("property_type", v)}><SelectTrigger data-testid="lf-type"><SelectValue /></SelectTrigger>
            <SelectContent>{LISTING_TYPES.map((t) => <SelectItem key={t.value} value={t.value}>{t.label}</SelectItem>)}</SelectContent></Select>
        </Field>
        <Field label="Purpose">
          <div className="grid grid-cols-2 rounded-md border border-border overflow-hidden" data-testid="lf-purpose">
            {["sale", "rent"].map((p) => <button key={p} type="button" onClick={() => set("purpose", p)} className={`py-2 text-sm font-medium transition ${form.purpose === p ? "bg-brand text-white" : "bg-card hover:bg-muted"}`} data-testid={`lf-purpose-${p}`}>{p === "sale" ? "For Sale" : "For Rent"}</button>)}
          </div>
        </Field>
        <Field label="Project / Building name"><Input value={form.project_name} onChange={(e) => set("project_name", e.target.value)} data-testid="lf-project" /></Field>
        <Field label="Builder name"><Input value={form.builder_name} onChange={(e) => set("builder_name", e.target.value)} data-testid="lf-builder" /></Field>
        <Field label="Configuration" hint="e.g. 2 BHK, 3 BHK + Study, Shop 250 sqft"><Input value={form.configuration} onChange={(e) => set("configuration", e.target.value)} list="lf-configs" data-testid="lf-configuration" /><datalist id="lf-configs">{CONFIG_SUGGESTIONS.map((c) => <option key={c} value={c} />)}</datalist></Field>
        <Field label="Carpet area (sq ft)"><Input type="number" min="0" value={form.carpet_area} onChange={(e) => set("carpet_area", e.target.value)} data-testid="lf-carpet" /></Field>
      </Section>

      <Section title="Location" sub="Visitors search by location, area and city.">
        <Field label="Full address" className="md:col-span-2"><Textarea rows={2} value={form.address} onChange={(e) => set("address", e.target.value)} data-testid="lf-address" /></Field>
        <Field label="Location / Area *" hint="e.g. Andheri West, Vasai East"><Input value={form.location} onChange={(e) => set("location", e.target.value)} data-testid="lf-location" /></Field>
        <Field label="City *"><Input value={form.city} onChange={(e) => set("city", e.target.value)} list="lf-cities" data-testid="lf-city" /><datalist id="lf-cities">{meta.cities.map((c) => <option key={c} value={c} />)}</datalist></Field>
      </Section>

      <Section title="Specifications">
        <Field label="Floor"><Input value={form.floor} onChange={(e) => set("floor", e.target.value)} placeholder="e.g. 7" data-testid="lf-floor" /></Field>
        <Field label="Total floors"><Input value={form.total_floors} onChange={(e) => set("total_floors", e.target.value)} placeholder="e.g. 22" data-testid="lf-total-floors" /></Field>
        <Field label="Furnishing">
          <Select value={form.furnishing || "none"} onValueChange={(v) => set("furnishing", v === "none" ? "" : v)}><SelectTrigger data-testid="lf-furnishing"><SelectValue placeholder="Select" /></SelectTrigger>
            <SelectContent><SelectItem value="none">Not specified</SelectItem>{FURNISHING.map((t) => <SelectItem key={t.value} value={t.value}>{t.label}</SelectItem>)}</SelectContent></Select>
        </Field>
        <Field label="Parking"><Input value={form.parking} onChange={(e) => set("parking", e.target.value)} placeholder="e.g. 1 covered" data-testid="lf-parking" /></Field>
        <Field label="Possession status">
          <Select value={form.possession_status || "none"} onValueChange={(v) => set("possession_status", v === "none" ? "" : v)}><SelectTrigger data-testid="lf-possession"><SelectValue placeholder="Select" /></SelectTrigger>
            <SelectContent><SelectItem value="none">Not specified</SelectItem>{POSSESSION.map((t) => <SelectItem key={t.value} value={t.value}>{t.label}</SelectItem>)}</SelectContent></Select>
        </Field>
        <Field label="MahaRERA registration no. (if applicable)"><Input value={form.rera_number} onChange={(e) => set("rera_number", e.target.value)} placeholder="P518000XXXXX" data-testid="lf-rera" /></Field>
        <Field label="Description" className="md:col-span-2"><Textarea rows={5} value={form.description} onChange={(e) => set("description", e.target.value)} data-testid="lf-description" /></Field>
        <Field label="Amenities" hint="Comma separated — Gym, Swimming pool, Lift, 24×7 security" className="md:col-span-2"><Textarea rows={2} value={amenText} onChange={(e) => setAmenText(e.target.value)} data-testid="lf-amenities" /></Field>
      </Section>

      <Section title="Pricing" sub="You can change the price or rent any time — the website updates immediately.">
        <Field label={isRent ? "Monthly rent (₹) *" : "Asking price (₹) *"}>
          <div className="relative"><IndianRupee size={14} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-muted-foreground" /><Input type="number" min="0" value={form.price} onChange={(e) => set("price", e.target.value)} className="pl-8" data-testid="lf-price" /></div>
        </Field>
        <Field label="Maintenance charges (₹ / month)"><Input type="number" min="0" value={form.maintenance_charges} onChange={(e) => set("maintenance_charges", e.target.value)} data-testid="lf-maintenance" /></Field>
        <div className="md:col-span-2 flex items-center gap-3 rounded-lg border border-border p-3">
          <Switch checked={!!form.featured} onCheckedChange={(v) => set("featured", v)} data-testid="lf-featured" />
          <div><div className="text-sm font-medium">Feature on homepage</div><div className="text-xs text-muted-foreground">Featured published properties appear first on the website homepage.</div></div>
        </div>
      </Section>

      <Section title="Media">
        <div className="md:col-span-2"><Label className="text-xs">Photos</Label><ListingPhotoUploader photos={form.photos} onChange={(p) => set("photos", p)} /></div>
        <Field label="Video link (YouTube)" className="md:col-span-2"><Input value={form.video_link} onChange={(e) => set("video_link", e.target.value)} placeholder="https://youtu.be/…" data-testid="lf-video" /></Field>
      </Section>

      <div className="sticky bottom-0 -mx-4 md:mx-0 bg-background/90 backdrop-blur border-t border-border px-4 md:px-0 py-3 flex flex-wrap gap-2 justify-end" data-testid="listing-form-actions">
        <Button variant="outline" onClick={() => navigate("/admin/listings")} data-testid="lf-cancel">Cancel</Button>
        {id && st === "published" ? (
          <>
            {meta.can_edit && <Button variant="outline" onClick={() => save(false)} disabled={!!busy} data-testid="lf-unpublish"><EyeOff size={14} className="mr-1.5" />Unpublish</Button>}
            <Button onClick={() => save(true)} disabled={!!busy} className="bg-brand hover:bg-brand-600 text-white" data-testid="lf-save"><Save size={14} className="mr-1.5" />{busy ? "Saving…" : "Save & keep live"}</Button>
          </>
        ) : (
          <>
            <Button variant="outline" onClick={() => save(id ? null : false)} disabled={!!busy} data-testid="lf-save-draft"><Save size={14} className="mr-1.5" />{busy === "draft" ? "Saving…" : id ? "Save" : "Save Draft"}</Button>
            {meta.can_edit && <Button onClick={() => save(true)} disabled={!!busy} className="bg-brand hover:bg-brand-600 text-white" data-testid="lf-publish"><Globe size={14} className="mr-1.5" />{busy === "publish" ? "Publishing…" : "Publish"}</Button>}
          </>
        )}
      </div>
    </div>
  );
}
