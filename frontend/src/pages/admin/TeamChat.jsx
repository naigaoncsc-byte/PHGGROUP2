import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { MessageSquare, Users2, UserPlus, Search, ArrowLeft, Hash, User, Phone } from "lucide-react";
import { MessageBubble } from "@/components/chat/MessageBubble";
import { Composer } from "@/components/chat/Composer";
import { NewChatDialog } from "@/components/chat/NewChatDialog";
import { dayLabel, fmtMsgTime, initials } from "@/components/chat/chatMeta";

function RoomRow({ r, active, onClick }) {
  const Icon = r.type === "lead" ? Hash : r.type === "group" ? Users2 : null;
  return (
    <button type="button" onClick={onClick} className={`w-full text-left px-3 py-2.5 flex items-center gap-2.5 border-l-2 transition-colors ${active ? "bg-brand-50 border-brand" : "border-transparent hover:bg-muted"}`} data-testid={`chat-room-${r.id}`}>
      <span className={`h-9 w-9 shrink-0 rounded-full grid place-items-center text-[11px] font-semibold ${r.type === "lead" ? "bg-amber-100 text-amber-800" : r.type === "group" ? "bg-violet-100 text-violet-700" : "bg-brand text-white"}`}>{Icon ? <Icon size={14} /> : initials(r.title)}</span>
      <span className="min-w-0 flex-1">
        <span className="flex items-center justify-between gap-2"><span className="font-medium text-sm truncate">{r.title}</span><span className="text-[10px] text-muted-foreground shrink-0">{fmtMsgTime(r.last_message_at)}</span></span>
        <span className="flex items-center justify-between gap-2"><span className="text-xs text-muted-foreground truncate">{r.last_sender_name ? `${r.last_sender_name}: ` : ""}{r.last_message || (r.type === "lead" ? "Lead discussion" : "No messages yet")}</span>{r.unread > 0 && <span className="shrink-0 min-w-[18px] h-[18px] px-1 rounded-full bg-brand text-white text-[10px] grid place-items-center" data-testid={`chat-unread-${r.id}`}>{r.unread}</span>}</span>
      </span>
    </button>
  );
}

export default function TeamChat() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const [rooms, setRooms] = useState([]);
  const [active, setActive] = useState(null);
  const [msgs, setMsgs] = useState([]);
  const [filter, setFilter] = useState("");
  const [dlg, setDlg] = useState(null);
  const bottomRef = useRef(null);
  const roomId = params.get("room");
  const leadId = params.get("lead");

  const loadRooms = useCallback(() => api.get("/chat/rooms").then((r) => setRooms(r.data)).catch(() => {}), []);
  useEffect(() => { loadRooms(); const t = setInterval(loadRooms, 8000); return () => clearInterval(t); }, [loadRooms]);

  // Open lead thread from ?lead=
  useEffect(() => {
    if (!leadId) return;
    api.get(`/chat/rooms/lead/${leadId}`).then((r) => { setActive(r.data); setParams({ room: r.data.id }, { replace: true }); loadRooms(); }).catch(() => navigate("/admin/chat", { replace: true }));
  }, [leadId, loadRooms, navigate, setParams]);

  // Derive the open room from the URL (?room=) so back/forward and the mobile back button stay in sync
  useEffect(() => {
    if (!roomId) { if (!leadId) setActive(null); return; }
    if (active?.id === roomId) return;
    const r = rooms.find((x) => x.id === roomId);
    if (r) setActive(r);
  }, [roomId, leadId, rooms, active]);

  const loadMsgs = useCallback(async () => {
    if (!active) return;
    try { const { data } = await api.get(`/chat/rooms/${active.id}/messages`); setMsgs(data.items); } catch { /* ignore */ }
  }, [active]);
  useEffect(() => { setMsgs([]); loadMsgs(); const t = setInterval(loadMsgs, 4000); return () => clearInterval(t); }, [loadMsgs]);
  useEffect(() => { bottomRef.current?.scrollIntoView({ behavior: "smooth" }); }, [msgs.length]);

  const open = (r) => { setActive(r); setParams({ room: r.id }); };
  const list = rooms.filter((r) => !filter || r.title.toLowerCase().includes(filter.toLowerCase()));
  const groups = [["Lead discussions", list.filter((r) => r.type === "lead")], ["Groups", list.filter((r) => r.type === "group")], ["Direct messages", list.filter((r) => r.type === "direct")]];

  return (
    <div className="space-y-4" data-testid="team-chat-page">
      <div className="flex items-start justify-between gap-3 flex-wrap">
        <div>
          <div className="text-[10px] uppercase tracking-[0.28em] text-brand">Team</div>
          <h1 className="font-display text-3xl sm:text-4xl leading-tight">Team Chat</h1>
          <p className="text-sm text-muted-foreground">Message colleagues, run group rooms and discuss leads without leaving the CRM.</p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" onClick={() => setDlg("group")} data-testid="chat-new-group-btn"><Users2 size={14} className="mr-1" />New group</Button>
          <Button onClick={() => setDlg("direct")} className="bg-brand text-white hover:bg-brand-600" data-testid="chat-new-dm-btn"><UserPlus size={14} className="mr-1" />New message</Button>
        </div>
      </div>

      <div className="rounded-xl border border-border bg-card overflow-hidden grid md:grid-cols-[300px_1fr] h-[calc(100vh-14rem)] min-h-[480px]">
        <aside className={`border-r border-border flex-col min-h-0 ${active ? "hidden md:flex" : "flex"}`} data-testid="chat-room-list">
          <div className="p-2 border-b border-border relative"><Search size={13} className="absolute left-4 top-1/2 -translate-y-1/2 text-muted-foreground" /><Input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Search chats" className="h-9 pl-8 text-sm" data-testid="chat-filter" /></div>
          <div className="flex-1 overflow-y-auto">
            {rooms.length === 0 && <div className="p-6 text-center text-sm text-muted-foreground" data-testid="chat-empty-rooms"><MessageSquare size={28} className="mx-auto mb-2 opacity-40" />No conversations yet.<br />Start one with <b>New message</b>.</div>}
            {groups.map(([label, items]) => items.length > 0 && (
              <div key={label}>
                <div className="px-3 pt-3 pb-1 text-[10px] uppercase tracking-[0.2em] text-muted-foreground">{label}</div>
                {items.map((r) => <RoomRow key={r.id} r={r} active={active?.id === r.id} onClick={() => open(r)} />)}
              </div>
            ))}
          </div>
        </aside>

        <section className={`flex-col min-h-0 ${active ? "flex" : "hidden md:flex"}`} data-testid="chat-pane">
          {!active ? (
            <div className="flex-1 grid place-items-center text-center text-muted-foreground p-6" data-testid="chat-no-room"><div><MessageSquare size={40} className="mx-auto mb-3 opacity-30" /><div className="font-medium text-foreground">Pick a conversation</div><div className="text-xs mt-1">or start a new message / group from the top right.</div></div></div>
          ) : (
            <>
              <header className="flex items-center gap-2 px-3 py-2.5 border-b border-border bg-muted/40">
                <Button variant="ghost" size="icon" className="md:hidden" onClick={() => setParams({})} data-testid="chat-back"><ArrowLeft size={16} /></Button>
                <div className="min-w-0 flex-1">
                  <div className="font-medium text-sm truncate" data-testid="chat-room-title">{active.title}</div>
                  <div className="text-[11px] text-muted-foreground truncate">{active.type === "lead" ? <>Lead thread · {active.lead?.assigned_to_name ? `Owner ${active.lead.assigned_to_name}` : "visible to the lead's reporting chain"}</> : active.type === "group" ? `${active.member_names?.length || 0} members · ${active.member_names?.join(", ")}` : "Private conversation"}</div>
                </div>
                {active.type === "lead" && active.lead && (
                  <div className="flex gap-1">
                    {active.lead.phone && <Button asChild variant="outline" size="sm" className="h-8 text-xs"><a href={`tel:${active.lead.phone}`} data-testid="chat-lead-call"><Phone size={12} className="mr-1" />Call</a></Button>}
                    <Button variant="outline" size="sm" className="h-8 text-xs" onClick={() => navigate(`/admin/leads/${active.lead.id}`)} data-testid="chat-lead-open"><User size={12} className="mr-1" />Open lead</Button>
                  </div>
                )}
                {active.type === "lead" && !active.lead && <Button variant="outline" size="sm" className="h-8 text-xs" onClick={() => navigate(`/admin/leads/${active.lead_id}`)} data-testid="chat-lead-open"><User size={12} className="mr-1" />Open lead</Button>}
              </header>
              <div className="flex-1 overflow-y-auto p-3 sm:p-4 space-y-2 bg-[radial-gradient(circle_at_top_right,rgba(6,33,62,0.04),transparent_60%)]" data-testid="chat-messages">
                {msgs.length === 0 && <div className="text-center text-xs text-muted-foreground py-10" data-testid="chat-no-messages">No messages yet — say hello.</div>}
                {msgs.map((m, i) => {
                  const prev = msgs[i - 1];
                  const newDay = !prev || dayLabel(prev.created_at) !== dayLabel(m.created_at);
                  return (
                    <div key={m.id}>
                      {newDay && <div className="text-center my-3"><span className="text-[10px] uppercase tracking-widest bg-muted text-muted-foreground px-2 py-0.5 rounded-full">{dayLabel(m.created_at)}</span></div>}
                      <MessageBubble msg={m} mine={m.sender_id === user?.id} showName={active.type !== "direct" && (!prev || prev.sender_id !== m.sender_id || newDay)} />
                    </div>
                  );
                })}
                <div ref={bottomRef} />
              </div>
              <Composer roomId={active.id} onSent={() => { loadMsgs(); loadRooms(); }} />
            </>
          )}
        </section>
      </div>
      <NewChatDialog open={!!dlg} mode={dlg || "direct"} onOpenChange={(o) => !o && setDlg(null)} onCreated={(r) => { loadRooms(); open(r); }} />
    </div>
  );
}
