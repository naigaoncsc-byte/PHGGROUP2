import { useState } from "react";
import { api } from "@/lib/api";
import { toast } from "sonner";
import { MailPlus, Send, Loader2 } from "lucide-react";

export function AddEmailPrompt({ lead, onDone }) {
  const [open, setOpen] = useState(false);
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      const { data } = await api.post(`/leads/${lead.id}/add-email`, { email });
      data.receipt_email_status === "sent" ? toast.success(`Email saved · receipt sent to ${data.email}`) : toast.error(data.receipt_email_status || "Email saved, receipt could not be sent");
      setOpen(false); onDone?.(data);
    } catch (err) { toast.error(err.response?.data?.detail?.[0]?.msg || err.response?.data?.detail || "Could not save email"); } finally { setBusy(false); }
  };
  if (!open) {
    return <button type="button" onClick={() => setOpen(true)} className="inline-flex items-center gap-1 rounded-full border border-dashed border-amber-300 bg-amber-50 text-amber-800 px-2.5 py-0.5 text-[11px] hover:bg-amber-100" data-testid="add-email-open"><MailPlus size={12} />No email · add &amp; send receipt</button>;
  }
  return (
    <form onSubmit={submit} className="inline-flex items-center gap-1.5" data-testid="add-email-form">
      <input type="email" required autoFocus value={email} onChange={(e) => setEmail(e.target.value)} placeholder="customer@email.com" className="h-7 w-48 rounded-md border border-input bg-background px-2 text-xs" data-testid="add-email-input" />
      <button type="submit" disabled={busy || !email} className="inline-flex h-7 items-center gap-1 rounded-md bg-brand px-2.5 text-[11px] text-white disabled:opacity-50" data-testid="add-email-send">{busy ? <Loader2 size={12} className="animate-spin" /> : <Send size={12} />}Save &amp; send receipt</button>
      <button type="button" onClick={() => setOpen(false)} className="text-[11px] text-muted-foreground hover:underline" data-testid="add-email-cancel">Cancel</button>
    </form>
  );
}
