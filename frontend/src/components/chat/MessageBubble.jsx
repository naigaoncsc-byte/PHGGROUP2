import { Link } from "react-router-dom";
import { User, Building2, Home } from "lucide-react";
import { ATT_LINK, fmtMsgTime, initials } from "./chatMeta";

const ICON = { lead: User, property: Building2, listing: Home };

export function AttachmentCard({ att, mine }) {
  const Icon = ICON[att.kind] || User;
  return (
    <Link to={ATT_LINK[att.kind]?.(att) || "#"} className={`flex items-center gap-2 rounded-md border px-2.5 py-1.5 text-xs mt-1 transition-colors ${mine ? "border-white/30 bg-white/10 hover:bg-white/20" : "border-border bg-background hover:bg-muted"}`} data-testid={`chat-att-${att.kind}-${att.id}`}>
      <span className={`grid place-items-center h-7 w-7 rounded ${mine ? "bg-white/20" : "bg-brand-50 text-brand"}`}><Icon size={13} /></span>
      <span className="min-w-0"><span className="block font-medium truncate">{att.label}</span><span className={`block text-[10px] truncate ${mine ? "text-white/70" : "text-muted-foreground"}`}>{att.kind.toUpperCase()}{att.sub ? ` · ${att.sub}` : ""}</span></span>
    </Link>
  );
}

export function MessageBubble({ msg, mine, showName }) {
  return (
    <div className={`flex gap-2 ${mine ? "justify-end" : "justify-start"}`} data-testid={`chat-msg-${msg.id}`}>
      {!mine && <div className="h-7 w-7 shrink-0 rounded-full bg-brand text-white grid place-items-center text-[10px] font-semibold mt-auto">{initials(msg.sender_name)}</div>}
      <div className={`max-w-[80%] sm:max-w-[65%] rounded-2xl px-3.5 py-2 text-sm shadow-sm ${mine ? "bg-brand text-white rounded-br-sm" : "bg-card border border-border rounded-bl-sm"}`}>
        {!mine && showName && <div className="text-[10px] uppercase tracking-widest text-brand mb-0.5">{msg.sender_name}</div>}
        {msg.text && <div className="whitespace-pre-wrap break-words leading-relaxed">{msg.text}</div>}
        {(msg.attachments || []).map((a, i) => <AttachmentCard key={i} att={a} mine={mine} />)}
        <div className={`text-[10px] mt-1 text-right ${mine ? "text-white/60" : "text-muted-foreground"}`}>{fmtMsgTime(msg.created_at)}</div>
      </div>
    </div>
  );
}
