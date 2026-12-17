import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Flame, Trophy, ChevronDown, ChevronUp } from "lucide-react";

const MANAGER_ROLES = ["super_admin", "admin", "senior_manager", "manager", "team_leader"];

export function FollowupStreak({ refreshKey }) {
  const { user } = useAuth();
  const [st, setSt] = useState(null);
  const [team, setTeam] = useState(null);
  const [open, setOpen] = useState(false);
  const isMgr = MANAGER_ROLES.includes(user?.role);
  useEffect(() => {
    api.get("/follow-ups/streak").then((r) => setSt(r.data)).catch(() => setSt(null));
    if (isMgr) api.get("/follow-ups/streaks").then((r) => setTeam(r.data.items)).catch(() => setTeam([]));
  }, [refreshKey, isMgr]);
  if (!st) return null;
  const hot = st.current >= 7;
  const msg = st.overdue_now > 0
    ? `${st.overdue_now} overdue follow-up${st.overdue_now === 1 ? "" : "s"} right now — clear them today to ${st.current > 0 ? "keep" : "start"} your streak`
    : st.current === 0 ? "Clear today with zero overdue and your streak starts tomorrow" : st.current === 1 ? "First clear day — keep it going tomorrow" : `${st.current} clear days in a row${st.best > st.current ? ` · best ${st.best}` : " · personal best"}`;
  return (
    <div className="space-y-2" data-testid="fu-streak">
      <div className={`flex flex-wrap items-center gap-3 rounded-xl border px-4 py-3 ${st.overdue_now > 0 ? "border-amber-200 bg-amber-50" : hot ? "border-orange-300 bg-gradient-to-r from-orange-50 to-amber-50" : "border-emerald-200 bg-emerald-50"}`}>
        <div className={`flex h-11 w-11 items-center justify-center rounded-full ${st.overdue_now > 0 ? "bg-amber-100 text-amber-600" : "bg-orange-100 text-orange-600"}`}><Flame size={22} className={hot && st.overdue_now === 0 ? "animate-pulse" : ""} /></div>
        <div className="flex-1 min-w-[200px]">
          <div className="flex items-baseline gap-2"><span className="font-display text-3xl leading-none" data-testid="fu-streak-current">{st.current}</span><span className="text-sm font-medium">day{st.current === 1 ? "" : "s"} with zero overdue</span>{st.best > 0 && <span className="inline-flex items-center gap-1 text-[11px] text-muted-foreground" data-testid="fu-streak-best"><Trophy size={11} />best {st.best}</span>}</div>
          <div className="text-xs text-muted-foreground mt-0.5" data-testid="fu-streak-msg">{msg}</div>
        </div>
        {isMgr && team && team.length > 0 && <button type="button" onClick={() => setOpen(!open)} className="inline-flex items-center gap-1 text-xs text-brand hover:underline" data-testid="fu-streak-team-toggle">{open ? <ChevronUp size={13} /> : <ChevronDown size={13} />}Team streaks ({team.length})</button>}
      </div>
      {isMgr && open && team && (
        <div className="rounded-xl border border-border bg-card overflow-x-auto" data-testid="fu-streak-team">
          <table className="w-full text-sm"><thead className="text-[10px] uppercase tracking-widest text-muted-foreground"><tr><th className="text-left px-4 py-2">#</th><th className="text-left px-2 py-2">Staff</th><th className="text-right px-2 py-2">Streak</th><th className="text-right px-2 py-2">Best</th><th className="text-right px-4 py-2">Overdue now</th></tr></thead>
            <tbody>{team.map((t, i) => <tr key={t.staff_id} className="border-t border-border" data-testid={`fu-streak-row-${t.staff_id}`}><td className="px-4 py-2 text-muted-foreground">{i + 1}</td><td className="px-2 py-2"><div className="font-medium">{t.staff_name}</div><div className="text-[10px] text-muted-foreground capitalize">{t.role.replace(/_/g, " ")}</div></td><td className="px-2 py-2 text-right"><span className={`inline-flex items-center gap-1 font-semibold ${t.current >= 7 ? "text-orange-600" : t.current > 0 ? "text-emerald-700" : "text-muted-foreground"}`}><Flame size={12} />{t.current}</span></td><td className="px-2 py-2 text-right text-muted-foreground">{t.best}</td><td className={`px-4 py-2 text-right font-semibold ${t.overdue_now > 0 ? "text-red-700" : "text-emerald-700"}`}>{t.overdue_now}</td></tr>)}</tbody></table>
        </div>
      )}
    </div>
  );
}
