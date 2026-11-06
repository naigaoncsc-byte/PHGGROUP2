import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Megaphone } from "lucide-react";

/**
 * Shows the currently-active admin notice once per login session.
 * Uses sessionStorage keyed by notice id so it re-appears next login,
 * but not on every route change within the same session.
 */
export default function NoticePopup() {
  const [notice, setNotice] = useState(null);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    let cancelled = false;
    const done = () => { window.__noticeDone = true; window.dispatchEvent(new CustomEvent("notice-popup-done")); };
    api.get("/notices/active")
      .then((r) => {
        if (cancelled) return;
        const n = r.data;
        if (!n) return done();
        const seen = sessionStorage.getItem(`notice_seen_${n.id}`);
        if (seen) return done();
        setNotice(n);
        setOpen(true);
      })
      .catch(() => done());
    return () => { cancelled = true; };
  }, []);

  const dismiss = () => {
    if (notice) sessionStorage.setItem(`notice_seen_${notice.id}`, "1");
    setOpen(false);
    window.__noticeDone = true;
    window.dispatchEvent(new CustomEvent("notice-popup-done"));
  };

  if (!notice) return null;

  return (
    <Dialog open={open} onOpenChange={(v) => { if (!v) dismiss(); }}>
      <DialogContent data-testid="notice-popup" className="max-w-lg">
        <DialogHeader>
          <div className="flex items-center gap-3">
            <div className="w-11 h-11 rounded-lg bg-gold text-brand-900 grid place-items-center shrink-0">
              <Megaphone size={20} />
            </div>
            <div>
              <div className="text-[10px] uppercase tracking-[0.28em] text-gold-dark">Important notice</div>
              <DialogTitle className="font-display text-2xl leading-tight" data-testid="notice-title">{notice.title}</DialogTitle>
            </div>
          </div>
        </DialogHeader>
        <div className="text-sm whitespace-pre-wrap leading-relaxed py-2" data-testid="notice-body">{notice.body}</div>
        <div className="text-[10px] text-muted-foreground">
          Posted by {notice.created_by_name || "Admin"}
          {notice.created_at && ` · ${new Date(notice.created_at).toLocaleDateString()}`}
        </div>
        <DialogFooter>
          <Button onClick={dismiss} className="bg-brand text-white hover:bg-brand-600" data-testid="notice-dismiss">Got it</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
