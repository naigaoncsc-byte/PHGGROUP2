import { useEffect, useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { ArrowLeft, Trash2 } from "lucide-react";
import { confirmDelete, canDelete } from "@/lib/confirmDelete";
import { useAuth } from "@/context/AuthContext";
import { AdCopyEditor } from "./AdCopyEditor";
import { AdAssets } from "./AdAssets";
import { AdCampaignBuilder } from "./AdCampaignBuilder";
import { AdReviewPanel } from "./AdReviewPanel";
import { StatusPill, fmtIst } from "./adsShared";

const TABS = [["copy", "Copy & scripts"], ["assets", "Creative assets"], ["campaign", "Campaign builder"], ["review", "Review & publish"], ["history", "History"]];

export function AdDetail({ id, perms, info, conn, onBack, onDeleted }) {
  const { user } = useAuth();
  const [ad, setAd] = useState(null);
  const [tab, setTab] = useState("copy");
  useEffect(() => { api.get(`/ads/drafts/${id}`).then((r) => setAd(r.data)).catch((e) => toast.error(formatApiError(e.response?.data?.detail))); }, [id]);
  if (!ad) return <div className="text-sm text-muted-foreground">Loading…</div>;
  const editable = perms.draft && !["submitted", "in_review", "active", "completed"].includes(ad.status);
  const del = async () => { if (!(await confirmDelete("Meta Ads", `Delete advertisement "${ad.name}"?`))) return; try { await api.delete(`/ads/drafts/${ad.id}`); toast.success("Deleted"); onDeleted(); } catch (e) { toast.error(formatApiError(e.response?.data?.detail)); } };
  return (
    <div className="space-y-4" data-testid="ad-detail">
      <div className="flex flex-wrap items-start gap-3">
        <Button variant="ghost" size="sm" onClick={onBack} data-testid="ad-back"><ArrowLeft size={14} className="mr-1" />All advertisements</Button>
        <div className="min-w-0 flex-1"><div className="flex flex-wrap items-center gap-2"><h2 className="font-display text-2xl leading-tight truncate" data-testid="ad-name">{ad.name}</h2><StatusPill status={ad.status} /><span className="text-xs text-muted-foreground">{ad.kind === "paid_campaign" ? "Paid campaign" : "Organic post"} · v{ad.version}</span></div>
          <div className="text-xs text-muted-foreground">{ad.property_snapshot?.title} · {ad.property_snapshot?.location || ad.property_snapshot?.city} · created by {ad.created_by_name} {fmtIst(ad.created_at)}</div></div>
        {canDelete(user) && <Button variant="outline" size="sm" onClick={del} data-testid="ad-delete"><Trash2 size={14} /></Button>}
      </div>
      <div className="flex gap-1 border-b border-border overflow-x-auto">{TABS.map(([k, l]) => <button key={k} type="button" onClick={() => setTab(k)} className={`px-3 py-2 text-sm border-b-2 -mb-px whitespace-nowrap ${tab === k ? "border-brand text-brand" : "border-transparent text-muted-foreground"}`} data-testid={`ad-tab-${k}`}>{l}</button>)}</div>
      {tab === "copy" && <AdCopyEditor ad={ad} onChange={setAd} canEdit={editable} ctas={info.ctas} />}
      {tab === "assets" && <AdAssets ad={ad} onChange={setAd} canEdit={editable} imageProvider={conn?.image_provider !== false} />}
      {tab === "campaign" && <AdCampaignBuilder ad={ad} info={info} onChange={setAd} canEdit={editable} canBudget={perms.change_budget} />}
      {tab === "review" && <AdReviewPanel ad={ad} perms={perms} onChange={setAd} conn={conn} />}
      {tab === "history" && <div className="rounded-xl border border-border bg-card divide-y divide-border text-sm" data-testid="ad-history">{[...(ad.history || [])].reverse().map((h, i) => <div key={i} className="px-3 py-2 flex justify-between gap-3"><div><b>{h.action.replace(/_/g, " ")}</b> <span className="text-muted-foreground">· {h.by}</span>{h.details && <div className="text-xs text-muted-foreground">{h.details}</div>}</div><div className="text-xs text-muted-foreground shrink-0">{fmtIst(h.at)}</div></div>)}</div>}
    </div>
  );
}
