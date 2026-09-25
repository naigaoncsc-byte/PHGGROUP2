import { useEffect, useState } from "react";
import { NavLink, Outlet, useNavigate, Link, useLocation } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import { api } from "@/lib/api";
import { LayoutDashboard, Building2, Users, UserCircle2, Briefcase, BarChart3, Scale, KeyRound, MessageSquareText, ShieldCheck, Archive, Settings, LogOut, ExternalLink, Bell, CalendarDays, Menu, ListChecks, Video, StickyNote, Flag, MapPin, CalendarCheck, ReceiptText, Globe, Home } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetTrigger, SheetTitle, SheetDescription } from "@/components/ui/sheet";
import NoticePopup from "@/components/NoticePopup";

const baseNav = [
  { to: "/admin", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/admin/properties", label: "Properties", icon: Building2 },
  { to: "/admin/listings", label: "Website Listings", icon: Home },
  { to: "/admin/leads", label: "Leads", icon: Users },
  { to: "/admin/follow-ups", label: "Follow-ups", icon: Flag },
  { to: "/admin/site-visits", label: "Site Visits", icon: MapPin },
  { to: "/admin/calendar", label: "Calendar", icon: CalendarDays },
  { to: "/admin/tasks", label: "Task Tracker", icon: ListChecks },
  { to: "/admin/meetings", label: "Meetings", icon: Video },
  { to: "/admin/notes", label: "Notes", icon: StickyNote },
  { to: "/admin/customers", label: "Customers", icon: UserCircle2 },
  { to: "/admin/staff", label: "Staff", icon: Briefcase },
  { to: "/admin/attendance", label: "Attendance", icon: CalendarCheck },
  { to: "/admin/leaves", label: "Leaves", icon: CalendarDays },
  { to: "/admin/reports", label: "Reports", icon: BarChart3 },
  { to: "/admin/legal", label: "Legal", icon: Scale },
  { to: "/admin/bills", label: "Sale Bill / Invoice", icon: ReceiptText },
  { to: "/admin/website", label: "Website", icon: Globe },
  { to: "/admin/whatsapp-templates", label: "WhatsApp", icon: MessageSquareText },
  { to: "/admin/settings", label: "Settings", icon: Settings },
];

export default function AdminLayout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [reminderCount, setReminderCount] = useState(0);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => { setMobileOpen(false); }, [location.pathname]);

  useEffect(() => {
    if (!user || user === false) return;
    api.get("/leads/reminders/upcoming", { params: { days: 1 } })
      .then((r) => setReminderCount(r.data?.length || 0))
      .catch(() => setReminderCount(0));
  }, [user]);

  const nav = (() => {
    let items = [...baseNav];
    // Users management: Super Admin + Admin
    if (user?.role === "super_admin" || user?.role === "admin") {
      items.splice(items.length - 1, 0, { to: "/admin/users", label: "Users", icon: ShieldCheck });
    }
    if (user?.role === "super_admin") {
      items.splice(items.length - 1, 0, { to: "/admin/permissions", label: "Permissions", icon: KeyRound });
      items.splice(items.length - 1, 0, { to: "/admin/trash", label: "Recycle Bin", icon: Archive });
    }
    return items;
  })();

  const doLogout = async () => { await logout(); navigate("/admin/login"); };

  const sidebarInner = (
    <>
      <div className="px-6 py-6 border-b border-white/10">
        <div className="flex items-center gap-2.5">
          <div className="grid place-items-center w-9 h-9 rounded-md bg-white text-brand"><Building2 size={18} strokeWidth={2.4} /></div>
          <div>
            <div className="font-display text-lg leading-none">Property Hubs</div>
            <div className="text-[10px] uppercase tracking-[0.28em] text-gold-light">Command Center</div>
          </div>
        </div>
      </div>
      <nav className="flex-1 px-3 py-4 overflow-y-auto">
        {nav.map((n) => (
          <NavLink
            key={n.to}
            to={n.to}
            end={n.end}
            onClick={() => setMobileOpen(false)}
            data-testid={`sidebar-${n.label.toLowerCase()}`}
            className={({ isActive }) =>
              `flex items-center gap-3 px-3.5 py-2.5 rounded-lg text-sm mb-1 transition ${
                isActive ? "bg-white text-brand font-semibold" : "text-white/70 hover:bg-white/5 hover:text-white"
              }`
            }
          >
            <n.icon size={16} />
            {n.label}
          </NavLink>
        ))}
      </nav>
      <div className="px-4 py-4 border-t border-white/10">
        <a href="/" target="_blank" rel="noreferrer" className="flex items-center gap-2 text-xs text-white/60 hover:text-white mb-3">
          <ExternalLink size={12} /> View Public Website
        </a>
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-full bg-gold text-brand-900 grid place-items-center font-semibold">
            {(user?.name || "?").charAt(0)}
          </div>
          <div className="flex-1 min-w-0">
            <div className="text-sm truncate">{user?.name}</div>
            <div className="text-[10px] uppercase tracking-widest text-white/50 truncate">{user?.role?.replace("_", " ")}</div>
          </div>
          <button onClick={doLogout} data-testid="logout-btn" className="text-white/60 hover:text-white p-1.5 rounded"><LogOut size={16} /></button>
        </div>
      </div>
    </>
  );

  return (
    <div className="min-h-screen flex bg-[hsl(var(--muted))]">
      <aside className="hidden md:flex md:w-64 lg:w-72 flex-col bg-[#06213E] text-white/85 fixed h-screen">
        {sidebarInner}
      </aside>

      <div className="flex-1 min-w-0 md:ml-64 lg:ml-72 flex flex-col">
        <header className="sticky top-0 z-30 glass border-b border-border">
          <div className="px-4 md:px-6 lg:px-10 h-16 flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 min-w-0">
              {/* Mobile hamburger */}
              <Sheet open={mobileOpen} onOpenChange={setMobileOpen}>
                <SheetTrigger asChild>
                  <Button variant="ghost" size="icon" className="md:hidden shrink-0" data-testid="mobile-menu-btn" aria-label="Open menu">
                    <Menu size={20} />
                  </Button>
                </SheetTrigger>
                <SheetContent side="left" className="p-0 w-72 bg-[#06213E] text-white/85 border-0 flex flex-col" data-testid="mobile-sidebar">
                  <SheetTitle className="sr-only">Navigation menu</SheetTitle>
                  <SheetDescription className="sr-only">Access all admin sections including Dashboard, Leads, Staff, Reports and Settings.</SheetDescription>
                  {sidebarInner}
                </SheetContent>
              </Sheet>
              <div className="min-w-0">
                <div className="text-[10px] uppercase tracking-[0.24em] text-muted-foreground hidden sm:block">Property Hubs • ERP</div>
                <div className="font-display text-base md:text-lg leading-none mt-0.5 truncate">Welcome back, {user?.name?.split(" ")[0]}</div>
              </div>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <Button variant="ghost" size="icon" data-testid="notifications-btn" asChild>
                <Link to="/admin" className="relative">
                  <Bell size={18} />
                  {reminderCount > 0 && (
                    <span className="absolute -top-0.5 -right-0.5 min-w-[16px] h-4 px-1 rounded-full bg-gold text-brand-900 text-[9px] font-bold grid place-items-center" data-testid="reminder-badge">
                      {reminderCount}
                    </span>
                  )}
                </Link>
              </Button>
              <div className="md:hidden">
                <Button variant="outline" size="sm" onClick={doLogout} data-testid="logout-btn-mobile"><LogOut size={14} /></Button>
              </div>
            </div>
          </div>
        </header>
        <main className="p-4 md:p-6 lg:p-10 flex-1 min-w-0">
          <NoticePopup />
          <Outlet />
        </main>
      </div>
    </div>
  );
}
