import { useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { MessageSquare } from "lucide-react";

export function ChatBadge() {
  const [n, setN] = useState(0);
  const navigate = useNavigate();
  const location = useLocation();
  useEffect(() => {
    const load = () => api.get("/chat/unread").then((r) => setN(r.data.unread || 0)).catch(() => {});
    load();
    const t = setInterval(load, 15000);
    return () => clearInterval(t);
  }, [location.pathname, location.search]);
  return (
    <Button variant="ghost" size="icon" className="relative" onClick={() => navigate("/admin/chat")} title="Team Chat" data-testid="chat-open-btn">
      <MessageSquare size={18} />
      {n > 0 && <span className="absolute -top-0.5 -right-0.5 min-w-[16px] h-4 px-1 rounded-full bg-emerald-600 text-white text-[9px] font-bold grid place-items-center" data-testid="chat-unread-badge">{n > 99 ? "99+" : n}</span>}
    </Button>
  );
}
