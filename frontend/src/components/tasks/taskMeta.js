export const PRIORITIES = ["low", "medium", "high", "very_high", "now"];
export const PRIORITY_META = {
  low: { label: "Low", dot: "bg-emerald-500", chip: "bg-emerald-50 text-emerald-700 border-emerald-200" },
  medium: { label: "Medium", dot: "bg-amber-400", chip: "bg-amber-50 text-amber-700 border-amber-200" },
  high: { label: "High", dot: "bg-orange-500", chip: "bg-orange-50 text-orange-700 border-orange-200" },
  very_high: { label: "Very High", dot: "bg-red-500", chip: "bg-red-50 text-red-700 border-red-200" },
  now: { label: "Now", dot: "bg-fuchsia-600", chip: "bg-fuchsia-50 text-fuchsia-700 border-fuchsia-200" },
};

export const OPEN_STATUSES = ["not_started", "in_progress", "delegated"];
export const STATUS_META = {
  not_started: { label: "Not Started", chip: "bg-slate-100 text-slate-700 border-slate-200" },
  in_progress: { label: "In Progress", chip: "bg-sky-50 text-sky-700 border-sky-200" },
  delegated: { label: "Delegated", chip: "bg-violet-50 text-violet-700 border-violet-200" },
  overdue: { label: "Overdue", chip: "bg-red-100 text-red-700 border-red-300" },
  completed: { label: "Completed", chip: "bg-emerald-50 text-emerald-700 border-emerald-200" },
};

export const EMPTY_TASK = {
  title: "", description: "", category: "Office Work", related_type: "none", related_id: "", related_name: "",
  due_date: "", due_time: "", priority: "medium", status: "not_started", assigned_to: "", assigned_to_name: "",
};

export const toPayload = (t) => ({
  title: t.title || "", description: t.description || "", category: t.category || "Office Work",
  related_type: t.related_type || "none", related_id: t.related_id || "", related_name: t.related_name || "",
  due_date: t.due_date || "", due_time: t.due_time || "", priority: t.priority || "medium",
  status: t.status || "not_started", assigned_to: t.assigned_to || "", assigned_to_name: t.assigned_to_name || "",
});

const IST = "Asia/Kolkata";

export const fmtDate = (iso) => {
  if (!iso) return "—";
  const [y, m, d] = iso.slice(0, 10).split("-");
  return `${d}-${m}-${y}`;
};

export const fmtTime12 = (hhmm) => {
  if (!hhmm) return "";
  const [h, m] = hhmm.split(":").map(Number);
  const ap = h >= 12 ? "PM" : "AM";
  return `${String(h % 12 || 12).padStart(2, "0")}:${String(m).padStart(2, "0")} ${ap}`;
};

export const fmtDateTimeIST = (iso) => {
  if (!iso) return "—";
  return new Intl.DateTimeFormat("en-IN", { timeZone: IST, day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit", hour12: true }).format(new Date(iso));
};

export const todayLabelIST = () =>
  new Intl.DateTimeFormat("en-IN", { timeZone: IST, weekday: "long", day: "numeric", month: "long", year: "numeric" }).format(new Date());
