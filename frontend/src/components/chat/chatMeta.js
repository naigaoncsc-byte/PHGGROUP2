export const OPEN_CHAT_EVENT = "open-team-chat";

export const fmtMsgTime = (iso) => {
  if (!iso) return "";
  const d = new Date(iso);
  const now = new Date();
  const sameDay = d.toLocaleDateString("en-IN", { timeZone: "Asia/Kolkata" }) === now.toLocaleDateString("en-IN", { timeZone: "Asia/Kolkata" });
  const time = d.toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit" });
  return sameDay ? time : `${d.toLocaleDateString("en-IN", { timeZone: "Asia/Kolkata", day: "2-digit", month: "short" })} ${time}`;
};

export const dayLabel = (iso) => new Date(iso).toLocaleDateString("en-IN", { timeZone: "Asia/Kolkata", weekday: "short", day: "2-digit", month: "short", year: "numeric" });

export const ATT_LINK = {
  lead: (a) => `/admin/leads/${a.id}`,
  property: () => "/admin/properties",
  listing: (a) => `/admin/listings/${a.id}/edit`,
};

export const ROOM_ICON_LABEL = { direct: "DM", group: "Group", lead: "Lead" };

export const initials = (name = "") => name.split(" ").filter(Boolean).slice(0, 2).map((s) => s[0]?.toUpperCase()).join("") || "?";
