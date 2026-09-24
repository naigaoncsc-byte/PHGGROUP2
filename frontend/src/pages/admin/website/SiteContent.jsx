import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Layout, Save } from "lucide-react";
import { toast } from "sonner";

const SECTIONS = [
  {
    title: "Hero",
    fields: [
      { k: "hero_eyebrow", label: "Eyebrow / tagline" },
      { k: "hero_title_line1", label: "Title — line 1" },
      { k: "hero_title_line2", label: "Title — line 2 (italic accent)" },
      { k: "hero_subtitle", label: "Subtitle", multiline: true },
      { k: "hero_image_url", label: "Background image URL" },
    ],
  },
  {
    title: "About / Pillars",
    fields: [
      { k: "about_title", label: "Section title" },
      { k: "about_body", label: "Body", multiline: true },
    ],
  },
  {
    title: "Featured Flats section",
    fields: [
      { k: "featured_title", label: "Section title" },
      { k: "featured_subtitle", label: "Section subtitle" },
    ],
  },
  {
    title: "Services section",
    fields: [
      { k: "services_title", label: "Section title" },
      { k: "services_subtitle", label: "Section subtitle" },
    ],
  },
  {
    title: "Branches section",
    fields: [
      { k: "branches_title", label: "Section title" },
      { k: "branches_subtitle", label: "Section subtitle" },
    ],
  },
  {
    title: "Documents section",
    fields: [
      { k: "documents_title", label: "Section title" },
      { k: "documents_subtitle", label: "Section subtitle" },
    ],
  },
  {
    title: "CTA banner",
    fields: [
      { k: "cta_title", label: "CTA title" },
      { k: "cta_body", label: "CTA body", multiline: true },
    ],
  },
  {
    title: "Contact & social",
    fields: [
      { k: "contact_phone", label: "Phone" },
      { k: "contact_email", label: "Email" },
      { k: "contact_address", label: "Address", multiline: true },
      { k: "whatsapp_number", label: "WhatsApp number (with country code)" },
      { k: "instagram_url", label: "Instagram URL" },
      { k: "facebook_url", label: "Facebook URL" },
      { k: "youtube_url", label: "YouTube URL" },
      { k: "linkedin_url", label: "LinkedIn URL" },
    ],
  },
];

export default function SiteContent({ canEdit }) {
  const [form, setForm] = useState({});
  const [stats, setStats] = useState([]);
  const [busy, setBusy] = useState(false);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    api.get("/settings/site")
      .then((r) => {
        setForm(r.data || {});
        setStats(r.data?.stats || []);
      })
      .finally(() => setLoaded(true));
  }, []);

  const setField = (k, v) => setForm({ ...form, [k]: v });
  const setStat = (i, k, v) => setStats(stats.map((s, idx) => idx === i ? { ...s, [k]: v } : s));
  const addStat = () => setStats([...stats, { value: "", label: "" }]);
  const rmStat = (i) => setStats(stats.filter((_, idx) => idx !== i));

  const save = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      const payload = { ...form, stats };
      const { data } = await api.patch("/settings/site", payload);
      setForm(data);
      setStats(data.stats || []);
      toast.success("Site content saved");
    } catch (e) { toast.error(e.response?.data?.detail || "Save failed"); }
    finally { setBusy(false); }
  };

  if (!loaded) return <div className="text-muted-foreground text-sm">Loading…</div>;

  return (
    <form onSubmit={save} className="space-y-6">
      <div className="flex justify-between items-center flex-wrap gap-2">
        <div className="text-sm text-muted-foreground flex items-center gap-2"><Layout size={14} /> Edit copy shown on the public homepage</div>
        {canEdit && <Button type="submit" disabled={busy} data-testid="site-content-save"><Save size={14} className="mr-2" />{busy ? "Saving…" : "Save all"}</Button>}
      </div>

      {SECTIONS.map((sec) => (
        <div key={sec.title} className="rounded-xl border border-border bg-card p-5">
          <div className="font-display text-lg mb-3">{sec.title}</div>
          <div className="grid sm:grid-cols-2 gap-3">
            {sec.fields.map((f) => (
              <div key={f.k} className={f.multiline ? "sm:col-span-2" : ""}>
                <Label className="text-xs text-muted-foreground mb-1 block">{f.label}</Label>
                {f.multiline
                  ? <Textarea rows={3} value={form[f.k] || ""} onChange={(e) => setField(f.k, e.target.value)} disabled={!canEdit} data-testid={`sc-${f.k}`} />
                  : <Input value={form[f.k] || ""} onChange={(e) => setField(f.k, e.target.value)} disabled={!canEdit} data-testid={`sc-${f.k}`} />}
              </div>
            ))}
          </div>
        </div>
      ))}

      <div className="rounded-xl border border-border bg-card p-5">
        <div className="flex items-center justify-between mb-3">
          <div className="font-display text-lg">Hero stats</div>
          {canEdit && <Button type="button" size="sm" variant="outline" onClick={addStat}>+ Add stat</Button>}
        </div>
        <div className="space-y-2">
          {stats.map((s, i) => (
            <div key={i} className="grid grid-cols-[1fr_2fr_auto] gap-2 items-center">
              <Input placeholder="1.2k+" value={s.value || ""} onChange={(e) => setStat(i, "value", e.target.value)} disabled={!canEdit} />
              <Input placeholder="Homes Sold" value={s.label || ""} onChange={(e) => setStat(i, "label", e.target.value)} disabled={!canEdit} />
              {canEdit && <Button type="button" variant="ghost" onClick={() => rmStat(i)} className="text-destructive">Remove</Button>}
            </div>
          ))}
          {stats.length === 0 && <div className="text-sm text-muted-foreground">No stats configured.</div>}
        </div>
      </div>

      {canEdit && (
        <div className="sticky bottom-4 flex justify-end">
          <Button type="submit" disabled={busy} className="shadow-lg" data-testid="site-content-save-bottom">
            <Save size={14} className="mr-2" />{busy ? "Saving…" : "Save all changes"}
          </Button>
        </div>
      )}
    </form>
  );
}
