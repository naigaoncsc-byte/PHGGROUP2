import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api, formatApiError } from "@/lib/api";
import { toast } from "sonner";
import { Megaphone, Link2, BarChart3, Users, ScrollText, LayoutGrid, ShieldAlert } from "lucide-react";
import { MetaConnection } from "@/components/ads/MetaConnection";
import { AdsList } from "@/components/ads/AdsList";
import { AdDetail } from "@/components/ads/AdDetail";
import { AdsPerformance, AdsLeads, AdsAudit } from "@/components/ads/AdsReports";
import { useAuth } from "@/context/AuthContext";

const TABS = [["ads", "Advertisements", LayoutGrid], ["performance", "Performance", BarChart3], ["leads", "Ad leads", Users], ["connection", "Meta connection", Link2], ["audit", "Audit trail", ScrollText]];

export default function MetaAds() {
  const { user } = useAuth();
  const [sp, setSp] = useSearchParams();
  const [perms, setPerms] = useState(null);
  const [info, setInfo] = useState(null);
  const [conn, setConn] = useState(null);
  const [forbidden, setForbidden] = useState(false);
  const tab = sp.get("tab") || "ads";
  const adId = sp.get("ad");
  const go = (patch) => { const n = new URLSearchParams(sp); Object.entries(patch).forEach(([k, v]) => (v ? n.set(k, v) : n.delete(k))); setSp(n); };
  const loadConn = () => api.get("/ads/connection").then((r) => setConn(r.data)).catch(() => setConn(null));
  useEffect(() => {
    api.get("/ads/me-permissions").then((r) => { const p = r.data.permissions; if (!Object.values(p).some(Boolean)) setForbidden(true); setPerms(p); }).catch(() => setForbidden(true));
    api.get("/ads/meta-info").then((r) => setInfo(r.data)).catch((e) => toast.error(formatApiError(e.response?.data?.detail)));
    loadConn();
  }, []);
  if (forbidden) return <div className="rounded-xl border border-border bg-card p-10 text-center max-w-lg mx-auto" data-testid="ads-forbidden"><ShieldAlert className="mx-auto text-destructive mb-3" size={28} /><div className="font-display text-2xl">No advertising access</div><p className="text-muted-foreground mt-2">Ask an administrator for Instagram & Facebook advertising permissions in Role & Permission Management.</p></div>;
  if (!perms || !info) return <div className="text-sm text-muted-foreground">Loading…</div>;
  const visible = TABS.filter(([k]) => k === "ads" || (k === "performance" && perms.view_performance) || (k === "leads" && (perms.view_performance || perms.draft || perms.review)) || (k === "connection") || (k === "audit" && (perms.review || perms.manage_connection || perms.view_performance)));
  return (
    <div className="space-y-5" data-testid="meta-ads-page">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div><div className="text-[10px] uppercase tracking-[0.28em] text-brand inline-flex items-center gap-1"><Megaphone size={11} />Module 16 · AI Advertising Agent</div><h1 className="font-display text-4xl leading-tight">Instagram & Facebook Ads</h1>
          <p className="text-sm text-muted-foreground">AI copy in English · Hindi · Marathi from verified CRM properties, housing-compliant campaigns, review-bound approvals and lead-form leads straight into the CRM.</p></div>
        {conn && <span className={`text-[10px] uppercase tracking-widest px-2.5 py-1 rounded-full ${conn.live ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-800"}`} data-testid="ads-header-mode">{conn.live ? "Live publishing ON" : "Test mode · publishing disabled"}</span>}
      </div>
      <div className="flex gap-1 border-b border-border overflow-x-auto">{visible.map(([k, l, I]) => <button key={k} type="button" onClick={() => go({ tab: k, ad: null })} className={`px-3 py-2 text-sm border-b-2 -mb-px whitespace-nowrap inline-flex items-center gap-1 ${tab === k && !adId ? "border-brand text-brand" : "border-transparent text-muted-foreground"}`} data-testid={`ads-tab-${k}`}><I size={13} />{l}</button>)}</div>
      {adId ? <AdDetail id={adId} perms={perms} info={info} conn={conn} onBack={() => go({ ad: null })} onDeleted={() => go({ ad: null, tab: "ads" })} />
        : tab === "ads" ? <AdsList perms={perms} statuses={info.statuses} onOpen={(id) => go({ ad: id })} />
          : tab === "performance" ? <AdsPerformance onOpen={(id) => go({ ad: id, tab: "ads" })} />
            : tab === "leads" ? <AdsLeads />
              : tab === "connection" ? <MetaConnection conn={conn} reload={loadConn} isSuper={user?.role === "super_admin"} />
                : <AdsAudit />}
    </div>
  );
}
