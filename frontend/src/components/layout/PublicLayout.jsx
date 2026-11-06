import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { useEffect, useState } from "react";
import { Menu, X, Phone, Mail } from "lucide-react";
import { Button } from "@/components/ui/button";
import { COMPANY, telLink } from "@/lib/company";

const nav = [
  { to: "/", label: "Home" },
  { to: "/properties", label: "Properties" },
  { to: "/buy", label: "Buy" },
  { to: "/rent", label: "Rent" },
  { to: "/commercial", label: "Commercial" },
  { to: "/about", label: "About" },
  { to: "/enquiry", label: "Enquiry" },
  { to: "/contact", label: "Contact" },
];

export default function PublicLayout() {
  const [open, setOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const loc = useLocation();
  const solid = scrolled || loc.pathname !== "/";

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 20);
    onScroll();
    window.addEventListener("scroll", onScroll);
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  useEffect(() => { setOpen(false); window.scrollTo(0, 0); }, [loc.pathname]);

  return (
    <div className="min-h-screen flex flex-col bg-background">
      <header
        data-testid="public-header"
        className={`fixed inset-x-0 top-0 z-50 transition-colors ${
          solid ? "glass shadow-[0_8px_32px_rgba(15,76,129,0.08)]" : "bg-transparent"
        }`}
      >
        <div className="max-w-7xl mx-auto px-5 lg:px-10 h-16 flex items-center justify-between">
          <Link to="/" className="flex items-center gap-2.5 group" data-testid="brand-link">
            <div className="grid place-items-center h-11 w-14 rounded-md bg-white overflow-hidden"><img src="/brand/logo.png" alt="Property Hub Group" className="h-full w-full object-contain" data-testid="brand-logo" /></div>
            <div className="leading-none">
              <div className={`font-display text-lg ${solid ? "text-foreground" : "text-white"} tracking-tight`}>Property Hub</div>
              <div className={`text-[10px] uppercase tracking-[0.28em] ${solid ? "text-brand" : "text-gold-light"}`}>Group</div>
            </div>
          </Link>

          <nav className="hidden md:flex items-center gap-1">
            {nav.map((n) => (
              <NavLink
                key={n.to}
                to={n.to}
                end={n.to === "/"}
                data-testid={`nav-${n.label.toLowerCase()}`}
                className={({ isActive }) =>
                  `px-3.5 py-2 text-sm rounded-md transition ${
                    isActive
                      ? solid ? "text-brand font-semibold" : "text-white font-semibold"
                      : solid ? "text-foreground/70 hover:text-brand" : "text-white/85 hover:text-white"
                  }`
                }
              >
                {n.label}
              </NavLink>
            ))}
          </nav>

          <div className="hidden md:flex items-center gap-2">
            <a href={telLink()} className={`text-sm ${solid ? "text-foreground/80" : "text-white/85"} hover:text-gold transition`} data-testid="call-cta">
              <Phone className="inline w-4 h-4 mr-1" />{COMPANY.phone}
            </a>
            <Link to="/admin/login" data-testid="staff-login-cta">
              <Button size="sm" className="bg-brand hover:bg-brand-600 text-white rounded-full px-4">Staff Login</Button>
            </Link>
          </div>

          <button className={`md:hidden ${solid ? "text-foreground" : "text-white"}`} onClick={() => setOpen(!open)} data-testid="mobile-menu-toggle">
            {open ? <X /> : <Menu />}
          </button>
        </div>

        {open && (
          <div className="md:hidden glass border-t border-border">
            <div className="px-5 py-4 flex flex-col gap-1">
              {nav.map((n) => (
                <NavLink key={n.to} to={n.to} end={n.to === "/"} className="py-2.5 text-foreground/85 hover:text-brand" data-testid={`mnav-${n.label.toLowerCase()}`}>
                  {n.label}
                </NavLink>
              ))}
              <Link to="/admin/login" className="mt-2">
                <Button className="w-full bg-brand text-white">Staff Login</Button>
              </Link>
            </div>
          </div>
        )}
      </header>

      <main className="flex-1 pt-16">
        <Outlet />
      </main>

      <footer className="bg-[#06213E] text-white/85 mt-24">
        <div className="max-w-7xl mx-auto px-5 lg:px-10 py-16 grid md:grid-cols-4 gap-10">
          <div className="md:col-span-2">
            <div className="flex items-center gap-2.5">
              <div className="grid place-items-center h-14 w-20 rounded-md bg-white overflow-hidden p-1"><img src="/brand/logo.png" alt="Property Hub Group" className="h-full w-full object-contain" /></div>
              <div>
                <div className="font-display text-2xl">Property Hub Group</div>
                <div className="text-[10px] uppercase tracking-[0.32em] text-gold-light">Estate • Advisory • Investment</div>
              </div>
            </div>
            <p className="mt-6 max-w-md text-white/60 leading-relaxed">
              An integrated real estate firm curating exceptional homes, commercial spaces and investment
              opportunities across India's most sought-after addresses.
            </p>
          </div>

          <div>
            <div className="text-xs uppercase tracking-[0.24em] text-gold-light mb-4">Explore</div>
            <ul className="space-y-2 text-sm">
              {nav.map((n) => (
                <li key={n.to}><Link to={n.to} className="text-white/70 hover:text-white">{n.label}</Link></li>
              ))}
            </ul>
          </div>

          <div>
            <div className="text-xs uppercase tracking-[0.24em] text-gold-light mb-4">Get in touch</div>
            <ul className="space-y-2 text-sm text-white/70">
              <li className="flex items-center gap-2"><Phone size={14} /> {COMPANY.phone}</li>
              <li className="flex items-center gap-2"><Mail size={14} /> {COMPANY.email}</li>
              <li>{COMPANY.address.line1},<br/>{COMPANY.address.line2},<br/>{COMPANY.address.line3}</li>
            </ul>
          </div>
        </div>
        <div className="border-t border-white/10">
          <div className="max-w-7xl mx-auto px-5 lg:px-10 py-5 flex flex-col sm:flex-row justify-between gap-2 text-xs text-white/50">
            <div>© {new Date().getFullYear()} {COMPANY.name}. All rights reserved.</div>
            <div className="flex gap-5 flex-wrap">
              <span>{COMPANY.rera}</span>
              <span>{COMPANY.cin}</span>
            </div>
          </div>
        </div>
      </footer>
    </div>
  );
}
