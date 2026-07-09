# Property Hubs Group — Product Requirements Document

## Original Problem Statement
Build a complete Enterprise Real Estate ERP + CRM + Public Website named **Property Hubs Group** — a commercial SaaS-quality platform for 50–100 staff, multiple branches, thousands of customers/properties/leads/transactions. Modules requested: 12 RBAC roles, Dashboard, CRM (Leads, Customers, Properties), Staff, Finance, Legal, Reports, Public Website, Integrations (WhatsApp, Email, SMS, Google Maps, Cloudinary), Security (JWT + refresh, RBAC, audit logs, rate limiting), Dark/Light mode, tables + filters + export.

## User Choices Confirmed
- Stack: React (CRA) + FastAPI + MongoDB (deviating from Next.js/NestJS/PostgreSQL/Prisma spec due to environment constraint)
- Scope: Functional MVP first
- Integrations (v1): WhatsApp click-to-chat, Google Maps embed, image URLs (object storage deferred)
- Auth: JWT + httpOnly cookies with refresh token
- Seed: Super Admin `superadmin@propertyhubs.com` / `Admin@123`

## Architecture
- **Backend**: FastAPI + Motor (async MongoDB). All routes under `/api`. JWT (HS256, 8h access + 7d refresh) stored as httpOnly cookies (SameSite=None Secure) with Bearer fallback. Bcrypt password hashing. Brute-force lockout via `login_attempts` collection keyed on X-Forwarded-For + email. Startup seeds Super Admin + 6 demo properties, creates indexes on `users.email` (unique), `login_attempts.identifier`, `properties.city/listing_type`, `leads.stage`.
- **Frontend**: React 19 + React Router 7 + Tailwind + Shadcn UI. Two route trees: Public (`/`, `/buy`, `/rent`, `/commercial`, `/property/:id`, `/about`, `/contact`) and Admin (`/admin/*` guarded by `ProtectedRoute` + `AdminLayout`).
- **Design**: Primary `#0F4C81` (brand blue), accent `#D4AF37` (champagne gold). Cormorant Garamond (display) + Outfit (body). Glassmorphism nav, grain textures, ambient shadows.

## Implemented (v1 — 2026-07-09)
- Auth: register, login, logout, me, refresh (cookie-based, X-Forwarded-For-aware brute force protection)
- Public Website: Home (hero + featured + pillars + CTA), Buy/Rent/Commercial listings with filters, Property Detail (image gallery, amenities, nearby, Google Maps embed, sticky inquiry form + Call/WhatsApp CTAs), About, Contact
- Public inquiry endpoint auto-creates leads with source=`website`
- Admin ERP: Login screen (split-hero design), Dashboard (6 KPI stat cards, lead pipeline bar chart, property-mix pie chart, recent-leads table), Properties CRUD, Leads CRUD (with pipeline stages), Customers CRUD (5 types), Staff CRUD (12-role RBAC gated to super_admin/admin/manager/hr), Settings (profile/roles/integrations/branding)
- 12 roles + role-based endpoint guards (Sales Executives see only assigned leads)
- Seeded 6 luxury demo properties across Mumbai/Goa/Karjat
- 23/23 backend pytest tests passing; frontend Playwright e2e all-green

## Personas
1. **Super Admin (owner/CTO)** — manages branches, users, permissions, backups.
2. **Sales Executive** — logs leads, updates pipeline, edits assigned property listings.
3. **HR / Accountant** — manages staff records and (v2) finance.
4. **Public Visitor / Buyer** — browses listings and submits inquiries.

## Prioritized Backlog
### P0 (next iteration)
- Property image upload via Emergent object storage
- Email notifications on inquiry (Resend/SendGrid)
- Finance module: Payments, Receipts, Invoices, Commission
- Legal module: Sale/Rent Agreement PDF generation
- Reports module: Revenue, Lead, Sales, Attendance, Branch reports
- Fine-grained permissions editor
- Lead ownership enforcement on PUT/DELETE for sales_executive

### P1
- Attendance & Leave management for staff
- WhatsApp Business API (beyond click-to-chat)
- Blog / Gallery / Testimonials / FAQ / Career / Projects pages on public site
- SEO: sitemap.xml, robots.txt, schema.org for property listings
- Export tables to PDF / Excel
- Multi-branch data segregation
- Dark mode toggle in header
- CSRF double-submit token on state-changing endpoints

### P2
- AI lead scoring, AI property description writer, AI chatbot
- Android / iOS app
- Franchise / Multi-company support
- Payroll automation
- Audit logs UI + database backup/restore controls
