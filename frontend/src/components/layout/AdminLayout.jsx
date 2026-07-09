import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import { LayoutDashboard, Building2, Users, UserCircle2, Briefcase, BarChart3, Scale, Settings, LogOut, ExternalLink, Bell } from "lucide-react";
import { Button } from "@/components/ui/button";

const nav = [
  { to: "/admin", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/admin/properties", label: "Properties", icon: Building2 },
  { to: "/admin/leads", label: "Leads", icon: Users },
  { to: "/admin/customers", label: "Customers", icon: UserCircle2 },
  { to: "/admin/staff", label: "Staff", icon: Briefcase },
  { to: "/admin/reports", label: "Reports", icon: BarChart3 },
  { to: "/admin/legal", label: "Legal", icon: Scale },
  { to: "/admin/settings", label: "Settings", icon: Settings },
];

export default function AdminLayout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const doLogout = async () => { await logout(); navigate("/admin/login"); };

  return (
    <div className="min-h-screen flex bg-[hsl(var(--muted))]">
      <aside className="hidden md:flex md:w-64 lg:w-72 flex-col bg-[#06213E] text-white/85 fixed h-screen">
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
      </aside>

      <div className="flex-1 md:ml-64 lg:ml-72 flex flex-col">
        <header className="sticky top-0 z-30 glass border-b border-border">
          <div className="px-6 lg:px-10 h-16 flex items-center justify-between">
            <div>
              <div className="text-[10px] uppercase tracking-[0.24em] text-muted-foreground">Property Hubs • ERP</div>
              <div className="font-display text-lg leading-none mt-0.5">Welcome back, {user?.name?.split(" ")[0]}</div>
            </div>
            <div className="flex items-center gap-2">
              <Button variant="ghost" size="icon" data-testid="notifications-btn"><Bell size={18} /></Button>
              <div className="md:hidden">
                <Button variant="outline" size="sm" onClick={doLogout} data-testid="logout-btn-mobile"><LogOut size={14} /></Button>
              </div>
            </div>
          </div>
        </header>
        <main className="p-6 lg:p-10 flex-1">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
