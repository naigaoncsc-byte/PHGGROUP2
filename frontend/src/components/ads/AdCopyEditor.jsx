import { useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Sparkles, Save } from "lucide-react";
import { LANG_LABEL } from "./adsShared";

const FIELDS = [["headline", "Headline (≤40 chars)"], ["primary_text", "Primary text"], ["description", "Description"], ["cta", "Call to action"], ["facebook_caption", "Facebook caption"], ["instagram_caption", "Instagram caption"]];

export function AdCopyEditor({ ad, onChange, canEdit, ctas }) {
  const [lang, setLang] = useState(ad.language || "en");
  const [busy, setBusy] = useState(false);
  const [draft, setDraft] = useState(null);
  const langs = ad.copy?.languages || {};
  const cur = draft ?? (langs[lang] || {});
  const generate = async () => {
    setBusy(true);
    try { const { data } = await api.post(`/ads/drafts/${ad.id}/generate-copy`, { languages: ["en", "hi", "mr"] }); onChange(data); setDraft(null); toast.success("AI copy generated in English, Hindi and Marathi"); }
    catch (e) { toast.error(formatApiError(e.response?.data?.detail)); } finally { setBusy(false); }
  };
  const save = async () => {
    setBusy(true);
    try { const { data } = await api.put(`/ads/drafts/${ad.id}`, { ad_copy: { languages: { ...langs, [lang]: cur } }, language: lang }); onChange(data); setDraft(null); toast.success("Copy saved — approval reset if it existed"); }
    catch (e) { toast.error(formatApiError(e.response?.data?.detail)); } finally { setBusy(false); }
  };
  const setPrimaryLang = async () => { try { const { data } = await api.put(`/ads/drafts/${ad.id}`, { language: lang }); onChange(data); toast.success(`${LANG_LABEL[lang]} set as the advertised language`); } catch (e) { toast.error(formatApiError(e.response?.data?.detail)); } };
  return (
    <div className="space-y-3" data-testid="ad-copy-editor">
      <div className="flex flex-wrap items-center gap-2">
        {Object.keys(LANG_LABEL).map((l) => <Button key={l} size="sm" variant={lang === l ? "default" : "outline"} onClick={() => { setLang(l); setDraft(null); }} data-testid={`ad-lang-${l}`}>{LANG_LABEL[l]}{langs[l] ? "" : " ·"}</Button>)}
        <span className="text-xs text-muted-foreground">Advertised language: <b>{LANG_LABEL[ad.language]}</b></span>
        {canEdit && lang !== ad.language && <Button size="sm" variant="ghost" onClick={setPrimaryLang} data-testid="ad-set-language">Use {LANG_LABEL[lang]} in the ad</Button>}
        <div className="flex-1" />
        {canEdit && <Button size="sm" variant="outline" onClick={generate} disabled={busy} data-testid="ad-generate-copy"><Sparkles size={13} className="mr-1" />{busy ? "Generating…" : "Generate AI copy (EN · HI · MR)"}</Button>}
        {canEdit && draft && <Button size="sm" onClick={save} disabled={busy} data-testid="ad-copy-save"><Save size={13} className="mr-1" />Save copy</Button>}
      </div>
      {!langs[lang] && !draft && <p className="text-sm text-muted-foreground">No {LANG_LABEL[lang]} copy yet. Generate it from verified CRM facts or type it below.</p>}
      <div className="grid gap-2 md:grid-cols-2">
        {FIELDS.map(([k, l]) => <label key={k} className={`text-xs ${k === "primary_text" || k.endsWith("caption") ? "md:col-span-2" : ""}`}>{l}
          {k === "cta" ? <select value={cur.cta || ""} disabled={!canEdit} onChange={(e) => setDraft({ ...cur, cta: e.target.value })} className="mt-1 h-9 w-full rounded-md border border-border bg-background px-2 text-sm" data-testid="ad-copy-cta"><option value="">—</option>{ctas.map((c) => <option key={c}>{c}</option>)}</select>
            : (k === "headline" || k === "description") ? <Input value={cur[k] || ""} disabled={!canEdit} onChange={(e) => setDraft({ ...cur, [k]: e.target.value })} data-testid={`ad-copy-${k}`} />
              : <Textarea rows={k === "primary_text" ? 4 : 3} value={cur[k] || ""} disabled={!canEdit} onChange={(e) => setDraft({ ...cur, [k]: e.target.value })} data-testid={`ad-copy-${k}`} />}
        </label>)}
      </div>
      <p className="text-[11px] text-muted-foreground">Language buttons only preview the copy. Changing the advertised language, text or CTA is a material change and resets any approval.</p>
      {ad.copy?.image_brief && <Block title="Image creative brief (for designers / AI image)" value={ad.copy.image_brief} />}
      {ad.copy?.reel_script && <Block title="Reel / video script — a script is NOT a generated video" value={ad.copy.reel_script} />}
      {ad.copy?.storyboard?.length > 0 && <div className="rounded-lg border border-border p-3"><div className="text-[10px] uppercase tracking-[0.2em] text-brand mb-1">Storyboard</div><ol className="text-sm space-y-1 list-decimal pl-4">{ad.copy.storyboard.map((s, i) => <li key={i}><b>{s.scene}</b> — {s.visual} <i>{s.text}</i> ({s.duration_sec}s)</li>)}</ol></div>}
      {ad.copy?.lead_form_questions?.length > 0 && <Block title="Lead form questions" value={ad.copy.lead_form_questions.map((q) => `${q.question} (${q.type})`)} />}
      {ad.copy?.whatsapp_draft && <Block title="WhatsApp inquiry reply drafts" value={ad.copy.whatsapp_draft} />}
      {ad.copy?.compliance_notes?.length > 0 && <Block title="AI compliance notes" value={ad.copy.compliance_notes} />}
    </div>
  );
}

function Block({ title, value }) {
  return <div className="rounded-lg border border-border p-3" data-testid={`ad-block-${title.split(" ")[0].toLowerCase()}`}><div className="text-[10px] uppercase tracking-[0.2em] text-brand mb-1">{title}</div>
    {Array.isArray(value) ? <ul className="text-sm space-y-0.5">{value.map((x, i) => <li key={i}>• {typeof x === "string" ? x : JSON.stringify(x)}</li>)}</ul>
      : typeof value === "object" ? <dl className="text-sm grid gap-1">{Object.entries(value).map(([k, v]) => <div key={k}><span className="text-muted-foreground">{k.replace(/_/g, " ")}: </span>{Array.isArray(v) ? v.join(" · ") : String(v)}</div>)}</dl> : <p className="text-sm whitespace-pre-wrap">{String(value)}</p>}</div>;
}
