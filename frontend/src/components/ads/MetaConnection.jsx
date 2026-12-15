import { useEffect, useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { CheckCircle2, XCircle, RefreshCw, ShieldAlert, Link2 } from "lucide-react";
import { fmtIst } from "./adsShared";

const Flag = ({ ok, label, id }) => <span className={`inline-flex items-center gap-1 text-xs ${ok ? "text-emerald-700" : "text-red-700"}`} data-testid={id || `ads-flag-${label.split(" ")[0].toLowerCase()}`} data-ok={ok ? "1" : "0"}>{ok ? <CheckCircle2 size={13} /> : <XCircle size={13} />}{label}</span>;

export function MetaConnection({ conn, reload, isSuper }) {
  const [form, setForm] = useState({ page_id: "", ig_user_id: "", ad_account_id: "" });
  const [guide, setGuide] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (conn) setForm({ page_id: conn.page_id || "", ig_user_id: conn.ig_user_id || "", ad_account_id: conn.ad_account_id || "" }); }, [conn]);
  if (!conn) return null;
  const can = conn.my_permissions?.manage_connection;
  const save = async (patch, msg = "Saved") => { setBusy(true); try { await api.put("/ads/connection", patch); toast.success(msg); reload(); } catch (e) { toast.error(formatApiError(e.response?.data?.detail)); } finally { setBusy(false); } };
  const check = async () => { setBusy(true); try { await api.post("/ads/connection/check"); toast.success("Connection check completed"); reload(); } catch (e) { toast.error(formatApiError(e.response?.data?.detail)); reload(); } finally { setBusy(false); } };
  const t = conn.token_status || {};
  return (
    <div className="grid gap-4 lg:grid-cols-2" data-testid="ads-connection">
      <div className="rounded-xl border border-border bg-card p-4 space-y-3">
        <div className="flex items-center justify-between"><div className="font-display text-lg inline-flex items-center gap-2"><Link2 size={16} />Meta account connection</div><span className={`text-[10px] uppercase tracking-widest px-2 py-0.5 rounded ${conn.live ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-800"}`} data-testid="ads-mode-badge">{conn.live ? "LIVE" : "TEST MODE — publishing disabled"}</span></div>
        <div className="grid grid-cols-2 gap-x-4 gap-y-1 text-sm">
          <Flag ok={conn.config.app_id} label="META_APP_ID" id="ads-key-app-id" /><Flag ok={conn.config.app_secret} label="META_APP_SECRET" id="ads-key-app-secret" /><Flag ok={conn.config.system_user_token} label="META_SYSTEM_USER_TOKEN" id="ads-key-token" /><Flag ok={conn.config.verify_token} label="META_VERIFY_TOKEN" id="ads-key-verify" />
        </div>
        <p className="text-xs text-muted-foreground">Keys are stored only on the server (Secrets). Graph API {conn.config.api_version}. Webhook: <code>{conn.webhook_url}</code></p>
        <div className="grid sm:grid-cols-3 gap-2">
          {[["page_id", "Facebook Page ID"], ["ig_user_id", "Instagram account ID"], ["ad_account_id", "Ad Account ID (digits)"]].map(([k, l]) => <label key={k} className="text-xs">{l}<Input value={form[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value.replace(/^act_/, "") })} disabled={!can} data-testid={`ads-conn-${k}`} /></label>)}
        </div>
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="outline" disabled={!can || busy} onClick={() => save(form, "Account IDs saved")} data-testid="ads-conn-save">Save IDs</Button>
          <Button size="sm" disabled={!can || busy || !conn.config.system_user_token} onClick={check} data-testid="ads-conn-check"><RefreshCw size={13} className="mr-1" />Run connection check</Button>
          <Button size="sm" variant="ghost" onClick={() => api.get("/ads/setup-guide").then((r) => setGuide(r.data)).catch((e) => toast.error(formatApiError(e.response?.data?.detail)))} data-testid="ads-setup-guide-btn">Setup guide</Button>
        </div>
        <div className="text-xs space-y-1 border-t border-border pt-2">
          <div>Token: {t.verified ? (t.is_valid ? (t.expired ? <span className="text-red-700">expired</span> : <span className="text-emerald-700">valid{t.never_expires ? " · never expires" : ` · expires ${fmtIst(new Date(t.expires_at * 1000).toISOString())}`}</span>) : <span className="text-red-700">invalid</span>) : "not verified yet"} {t.checked_at && <span className="text-muted-foreground">· checked {fmtIst(t.checked_at)}</span>}</div>
          {conn.page_name && <div>Page: <b>{conn.page_name}</b> · Instagram: <b>{conn.ig_username || conn.ig_user_id || "—"}</b> · Ad account: <b>{conn.ad_account_name || conn.ad_account_id || "—"}</b> ({conn.currency})</div>}
          {conn.last_error && <div className="text-red-700" data-testid="ads-conn-error">{conn.last_error}</div>}
        </div>
        {isSuper && <div className="border-t border-border pt-3 space-y-2">
          <label className="flex items-center justify-between text-sm">Test mode (no publishing, dry-run only)<Switch checked={!!conn.test_mode} onCheckedChange={(v) => save({ test_mode: v }, v ? "Test mode on" : "Test mode off")} data-testid="ads-test-mode" /></label>
          <label className="flex items-center justify-between text-sm">Live publishing enabled<Switch checked={!!conn.live_publishing_enabled} disabled={conn.test_mode} onCheckedChange={(v) => save({ live_publishing_enabled: v }, v ? "Live publishing enabled" : "Live publishing disabled")} data-testid="ads-live-toggle" /></label>
          <p className="text-[11px] text-muted-foreground inline-flex gap-1"><ShieldAlert size={12} />Live publishing requires a successful connection check with all permissions granted. Keep it off until acceptance tests pass.</p>
        </div>}
      </div>
      <div className="space-y-4">
        <div className="rounded-xl border border-border bg-card p-4">
          <div className="font-display text-lg mb-2">Permissions & capabilities</div>
          <div className="grid sm:grid-cols-2 gap-x-4 gap-y-1 mb-3" data-testid="ads-scopes">{conn.permissions.map((p) => <Flag key={p.scope} ok={p.granted} label={`${p.scope} — ${p.label}`} />)}</div>
          <div className="divide-y divide-border text-sm" data-testid="ads-capabilities">{conn.capabilities.map((c) => <div key={c.key} className="flex items-start justify-between gap-2 py-1.5"><span>{c.name}</span><span className={`text-xs text-right ${c.supported ? "text-emerald-700" : "text-red-700"}`}>{c.supported ? "Available" : `Not available — ${c.reason}`}</span></div>)}</div>
        </div>
        <div className="rounded-xl border border-border bg-card p-4">
          <div className="font-display text-lg mb-1">Meta review requirements</div>
          <ul className="text-xs text-muted-foreground list-disc pl-4 space-y-0.5">{conn.review_requirements.map((r) => <li key={r}>{r}</li>)}</ul>
        </div>
        {can && <div className="rounded-xl border border-border bg-card p-4 space-y-2">
          <div className="font-display text-lg">Lead handling rules</div>
          <label className="flex items-center justify-between text-sm">Auto-contact ad leads (WhatsApp/Calling agents)<Switch checked={!!conn.lead_rules?.auto_contact} onCheckedChange={(v) => save({ lead_rules: { auto_contact: v } })} data-testid="ads-auto-contact" /></label>
          <label className="flex items-center justify-between text-sm">Require form consent before auto-contact<Switch checked={conn.lead_rules?.require_consent_for_auto_contact !== false} onCheckedChange={(v) => save({ lead_rules: { require_consent_for_auto_contact: v } })} data-testid="ads-consent-rule" /></label>
          <p className="text-[11px] text-muted-foreground">Leads without consent are never contacted automatically. Assignment follows the campaign's assignee or the existing CRM unassigned rules (Admin only).</p>
        </div>}
        {guide && <div className="rounded-xl border border-brand/30 bg-brand/5 p-4 text-xs space-y-1" data-testid="ads-setup-guide">{guide.steps.map((s) => <p key={s}>{s}</p>)}</div>}
      </div>
    </div>
  );
}
