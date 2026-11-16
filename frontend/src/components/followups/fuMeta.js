export const FU_STATUSES = ["pending", "in_progress", "completed", "missed"];
export const FU_STATUS_META = {
  pending: { label: "Pending", chip: "bg-slate-100 text-slate-700 border-slate-200" },
  in_progress: { label: "In Progress", chip: "bg-sky-50 text-sky-700 border-sky-200" },
  completed: { label: "Completed", chip: "bg-emerald-50 text-emerald-700 border-emerald-200" },
  missed: { label: "Missed", chip: "bg-red-50 text-red-700 border-red-200" },
};
export const FU_PRIORITY_META = {
  High: "bg-red-100 text-red-700 border-red-200",
  Medium: "bg-amber-100 text-amber-800 border-amber-200",
  Low: "bg-sky-100 text-sky-700 border-sky-200",
};
export const FU_TYPES = ["Phone Call", "WhatsApp", "SMS", "Email", "Office Visit", "Site Visit"];
export const STAGE_COLOR = {
  new: "bg-slate-100 text-slate-700", contacted: "bg-sky-100 text-sky-700", follow_up: "bg-amber-100 text-amber-800", site_visit: "bg-violet-100 text-violet-700",
  booking: "bg-emerald-100 text-emerald-700", sale_agreement: "bg-teal-100 text-teal-700", loan_documentation: "bg-indigo-100 text-indigo-700",
  loan_sanction: "bg-blue-100 text-blue-700", loan_disbursement: "bg-cyan-100 text-cyan-700", key_handover: "bg-gold/20 text-gold-dark", lost: "bg-red-100 text-red-700",
};
export const EMPTY_FU = {
  lead_id: "", stage: "follow_up", assigned_to: "", assigned_to_name: "", follow_up_date: "", follow_up_time: "", priority: "Medium", type: "Phone Call",
  conversation: "", next_action: "", next_follow_up_date: "", next_follow_up_time: "", status: "pending", phone: "", contact_method: "", outcome: "", contact_at: "", site_visit_id: "",
};
export const fmtD = (iso) => (iso ? iso.slice(0, 10).split("-").reverse().join("-") : "—");
export const fmtT = (hhmm) => { if (!hhmm) return ""; const [h, m] = hhmm.split(":").map(Number); return `${String(h % 12 || 12).padStart(2, "0")}:${String(m).padStart(2, "0")} ${h >= 12 ? "PM" : "AM"}`; };
export const fmtDT = (iso) => (iso ? new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit", hour12: true }).format(new Date(iso)) : "—");
