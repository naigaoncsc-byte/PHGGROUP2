export const BUCKET_META = {
  overdue: { label: "Overdue", chip: "bg-red-100 text-red-700 border-red-200", bar: "border-l-red-500", bg: "bg-red-50/70" },
  pending: { label: "Pending", chip: "bg-orange-100 text-orange-700 border-orange-200", bar: "border-l-orange-400", bg: "bg-white" },
  in_progress: { label: "In Progress", chip: "bg-sky-100 text-sky-700 border-sky-200", bar: "border-l-sky-500", bg: "bg-white" },
  completed: { label: "Completed", chip: "bg-emerald-100 text-emerald-700 border-emerald-200", bar: "border-l-emerald-500", bg: "bg-emerald-50/60" },
  missed: { label: "Missed", chip: "bg-slate-100 text-slate-600 border-slate-200", bar: "border-l-slate-400", bg: "bg-slate-50" },
};

export const KIND_META = {
  task: { label: "Task", chip: "bg-brand-50 text-brand border-brand-100", link: () => "/admin/tasks" },
  follow_up: { label: "Follow-up", chip: "bg-violet-50 text-violet-700 border-violet-200", link: (i) => (i.lead_id ? `/admin/leads/${i.lead_id}` : "/admin/follow-ups") },
  site_visit: { label: "Site Visit", chip: "bg-teal-50 text-teal-700 border-teal-200", link: (i) => (i.lead_id ? `/admin/leads/${i.lead_id}` : "/admin/site-visits") },
};

export const TODAY_SECTIONS = [
  { key: "tasks", label: "Today's Due Tasks" },
  { key: "follow_ups", label: "Today's Follow-ups" },
  { key: "site_visits", label: "Today's Site Visits" },
  { key: "pending", label: "Pending Tasks", hint: "Open tasks due later or without a date" },
  { key: "overdue", label: "Overdue", hint: "Past due — needs attention", danger: true },
];

export const TOMORROW_SECTIONS = [
  { key: "tasks", label: "Tomorrow's Due Tasks" },
  { key: "follow_ups", label: "Tomorrow's Follow-ups" },
  { key: "site_visits", label: "Tomorrow's Site Visits" },
];

export const AGENDA_SEEN_KEY = (uid) => `agenda_seen_${uid}`;
export const OPEN_AGENDA_EVENT = "open-daily-agenda";
export const openDailyAgenda = () => window.dispatchEvent(new CustomEvent(OPEN_AGENDA_EVENT));

export const fmtDate = (iso) => (iso ? iso.slice(0, 10).split("-").reverse().join("-") : "—");
export const fmtTime = (hhmm) => {
  if (!hhmm) return "";
  const [h, m] = hhmm.split(":").map(Number);
  return `${String(h % 12 || 12).padStart(2, "0")}:${String(m).padStart(2, "0")} ${h >= 12 ? "PM" : "AM"}`;
};
export const fmtLongDate = (iso) =>
  iso ? new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", weekday: "long", day: "2-digit", month: "long", year: "numeric" }).format(new Date(`${iso}T12:00:00+05:30`)) : "";
