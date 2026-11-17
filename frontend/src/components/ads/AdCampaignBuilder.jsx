import { useEffect, useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Save } from "lucide-react";

export function AdCampaignBuilder({ ad, info, onChange, canEdit, canBudget }) {
  const [f, setF] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { setF({ objective: ad.objective, placements: ad.placements || [], destination: ad.destination || {}, budget: ad.budget || {}, schedule: ad.schedule || {}, audience: ad.audience || {}, cities: (ad.audience?.cities || []).join(", ") }); }, [ad]);
  if (!f) return null;
  const isPaid = ad.kind === "paid_campaign";
  const live = !!ad.meta?.campaign_id;
  const save = async () => {
    setBusy(true);
    try {
      const body = isPaid ? { objective: f.objective, placements: f.placements, destination: f.destination, schedule: f.schedule, audience: { cities: f.cities.split(",").map((s) => s.trim()).filter(Boolean), languages: f.audience.languages || [] } } : { placements: f.placements, destination: f.destination };
      if (isPaid && (canBudget || !live)) body.budget = { type: f.budget.type || "daily", amount: Number(f.budget.amount || 0) };
      const { data } = await api.put(`/ads/drafts/${ad.id}`, live ? { budget: body.budget } : body); onChange(data); toast.success(live ? "Budget change recorded — needs approval before it is applied" : "Campaign settings saved");
    } catch (e) { toast.error(formatApiError(e.response?.data?.detail)); } finally { setBusy(false); }
  };
  const tp = (k) => setF({ ...f, placements: f.placements.includes(k) ? f.placements.filter((x) => x !== k) : [...f.placements, k] });
  const dis = !canEdit && !(live && canBudget);
  return (
    <div className="space-y-4" data-testid="ad-campaign-builder">
      <div className="grid gap-3 md:grid-cols-2">
        {isPaid && <label className="text-xs">Campaign objective<select value={f.objective} disabled={dis || live} onChange={(e) => setF({ ...f, objective: e.target.value })} className="mt-1 h-9 w-full rounded-md border border-border bg-background px-2 text-sm" data-testid="ad-objective">{info.objectives.map((o) => <option key={o.key} value={o.key}>{o.label}</option>)}</select></label>}
        <div className="text-xs">Placements<div className="mt-1 flex flex-wrap gap-1">{info.placements.map((p) => <button type="button" key={p.key} disabled={dis || live} onClick={() => tp(p.key)} className={`px-2 py-1 rounded-full border text-xs ${f.placements.includes(p.key) ? "bg-brand text-white border-brand" : "border-border"}`} data-testid={`ad-placement-${p.key}`}>{p.label}</button>)}</div></div>
        <label className="text-xs">Destination<select value={f.destination.type || "lead_form"} disabled={dis || live} onChange={(e) => setF({ ...f, destination: { ...f.destination, type: e.target.value } })} className="mt-1 h-9 w-full rounded-md border border-border bg-background px-2 text-sm" data-testid="ad-destination">{info.destinations.map((d) => <option key={d.key} value={d.key}>{d.label}</option>)}</select></label>
        {f.destination.type === "lead_form" && <label className="text-xs">Meta lead form ID (optional — created in Ads Manager)<Input value={f.destination.form_id || ""} disabled={dis || live} onChange={(e) => setF({ ...f, destination: { ...f.destination, form_id: e.target.value } })} data-testid="ad-form-id" /></label>}
        {f.destination.type === "whatsapp" && <label className="text-xs">WhatsApp business number<Input value={f.destination.whatsapp_number || ""} disabled={dis || live} onChange={(e) => setF({ ...f, destination: { ...f.destination, whatsapp_number: e.target.value } })} data-testid="ad-whatsapp" /></label>}
        {f.destination.type === "website" && <label className="text-xs">Website URL (https://)<Input value={f.destination.url || ""} disabled={dis || live} onChange={(e) => setF({ ...f, destination: { ...f.destination, url: e.target.value } })} data-testid="ad-url" /></label>}
      </div>
      {isPaid && <>
        <div className="grid gap-3 md:grid-cols-4">
          <label className="text-xs">Budget type<select value={f.budget.type || "daily"} disabled={!canBudget && live} onChange={(e) => setF({ ...f, budget: { ...f.budget, type: e.target.value } })} className="mt-1 h-9 w-full rounded-md border border-border bg-background px-2 text-sm" data-testid="ad-budget-type"><option value="daily">Daily</option><option value="lifetime">Lifetime</option></select></label>
          <label className="text-xs">Amount ({info.currency})<Input type="number" min={0} value={f.budget.amount ?? ""} disabled={!canBudget && live} onChange={(e) => setF({ ...f, budget: { ...f.budget, amount: e.target.value } })} data-testid="ad-budget-amount" /></label>
          <label className="text-xs">Start (IST)<Input type="datetime-local" value={f.schedule.start || ""} disabled={dis || live} onChange={(e) => setF({ ...f, schedule: { ...f.schedule, start: e.target.value } })} data-testid="ad-start" /></label>
          <label className="text-xs">End (IST){f.budget.type === "lifetime" ? " · required" : ""}<Input type="datetime-local" value={f.schedule.end || ""} disabled={dis || live} onChange={(e) => setF({ ...f, schedule: { ...f.schedule, end: e.target.value } })} data-testid="ad-end" /></label>
        </div>
        {ad.pending_budget && <div className="text-xs rounded-md bg-amber-50 border border-amber-200 text-amber-800 p-2" data-testid="ad-pending-budget">Pending budget change: {ad.pending_budget.type} {ad.pending_budget.currency} {ad.pending_budget.amount} — awaiting approval, not yet applied at Meta.</div>}
        <div className="rounded-lg border border-border p-3 space-y-2">
          <div className="text-[10px] uppercase tracking-[0.2em] text-brand">Audience — Meta housing (Special Ad Category) rules applied</div>
          <label className="text-xs block">Cities / regions in India (comma separated)<Input value={f.cities} disabled={dis || live} onChange={(e) => setF({ ...f, cities: e.target.value })} data-testid="ad-cities" /></label>
          <div className="text-xs text-muted-foreground">Age 18–65+ · all genders · no pincode targeting · no protected-trait targeting (locked by the server).</div>
          <ul className="text-[11px] text-muted-foreground list-disc pl-4">{info.housing_rules.map((r) => <li key={r}>{r}</li>)}</ul>
        </div>
      </>}
      {!dis && <Button size="sm" onClick={save} disabled={busy} data-testid="ad-campaign-save"><Save size={13} className="mr-1" />{live ? "Request budget change" : "Save campaign settings"}</Button>}
      {live && <p className="text-[11px] text-muted-foreground">This campaign exists at Meta — objective, placements, destination and audience are locked. Create a new advertisement for a different setup.</p>}
    </div>
  );
}
