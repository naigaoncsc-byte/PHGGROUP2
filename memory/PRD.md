# Property Hubs Group — PRD

## Original Problem
Build a complete Enterprise Real Estate ERP + CRM + Public Website ("Property Hubs Group") — a commercial SaaS-quality platform capable of handling 50-100 staff, multi-branch, thousands of properties/customers/leads.

Original spec: Next.js + NestJS + PostgreSQL. **Adapted to available platform: React + FastAPI + MongoDB (agreed with user).**

Branding: Primary Blue #0F4C81, White, Light/Dark Gray. Style: premium, corporate, glassmorphic accents, rounded cards.

## User Personas
- **Super Admin / Admin**: full access, seeds all data, RBAC, branches, all reports
- **Manager / Team Leader**: team scope on leads/customers
- **Sales Executive / Telecaller**: only own leads
- **HR / Accountant / Legal / Document Executive / Reception**: departmental scope
- **Customer** (via public site): browses, submits inquiries, schedules visits

## Architecture
- **Backend**: FastAPI + Motor (async MongoDB). All routes under `/api`. JWT auth with httpOnly cookies (SameSite=None, Secure), bcrypt password hashing, brute-force lockout (5 attempts / 15 min), refresh token flow, role-based dependencies.
- **Frontend**: React 19 + React Router 7 + Tailwind + shadcn/ui + Recharts + Framer Motion + Sonner. AuthContext with `withCredentials`. Split into Public Layout (marketing site) and Admin Layout (ERP portal).
- **DB**: MongoDB collections — `users`, `login_attempts`, `properties`, `leads`, `customers`, `staff`.
- **Seed on startup**: super admin user + 6 demo properties (villa, penthouse, office, plot, shop, apartment across Mumbai/Goa/Karjat).

## Core Requirements (static)
Auth + RBAC · Dashboard · Properties CRUD · Leads pipeline · Customers · Staff · Public Website · Public inquiry form → auto-CRM · Google Maps embed · WhatsApp/Call CTAs · Responsive · Light/Dark ready

## What's implemented (as of 2026-07-09)
- [x] **JWT auth**: register/login/logout/me/refresh with httpOnly cookies + brute-force lockout
- [x] **Seeded super admin**: superadmin@propertyhubs.com / Admin@123
- [x] **12 roles constant** with role-based route guards (`require_role`)
- [x] **Properties API**: public read + filtered list (listing_type, property_type, city, featured, search), admin CRUD, 6 demo listings seeded
- [x] **Leads API**: pipeline stages (new → contacted → qualified → site_visit → negotiation → converted/lost), scoped by sales_executive
- [x] **Public Inquiry endpoint**: `/api/inquiries` (no auth) creates lead automatically
- [x] **Customers API**: buyer/seller/tenant/investor/owner types
- [x] **Staff API**: restricted to super_admin/admin/hr/manager
- [x] **Dashboard stats API**: totals, pipeline breakdown, property mix, revenue estimate, recent leads
- [x] **Public Website**: Home (hero, search, featured, pillars, CTA), Buy/Rent/Commercial listing with filters, Property Detail (gallery, amenities, Google Maps iframe, sticky inquiry form, WhatsApp + Call CTAs, schedule visit), About, Contact
- [x] **Admin Portal**: Login, Dashboard with KPI tiles + BarChart pipeline + PieChart property mix + recent leads, Properties table w/ CRUD dialog, Leads Kanban board + list view, Customers table, Staff table, Settings
- [x] Design system: Cormorant Garamond display + Outfit body, brand palette, glassmorphism, grain texture, hover-lift micro-interactions
- [x] Backend tests: 23/23 passing (auth, CRUD, RBAC, brute-force lockout, dashboard, inquiries)

## Prioritized Backlog

### P0 — Blocking for enterprise launch
- [ ] File uploads for property images/videos/floor plans/documents (Emergent object storage integration)
- [ ] Finance module: Payments, Receipts, Expenses, Invoices, Commission, GST, Salary
- [ ] Legal module: Sale/Rent/Leave-License agreement PDF generation (with stamp duty & registration charges calculators)
- [ ] Reports: Revenue / Lead / Sales / Property / Attendance / Finance / Branch / Manager reports with export (PDF, Excel)
- [ ] Attendance & Leave management module

### P1 — High value
- [ ] Email notifications (Resend/SendGrid) for new inquiries + assignment alerts
- [ ] Advanced role-permissions editor (Super Admin only)
- [ ] Branches management (multi-branch CRUD, users scoped by branch)
- [ ] Property Videos & Floor Plans (upload + preview)
- [ ] Follow-up scheduler with reminders on Dashboard
- [ ] Blog / FAQ / Testimonials / Gallery / Projects / Services / Career / Privacy / Terms — remaining marketing pages
- [ ] SEO: sitemap.xml, robots.txt, structured data (Schema.org RealEstateListing)
- [ ] Global Search (Ctrl+K)
- [ ] Dark mode toggle (base tokens already in place)

### P2 — Future-ready
- [ ] AI Lead Scoring (Claude Sonnet or GPT-5.2 via emergentintegrations)
- [ ] AI Property Description generator
- [ ] AI Chatbot for public site
- [ ] WhatsApp Business API automation
- [ ] Multi-company / Franchise management
- [ ] Audit Logs & Backup/Restore utilities
- [ ] Android/iOS apps

## Next Tasks
1. Wire object storage for image uploads (drag-and-drop in property dialog)
2. Build Finance + Legal modules with PDF generation
3. Attendance/Leave module + Staff performance dashboard
4. Email notifications on new inquiry + lead assignment
5. Complete marketing pages (Blog, Testimonials, Career, Privacy/Terms)

## Test Credentials
- Super Admin: `superadmin@propertyhubs.com` / `Admin@123`
