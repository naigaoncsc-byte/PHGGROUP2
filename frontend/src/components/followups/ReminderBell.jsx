import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Bell, Phone, AlertTriangle, CalendarClock, CalendarDays } from "lucide-react";
import { fmtD, fmtT } from "@/components/followups/fuMeta";

const BUCKET = {
  overdue: { label: "Overdue", cls: "text-red-600", icon: AlertTriangle },
  today: { label: "Due today", cls: "text-orange-600", icon: CalendarClock },
  tomorrow: { label: "Due tomorrow", cls: "text-brand", icon: CalendarDays },
};

export function ReminderBell({ user }) {
  const [data, setData] = useState({ items: [], count: 0 });
  const [open, setOpen] = useState(false);
  const location = useLocation();

  useEffect(() => {
    if (!user || user === false) return;
    api.get("/follow-ups/reminders").then((r) => setData(r.data)).catch(() => setData({ items: [], count: 0 }));
  }, [user, location.pathname]);

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button variant="ghost" size="icon" className="relative" data-testid="notifications-btn">
          <Bell size={18} />
          {data.count > 0 && <span className="absolute -top-0.5 -right-0.5 min-w-[16px] h-4 px-1 rounded-full bg-gold text-brand-900 text-[9px] font-bold grid place-items-center" data-testid="reminder-badge">{data.count}</span>}
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-[340px] p-0" data-testid="reminder-popover">
        <div className="px-4 py-3 border-b border-border flex items-center justify-between">
          <div><div className="text-[10px] uppercase tracking-[0.24em] text-brand">Reminders</div><div className="font-display text-lg leading-none mt-0.5">Follow-ups</div></div>
          <Link to="/admin/follow-ups" onClick={() => setOpen(false)} className="text-xs text-brand hover:underline" data-testid="reminder-view-all">View all</Link>
        </div>
        <div className="max-h-[360px] overflow-y-auto">
          {data.items.length === 0 && <div className="px-4 py-8 text-center text-sm text-muted-foreground" data-testid="reminder-empty">No follow-ups due. You're all caught up.</div>}
          {data.items.map((f) => { const b = BUCKET[f.bucket] || BUCKET.today; const Icon = b.icon; return (
            <Link key={f.id} to={`/admin/leads/${f.lead_id}`} onClick={() => setOpen(false)} className={`block px-4 py-2.5 border-b border-border/60 hover:bg-muted/50 ${f.bucket === "overdue" ? "bg-red-50/60" : ""}`} data-testid={`reminder-item-${f.id}`}>
              <div className="flex items-center justify-between gap-2">
                <div className="text-sm font-medium truncate">{f.lead_name || "Lead"}</div>
                <span className={`text-[10px] uppercase tracking-widest inline-flex items-center gap-1 ${b.cls}`}><Icon size={10} />{b.label}</span>
              </div>
              <div className="text-[11px] text-muted-foreground flex flex-wrap gap-x-2 mt-0.5">
                <span>{fmtD(f.follow_up_date)} {fmtT(f.follow_up_time)}</span>
                <span>· {f.stage?.replace(/_/g, " ")}</span>
                {f.phone && <span className="inline-flex items-center gap-0.5"><Phone size={9} />{f.phone}</span>}
                {user?.role === "super_admin" && f.assigned_to_name && <span>· {f.assigned_to_name}</span>}
              </div>
              {f.next_action && <div className="text-[11px] text-foreground/80 truncate mt-0.5">→ {f.next_action}</div>}
            </Link>); })}
        </div>
      </PopoverContent>
    </Popover>
  );
}
