import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, formatApiError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Sparkles, RefreshCw } from "lucide-react";
import { StatusPill, fmtIst, money } from "./adsShared";

const K = ({ label, value, sub }) => <div className="rounded-xl border border-border bg-card p-3"><div className="text-[10px] uppercase tracking-[0.2em] text-muted-foreground">{label}</div><div className="font-display text-2xl">{value}</div>{sub && <div className="text-[11px] text-muted-foreground">{sub}</div>}</div>;

export function AdsPerformance({ onOpen }) {
  const [p, setP] = useState(null);
  const [rec, setRec] = useState(null);
  const [busy, setBusy] = useState(false);
  const load = () => api.get("/ads/performance").then((r) => setP(r.data)).catch((e) => toast.error(formatApiError(e.response?.data?.detail)));
  useEffect(() => { load(); }, []);
  const recommend = async () => { setBusy(true); try { const { data } = await api.post("/ads/recommendations", {}); setRec(data); } catch (e) { toast.error(formatApiError(e.response?.data?.detail)); } finally { setBusy(false); } };
  if (!p) return <div className="text-sm text-muted-foreground">Loading…</div>;
  const t = p.totals;
  return (
    <div className="space-y-4" data-testid="ads-performance">
      <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground"><span>Currency {p.currency} · generated {p.generated_at_ist}{p.test_mode ? " · TEST MODE — no provider data" : ""}</span><div className="flex-1" /><Button size="sm" variant="ghost" onClick={load} data-testid="ads-perf-reload"><RefreshCw size={13} /></Button><Button size="sm" variant="outline" onClick={recommend} disabled={busy || p.items.length === 0} data-testid="ads-recommend"><Sparkles size={13} className="mr-1" />{busy ? "Analysing…" : "AI recommendations"}</Button></div>
      <div className="grid gap-3 grid-cols-2 md:grid-cols-4 xl:grid-cols-8">
        <K label="Spend (Meta)" value={money(t.spend, p.currency)} /><K label="Impressions" value={t.impressions} /><K label="Reach" value={t.reach} /><K label="Clicks" value={t.clicks} />
        <K label="Leads (Meta)" value={t.leads_meta} sub={t.cost_per_lead_meta != null ? `CPL ${money(t.cost_per_lead_meta, p.currency)}` : "CPL —"} /><K label="Leads (CRM-linked)" value={t.leads_crm} /><K label="Site visits (CRM)" value={t.site_visits} /><K label="Bookings (CRM)" value={t.bookings} />
      </div>
      <p className="text-[11px] text-muted-foreground">{p.note}</p>
      <div className="rounded-xl border border-border bg-card overflow-x-auto">
        <table className="w-full text-sm min-w-[900px]">
          <thead className="text-xs uppercase tracking-widest text-muted-foreground bg-muted/40"><tr><th className="text-left px-3 py-2">Campaign</th><th className="text-left px-3 py-2">Status</th><th className="text-right px-3 py-2">Spend</th><th className="text-right px-3 py-2">Impr.</th><th className="text-right px-3 py-2">Reach</th><th className="text-right px-3 py-2">Clicks</th><th className="text-right px-3 py-2">Leads (Meta)</th><th className="text-right px-3 py-2">CPL</th><th className="text-right px-3 py-2">CRM leads / visits / bookings</th><th className="text-left px-3 py-2">Last sync</th></tr></thead>
          <tbody>{p.items.map((r) => { const m = r.meta_reported; return (
            <tr key={r.id} className="border-t border-border" data-testid={`ads-perf-row-${r.id}`}>
              <td className="px-3 py-2"><button type="button" className="text-brand hover:underline text-left" onClick={() => onOpen(r.id)}>{r.name}</button><div className="text-xs text-muted-foreground">{r.property}</div>{(r.issues || r.last_error) && <div className="text-xs text-red-700">{r.last_error || JSON.stringify(r.issues)}</div>}</td>
              <td className="px-3 py-2"><StatusPill status={r.status} /></td>
              <td className="px-3 py-2 text-right">{m ? money(m.spend, p.currency) : "—"}</td><td className="px-3 py-2 text-right">{m ? m.impressions : "—"}</td><td className="px-3 py-2 text-right">{m ? m.reach : "—"}</td><td className="px-3 py-2 text-right">{m ? m.clicks : "—"}</td><td className="px-3 py-2 text-right">{m ? m.leads : "—"}</td><td className="px-3 py-2 text-right">{m?.cost_per_lead != null ? money(m.cost_per_lead, p.currency) : "—"}</td>
              <td className="px-3 py-2 text-right">{r.crm_linked.leads} / {r.crm_linked.site_visits} / {r.crm_linked.bookings}</td><td className="px-3 py-2 text-xs text-muted-foreground">{m ? `${fmtIst(r.synced_at)} · ${m.range?.since}→${m.range?.until}` : "no provider data"}</td>
            </tr>); })}
          {p.items.length === 0 && <tr><td colSpan={10} className="py-8 text-center text-muted-foreground">No paid campaigns yet.</td></tr>}</tbody>
        </table>
      </div>
      {rec && <div className="rounded-xl border border-brand/30 bg-brand/5 p-4 text-sm space-y-2" data-testid="ads-recommendations"><div className="font-display text-lg">AI recommendations — every change needs approval</div><p>{rec.summary}</p>
        <ul className="space-y-1">{(rec.recommendations || []).map((r, i) => <li key={i} className="rounded-md border border-border bg-card p-2"><b>{r.campaign}</b> · <span className="uppercase text-xs tracking-wider text-brand">{r.action?.replace(/_/g, " ")}</span><div className="text-xs">{r.reason}</div>{r.proposed_change && <div className="text-xs text-muted-foreground">Proposed: {typeof r.proposed_change === "string" ? r.proposed_change : JSON.stringify(r.proposed_change)}</div>}</li>)}</ul></div>}
    </div>
  );
}

export function AdsLeads() {
  const [d, setD] = useState(null);
  useEffect(() => { api.get("/ads/leads").then((r) => setD(r.data)).catch((e) => toast.error(formatApiError(e.response?.data?.detail))); }, []);
  if (!d) return <div className="text-sm text-muted-foreground">Loading…</div>;
  return (
    <div className="space-y-4" data-testid="ads-leads">
      <div className="rounded-xl border border-border bg-card divide-y divide-border text-sm">
        {d.items.length === 0 && <div className="py-8 text-center text-muted-foreground">No Instagram / Facebook leads visible to you yet.</div>}
        {d.items.map((l) => <div key={l.id} className="px-3 py-2 flex flex-wrap items-center justify-between gap-2" data-testid={`ads-lead-${l.id}`}><div><Link to={`/admin/leads/${l.id}`} className="font-medium text-brand hover:underline">{l.name}</Link> <span className="text-xs text-muted-foreground">{l.lead_code} · {l.source} · {l.phone}</span><div className="text-xs text-muted-foreground">{l.meta_ad?.campaign_name || "campaign not linked"} · form {l.meta_ad?.form_id || "—"} · consent {l.meta_ad?.consent?.consent_given ? "yes" : "not supplied"} · {l.interest}</div></div><div className="text-xs text-right"><div>{l.stage} · {l.assigned_to_name || "unassigned"}</div><div className="text-muted-foreground">{fmtIst(l.created_at)}</div></div></div>)}
      </div>
      {d.events.length > 0 && <div className="rounded-xl border border-border bg-card p-3"><div className="text-[10px] uppercase tracking-[0.2em] text-brand mb-1">Webhook events (last 50, admin)</div><div className="text-xs divide-y divide-border">{d.events.map((e) => <div key={e.id} className="py-1 flex justify-between gap-2"><span>{e.leadgen_id} · {e.platform} · <b>{e.status}</b>{e.error ? ` · ${e.error}` : ""}{e.signature_ok ? " · signed" : ""}</span><span className="text-muted-foreground">{fmtIst(e.received_at)}</span></div>)}</div></div>}
    </div>
  );
}

export function AdsAudit() {
  const [d, setD] = useState(null);
  useEffect(() => { api.get("/ads/audit").then((r) => setD(r.data)).catch((e) => toast.error(formatApiError(e.response?.data?.detail))); }, []);
  if (!d) return <div className="text-sm text-muted-foreground">Loading…</div>;
  return (
    <div className="grid gap-4 lg:grid-cols-3" data-testid="ads-audit">
      <div className="lg:col-span-2 rounded-xl border border-border bg-card divide-y divide-border text-sm">{d.items.map((a) => <div key={a.id} className="px-3 py-2 flex justify-between gap-3" data-testid={`ads-audit-row-${a.id}`}><div><b>{a.action.replace(/_/g, " ")}</b> <span className="text-muted-foreground">· {a.user_name} ({a.role}) · {a.target_type} {a.target_id}</span>{a.details && <div className="text-xs text-muted-foreground">{a.details}</div>}</div><div className="text-xs text-muted-foreground shrink-0">{a.at_ist}</div></div>)}{d.items.length === 0 && <div className="py-8 text-center text-muted-foreground">No audit entries.</div>}</div>
      <div className="rounded-xl border border-border bg-card p-3"><div className="text-[10px] uppercase tracking-[0.2em] text-brand mb-1">Meta API log</div><div className="text-xs divide-y divide-border">{d.integration_log.map((l) => <div key={l.id} className="py-1"><span className={l.ok ? "text-emerald-700" : "text-red-700"}>{l.ok ? "OK" : `ERR ${l.code}`}</span> {l.method} {l.path}{l.human ? ` — ${l.human}` : ""}<div className="text-muted-foreground">{fmtIst(l.at)}</div></div>)}{d.integration_log.length === 0 && <div className="text-muted-foreground">No Meta API calls yet.</div>}</div></div>
    </div>
  );
}
