import { useEffect, useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { ShieldCheck, Send, ThumbsDown, Rocket, Pause, Play, RefreshCw, AlertTriangle } from "lucide-react";
import { fmtIst, money, idem, StatusPill } from "./adsShared";

export function AdReviewPanel({ ad, perms, onChange, conn }) {
  const [packet, setPacket] = useState(null);
  const [comment, setComment] = useState("");
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [busy, setBusy] = useState("");
  const [lastResult, setLastResult] = useState(null);
  useEffect(() => { api.get(`/ads/drafts/${ad.id}/review-packet`).then((r) => setPacket(r.data)).catch(() => setPacket(null)); }, [ad.id, ad.version, ad.status]);
  const act = async (label, fn, ok) => { setBusy(label); try { const { data } = await fn(); onChange(data); if (data.result) setLastResult(data.result); if (ok) toast.success(ok); } catch (e) { const d = e.response?.data?.detail; toast.error(typeof d === "object" && d?.issues ? `${d.message}: ${d.issues.join(" ")}` : formatApiError(d)); } finally { setBusy(""); } };
  const isPaid = ad.kind === "paid_campaign";
  const canPublish = isPaid ? perms.activate_campaign : perms.publish_post;
  const pub = () => { setConfirmOpen(false); act("publish", () => api.post(`/ads/drafts/${ad.id}/publish`, { confirm: true, idempotency_key: idem() }), conn?.live ? "Sent to Meta" : "Dry run completed — nothing was sent (test mode)"); };
  const state = (action) => act(action, () => api.post(`/ads/drafts/${ad.id}/state`, { action, idempotency_key: idem() }), `Campaign ${action}d`);
  if (!packet) return <div className="text-sm text-muted-foreground">Loading review packet…</div>;
  const cp = packet.copy || {};
  return (
    <div className="space-y-4" data-testid="ad-review-panel">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <StatusPill status={ad.status} /><span>Version <b>v{ad.version}</b></span>
        {ad.approval ? <span className={ad.approval_valid ? "text-emerald-700" : "text-red-700"} data-testid="ad-approval-state">{ad.approval_valid ? `Approved v${ad.approval.version} by ${ad.approval.by_name} · ${fmtIst(ad.approval.at)}` : `Approval for v${ad.approval.version} is no longer valid — re-approval required`}</span> : <span className="text-muted-foreground" data-testid="ad-approval-state">Not approved</span>}
        <span className={`ml-auto text-[10px] uppercase tracking-widest px-2 py-0.5 rounded ${conn?.live ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-800"}`}>{packet.mode}</span>
      </div>
      {ad.compliance_warnings?.length > 0 && <div className="rounded-md border border-amber-200 bg-amber-50 p-2 text-xs text-amber-800" data-testid="ad-compliance-warnings"><AlertTriangle size={12} className="inline mr-1" />{ad.compliance_warnings.join(" ")}</div>}
      {ad.review_feedback && ad.status === "draft" && <div className="rounded-md border border-red-200 bg-red-50 p-2 text-xs text-red-800" data-testid="ad-review-feedback">Reviewer feedback: {ad.review_feedback}</div>}
      {ad.meta?.review_feedback && <div className="rounded-md border border-red-200 bg-red-50 p-2 text-xs text-red-800">Meta review feedback: {JSON.stringify(ad.meta.review_feedback)}</div>}
      {ad.last_error && ad.status === "failed" && <div className="rounded-md border border-red-200 bg-red-50 p-2 text-xs text-red-800" data-testid="ad-last-error">Publishing failed: {ad.last_error}</div>}

      <div className="grid gap-3 md:grid-cols-2 text-sm" data-testid="ad-review-packet">
        <div className="rounded-lg border border-border p-3 md:col-span-2"><Lbl>Exact creative & copy ({packet.language})</Lbl>
          <div className="font-medium">{cp.headline || <i className="text-muted-foreground">no headline</i>}</div><p className="whitespace-pre-wrap">{cp.primary_text}</p><p className="text-muted-foreground">{cp.description} · CTA {cp.cta}</p>
          <div className="flex gap-2 mt-2 flex-wrap">{packet.assets.map((a) => <div key={a.id} className="w-28">{a.type === "video" ? <div className="h-20 bg-black rounded text-white grid place-items-center text-xs">video</div> : <img src={a.url} alt={a.label} className="h-20 w-28 object-cover rounded" />}<div className={`text-[10px] ${a.is_ai_generated ? "text-amber-700" : "text-muted-foreground"}`}>{a.is_ai_generated ? "AI illustrative" : a.is_actual_property_photo ? "Actual photo" : a.type}</div></div>)}{packet.assets.length === 0 && <span className="text-red-700 text-xs">No asset selected</span>}</div>
        </div>
        <div className="rounded-lg border border-border p-3"><Lbl>Property (verified CRM record)</Lbl><div>{packet.property?.title} · {packet.property?.configuration} · {packet.property?.location || packet.property?.city}</div><div>Price {money(packet.property?.price, "INR")} · {packet.property?.availability} · RERA {packet.property?.rera_number || "not provided"}</div></div>
        <div className="rounded-lg border border-border p-3"><Lbl>Page · Instagram · Ad account</Lbl><div>Page: {packet.identity.page_name || packet.identity.page_id || <Missing />}</div><div>Instagram: {packet.identity.instagram || <Missing />}</div><div>Ad account: {packet.identity.ad_account_name || packet.identity.ad_account_id || <Missing />} ({packet.identity.currency})</div></div>
        {isPaid && <>
          <div className="rounded-lg border border-border p-3"><Lbl>Audience & placements</Lbl><div>India · {packet.audience?.cities?.join(", ") || "all cities"} · age 18–65+ · all genders · HOUSING category</div><div>{(packet.placements || []).join(", ")}</div><div>Objective {packet.objective}</div></div>
          <div className="rounded-lg border border-border p-3"><Lbl>Destination</Lbl><div>{packet.destination?.type} {packet.destination?.form_id || packet.destination?.whatsapp_number || packet.destination?.url}</div>{packet.destination?.lead_form_questions?.length > 0 && <div className="text-xs text-muted-foreground">{packet.destination.lead_form_questions.length} form questions</div>}</div>
          <div className="rounded-lg border border-border p-3 md:col-span-2" data-testid="ad-review-budget"><Lbl>Budget, duration & spending implications</Lbl>
            <div>{packet.budget?.type} budget <b>{money(packet.budget?.amount, packet.budget?.currency)}</b>{packet.pending_budget && <span className="text-amber-700"> → pending {money(packet.pending_budget.amount, packet.pending_budget.currency)} ({packet.pending_budget.type})</span>}</div>
            <div>{packet.schedule?.start || "start immediately"} → {packet.schedule?.end || "no end date"} (Asia/Kolkata){packet.duration_days ? ` · ${packet.duration_days} days` : ""}</div>
            <div>Estimated maximum spend: <b>{packet.estimated_max_spend != null ? money(packet.estimated_max_spend, packet.budget?.currency) : "open-ended (daily budget with no end date)"}</b></div>
            <div className="text-xs text-muted-foreground">{packet.spending_note}</div></div>
        </>}
      </div>

      <Textarea rows={2} placeholder="Review comment (optional)" value={comment} onChange={(e) => setComment(e.target.value)} data-testid="ad-review-comment" />
      <div className="flex flex-wrap gap-2">
        {perms.draft && ["draft", "rejected", "paused"].includes(ad.status) && <Button size="sm" variant="outline" disabled={!!busy} onClick={() => act("submit", () => api.post(`/ads/drafts/${ad.id}/submit-review`, { comment }), "Submitted for internal review")} data-testid="ad-submit-review"><Send size={13} className="mr-1" />Submit for internal review</Button>}
        {perms.review && (ad.status === "internal_review" || ad.pending_budget) && <Button size="sm" disabled={!!busy} onClick={() => act("approve", () => api.post(`/ads/drafts/${ad.id}/approve`, { comment }), `Approved v${ad.version}`)} data-testid="ad-approve"><ShieldCheck size={13} className="mr-1" />Approve v{ad.version}</Button>}
        {perms.review && ["internal_review", "approved"].includes(ad.status) && <Button size="sm" variant="outline" disabled={!!busy} onClick={() => act("reject", () => api.post(`/ads/drafts/${ad.id}/reject`, { comment }), "Sent back to draft")} data-testid="ad-reject"><ThumbsDown size={13} className="mr-1" />Reject</Button>}
        {canPublish && (ad.status === "approved" || (ad.pending_budget && ad.approval_valid)) && <Button size="sm" className="bg-brand text-white" disabled={!!busy || !ad.approval_valid} onClick={() => setConfirmOpen(true)} data-testid="ad-publish"><Rocket size={13} className="mr-1" />{!conn?.live ? "Run dry run (test mode)" : ad.pending_budget && ad.meta?.campaign_id ? "Apply approved budget" : isPaid ? "Submit to Meta & activate" : "Publish post"}</Button>}
        {perms.activate_campaign && isPaid && ad.meta?.campaign_id && ad.status === "active" && <Button size="sm" variant="outline" disabled={!!busy} onClick={() => state("pause")} data-testid="ad-pause"><Pause size={13} className="mr-1" />Pause</Button>}
        {perms.activate_campaign && isPaid && ad.meta?.campaign_id && ad.status === "paused" && <Button size="sm" variant="outline" disabled={!!busy || !ad.approval_valid} onClick={() => state("resume")} data-testid="ad-resume"><Play size={13} className="mr-1" />Resume</Button>}
        {(perms.view_performance || perms.activate_campaign) && (ad.meta?.campaign_id || ad.meta?.facebook_post_id) && <Button size="sm" variant="ghost" disabled={!!busy} onClick={() => act("sync", () => api.post(`/ads/drafts/${ad.id}/sync`), "Synced with Meta")} data-testid="ad-sync"><RefreshCw size={13} className="mr-1" />Sync Meta status</Button>}
      </div>
      {lastResult && <div className="rounded-lg border border-border bg-muted/30 p-3 text-xs" data-testid="ad-publish-result"><div className="font-medium mb-1">{lastResult.mode === "test" ? "Dry run — nothing was sent to Meta" : "Meta response"}</div><p>{lastResult.message}</p><pre className="whitespace-pre-wrap max-h-60 overflow-auto mt-1">{JSON.stringify(lastResult.would_send || lastResult, null, 1)}</pre></div>}
      {ad.last_dry_run && !lastResult && <div className="text-xs text-muted-foreground">Last dry run: v{ad.last_dry_run.version} by {ad.last_dry_run.by} · {fmtIst(ad.last_dry_run.at)}</div>}

      <Dialog open={confirmOpen} onOpenChange={setConfirmOpen}>
        <DialogContent data-testid="ad-publish-confirm">
          <DialogHeader><DialogTitle className="font-display text-2xl">{conn?.live ? "Confirm publishing to Meta" : "Confirm dry run (test mode)"}</DialogTitle>
            <DialogDescription>{isPaid ? `This will ${conn?.live ? "create and activate" : "simulate"} a paid HOUSING campaign on ad account ${packet.identity.ad_account_id || "—"} with a ${packet.budget?.type} budget of ${money(packet.pending_budget?.amount ?? packet.budget?.amount, packet.budget?.currency)}${packet.estimated_max_spend != null ? ` (max ≈ ${money(packet.estimated_max_spend, packet.budget?.currency)})` : ""}.` : `This will ${conn?.live ? "publish" : "simulate publishing"} an organic post on ${packet.identity.page_name || "the Facebook Page"}${packet.identity.instagram ? ` and Instagram @${packet.identity.instagram}` : ""}.`} Approved version v{ad.approval?.version}. {conn?.live ? "Real money / public content." : "No request is sent to Meta in test mode."}</DialogDescription></DialogHeader>
          <div className="flex justify-end gap-2"><Button variant="outline" onClick={() => setConfirmOpen(false)} data-testid="ad-publish-cancel">Cancel</Button><Button className="bg-brand text-white" onClick={pub} data-testid="ad-publish-confirm-btn">{conn?.live ? "Yes, publish" : "Run dry run"}</Button></div>
        </DialogContent>
      </Dialog>
    </div>
  );
}

const Lbl = ({ children }) => <div className="text-[10px] uppercase tracking-[0.2em] text-brand mb-1">{children}</div>;
const Missing = () => <span className="text-red-700 text-xs">not connected</span>;
