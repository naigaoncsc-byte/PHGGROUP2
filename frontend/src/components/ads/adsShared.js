export const fmtIst = (iso) => (iso ? new Date(iso).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) : "—");
export const money = (n, cur = "INR") => (n == null ? "—" : new Intl.NumberFormat("en-IN", { style: "currency", currency: cur, maximumFractionDigits: 0 }).format(n));
export const idem = () => `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
export const STATUS_STYLE = {
  draft: "bg-muted text-muted-foreground", internal_review: "bg-amber-100 text-amber-800", approved: "bg-sky-100 text-sky-800", submitted: "bg-indigo-100 text-indigo-800", in_review: "bg-indigo-100 text-indigo-800",
  active: "bg-emerald-100 text-emerald-800", rejected: "bg-red-100 text-red-800", paused: "bg-orange-100 text-orange-800", completed: "bg-slate-200 text-slate-700", failed: "bg-red-100 text-red-800",
};
export const StatusPill = ({ status }) => <span className={`text-[10px] uppercase tracking-widest px-2 py-0.5 rounded ${STATUS_STYLE[status] || "bg-muted"}`} data-testid={`ad-status-${status}`}>{(status || "").replace(/_/g, " ")}</span>;
export const LANG_LABEL = { en: "English", hi: "Hindi", mr: "Marathi" };
