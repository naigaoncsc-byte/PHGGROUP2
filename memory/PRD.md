# Property Hubs Group — Product Requirements Document

## Original Problem Statement
Build a complete Enterprise Real Estate ERP + CRM + Public Website named **Property Hubs Group** — a commercial SaaS-quality platform for 50–100 staff, multiple branches, thousands of customers/properties/leads/transactions. Modules requested: 12 RBAC roles, Dashboard, CRM (Leads, Customers, Properties), Staff, Finance, Legal, Reports, Public Website, Integrations (WhatsApp, Email, SMS, Google Maps, Cloudinary), Security (JWT + refresh, RBAC, audit logs, rate limiting), Dark/Light mode, tables + filters + export.

## User Choices Confirmed
- Stack: React (CRA) + FastAPI + MongoDB
- Auth: JWT + httpOnly cookies with refresh token
- Seed: Super Admin `admin@propertyhubs.com` / `PhG@2026#Launch!7Q`
- WhatsApp click-to-chat, Google Maps embed, Cloudinary/URL images

## Architecture
- **Backend**: FastAPI + Motor (async MongoDB). All routes under `/api`. JWT (HS256) as httpOnly cookies (SameSite=None Secure). Bcrypt. Brute-force lockout. server.py = 2,780+ lines (needs router-split before Finance/Chat).
- **Frontend**: React 19 + React Router 7 + Tailwind + Shadcn UI. Public routes + Admin routes behind `ProtectedRoute` + `AdminLayout`.
- **Design**: Primary `#0F4C81` (brand blue), accent `#D4AF37` (champagne gold). Cormorant Garamond + Outfit.

## Implemented (running list — see CHANGELOG for dates)
- Auth (JWT httpOnly cookies + brute-force lockout, Change Password UI)
- 12-role RBAC + per-user fine-grained permission overrides
- Public Website: Home, Buy/Rent/Commercial, Property Detail (gallery, map, sticky inquiry), About, Contact, Enquiry
- Admin ERP: Dashboard, Properties, Leads, Customers, Staff, Reports, Legal, WhatsApp Templates, Users, Permissions, Recycle Bin, Settings
- Properties: Owner name/mobile, Sourcing manager fields
- Leads & Customers: Soft-delete, Excel import, Call History logs, strict 10-digit phone validation
- Reports: Staff performance, date/branch filters, full JSON export, Lead import
- Legal Module: Sale Agreement PDF, Rent + Leave & License agreements with mobile fields and Renewal Date alerts on Dashboard
- Calendar page `/admin/calendar` with follow-ups
- 100% mobile-responsive admin (hamburger + Sheet drawer)

### Feb 2026 (this fork — Productivity Suite)
- **Tasks** (`/admin/tasks`): priority (low/med/high), due date via shadcn DatePicker, status (open/in_progress/done), assignee, toggle-done checkbox, overdue flag, status filter
- **Todos** (`/admin/todos`): personal per-user quick list, toggle + delete, open/done counters
- **Meetings** (`/admin/meetings`): date/time/duration/location/online link/agenda/notes/status, status filter, card grid view
- **Notes** (`/admin/notes`): sticky-note UI, 6 colours, tag chips, pin-to-top, debounced search, per-user private
- **Dashboard widgets**: "Open tasks" (top 5) + "Upcoming meetings" (top 5) with "View all" deep-links
- Sidebar: 4 new entries (Tasks / To-Do / Meetings / Notes)

### Feb 2026 (this fork — Lead Follow-up CRM Suite)
- **Lead Detail** (`/admin/leads/:id`) with 5 tabs: Overview, Follow-ups, Site Visits, Comms, Timeline
- **Auto Lead Code** (LD-1001+) via Mongo counter
- **Duplicate Detection** by phone with force-create option
- **Lead Aging Badges** (0-3 emerald, 4-7 sky, 8-15 amber, 16-30 orange, 30+ red)
- **Bulk Actions** on leads: bulk-assign, bulk-status, bulk-message (broadcast to comm log)
- **Follow-ups Module** (`/admin/follow-ups`) with scope tabs (Overdue/Today/Tomorrow/Upcoming/All)
- **Site Visits Module** (`/admin/site-visits`) with auto-Google-Maps URL
- **Communications Log** per lead (call/whatsapp/sms/email/note) with auto stage bump new→contacted
- **Lead Timeline** (`/leads/{id}/timeline`) auto-logs create/status/assigned/followup/site_visit/comm/bulk
- **Dashboard Leaderboard**: top staff by conversion this month
- **Dashboard Smart Alerts**: birthdays today, anniversaries today, 24h stale escalations
- **Reports**: Monthly conversions line chart (last 6 months) + Missed Follow-ups panel
- Lead form fields added: `dob`, `anniversary_date`, `city`, `property_type`
- Backend: `/api/tasks`, `/api/todos`, `/api/meetings`, `/api/notes`, `/api/productivity/summary`, `/api/schedules`
- Suppressed ResizeObserver dev overlay pointer interception in `index.js`
- Testing: iteration_17.json → 6/6 backend + 26/26 frontend PASSED

### Feb 2026 (this fork — Legal Quotation + WhatsApp Share)
- Backend: `_generate_quotation_pdf` / `_generate_quotation_docx` (reportlab + python-docx)
- Legal.jsx: Client Quotation section inside New Agreement dialog (8 fields + docs list + live total)
- Endpoints: `POST /api/legal/quotation/preview.pdf|.docx`, `GET /api/legal/agreements/{aid}/quotation.pdf|.docx`
- **WhatsApp share flow (Feb 22)** — Bug-fixed missing FileText/MessageCircle imports (was crashing Legal.jsx)
  - Backend: `shared_files` mongo collection + `/app/backend/shared_files/` disk storage (7-day TTL)
  - `POST /api/legal/quotation/share {share_format: pdf|docx}` → returns public share URL
  - `POST /api/legal/agreements/{aid}/share {kind: agreement_pdf|quotation_pdf|quotation_docx}`
  - `GET /api/legal/shared/{token}` — **no auth**; K8s-ingress-aware base URL via x-forwarded-host
  - Frontend: "WhatsApp" button in Quotation section + WhatsApp icon in each agreement row
  - Small dialog: +91 prefix, 10-digit phone (pre-filled from Party 2 mobile), PDF/Word toggle
  - Click → generates share link, opens `wa.me/91<num>?text=<message with link>` in new tab
- **Agreement form simplification (Feb 22)**
  - Added `"manual"` agreement_type (prefix PHG/MN/YYYY/####) — for saving without any type-specific rules
  - Removed Commercial terms + Witness 1/2 sections; addresses / consideration now all optional server-side
  - Quotation section: "Calculate on" selector (higher / agreement / government value) → shows live Base value
  - Stamp duty & Regn. fee: 1%–10% dropdown (or Manual %) — auto-computes value from Base × %
  - PDF now prints "(5% of base)" annotation next to the row when % is chosen
- **Custom Agreement Types + Party Details Quotation PDF (Feb 22)**
  - New collection `custom_agreement_types` with `{name, slug}` + endpoints `GET/POST/DELETE /api/legal/custom-types`
  - `AgreementIn.agreement_type: str` (accepts any custom slug e.g. `gift_deed`, `release_deed`, `sale_deed`)
  - `_next_agreement_no` derives 2-letter prefix from custom name (Gift Deed → `PHG/GD/YYYY/####`)
  - Frontend: Type dropdown lists built-ins + Saved Types; inline "Add type" input creates & selects a new type immediately
  - Property section relabelled: `Built-up Area (sq mtr)` + `Ready Reckoner Value (Rs. / sq mtr)`
  - Auto-compute: `Government value = area × RRV` (live), shown with green "auto" badge
  - New quotation PDF layout — brand-blue header band, gold accent bars, PURCHASER + SELLER blocks with `1) 2) 3)` lines, DETAILS OF PREMISES block, numbered PARTICULARS table, gold TOTAL row, DOCUMENTS REQ. block, MahaRERA subtitle. Uses Liberation Sans TTF for Unicode bullets. Same structure mirrored in DOCX.
  - **"New quotation" button** (Feb 23) — added next to "New agreement" on the Legal page. Opens the same dialog in `quotationMode`: title "New quotation", auto-scrolls to the quotation section, footer shows only PDF · Word · WhatsApp · Close (Generate & save hidden), "Additional / custom clauses" hidden.
  - **Shree Samarath Consultancy branding + ad image (Feb 23)**
    - PDF title changed to **PARTY DETAILS** with company **SHREE SAMARATH CONSULTANCY** (MahaRERA A031242502842)
    - Gold contact strip: `MOBILE · NAIGAON EAST — 9209463396 | PALGHAR EAST — 9225390911`
    - Signature line updated to "Authorised Signatory · Shree Samarath Consultancy"
  - **Quotation PDF v5 — Warm beige/cream theme + Saved Quotations (Feb 23)**
    - Full palette swap from orange to warm beige/cream: rich brown `#8B6F47` headers, warm tan `#D4A574` accents, light cream `#FDF8F0` backgrounds, tan-gold `#E5D2B7` contact strip, dark brown `#5D4A2C` text. Matches user's reference picture.
    - **Saved Quotations** — new `quotations` collection with `quotation_no` (`PHG/QT/YYYY/####`), `status` (draft/sent/accepted/rejected/converted), `quotation_total`, timestamps
    - Endpoints: `POST /api/legal/quotations` · `GET /api/legal/quotations` · `GET /api/legal/quotations/{qid}` · `PATCH /api/legal/quotations/{qid}/status` · `DELETE /api/legal/quotations/{qid}` · `GET /api/legal/quotations/{qid}/pdf|docx` · `POST /api/legal/quotations/{qid}/share`
    - Frontend: **Agreements | Quotations** tab switcher at the top of the Legal page. New "Save quotation" button in quotation-mode footer (brand blue, next to PDF/Word/WhatsApp). Quotations table shows quotation number, client, property, total, date, colored status dropdown, and Download/WhatsApp/Delete actions.
  - `AgreementIn.agreement_type: str` (accepts any custom slug e.g. `gift_deed`, `release_deed`, `sale_deed`)
  - `_next_agreement_no` derives 2-letter prefix from custom name (Gift Deed → `PHG/GD/YYYY/####`)
  - Frontend: Type dropdown lists built-ins + Saved Types; inline "Add type" input creates & selects a new type immediately
  - Property section relabelled: `Built-up Area (sq mtr)` + `Ready Reckoner Value (Rs. / sq mtr)`
  - Auto-compute: `Government value = area × RRV` (live), shown with green "auto" badge
  - New quotation PDF layout — brand-blue header band, gold accent bars, PURCHASER + SELLER blocks with `1) 2) 3)` lines, DETAILS OF PREMISES block, numbered PARTICULARS table, gold TOTAL row, DOCUMENTS REQ. block, MahaRERA subtitle. Uses Liberation Sans TTF for Unicode bullets. Same structure mirrored in DOCX.
- Legal.jsx: Client Quotation section inside New Agreement dialog (8 fields + docs list + live total)
- Endpoints: `POST /api/legal/quotation/preview.pdf|.docx`, `GET /api/legal/agreements/{aid}/quotation.pdf|.docx`
- **WhatsApp share flow (Feb 22)** — Bug-fixed missing FileText/MessageCircle imports (was crashing Legal.jsx)
  - Backend: `shared_files` mongo collection + `/app/backend/shared_files/` disk storage (7-day TTL)
  - `POST /api/legal/quotation/share {share_format: pdf|docx}` → returns public share URL
  - `POST /api/legal/agreements/{aid}/share {kind: agreement_pdf|quotation_pdf|quotation_docx}`
  - `GET /api/legal/shared/{token}` — **no auth**; K8s-ingress-aware base URL via x-forwarded-host
  - Frontend: "WhatsApp" button in Quotation section + WhatsApp icon in each agreement row
  - Small dialog: +91 prefix, 10-digit phone (pre-filled from Party 2 mobile), PDF/Word toggle
  - Click → generates share link, opens `wa.me/91<num>?text=<message with link>` in new tab
  - Verified end-to-end via curl: PDF 3045B, DOCX 37KB, agreement PDF 6037B, public link works without cookie

## Personas
1. Super Admin — branches, users, permissions, backups
2. Sales Executive — leads pipeline, assigned properties
3. HR / Accountant — staff, finance (v2)
4. Public Visitor — browse + inquire

## Prioritized Backlog

### P0 (next iteration)
- **Chat / Internal messaging** (image-approved feature; user explicitly next in queue)
- Property image upload via Emergent object storage
- Refactor `server.py` (2,780 lines) into `routes/` before Finance/Chat drops in

### P1
- Finance module: Payments, Receipts, Expenses, Commission, GST, Invoices, Salary
- Email notifications on inquiry (Resend/SendGrid — needs API key)
- Expanded Legal PDFs: Rent + Leave & License full PDF (currently only data + renewal alerts)
- Attendance & Leave management for staff
- WhatsApp Business API (beyond click-to-chat)

### P2
- Blog / Gallery / Testimonials / FAQ / Career / Projects pages on public site
- SEO: sitemap.xml, robots.txt, schema.org
- Export tables to PDF / Excel
- Multi-branch data segregation, Dark mode toggle
- CSRF double-submit token
- AI lead scoring, AI property description writer, AI chatbot
- Payroll automation, Audit logs UI, DB backup/restore controls
