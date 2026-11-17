import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, formatApiError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Switch } from "@/components/ui/switch";
import { Bot, Activity, ShieldCheck, Sparkles, RefreshCw, AlertTriangle, CheckCircle2, Clock, Copy } from "lucide-react";

const LINK = { chat: "/admin", voice: "/admin/voice-permissions", lead: "/admin/leads", followup: "/admin/follow-ups", site_visit: "/admin/site-visits", property_search: "/admin/properties", performance: "/admin/reports", mis: "/admin/reports", tasks_habits: "/admin/habits", ads: "/admin/ads" };
const fmt = (iso) => (iso ? new Date(iso).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) : "—");
const TABS = [["agents", "Agents", Bot], ["insights", "AI Insights", Sparkles], ["settings", "Automation & Settings", ShieldCheck], ["activity", "Activity History", Activity], ["health", "Integration Health", AlertTriangle]];

function Insights() {
  const [period, setPeriod] = useState("daily");
  const [kind, setKind] = useState("performance");
  const [res, setRes] = useState(null);
  const [busy, setBusy] = useState(false);
  const run = async (refresh = false) => {
    setBusy(true);
    try { const { data } = await api.post(kind === "performance" ? "/ai/performance-summary" : "/ai/mis-report", { period, refresh }); setRes(data); if (!data.cached) toast.success("AI report generated"); }
    catch (e) { toast.error(formatApiError(e.response?.data?.detail)); } finally { setBusy(false); }
  };
  const r = res?.result || {};
  const Section = ({ title, value }) => value == null ? null : (
    <div className="rounded-lg border border-border p-3"><div className="text-[10px] uppercase tracking-[0.2em] text-brand mb-1">{title}</div>
      {typeof value === "string" ? <p className="text-sm whitespace-pre-wrap">{value}</p> : Array.isArray(value) ? <ul className="text-sm space-y-1">{value.map((x, i) => <li key={i}>• {typeof x === "string" ? x : Object.entries(x).map(([k, v]) => `${k}: ${v}`).join(" · ")}</li>)}</ul> : <pre className="text-xs whitespace-pre-wrap">{JSON.stringify(value, null, 1)}</pre>}</div>);
  return (
    <div className="space-y-3" data-testid="ai-insights">
      <div className="flex flex-wrap items-center gap-2">
        <select value={kind} onChange={(e) => setKind(e.target.value)} className="h-9 rounded-md border border-border bg-background px-2 text-sm" data-testid="ai-insight-kind"><option value="performance">Staff Performance Agent</option><option value="mis">Office MIS Reporting Agent</option></select>
        {["daily", "weekly", "monthly"].map((p) => <Button key={p} size="sm" variant={period === p ? "default" : "outline"} onClick={() => setPeriod(p)} data-testid={`ai-period-${p}`}>{p === "daily" ? "Today" : p}</Button>)}
        <Button size="sm" onClick={() => run(false)} disabled={busy} data-testid="ai-insight-run"><Sparkles size={14} className="mr-1" />{busy ? "Analysing…" : "Generate"}</Button>
        {res && <Button size="sm" variant="ghost" onClick={() => run(true)} disabled={busy} data-testid="ai-insight-refresh"><RefreshCw size={14} className="mr-1" />Refresh</Button>}
        {res && <span className="text-xs text-muted-foreground">{res.cached ? "cached · " : ""}{fmt(res.at)} · {res.generated_by}</span>}
      </div>
      {res && <div className="grid gap-3 md:grid-cols-2" data-testid="ai-insight-result">
        <div className="md:col-span-2 rounded-xl border border-brand/30 bg-brand/5 p-4"><div className="font-display text-xl">{r.headline || r.title || "AI report"}</div><p className="text-sm mt-1">{r.assessment || r.executive_summary}</p></div>
        {Object.entries(r).filter(([k]) => !["headline", "title", "assessment", "executive_summary"].includes(k)).map(([k, v]) => <Section key={k} title={k.replace(/_/g, " ")} value={v} />)}
      </div>}
    </div>
  );
}

export default function AiControlCenter() {
  const { user } = useAuth();
  const isSuper = user?.role === "super_admin";
  const [tab, setTab] = useState("agents");
  const [s, setS] = useState(null);
  const [health, setHealth] = useState(null);
  const [activity, setActivity] = useState([]);
  const [dups, setDups] = useState(null);
  const [forbidden, setForbidden] = useState(false);
  const isAdmin = ["super_admin", "admin"].includes(user?.role);
  const load = () => api.get("/ai/settings").then((r) => setS(r.data)).catch((e) => { if (e.response?.status === 403) setForbidden(true); else toast.error(formatApiError(e.response?.data?.detail)); });
  useEffect(() => { if (!isAdmin) { setForbidden(true); return; } load(); api.get("/leads/duplicates/scan").then((r) => setDups(r.data.total_groups)).catch(() => {}); }, [isAdmin]);
  useEffect(() => { const err = (e) => toast.error(formatApiError(e.response?.data?.detail)); if (tab === "health") api.get("/ai/health").then((r) => setHealth(r.data)).catch(err); if (tab === "activity") api.get("/ai/activity").then((r) => setActivity(r.data.items)).catch(err); }, [tab]);
  const save = async (patch, msg = "Saved") => { try { const { data } = await api.put("/ai/settings", patch); setS(data); toast.success(msg); } catch (e) { toast.error(formatApiError(e.response?.data?.detail)); } };
  const saveIf = (key, value, current) => { if (String(value) !== String(current)) save({ [key]: value }); };
  if (forbidden) return <div className="rounded-xl border border-border bg-card p-10 text-center max-w-lg mx-auto" data-testid="ai-forbidden"><ShieldCheck className="mx-auto text-destructive mb-3" size={28} /><div className="font-display text-2xl">Admin only</div><p className="text-muted-foreground mt-2">The AI Control Center is available to Admin and Super Admin.</p></div>;
  if (!s) return <div className="text-sm text-muted-foreground">Loading…</div>;
  return (
    <div className="space-y-5" data-testid="ai-control-center">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div><div className="text-[10px] uppercase tracking-[0.28em] text-brand">All-in-one AI agent system</div><h1 className="font-display text-4xl leading-tight">AI Control Center</h1><p className="text-sm text-muted-foreground">Model {s.model} · today {s.usage.requests_today} requests · ${s.usage.cost_today_usd} · month ${s.usage.cost_month_usd} / ${s.monthly_spend_limit_usd}</p></div>
        {dups > 0 && <Link to="/admin/leads" className="rounded-full bg-amber-50 text-amber-800 border border-amber-200 px-3 py-1 text-xs" data-testid="ai-dup-badge">{dups} duplicate-phone lead group(s) detected</Link>}
      </div>
      <div className="flex gap-1 border-b border-border overflow-x-auto">{TABS.map(([k, l, I]) => <button key={k} type="button" onClick={() => setTab(k)} className={`px-3 py-2 text-sm border-b-2 -mb-px whitespace-nowrap inline-flex items-center gap-1 ${tab === k ? "border-brand text-brand" : "border-transparent text-muted-foreground"}`} data-testid={`ai-tab-${k}`}><I size={13} />{l}</button>)}</div>

      {tab === "agents" && (
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3" data-testid="ai-agents-grid">
          {s.agents_meta.map((a) => (
            <div key={a.key} className={`rounded-xl border p-4 ${a.enabled ? "border-border bg-card" : "border-dashed border-border bg-muted/30"}`} data-testid={`ai-agent-${a.key}`}>
              <div className="flex items-start justify-between gap-2">
                <div><div className="font-medium">{a.name}</div><div className="text-xs text-muted-foreground mt-0.5">{a.description}</div>{a.stage && <div className="text-[11px] text-amber-700 mt-1">{a.stage}</div>}</div>
                <Switch checked={a.enabled} disabled={!isSuper || !!a.stage} onCheckedChange={(v) => save({ agents: { [a.key]: v } }, `${a.name} ${v ? "enabled" : "disabled"}`)} data-testid={`ai-agent-toggle-${a.key}`} />
              </div>
              <div className="flex items-center justify-between mt-3">
                <span className={`text-[10px] uppercase tracking-widest px-2 py-0.5 rounded ${a.enabled ? "bg-emerald-100 text-emerald-800" : "bg-muted text-muted-foreground"}`} data-testid={`ai-agent-status-${a.key}`}>{a.enabled ? "Enabled" : "Disabled"}</span>
                {LINK[a.key] && <Link to={LINK[a.key]} className="text-xs text-brand hover:underline">Open module →</Link>}
              </div>
            </div>
          ))}
        </div>
      )}

      {tab === "insights" && <Insights />}

      {tab === "settings" && (
        <div className="grid gap-4 md:grid-cols-2" data-testid="ai-settings">
          <div className="rounded-xl border border-border bg-card p-4 space-y-3">
            <div className="font-display text-lg">Model & limits</div>
            <label className="text-xs block">OpenAI model<select value={s.model} onChange={(e) => save({ model: e.target.value }, "Model updated")} className="mt-1 h-9 w-full rounded-md border border-border bg-background px-2 text-sm" data-testid="ai-model">{s.models.map((m) => <option key={m} value={m}>{m}</option>)}</select></label>
            <label className="text-xs block">Monthly spending limit (USD)<Input type="number" min={1} defaultValue={s.monthly_spend_limit_usd} onBlur={(e) => saveIf("monthly_spend_limit_usd", Number(e.target.value), s.monthly_spend_limit_usd)} data-testid="ai-spend-limit" /></label>
            <label className="text-xs block">Daily request limit<Input type="number" min={1} defaultValue={s.daily_request_limit} onBlur={(e) => saveIf("daily_request_limit", Number(e.target.value), s.daily_request_limit)} data-testid="ai-daily-limit" /></label>
            <label className="text-xs block">Data retention (days) for AI/voice logs<Input type="number" min={7} defaultValue={s.retention_days} onBlur={(e) => saveIf("retention_days", Number(e.target.value), s.retention_days)} data-testid="ai-retention" /></label>
            {isSuper && <Button size="sm" variant="outline" onClick={() => api.post("/ai/retention/run").then((r) => toast.success(`Purged: ${JSON.stringify(r.data.deleted)}`)).catch((e) => toast.error(formatApiError(e.response?.data?.detail)))} data-testid="ai-retention-run">Run retention clean-up now</Button>}
          </div>
          <div className="rounded-xl border border-border bg-card p-4 space-y-3">
            <div className="font-display text-lg">Automation rules</div>
            <label className="flex items-center justify-between text-sm">Automatic AI lead summary & priority on every lead update<Switch checked={!!s.lead_ai_auto} onCheckedChange={(v) => save({ lead_ai_auto: v })} data-testid="ai-lead-auto" /></label>
            <div className="text-sm">Unattended-lead threshold & auto-reassignment: configured in <Link to="/admin/settings" className="text-brand underline">System Settings → Lead auto-transfer</Link>.</div>
            <label className="text-xs block">Escalation rules<Textarea rows={3} defaultValue={s.escalation_rules} onBlur={(e) => saveIf("escalation_rules", e.target.value, s.escalation_rules)} data-testid="ai-escalation" /></label>
            <div className="grid grid-cols-3 gap-2 text-xs">
              <label>Daily MIS time<Input type="time" defaultValue={s.report_schedule?.daily_mis} onBlur={(e) => save({ report_schedule: { ...s.report_schedule, daily_mis: e.target.value } })} data-testid="ai-sched-daily" /></label>
              <label>Weekly day<select defaultValue={s.report_schedule?.weekly_day} onChange={(e) => save({ report_schedule: { ...s.report_schedule, weekly_day: e.target.value } })} className="mt-1 h-9 w-full rounded-md border border-border bg-background px-1 text-sm">{["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"].map((d) => <option key={d}>{d}</option>)}</select></label>
              <label>Monthly day<Input type="number" min={1} max={28} defaultValue={s.report_schedule?.monthly_day} onBlur={(e) => save({ report_schedule: { ...s.report_schedule, monthly_day: Number(e.target.value) } })} /></label>
            </div>
            <p className="text-[11px] text-muted-foreground">Report schedules are applied by the Automation Engine (Stage 2, n8n). Until then, generate reports on demand from AI Insights.</p>
          </div>
        </div>
      )}

      {tab === "activity" && (
        <div className="rounded-xl border border-border bg-card divide-y divide-border text-sm" data-testid="ai-activity">
          {activity.length === 0 && <div className="py-8 text-center text-muted-foreground">No AI activity yet.</div>}
          {activity.map((a) => <div key={a.id} className="flex items-center justify-between gap-3 px-3 py-2" data-testid={`ai-activity-row-${a.id}`}><div><span className="font-medium">{a.agent}</span> <span className="text-muted-foreground">· {a.user_name} · {a.model}</span>{a.meta?.tools?.length ? <span className="text-xs text-muted-foreground"> · {a.meta.tools.join(", ")}</span> : null}{!a.ok && <div className="text-xs text-red-600">{a.error}</div>}</div><div className="text-right text-xs text-muted-foreground shrink-0">{a.ok ? <CheckCircle2 size={12} className="inline text-emerald-600" /> : <AlertTriangle size={12} className="inline text-red-600" />} ~{a.tokens_est} tok · ${a.cost_usd?.toFixed(4)}<div>{fmt(a.at)}</div></div></div>)}
        </div>
      )}

      {tab === "health" && health && (
        <div className="grid gap-4 md:grid-cols-2" data-testid="ai-health">
          <div className="rounded-xl border border-border bg-card divide-y divide-border">{health.integrations.map((i) => <div key={i.key} className="flex items-center justify-between px-4 py-3 text-sm" data-testid={`ai-int-${i.key}`}><div><div className="font-medium">{i.name}</div><div className="text-xs text-muted-foreground">{i.note || (i.last_ok_at ? `last OK ${fmt(i.last_ok_at)}` : "")}</div></div><span className={`text-[10px] uppercase tracking-widest px-2 py-0.5 rounded ${i.status === "ok" ? "bg-emerald-100 text-emerald-800" : i.configured ? "bg-sky-100 text-sky-800" : "bg-muted text-muted-foreground"}`}>{i.status === "ok" ? "OK" : i.configured ? "Configured" : "Not configured"}</span></div>)}</div>
          <div className="rounded-xl border border-border bg-card p-4"><div className="font-display text-lg mb-2 inline-flex items-center gap-1"><Clock size={14} />Recent errors</div>{health.errors.length === 0 ? <div className="text-sm text-muted-foreground">No AI errors logged.</div> : health.errors.map((e) => <div key={e.id} className="text-xs border-b border-border py-1.5"><span className="font-medium">{e.agent}</span> · {e.user_name} · {fmt(e.at)}<div className="text-red-600">{e.error}</div></div>)}
            <div className="mt-3 text-xs text-muted-foreground">Auto-transfer: {health.auto_transfer.enabled ? `ON · ${health.auto_transfer.minutes} min` : "OFF"} · today {health.usage.requests_today} req, {health.usage.errors_today} errors</div>
            <Button size="sm" variant="outline" className="mt-3" onClick={() => { navigator.clipboard?.writeText(JSON.stringify(health, null, 2)); toast.success("Copied"); }} data-testid="ai-health-copy"><Copy size={13} className="mr-1" />Copy diagnostics</Button></div>
        </div>
      )}
    </div>
  );
}
