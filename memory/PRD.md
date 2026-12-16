# Property Hub Group — Product Requirements Document

## Original Problem Statement
Build a complete Enterprise Real Estate ERP + CRM + Public Website named **Property Hub Group** — a commercial SaaS-quality platform for 50–100 staff, multiple branches, thousands of customers/properties/leads/transactions. Modules requested: 12 RBAC roles, Dashboard, CRM (Leads, Customers, Properties), Staff, Finance, Legal, Reports, Public Website, Integrations (WhatsApp, Email, SMS, Google Maps, Cloudinary), Security (JWT + refresh, RBAC, audit logs, rate limiting), Dark/Light mode, tables + filters + export.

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
  - **Quotation PDF v7 — Very light Pink+Orange theme + Soft-Delete Trash (Feb 23)**
    - Full palette swap to pink+orange pastels: pink-500 `#EC4899` header bands, orange-400 `#FB923C` » accents, orange-300 `#FDBA74` light peach TOTAL row, rose-100 `#FFE4E6` contact strip, rose-50 backgrounds, orange-100 alt rows, pink-900 `#831843` deep text. Soft and elegant.
    - **Soft delete for quotations** — Any staff DELETE on a quotation now sets `deleted_at` and moves it to a Super Admin trash. Endpoints: `GET /api/legal/quotations/trash` (super_admin only), `POST /api/legal/quotations/{qid}/restore` (super_admin only), `DELETE /api/legal/quotations/{qid}?permanent=true` (super_admin only). Regular list endpoint filters out soft-deleted docs.
    - Frontend: new **🗑 Trash** tab visible only to Super Admin. Shows quotation no., client, property, total, deleted-by, deleted-at, with **Restore** and permanent-delete actions. Tab counts update after every delete/restore.
  - `AgreementIn.agreement_type: str` (accepts any custom slug e.g. `gift_deed`, `release_deed`, `sale_deed`)
  - `_next_agreement_no` derives 2-letter prefix from custom name (Gift Deed → `PHG/GD/YYYY/####`)
  - Frontend: Type dropdown lists built-ins + Saved Types; inline "Add type" input creates & selects a new type immediately
  - Property section relabelled: `Built-up Area (sq mtr)` + `Ready Reckoner Value (Rs. / sq mtr)`
  - Auto-compute: `Government value = area × RRV` (live), shown with green "auto" badge
  - New quotation PDF layout — brand-blue header band, gold accent bars, PURCHASER + SELLER blocks with `1) 2) 3)` lines, DETAILS OF PREMISES block, numbered PARTICULARS table, gold TOTAL row, DOCUMENTS REQ. block, MahaRERA subtitle. Uses Liberation Sans TTF for Unicode bullets. Same structure mirrored in DOCX.

### Sep 2026 (this fork — Sale Bill / Invoice Module + Object Storage)
- **Emergent Object Storage migration** — `shared_files` no longer written to pod disk. `_store_shared_file` uploads bytes via `_put_object` (session-scoped storage_key from `/objstore/api/v1/storage/init`, lazy + startup init, 404 → force re-init once). `GET /api/legal/shared/{token}` serves from object storage with legacy local-disk fallback. `EMERGENT_LLM_KEY` added to backend/.env.
- **Company Settings DB** — `db.settings {_id:"company"}` with company_name, office_address, mobile, email, website, rera_number, bill_terms. Endpoints `GET/PATCH /settings/company`. Nothing hard-coded on bills — header reads from this. Frontend: `CompanySettingsCard` on `/admin/settings`.
- **Sale Bill / Invoice module** (`bills` collection, `PH/SALE/YYYY/####` auto-number with manual override):
  - Endpoints: `POST/GET/PATCH/DELETE /api/bills`, `GET /api/bills/{id}`, `POST /api/bills/{id}/duplicate`, `GET /api/bills/{id}/pdf`, `POST /api/bills/preview-pdf`, `POST /api/bills/{id}/share` (WhatsApp public link)
  - Filters on list: customer, builder, project, flat, bill_no, date_from/date_to, payment_status
  - Server-enforced auto-calc `_bill_compute`: brokerage_amt = %×agreement, final_payable = brokerage+doc+other+tax−discount, balance_amount = total−booking−down−loan, balance_due = final−received, payment_status auto (paid/partially_paid/unpaid)
  - Professional A4 PDF `_generate_bill_pdf`: navy/gold Property Hub header (name, Real Estate Consultant, MahaRERA, contact line from settings), BILL/INVOICE meta strip, Customer/Builder/Property/Transaction section tables, PARTICULARS charges table with gold FINAL PAYABLE row, PAYMENT details with status, triple-RERA info line, T&C block (from company settings), 3-way signature row (Customer / Company Stamp / Authorized Signatory)
  - Frontend: `/admin/bills` (history list + filters + 7 row actions: View/Edit/Duplicate/Print/Download/WhatsApp/Delete), `/admin/bills/new` + `/admin/bills/:id/edit` (full-page form with live auto-calc fields, Preview/Save/Print/Download/WhatsApp buttons, `?view=1` read-only mode), sidebar nav "Sale Bill / Invoice" added to AdminLayout
  - Verified: bill_no PH/SALE/2026/0001-0003, brokerage 1%×55L=55,000, final 79,900, status auto partially_paid→paid, filters, duplicate, PDF 2-page render, public share URL works without auth via object storage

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

### Sep 2026 (Dynamic Public Website & Admin Control Modules)
- Backend CRUD: `/api/website/branches|flats|services|documents`, `GET/PATCH /api/settings/site`, unified `GET /api/public/homepage`. Flats store Base64 images in Mongo (user request, 1 MB × 12).
- Frontend: `/admin/website` (5 tabs: Branches, Flats, Services, Required Docs, Site Content); `Home.jsx` redesigned (Light Pink + Orange brand theme, featured-first flats then latest). Tested 17/17 (iteration_18.json).
- **Bug fix**: `PropertyCard` was dropped from redesigned `Home.jsx` → build error in `PropertyList.jsx` (/buy, /rent, /commercial). Extracted to `/app/frontend/src/components/PropertyCard.jsx`; import updated. Verified /buy renders 9 cards.

### Sep 2026 (Unified Task Tracker — replaces old Tasks + To-Do pages)
- User choices: replace both `/admin/tasks` & `/admin/todos` with one Task Tracker at `/admin/tasks` (todos redirect); statuses Not Started / In Progress / Delegated / Overdue(auto) / Completed (no Cancelled); reopen = super_admin/admin/manager (or `tasks.edit` permission); kept in `server.py` (user declined router split); added `tasks` module to Permissions matrix so admin can grant rights.
- Backend (`server.py` "# ---------- Task Tracker"): `_has_perm()` effective permission helper (override > stored matrix > defaults); `GET /tasks/meta`, `GET /tasks/related-search`, `GET /tasks` (tab/q/priority/status/category/assigned_to/due_from/due_to/sort/order → items + counts), `GET /tasks/export.xlsx`, `POST/PUT/DELETE /tasks`, `PATCH /tasks/{id}/status|complete|reopen`, `GET /tasks/{id}`. IST via `ZoneInfo("Asia/Kolkata")`; due_date+due_time overdue check. Timestamped `history[]` (created/edited/reassigned/status_changed/completed/reopened). Startup `_migrate_todos_to_tasks()` folded legacy `todos` into `tasks` (idempotent via `migrated_task_id`) and normalised open/done→not_started/completed. `/productivity/summary` now counts from `tasks`.
- Frontend: `pages/admin/TaskTracker.jsx` + `components/tasks/{taskMeta.js,TaskFormDialog,TaskTable (desktop table + mobile cards),TaskFilters,TaskHistoryDialog}`. Header cards styled after user's spreadsheet reference (lavender title, mint Today's Date, pastel count cards, pink table band). Inline priority/status/assignee selects, sortable headers, dd-mm-yyyy dates, Excel export. Dashboard "Open tasks" widget repointed. Old `Tasks.jsx`/`Todos.jsx` deleted.
- Tested: iteration_19.json — 15/15 backend pytest + full frontend flows (add → In Progress → complete → Completed tab → reopen → back; persists after refresh; RBAC for sales_executive; mobile 390px no overflow).

### Sep 2026 (Website Listings module — Add Property / Manage Properties / public search)
- User choices: brand-new module (legacy `/admin/properties` + `/buy` `/rent` untouched); photos uploaded from device → **Emergent Object Storage**; access via new `listings` module in Permissions matrix (super admin grants); homepage Featured now pulls from published listings (fallback to legacy website_flats when none).
- Backend (`server.py` "# ---------- Property Listings"): `listings` collection, `ListingIn` (title, type flat|shop|bungalow|plot|office|other, purpose sale|rent, project/builder, address/location/city, carpet_area, configuration, floor/total_floors, furnishing, parking, possession_status, description, amenities, photos, video_link, price, maintenance_charges, rera_number, featured), status draft|published|unpublished|archived, `listing_code PH-L-0001`. Endpoints: `GET /listings/meta`, `POST /listings/upload` (multipart, jpg/png/webp ≤8 MB → object storage, served via public `GET /listings/media/{token}` w/ immutable cache), `GET/POST /listings` (`?publish=true`), `GET/PUT /listings/{id}` (`?publish=true|false`), `PATCH /listings/{id}/status`, `DELETE` (super_admin), public `GET /public/listings` (q over location/city/address/project/title, purpose, property_type, min/max_price, sort) + `GET /public/listings/{id}` (published only + similar). Permissions defaults: admin all, manager no archive, team_leader publish, sales_exec drafts only (`_LISTINGS_DRAFT`). `InquiryIn.email` now coerces "" → None.
- Frontend: `/admin/listings` (ManageListings: status tabs w/ counts, search, purpose/type filters, per-row view/edit/publish/unpublish/archive/restore/delete, inline price-change dialog), `/admin/listings/new` + `/admin/listings/:id/edit` (ListingForm full page, Save Draft / Publish / Unpublish, `ListingPhotoUploader` drag-drop w/ cover), Dashboard header "Add Property" + "Manage Properties" buttons, sidebar "Website Listings". Public: nav "Properties" → `/properties` (PropertiesSearch: Buy/Rent toggle, location search w/ city datalist, type, price/rent range, sort, URL-synced, "No properties found" + Clear filters), `/properties/:id` (ListingDetail: gallery, specs, amenities, YouTube embed, map, RERA, enquiry form, similar). Home hero search → `/properties?q=&purpose=`; featured cards link to listing detail.
- Tested: iteration_20.json — 21/21 backend pytest; frontend admin + public flows on desktop & mobile. Two tester findings fixed & self-verified: inquiry without email (422 → OK), hero redirect (confirmed → /properties?q=).

### Sep 2026 (Follow-up CRM rebuild on Lead Pipeline)
- User choices: two-way assignee sync (follow-up assignee → lead.assigned_to; pipeline reassign / bulk-assign → open follow-ups move), stage sync (follow-up stage → lead stage + timeline), header bell = reminders popover, legacy follow-ups migrated (`schema_v: 2`), **Super Admin-only Excel export (month/quarter/year/custom) + import (xlsx/csv)**.
- Backend (`server.py` "LEAD FOLLOW-UP CRM MODULE" ~4500-4900): `FollowUpIn` (lead_id, stage[11 JOURNEY stages], assigned_to, follow_up_date/time IST, priority, type, conversation, next_action, next_follow_up_date/time, status pending|in_progress|completed|missed, phone), `history[]`. Endpoints: `GET /follow-ups/meta`, `GET /follow-ups/reminders` (overdue/today/tomorrow; super_admin all), `GET /follow-ups?scope=today|upcoming|overdue|completed|all&stage&assigned_to&status&date_from&date_to&overdue&q&lead_id` → items+counts, `GET /follow-ups/export.xlsx?period=`, `POST /follow-ups/import`, `GET/POST/PUT/DELETE /follow-ups[/{id}]`, `PATCH /{id}/status|complete`. Helpers `_fu_sync_lead`, `_fu_reassign_for_lead` (called from PUT /leads and bulk-assign), `_migrate_followups_v2` at startup. Managers = super_admin/admin/manager/team_leader see all; others own only.
- Frontend: `pages/admin/FollowUps.jsx` (scope cards, filters incl. overdue toggle + date range + name/phone search, table w/ inline status, complete/edit/history/delete, export/import panel), `components/followups/{FollowUpFormDialog (lead search picker, auto phone/stage/assignee), FollowUpHistoryDialog, ReminderBell (Popover in AdminLayout header), fuMeta.js}`; LeadDetail follow-ups tab uses the new dialog and shows stage/assignee/status/conversation latest-first.
- Tested: iteration_21.json — 28/28 backend pytest + all frontend flows incl. pipeline sync, bell, export/import, mobile.

### Sep 2026 (Data Centre — Super Admin Excel Export/Import for all modules)
- User choices: super_admin only; import = upsert (ID column → unique keys); Reports export-only; Legal & Sale Bills import header rows only; Website Flats photos excluded; no templates.
- Backend (`server.py` "# DATA CENTRE" section before /public/homepage): `DX_SPECS` registry (per collection: label, date_field, unique keys, fields, types, refs staff/lead, readonly, defaults, filter), `DX_GROUPS` (legal → agreements+quotations sheets; website → 4 sheets; reports → 5 computed sheets). Endpoints (all `require_role("super_admin")`): `GET /data/modules`, `GET /data/export.xlsx?module=&period=month|quarter|year|custom|all&date_from&date_to`, `POST /data/import?module=` (xlsx multi-sheet or csv; resolves staff names → ids, lead code/phone → lead; soft-deleted rows excluded from matching; unknown refs reported as row errors).
- Frontend: `components/ExportImportBar.jsx` (renders only for super_admin; period select, custom DatePickers, Export, Import w/ result dialog) placed under the header of Properties, Website Listings, Leads, Site Visits, Meetings, Customers, Staff, Attendance, Leaves, Reports (export-only), Legal, Sale Bills, Website; central `pages/admin/DataCentre.jsx` at `/admin/data` (sidebar "Data Centre", super_admin only).
- Tested: iteration_22.json — 35/35 backend + all frontend flows; two minor matcher hardenings applied afterwards & verified (lead ref without digits no longer catch-all; deleted_at filtered on unique-key match).

### Sep 2026 (Staff Goals module)
- Backend (`server.py` "# STAFF GOALS" before /public/homepage): `goals` collection {staff_id, staff_name, period daily|weekly|monthly|yearly, targets{calls,follow_ups,site_visits,bookings}, start_date, end_date, note, history[]}. Endpoints: `GET /goals/meta`, `GET /goals`, `POST /goals` (multi staff_ids; staff self-only unless super_admin/admin), `PUT/DELETE /goals/{id}`, `GET /goals/dashboard?staff_id&date` (4 periods × 4 metrics: target/achieved/remaining/above/pct/status_label), `GET /goals/records?metric&start&end&staff_id` (underlying records + calculation rule), `GET /goals/monthly?month&staff_id` (vs previous month, change qty/%, all-staff summary, in_progress flag; monthly target falls back to daily×days). Actuals (IST): call_logs by created_by/call_date; follow_ups completed by completed_by/completed_at; site_visits completed by completed_by/completed_at (complete endpoint now stores completed_by); bookings = first `journey_history.to=="booking"` entry per lead (by/at) — PUT /leads and follow-up stage sync now push journey_history.
- Frontend: `/admin/goals` (Goals.jsx: Dashboard w/ staff selector for admins, Manage Goals list + multi-staff form + change history, Monthly Comparison w/ month/staff filters & in-progress badge); `components/goals/{GoalDashboard.jsx (ProgressRow, RecordsDialog, TodayGoalsWidget), GoalsList.jsx, MonthlyComparison.jsx}`; Today's goals widget on /admin dashboard; sidebar "Staff Goals".
- Tested: iteration_23.json — 24/24 backend + frontend flows; mobile overflow fixed & verified (390px scrollWidth == clientWidth).

### Sep 2026 (10-digit mobile validation + property search refinements)
- Backend: `Mobile` / `OptionalMobile` Annotated types (`_normalize_mobile`: strips separators, drops +91/0 prefix, requires exactly 10 digits starting 6-9) applied to LeadIn, CustomerIn, StaffIn, InquiryIn (required) and UserAdminCreate, FollowUpIn, BranchIn (optional). Frontend `api.js` interceptor flattens pydantic 422 `detail` arrays into a readable string; existing `PhoneInput` component now also used on Contact, PropertyDetail, ListingDetail inquiry forms, Follow-up dialog, Website Branches.
- Public `/properties`: new **configuration** filter (1 RK / 1 BHK / 2 BHK / 3 BHK / 4+ BHK → `GET /public/listings?configuration=2bhk`, regex on `configuration` field) and finer **budget ranges** (Under 10 L, 10–20 L, 20–30 L, 30–40 L, 40–50 L, 50–75 L, 75 L–1 Cr, 1–1.5 Cr, 1.5–2 Cr, 2–3 Cr, 3–5 Cr, 5 Cr+; rent 10k steps). URL param `config`. Admin ListingForm configuration input has suggestions datalist (1 RK … 5 BHK).
- Self-tested via curl + screenshots (filters, URL sync, no-results, phone sanitising, mobile layout).
### Nov 2026 (Rebrand: Property Hub Group + logo)
- Company name changed everywhere from "Property Hubs (Group)" → "Property Hub (Group)" in frontend (13 files), backend strings (API title, WA templates, reports, legal COMPANY_INFO, bill defaults, site content defaults) and DB docs (settings, site_settings, wa_templates, website_* , notices). Emails/domains (`propertyhubs.com`) intentionally unchanged.
- Logo: user-uploaded PNG saved to `frontend/public/brand/logo.png` (800×533) + `brand/icon.png` (favicon/apple-touch) and `backend/brand_logo.png` (`BRAND_LOGO_PATH`). Placed in public header + footer, admin sidebar, login page, browser tab icon, and Sale Bill PDF header (white logo badge beside navy header; subtitle now "Real Estate & Legal Consultancy").
- Admin **Inventory → Properties** (`/admin/properties`, legacy collection) got the same filter row: Location select (distinct cities from `GET /properties` → `cities`), Configuration (bedrooms 0=1 RK, 1–3, 4+ → `?bedrooms=`), Sale/Rent/Lease, price/rent range (`min_price`/`max_price`), Clear + count. Verified via screenshot (12 → 3 → 1 → 0 → clear).

### Nov 2026 (Daily Agenda login popup — Today / Tomorrow)
- Backend (`server.py`, block "DAILY AGENDA POPUP" before router registration): `GET /api/daily-agenda?staff_id=` → `{today:{tasks,follow_ups,site_visits,pending,overdue}, tomorrow:{tasks,follow_ups,site_visits}, counts, is_admin, staff[], today_ist, tomorrow_ist}`. Unified item shape (`kind task|follow_up|site_visit`, customer_name, phone, description, property, assigned_to_name, date, time, status, bucket overdue|pending|in_progress|completed|missed, remarks, lead_id). Deduped by `kind:id`; IST. Admin roles (super_admin/admin/manager) see all + staff filter; others only own (tasks/follow-ups by assigned_to, site visits by assigned/created_by/lead assignee).
- `POST /api/daily-agenda/{kind}/{id}/action` body `{action: complete|reschedule|remark, date, time, remarks}` → updates record, pushes `history`, logs lead timeline; follow-up reschedule also syncs `lead.follow_up_date`. Validates date/time (400), 404, 403 for non-owners.
- Frontend: `components/agenda/{DailyAgendaPopup,AgendaItem,agendaMeta}.jsx`. Auto-opens once per login session (sessionStorage `agenda_seen_<uid>`, cleared on login/logout) and waits for the admin NoticePopup to finish (`notice-popup-done` event). Reopen via header icon (`agenda-open-btn` + badge) or Dashboard "Today's Agenda" button (`openDailyAgenda()` event). Polls every 30 s while open / 2 min in background. Quick actions: Complete, Call (tel:), WhatsApp (wa.me, phone normalised), Reschedule, Remarks, View. Empty state "No Tasks Scheduled". Mobile verified at 390 px.
- Side change: single global sonner `<Toaster>` now lives in `AdminLayout`; per-page Toasters removed from all admin pages (Login keeps its own).
- Tested: `/app/test_reports/iteration_24.json` (backend 10/10 + frontend flows); the 3 reported issues (missing toaster on dashboard, wa.me with +91, loose date validation) fixed and self-verified.
### Nov 2026 (Team Chat + Agenda Snooze)
- **Team Chat** (`/admin/chat`, nav "Team Chat", header `ChatBadge` with unread count polled 15 s): direct messages (deduped per pair), group rooms (name + members; creator/admin can delete, others leave via `DELETE /chat/rooms/{id}`), per-lead discussion threads (`GET /chat/rooms/lead/{lead_id}` get-or-create; access = lead hierarchy access; joins caller as member; messages also logged to lead timeline as "Team chat: …"). Messages: text + up to 5 shared cards (lead within visibility / property / listing) via `GET /chat/share-search?q=`. Endpoints: `GET /chat/rooms`, `GET /chat/unread` (only rooms I'm a member of), `GET /chat/contacts`, `POST /chat/rooms`, `GET/POST /chat/rooms/{rid}/messages?after=`. Collections `chat_rooms`, `chat_messages`; purge cascades lead rooms. Frontend: `pages/admin/TeamChat.jsx`, `components/chat/{Composer,MessageBubble,NewChatDialog,ChatBadge,chatMeta}`; Lead detail "Discuss with team" → `/admin/chat?lead=<id>`; room selection derived from `?room=` (mobile back works).
- **Snooze** in Daily Agenda: `POST /daily-agenda/{kind}/{id}/snooze {until: 1h|tomorrow|clear}` stores `snoozed_until.{user_id}` (per user, due date unchanged; tomorrow = 08:00 IST). `GET /daily-agenda?include_snoozed=true`; `counts.snoozed`; items carry `snoozed/snoozed_until`. UI: Snooze dropdown / Unsnooze on each card, footer "N snoozed · show" toggle, "All items snoozed" empty state.
- Tested: `/app/test_reports/iteration_26.json` (backend 11/11 pytest `tests/test_iteration26_chat_snooze.py`; frontend desktop+mobile pass). Fixed after test: mobile chat back race, lead-thread unread noise, snooze permission incl. lead owner, room leave/delete, indexes.

### Nov 2026 (Role-Based Lead Access & Reporting Hierarchy)
- New role `senior_manager` (between admin and manager; added to ROLES, hierarchy-allowed, default permissions, all manager role tuples). Users carry `employee_id` (auto `PHG-0xxx`), `designation`, `department`, `reports_to` (user id, cycle/self validated), `team_id` (validated). `teams` collection + `GET/POST/PUT/DELETE /api/teams`; `GET /api/hierarchy` (tree; admins whole company, others own subtree).
- Lead ownership fields: `lead_owner_id`(=assigned_to), `assignment_type` self|manager_assigned, `assigned_by(_name)`, `reporting_manager_id(_name)`, `team_id(_name)`, `reassignment_history[]`; `created_by` never overwritten. Startup `_migrate_lead_ownership()` back-fills existing leads (idempotent).
- Backend RBAC helpers (after `_log_timeline`): `_subtree_ids`, `_lead_scope` (`assigned_to|assigned_by|reporting_manager_id ∈ my subtree`; admins unrestricted), `_Scoped` collection wrapper, `_leads_for`, `_lead_child_scope` (follow-ups/site visits/timeline/comms by visible lead ids), `_get_lead_or_403`, `_assert_can_assign` (assigners: super_admin/admin/senior_manager/manager/team_leader, only within subtree), `_assignment_fields`. Applied to leads list/detail/update/delete/journey/timeline/comms/call-logs/bulk ops/import, follow-ups (list, load, create, reminders, missed), site visits (list/create/complete/delete), dashboard stats, leaderboard, smart alerts, productivity, schedules, calendar, reports (summary/staff/leads/monthly), eligible-for-leads, task related-search, daily agenda (managers see subtree, staff filter scoped). Unassigned leads → admins only. Previous owner loses access on transfer. Purge/empty-trash cascade-delete child records.
- Frontend: Users page hierarchy section (Employee ID, Designation, Department, Team, Reports to) + Reports-to/Team columns + Teams dialog (`components/hierarchy/TeamsDialog.jsx`); Leads form "Lead ownership" toggle Self Generated / Manager Assigned (auto by assignee, assign list = reporting team, disabled for non-assigners) + "Self generated / Assigned by X" in list; Lead detail "Ownership & access" card with reassignment history and 403 → "Access denied" redirect; Dashboard "Individual performance" team widget (`components/hierarchy/TeamPerformance.jsx`, scoped `/reports/staff`).
- Test accounts & hierarchy in `/app/memory/test_credentials.md`; self-test `/app/backend/tests/hier_smoke.py`; report `/app/test_reports/iteration_25.json` (frontend all pass; backend 10/11 → IDOR on site-visit complete/delete + 5 minor leaks fixed, pytest suite now 11/11).




## Personas
1. Super Admin — branches, users, permissions, backups
2. Sales Executive — leads pipeline, assigned properties
3. HR / Accountant — staff, finance (v2)
4. Public Visitor — browse + inquire

## Prioritized Backlog

### P0 (next iteration)
- **Refactor `server.py` (>7,000 lines) into `routes/`** — CRITICAL; user declined once (Task Tracker), raise again before next big feature
- ~~Team Chat / Snooze~~ — done (see Nov 2026 Team Chat entry)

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


## 2026-06 — Call & WhatsApp Follow-up Module (DONE, iteration_28/29 passed)
- Backend `comm_logs` block in server.py: POST /comms/start (call | wa_call | wa_msg | sms → launch_url tel:/wa.me/sms:), PATCH /comms/{id}/outcome (manual outcome, duration flagged `duration_source=manual`, optional next follow-up), GET /comms (lead/staff scoped), DELETE /comms/{id}, GET /comms/report (per-employee counts/duration). Templates fill {name} {agent_name} {interest} {follow_up_date}.
- Frontend: components/comms/CommButtons.jsx + CommHistory.jsx (Follow-ups rows, Lead detail header + Comms tab), pages/admin/CommReports.jsx (/admin/comm-reports). Lead purge + empty trash remove comm_logs & lead chat rooms.
- Constraint kept: external call duration is never shown as "verified" — manual entry only, unless an authorized telephony/WhatsApp provider is integrated later.

## 2026-06 — AI Voice Agent Permissions (DONE, iteration_29 passed 14/14 backend + all UI flows)
- Independent of CRM login & GPS. User fields `voice_access` (bool), `voice_permissions` {10 commands}. Collections `voice_permission_history` (admin_id/name, employee_id/name, action, changes, at IST) and `voice_command_log`.
- API (admin/super_admin only; admin cannot edit super_admin; nobody edits own row): GET /voice/permissions, PUT /voice/permissions/{uid}, POST /voice/permissions/bulk {user_ids | all, voice_access, voice_permissions?}, GET /voice/permissions/history. Any user: GET /voice/me; POST /voice/command {command} enforced server-side (403 when access off / command not permitted).
- UI: /admin/voice-permissions (nav "Voice Agent Access"): per-employee switch + command ticks, multi-select bulk bar, Enable all / Disable all, history dialog, search. Floating mic (components/voice/VoiceMicButton.jsx) shows only while voice_access is true; polls /voice/me every 30s → disappears with toast when admin disables. Panel lists permitted commands and verifies permission via /voice/command (actual speech/AI agent NOT built yet — permission layer only).

## Backlog
- P1: Authorized WhatsApp Business / telephony provider for verified call duration & delivery receipts.
- P2: server.py modular router refactor (user previously declined; needs approval).
- P2: Chat preview uses sender first name only (ambiguous for same first names).


## 2026-06 — FULL CRM AI VOICE WORK AGENT (DONE, iteration_30: 15/15 backend, all UI flows pass)
- Model: OpenAI gpt-5.4 via EMERGENT_LLM_KEY (emergentintegrations LlmChat, streaming + tool calling). STT/TTS: browser Web Speech API (hi-IN / en-IN / auto), typed fallback, continuous mode toggle.
- Backend block "AI VOICE WORK AGENT" in server.py: 45 @vtool tools across 16 modules (leads, customers, followups, communications, properties, site_visits, deals, payments, attendance, employees, tasks, goals, reports, documents, notifications, admin_settings). Every tool calls the existing /api endpoints over HTTP (VOICE_INTERNAL_API in backend/.env) forwarding the caller's own cookie → identical RBAC, session and identity; no duplicate business logic.
- Sensitive tools (create lead/customer/listing, assign/delete lead, send WhatsApp/SMS, record payment, mark attendance, leave, set goal, employee update, notice, voice access) run dry-run → pending confirmation stored in voice_sessions; confirm_pending_action only allowed in a LATER user turn (server guard); cancel_pending_action clears. Ambiguous lead/staff matches → short list, agent asks.
- Endpoints: POST /voice/agent/chat (SSE: delta | tool running/pending/done/error | done{reply,pending,effects[navigate|launch]} | error), POST /voice/agent/reset, GET /voice/logs (admin). Collections voice_sessions (transcript + pending), voice_command_log (text, tools, reply, actions_executed, IST date).
- Permissions now module-based (VOICE_COMMANDS = 16 modules; legacy 10 keys auto-migrated at startup). Admin page shows module columns + "Command logs" dialog.
- Frontend: components/voice/VoiceAssistant.jsx (panel, SSE reader, Confirm/Cancel buttons, launch buttons for tel:/wa.me, auto-navigate), useVoiceIO.js, VoiceMicButton.jsx gate (30 s poll). main has pb-24 so the mic never covers actions.

## Backlog (updated)
- P1: Authorized WhatsApp Business / telephony provider for verified call duration & delivery receipts.
- P2: Move voice agent (and later other blocks) out of server.py into modules — needs user approval (server.py ≈ 10.2k lines).
- P2: Location Tracking date filter → shadcn calendar; chat preview first-name ambiguity.
- P2: OpenAI Whisper/TTS option for noisy sites / consistent voice (user chose browser defaults).


## 2026-06 — Global Delete Restriction & Role Permissions (DONE, iteration_31/32)
- One central `delete_policy_middleware` (server.py end): every DELETE / delete-like POST (/trash/empty, /purge) under /api → allowed only for super_admin/admin (DELETE_ROLES hard rule) AND matrix delete=true; export (GET */export*, *.xlsx) and /leads/bulk-assign checked against matrix export/assign. Blocked + successful deletes logged to `deletion_log` (user, role, module, record snapshot/summary, IP, via app|voice_agent, IST date/time). GET /permissions/deletion-log(+/{id}), GET /permissions/me.
- ACTIONS = view, create, edit, delete, assign, export; `_effective_matrix` layers stored matrix over defaults; Admin may edit matrix except super_admin/admin rows; delete never grantable to other roles (400). Page /admin/permissions "Role & Permission Management" + Deletion audit log dialog.
- Frontend: lib/confirmDelete.js + components/perms/DeleteConfirmHost.jsx (single confirmation dialog, module + record name); all delete buttons tagged data-perm="delete" and hidden via `.no-delete` on admin-root for non-admins; Voice delete_lead blocked for non-admins.

## 2026-06 — Habit Tracker + 15 permissions (DONE, iteration_33/34)
- Collections `habits` (personal | company assigned_to[]), `habit_logs` (per habit/user/date, value/done, streaks). Endpoints /habits, /habits/{id}, /habits/{id}/log, /habits/history, /habits/logs/{id}, /habits/report (daily|weekly|monthly), /habits/report/export.xlsx, /habits/permissions (role matrix, _id "habits" in permissions), /habits/permissions/user/{uid} (override in users.habit_permissions_override), /habits/me-permissions. Delete perms hard-locked to admins. Voice module "habits" (list/log/create/report).
- UI: /admin/habits (Today / History / Reports + Excel), Permissions page section "Habit Tracker permissions", Users page flame icon → per-employee override dialog.

## 2026-06 — Follow-up stages, Site-visit property selection, Lead history, Auto-transfer (DONE, iteration_33/34)
- FollowUpIn + contact_method, outcome, contact_at, site_visit payload, site_visit_id; stage list = JOURNEY_LABEL incl. lost ("Lost / Not Interested"). Saving updates lead stage + journey_history (prev/new/by/at), never ownership; qualifying outcomes (answered, interested, not_interested, callback_requested, meeting_done, replied) set lead.last_qualifying_contact_at. Stage site_visit requires visit (≥1 property) → linked site_visits doc with property snapshots, field executive, meeting location, history[], feedback[].
- Endpoints: GET /followup-options, GET /property-search (properties + listings), PUT /site-visits/{sid} (in-place), POST /site-visits/{sid}/feedback, POST /site-visits/{sid}/book (→ Booked, never automatic), GET /leads/{lid}/activity (followup|stage|transfer|site_visit, filters).
- Auto-transfer: settings _id lead_auto_transfer {enabled, minutes 15|30|60, target manager|unassign, enabled_at}; sweep (throttled on GET /leads, POST /leads/auto-transfer/run, cron POST /cron/lead-auto-transfer with WEBHOOK_CRON_SECRET; .emergent/crons.yml */15) moves leads assigned after enabled_at with no qualifying contact within window to users.reports_to (not admin) or Admin pool; no cascade; lead_transfer_log + reassignment_history type auto_transfer. Settings card in System Settings.
- UI: FollowUpFormDialog (stage/contact/outcome/contact_at + Site Visit section + PropertyPicker), LeadDetail History tab (LeadActivity), SiteVisitCard (status, reschedule, feedback, book) in LeadDetail + Site Visits page.


## 2026-06 — ALL-IN-ONE AI AGENT SYSTEM — Stage 1: AI Control Center (DONE, iteration_35 20/20 + UI pass; follow-up fixes applied)
- server.py block "AI CONTROL CENTER": AI_AGENTS registry (12 agents; calling/whatsapp/automation locked until Stage 4/3/2), settings doc settings._id "ai_agents" {agents, model (gpt-6-sol), monthly_spend_limit_usd, daily_request_limit, retention_days, escalation_rules, report_schedule, lead_ai_auto}; `_ai_guard(agent)` (503 disabled / 429 limits) + `_ai_log` (ai_usage_log: tokens est, cost est, ok/error) wrap every LLM call via `_ai_complete`; voice agent guarded/logged, voice tools filtered by agent toggles (_VOICE_MODULE_AGENT).
- Endpoints: GET/PUT /ai/settings (agents toggle = super_admin only), GET /ai/health, GET /ai/activity, POST /ai/retention/run, POST /leads/{lid}/ai-summary (+ auto refresh on lead create/update/follow-up when lead_ai_auto), GET /leads/duplicates/scan, POST /ai/performance-summary, POST /ai/mis-report (cached per day in ai_reports; refresh flag), GET /ai/reports.
- UI: /admin/ai (Agents grid, AI Insights, Automation & Settings, Activity History, Integration Health), LeadAiCard in Lead detail → History tab.
- Remaining stages (need user keys via secrets tool): Stage 2 n8n bridge (7 automations, idempotency, retries, DLQ) · Stage 3 WhatsApp Cloud API agent (webhook signature, consent/opt-out, templates, 24h window) · Stage 4 Retell AI calling adapter · Stage 5 Google Maps Places/Geocoding · Stage 6 Hostinger VPS deployment checklist + env docs.
- Known limits: _ai_guard limit check is not atomic under heavy concurrency; auto lead-AI shares the daily quota.

## 2026-12 — MODULE 16: Instagram & Facebook AI Advertising Agent (DONE, iteration_36 20/20 backend + UI pass; 5 follow-up fixes verified in iteration_37)
- Backend block "# MODULE 16" in server.py: Meta connection (System User token from env META_APP_ID/META_APP_SECRET/META_SYSTEM_USER_TOKEN/META_VERIFY_TOKEN via Secrets — NOT yet configured), debug_token/scope checks, capabilities list, TEST MODE default (publish = dry run, nothing sent to Meta; Super Admin only can enable live), AI copy EN/HI/MR via _ai_complete("ads"), async Nano Banana illustrative image (labelled, not actual property), CRM photo import/uploads to object storage, housing-compliant campaign builder (HOUSING, age 18-65 locked, no gender/pincode), workflow draft→internal_review→approved→(publish) with approval bound to version, idempotency keys scoped to ad+version, pause/resume/sync, provider insights + CRM-linked outcomes, AI recommendations (approval required), verified leadgen webhook POST /api/webhooks/meta-leads (503 until META_APP_SECRET; signature required), /ads/webhook-test simulator, lead dedupe by leadgen_id + phone, 7 ads permissions (db.permissions {_id:"ads"} + user override ads_permissions_override), audit (db.ads_audit), integration log.
- Frontend: /admin/ads (MetaAds.jsx + components/ads/*), AdsPermissions in Permissions page, nav "Meta Ads Agent".
- Pending user action: add Meta keys via Secrets, set Page/IG/Ad-account IDs, run connection check, pass acceptance tests, then Super Admin disables test mode.

## 2026-12 — Sale Bill / Invoice: Edit Invoice, Company & Bank snapshots, line items, PDF + Word (DONE, iteration_37 13/13 backend + UI pass; follow-up fixes applied & self-verified)
- Each bill now stores company{} and bank{} snapshots (+ qr_data_url generated from UPI via qrcode, amount_in_words, items[] with subtotal/tax_total, due_date, reference_number, customer_gstin, edit_history[] with masked account numbers, details_verified*). Legacy bills without snapshot → verification_required: PDF/DOCX/PATCH return 409 until an authorized user verifies & saves (never silently substituted).
- Permissions db.permissions {_id:"bills"}: edit_invoice, edit_company_bank, manage_company_defaults, download (defaults: super_admin all; admin edit_invoice+manage_defaults+download; view roles download). Endpoints /bills-permissions, /bills-me-permissions.
- Defaults for NEW invoices: db.company_profiles + db.bank_accounts (/settings/company-profiles, /settings/bank-accounts); /bills/assets uploads (logo/signature/stamp); /bills/{id}/history; /bills/{id}/docx (python-docx, editable tables); PDF filename Sale_Invoice_<no>.pdf.
- Frontend: BillForm.jsx (Edit Invoice: company/bank section, line items editor, dirty tracking + save-before-download prompt, history, compact mobile footer, read-only without permission), BillDetail.jsx (/admin/bills/:id), CompanyBank.jsx (/admin/company-bank), BillPermissions in Permissions page, Bills list: View/Edit/PDF/Word actions.
- Known backlog: router modularisation of server.py (user previously declined), shadcn Select for profile pickers.

## 2026-12 — Shree Samarth Consultancy Quotation PDF re-theme + Bank Account Details (DONE, iteration_38 20/20 backend + UI pass; 3 minor follow-ups fixed)
- `_generate_quotation_pdf` rewritten: navy #062750 / gold #F4C542 / dark gold #D4A017 / light blue #EAF3FC theme, golden curves + navy footer (canvas `_decor`), DejaVu font for ₹, `_inr()` Indian grouping, forced 2-page layout (page 1 ends with gold TOTAL + rounded gold-bordered BANK ACCOUNT DETAILS box with QR on the right; page 2 docs / legal services / website / terms / signatory). DOCX re-themed with bank table. Company name corrected everywhere to SHREE SAMARTH CONSULTANCY.
- `db.quotation_bank_accounts` CRUD: GET/POST/PUT `/legal/quotation-settings/bank-accounts`, PATCH `.../{id}/active` (super_admin/admin manage; others see masked). Validation: bank name + account no. required, confirm must match, IFSC pattern, inactive cannot be default; deactivating the default promotes another active account. QR uploaded via `/bills/assets` kind=qr.
- AgreementIn/quotation fields `bank_account_id`, `show_bank_details`, `show_payment_qr`; `_attach_quotation_bank()` is awaited before every quotation PDF/DOCX build (download, preview, share, agreement quotation).
- Frontend: Settings → Quotation Settings → Bank Account Details card (`components/legal/QuotationBankSettings.jsx`), quotation form bank picker + preview (`QuotationBankPicker.jsx`). Test bank accounts were removed — no dummy account numbers remain; admin must add the real account.

## 2026-12 — WhatsApp Client Retention & Automation (DONE, iteration_39 21/26 → all 5 defects fixed; iteration_40 retest 16/18 → remaining festival-delete + soft-delete-mobile gaps fixed & self-verified)
- User choices: Click-to-Chat (wa.me) now, official WhatsApp Business API staged (NOT configured: WHATSAPP_ACCESS_TOKEN / WHATSAPP_APP_SECRET / WHATSAPP_VERIFY_TOKEN via Secrets + phone_number_id/waba_id in settings; webhook POST /api/webhooks/whatsapp-status); auto-import of booked/sold leads; retention module only (invoice theme, Shree Samarth real bank/UPI, quotation payment tracking, Meta keys/test-mode exit DEFERRED by user).
- Backend block "WHATSAPP CLIENT RETENTION" in server.py: collections retention_customers (soft delete deleted_at), retention_messages (statuses scheduled/needs_review/pending_manual/sent_manual/sent_api/delivered/read/failed/cancelled/expired/skipped_consent), retention_templates (defaults per event, api_template_name mapping), retention_festivals, retention_referrals, retention_audit; settings._id "retention" {automation_enabled, paused, send_start/send_end IST, min_gap_days, company_mobile, referral_requires_feedback, api{}}.
- Events RET_EVENTS: registration, post7/30/90/180 (post180 local-update → needs_review/admin approve), possession, pre-possession, birthday, marriage_anniversary, home_anniversary (≥ possession+365d), festival (custom message/image; preferred_festivals), referral, manual. `_ret_build_schedule` idempotent per (customer,event,date), never past dates; consent "granted" & not do_not_contact required; opt-out/DNC/delete cancels open messages; `_ret_resync_festival_schedules` on festival create/update/delete.
- RBAC: RET_MANAGE_ROLES super_admin/admin (settings, templates, festivals, import, delete, approve); RET_VIEW_ROLES staff see only customers assigned to them / their subtree or created by them (`_ret_scope`, `_ret_customer_in_scope` enforced on messages, referrals, request-referral).
- Dispatcher: cron POST /api/cron/retention-dispatch (.emergent/crons.yml */15, WEBHOOK_CRON_SECRET bearer, fast ack, background) → due messages within sending hours become Task Tracker tasks for assigned staff (login popup/daily agenda) + pending_manual with wa.me link; API send only when configured.
- Endpoints: /retention/customers (CRUD, import-leads, import-file CSV/XLSX, {id}/request-referral), /retention/messages (list/create/{id}/action preview|edit|reschedule|cancel|approve|mark_sent|retry), /retention/templates, /retention/festivals, /retention/referrals (+ {id}/convert → CRM lead, dedupe by phone), /retention/settings, /retention/dashboard, /retention/assets (image/PDF upload to object storage).
- Frontend: /admin/retention (pages/admin/Retention.jsx; nav "Client Retention"): Dashboard, Customers (add/edit, import, Send WhatsApp compose w/ schedule, Open WhatsApp + Mark sent), Messages queue, Templates, Festivals, Referrals, Settings (automation + API status honestly shown as "Not configured — Click-to-Chat mode").
- Next: when user supplies WhatsApp Cloud API credentials via Secrets → enable API sending path, template mapping, delivery webhooks (Stage 3).

## 2026-12 — Invoice PDF navy/gold re-theme + Quotation payment tracking (DONE, iteration_41 16/18 backend + UI 100%; 2 bugs + cosmetic items fixed & self-verified)
- `_generate_bill_pdf` rewritten in the Shree Samarth palette (navy #062750 / gold #F4C542 / dark gold #D4A017 / light blue #EAF3FC), DejaVu font + `_inr()` Indian grouping (legacy "Rs." strings from `_bill_rows` converted via `inr()`), golden curves (bottom curve kept below content) + navy footer with company/RERA/page, navy header band with gold rules, 4-col meta box, section tables with light-blue label cells, gold TOTAL row, rounded gold bank box with UPI QR, coloured payment status. DOCX unchanged.
- Quotation payments (user choice: single advance + single balance; overdue = balance unpaid after `payment_due_date` in IST; PDF unchanged): `PATCH /legal/quotations/{id}/payment` {payment_due_date, advance{amount,date,mode,reference}, balance{…}, payment_notes}; roles QUOTATION_PAY_ROLES (+accountant). Dates normalised to YYYY-MM-DD (400 otherwise), amount>0 needs date, received > total → 400, total 0 → 400, negative → 422, trashed → 404; payment_history[] + payment_updated_by/at. `_quotation_out` adds derived `payment` {total, received, balance_due, status pending|partially_paid|paid|overdue, payment_due_date, days_overdue} to list/get/update responses. Editing a quotation (AgreementIn) never touches payment fields.
- Frontend: Legal → Quotations tab: payment filter cards (All/Pending/Advance received/Overdue/Paid with counts & amounts), Payment column badge, ₹ action → `components/legal/QuotationPaymentDialog.jsx` (due date, advance, balance, live received/balance summary, over-total guard).

## 2026-12 — Instant Meta lead alert (beep + Call / WhatsApp toast) (DONE, self-tested: webhook-test → alert → toast → ack; RBAC: unassigned alert hidden from sales exec)
- `_meta_lead_ingest` → `_lead_alert_create` (db.lead_alerts: lead_id, name, phone, platform, campaign/property, assigned_to, kind meta_lead | meta_lead_repeat, acked_by[], responses[]). `GET /lead-alerts?since=` (admins all; senior_manager/manager/team_leader subtree; others only own assigned; last 12h, un-acked) returns items + wa_link; `POST /lead-alerts/{id}/ack` {action ack|called|whatsapp} — called/whatsapp logs an "Instant response" timeline entry with response time.
- Frontend `components/leads/LeadAlertListener.jsx` mounted in AdminLayout header: polls every 10 s, plays a 3× two-tone beep (Web Audio, unlocked on first click; mute toggle persisted in localStorage `phg_lead_alert_sound`), browser Notification when tab hidden, persistent top-right toast with Call now (tel:), WhatsApp (wa.me prefilled), Open lead, Dismiss. Works for simulated leads today; real Meta leads flow once Meta webhook is configured.

## 2026-12 — Round-robin lead routing · Lead Response Report · Website lead alerts · Public contact details (DONE, iteration_42 backend 13/13 + UI pass; report-accuracy/RBAC follow-ups fixed & self-verified)
- Routing (user choices: on duty = active login session (≤12h), pool sales_executive+telecaller+team_leader, nobody on duty → fallback assignee else Admin pool, miss = 30 min): settings._id "lead_routing" {round_robin_enabled, pool_roles, fallback_assignee_id, miss_minutes, sources[meta,website], rr_last{}}; `_on_duty_pool`, `_round_robin_assign` (least-recently routed), `_apply_routing`; GET/PUT /settings/lead-routing (admin; card in System Settings `lead-routing-card`). Applied in `_meta_lead_ingest` (campaign assignee > round robin > Meta default assignee) and `POST /inquiries` (website; now lead_code, dedupe by phone → repeat alert, timeline "Auto-assigned to …").
- Alerts generalised: kind meta_lead|website_lead(+_repeat), date_ist, assignment_type; `_alert_scope` enforced on GET and ack; alerts for deleted leads hidden (lead_deleted flag); ack actions ack|called|whatsapp|opened; toast shows "Assigned: <name>" / "Unassigned · Admin pool"; max 3 toasts at once + "N more" summary.
- Report: GET /lead-response-report (super_admin/admin all; senior_manager/manager/team_leader subtree) → totals, by_staff, by_day, leads[] with status answered|late|pending|missed (only called/whatsapp/opened count as a response; dismiss does not). Page /admin/lead-response (nav "Lead Response"), IST date presets, 403 message for others.
- Public site: `lib/company.js` offices[] (Naigaon: Office No. 03, Woodland Complex Bldg, W-1 Wing, Opp. Don Bosco School, Naigaon East 401208, 9209463396; Palghar: Office No. 09, Park View Bldg, Near ISKCON Temple, Palghar East 401404, 9225390911), email info.propertyhubgroup@gmail.com; footer + Contact page list both offices; backend COMPANY_INFO updated.

## 2026-12 — Transfer/miss timer options (5/10/15/30/60) + Miss escalation to logged-in manager (DONE, self-tested: 5-min miss → escalation alert reached online manager; Admin pool when no manager online; idempotent)
- `AutoTransferSettingsIn.minutes` and `LeadRoutingIn.miss_minutes` now Literal[5,10,15,30,60] (admin/super_admin); lead-auto-transfer cron tightened to */5.
- Escalation: settings.lead_routing.escalation_enabled; `_online_manager_for(uid)` walks reports_to up to 8 hops and picks the first manager with an active ≤12h session; `_escalate_missed_alerts()` (alerts older than miss window, no called/whatsapp/opened response, not yet escalated) inserts kind "escalation" alert (assigned_to manager or "" = Admin pool, original_assignee_name, miss_minutes, parent_alert_id), marks parent escalated_at/escalation, logs timeline "Escalated · no response in N min"; ownership unchanged. Triggers: cron POST /cron/lead-escalation (*/5, WEBHOOK_CRON_SECRET), throttled sweep (60s) on GET /lead-alerts, manual POST /lead-alerts/escalation/run (admin). Settings card shows escalation toggle + "escalated today"; toast red border "Escalated · unanswered N min" with "<assignee> did not respond → you".

## 2026-12 — Attendance duty check + Escalation transfer (DONE, self-tested: absent staff skipped from rotation; 2nd miss in a day moved lead to online manager with transfer log)
- settings.lead_routing: require_attendance (pool filtered by db.attendance today status in ATTENDANCE_PRESENT = present/late/half_day/wfh/field; GET shows logged_in_not_checked_in), escalation_transfer_enabled + escalation_transfer_after (1|2|3, default 2). `_escalate_missed_alerts` → `_escalation_transfer` moves the lead (only if still owned by the original assignee and an online manager exists): assignment_type "escalation_transfer", reassignment_history, timeline, lead_transfer_log type escalation_transfer; escalation alert flagged transferred → toast says "lead moved to you". Routing card has both toggles + misses selector.

## 2026-12 — Transfer Report (DONE, self-tested: endpoint totals/by_staff/by_day/items, 403 for sales; UI section renders under Lead Response)
- GET /lead-transfer-report?date_from&date_to&staff (REPORT_ROLES; managers scoped to subtree from/to): reads lead_transfer_log (types auto_transfer, escalation_transfer) + escalation alerts → totals, by_staff {escalations, auto_transfers (lost by timer), escalation_transfers (lost by misses), received}, by_day, items[≤300]. Rendered by `components/leads/TransferReport.jsx` below the response report on /admin/lead-response, sharing the same date/staff filters.

## 2026-12 — New logo · Duty badge · Excel report export (DONE, self-tested)
- Logo: public asset URL in `lib/company.js` COMPANY.logoUrl (used by Login, PublicLayout header/footer, AdminLayout sidebar; containers widened for the 2.5:1 mark); backend BRAND_LOGO_URL + `_brand_logo_bytes()` (httpx fetch, cached, falls back to backend/brand_logo.png) used in quotation PDF, invoice PDF and DOCX; header logo columns widened to 48mm. Favicon (/brand/icon.png) unchanged.
- GET /lead-alerts/duty-status → header `DutyBadge` (On duty / Off duty, pool-role users only; tooltip reason; polls 60s).
- GET /lead-response-report/export (REPORT_ROLES) → .xlsx with sheets Summary, Response by staff, Response by day, Lead by lead, Transfers by staff, Transfer log (navy header row); "Export Excel" button on /admin/lead-response (`lr-export`).

## 2026-12 — Weekly Excel report email + Google Maps navigate buttons (DONE, self-tested: manual send 202 to delivered@resend.dev with xlsx attachment; cron endpoint 401/200; maps links verified)
- Email: Emergent managed email (`email_init` done, EMERGENT_EMAIL_KEY in env). `backend/emailer.py` (EMAIL_FROM_NAME "Property Hub Group", reply-to info.propertyhubgroup@gmail.com, attachments base64) + `backend/email_guard.py` (_assert_safe_email on every send). `_send_weekly_report()` builds last-7-days (IST) response + transfer summary HTML + 6-sheet xlsx attachment; one send per recipient (undeliverable address can't block others); idempotent per week via email_log; recipients = settings.lead_routing.weekly_report_recipients (admin-edited, EmailStr validated, default info.propertyhubgroup@gmail.com — admin @propertyhubs.com account addresses were rejected as undeliverable). Cron `weekly-lead-report` Mon 09:00 Asia/Kolkata → POST /cron/weekly-lead-report; manual POST /lead-response-report/send-weekly; toggle/recipients/Send now in routing card. app_base_url captured from admin requests for the in-email CRM link.
- Cron cadence: lead-auto-transfer and lead-escalation moved to */15 (prod discards faster schedules); 4 of 5 cron slots used.
- Public site: COMPANY.offices[].mapsUrl (Google Maps search links); "Navigate" pills in footer, "Navigate with Google Maps" buttons on Contact page.

## 2026-12 — Retention: automatic email copy alongside WhatsApp (DONE, self-tested: compose "Send now" → email_status sent; invalid email → 422)
- Customer fields `email` (validated) + `email_enabled` (default true); settings.retention.email_enabled (global). `_ret_email_copy()` sends the rendered message as a branded HTML email via emailer (idempotent per message, consent/DNC respected) when a message becomes pending_manual (dispatcher) / sent_api, and immediately on manual "Send now"; stores email_status/email_to/email_error on the message. UI: Email field + "Also email" checkbox in customer dialog, ✉ emailed / email failed badge in Messages + compose result, Settings toggle.

## 2026-12 — Website enquiry receipt email (DONE, self-tested: POST /inquiries with email → receipt sent, logged on lead receipt_email_status + email_log kind inquiry_receipt)
- `OFFICES` constant (Naigaon/Palghar address, phone, Google Maps link) + `_send_inquiry_receipt()` fired as background task from POST /inquiries for new and repeat enquiries when the enquirer typed an email: branded HTML (reference lead_code, property, visit date, message, advisor name, both offices with tel + "Navigate with Google Maps" buttons); idempotent per lead.

## 2026-12 — Favicon / home-screen icons from new logo (DONE, verified served 200 + index.html links)
- Emblem (roof + PH + buildings) cropped from the new logo → public/brand/favicon.ico (16–64), favicon-32.png, favicon-64.png, icon-192.png, apple-touch-icon.png (180), icon.png (512). index.html: icon links, apple-touch-icon, theme-color #062750, manifest link; manifest.json rewritten (name, icons, standalone, theme/background).

## 2026-12 — PWA install banner (DONE, self-tested on mobile viewport: iOS instructions variant shown, dismiss hides for 7 days)
- public/sw.js (installability; network-first, never caches /api; caches /brand + manifest; offline.html fallback for navigations), registered in src/index.js in production only. manifest.json start_url /admin, scope /, standalone. `components/layout/InstallBanner.jsx` in AdminLayout: Android/Chrome → captures beforeinstallprompt and shows one-tap Install; iOS Safari → Share → Add to Home Screen hint; hidden when already standalone; dismissal stored 7 days (phg_install_dismissed_at); positioned above the voice mic button.

## 2026-12 — Receipt status badge + admin resend (DONE, self-tested: badge "Receipt sent", resend 200 for admin / 403 for sales)
- /leads/{id}/detail adds can_resend_receipt (super_admin/admin with email); POST /leads/{id}/receipt-email re-sends the enquiry confirmation (force, no idempotency key) and logs a timeline entry. LeadDetail header shows Receipt sent / Receipt failed / No receipt sent pill (hover for time/error) + Resend / Send receipt link for admins.

## 2026-12 — Web push for lead alerts (DONE; signing path verified against push provider (410 for fake endpoint), UI toggle present; real subscription cannot be tested headless/incognito)
- VAPID keys generated and stored in backend/.env (VAPID_PUBLIC_KEY, VAPID_PRIVATE_KEY, VAPID_SUBJECT) — must also be set as production secrets on publish. pywebpush added to requirements.
- Endpoints: GET /push/vapid-public-key, POST /push/subscribe, DELETE /push/subscribe?endpoint=, GET /push/status. db.push_subscriptions per device. `_push_alert()` fires on every lead alert + escalation to assignee, their reporting chain and all Admin/Super Admin; stale subs (404/410) auto-removed.
- sw.js: push → notification (icon, vibrate, requireInteraction, actions Call now / Open lead), notificationclick → focus/open lead or tel:. SW now registered in dev too. Header `PushToggle` (BellRing/BellOff) asks permission, subscribes, stores; per-device.

## 2026-12 — Quiet hours, rich retention emails, missing-email prompt (DONE; backend curl + unit test of quiet filter + UI screenshots)
- Quiet hours: per-user `users.quiet_hours {enabled,start,end}` (IST, overnight ranges ok). `GET /push/status` returns it + `escalations_always`; `PUT /push/quiet-hours`. `_push_to_users` skips subs in quiet hours unless payload.kind=="escalation" and role in PUSH_MANAGER_ROLES (super_admin, admin, senior_manager, manager, team_leader). Header bell is now a popover (device switch + quiet hours).
- Retention emails: templates gained `email_subject` (variables supported) + `email_hero_url` (fallback hero, upload via /retention/assets). `_ret_email_build()` → logo header, hero (customer's own listing photo via lead.property_id or title match → template hero → message image), event label, message, property card, both offices with Google Maps buttons, WhatsApp/email footer. `GET /retention/templates/{key}/email-preview` (HTML) → Templates tab “mail” icon opens preview dialog.
- Missing email: `POST /leads/{lid}/add-email {email}` (any role with lead access; only when lead has no email) saves email + sends receipt immediately + timeline entry. LeadDetail shows amber “No email · add & send receipt” pill → inline input → badge updates. Admin resend unchanged.

## 2026-12 — Push Delivery Log + weekly quiet-hours count (DONE; verified via synthetic alert, curl, xlsx parse, screenshot)
- `_push_to_users(..., ctx)` now writes `db.push_delivery_log` rows per recipient/device: status ∈ delivered | quiet_hours | no_device | expired | failed, with reason text + device label (`_device_label` from user agent), alert_id/lead_id/lead_code/lead_name/kind/date_ist.
- `GET /push/delivery-log?date=&date_to=` and `/push/delivery-log/export` (Admin/Super Admin only, 403 otherwise). UI: `PushDeliveryLog.jsx` section at bottom of Lead Response page (admin only) with date picker, totals, by-staff table, expandable alert-by-alert recipients, Excel.
- Weekly/any Excel (`/lead-response-report/export`) for admins gains sheet "Phone alerts by staff" (Delivered / Silenced (quiet hours) / No device / Expired / Failed) + Summary row "Phone alerts silenced by quiet hours"; weekly email gains "PHONE ALERTS BY STAFF" table. Managers' export unchanged (6 sheets).

## 2026-12 — Admin "nobody reached" warning + on-duty no-device nudge (DONE; mocked-push unit test + UI screenshot)
- `_warn_admins_if_unreached()` after every lead/escalation push: if no non-admin recipient (assignee + manager chain) got a delivered push → `lead_alerts.phone_unreached=True`, push kind `undelivered_warning` ("Nobody's phone got this lead — please call") to all Admin/Super Admin (bypasses their quiet hours), logged in push_delivery_log. Delivery log shows "Nobody reached · admins warned" badge + "Nobody reached" total card.
- `lib/push.js` shared helpers (pushStatus/subscribeThisDevice/unsubscribeThisDevice). `PushNudgeBanner` (AdminLayout, above Outlet): shows when on_duty (duty-status) and this device has no subscription; one-tap "Turn on phone alerts"; dismiss snoozes 24h (localStorage ph_push_nudge_dismissed_at); blocked-permission variant text. Fires `ph-push-changed` so header bell refreshes.

## 2026-12 — Daily Push Health email (DONE; cron + idempotency verified, real email sent to admin list, HTML screenshot)
- `_daily_health_data()` → staff (pool roles + managers/TL/senior mgr, active) without any push_subscription; `lead_alerts.phone_unreached` for yesterday (IST) with "answered later / still not called"; overdue follow-ups (status pending/in_progress, follow_up_date < today) with days late + per-staff counts.
- `_send_daily_push_health()` → branded email (3 KPI cards + 3 tables, links to Push Delivery Log / Follow-ups), subject "Push health <date>: N without phone · N unreached · N missed follow-ups"; recipients = weekly_report_recipients; idempotent per day (`email_log.key = daily-push-health-<date>`), status in settings `daily_health_last_status/_last_sent_at`.
- Cron `daily-push-health` 08:30 IST → `POST /api/cron/daily-push-health` (bearer WEBHOOK_CRON_SECRET, X-Webhook-Id dedupe). Admin endpoints: `GET /push/health-report`, `POST /push/health-report/send-now`. Settings card row: toggle `daily_health_enabled` + Send now + last status.

## 2026-12 — Staff morning overdue follow-up push (DONE; mocked-push unit test + cron + settings UI)
- `_send_staff_overdue_pushes()` → for each staff with a push subscription and overdue follow-ups (status pending/in_progress, follow_up_date < today IST, assigned_to = user): push "You have N overdue follow-ups" + first 3 lead names/dates + "clear them before 12:00 noon", url `/admin/follow-ups?scope=overdue` (FollowUps page now reads ?scope). Kind `overdue_followups` (respects quiet hours), logged in push_delivery_log with alert_id `overdue-<date>-<uid>`. Once per day (cron_runs job staff_overdue_push_done).
- Cron `staff-overdue-push` 09:00 IST → `POST /api/cron/staff-overdue-push`. Admin `POST /push/overdue-followups/send-now`. Setting `staff_overdue_push_enabled` + `staff_overdue_push_last` shown in SystemSettingsCard row. sw.js action label "Open follow-ups" for this kind.

## 2026-12 — Retention property photo picker (DONE; API + UI verified)
- `retention_customers.property_image_url` (https-validated) — admin override used first by `_ret_property_photo()`; then lead.property_id in db.properties(images)/db.listings(photos); then title match in both; then template hero.
- `GET /retention/property-photos?q=` (Admin/Super Admin) lists properties + website listings with photos. `GET /retention/customers/{cid}/email-preview?event=` renders the real email for that customer with a "Photo: Admin-picked / Auto / none" note.
- UI: `components/retention/PropertyPhotoField.jsx` inside CustomerDialog (manage only): thumbnail, Pick from properties (searchable photo grid dialog), Upload (object storage via /retention/assets), Use automatic, Email preview.

## 2026-12 — Property photo on WhatsApp greetings (DONE; API-verified + UI screenshot)
- `_ret_build_schedule` sets `image_url` = `_ret_property_photo(cust)` on every auto greeting (festival keeps its own image, falls back to property photo); `image_source` ∈ property|festival|upload. Manual compose without an image defaults to the property photo. Customer update (photo/property/lead change) refreshes pending messages' photo (`photos_refreshed` in response) and the rebuilt schedule.
- Email hero already prefers `m.image_url` → both channels show the same photo. API send (`type: image` + caption) uses it automatically; Click-to-Chat cannot attach, so Messages list shows a thumbnail link + preview explains "open the photo, save, share".

## 2026-12 — Noon follow-up check (DONE; mocked-push unit test incl. team scoping, cron auth, settings)
- `_send_noon_followup_check()` 12:30 IST: overdue follow-ups grouped per staff; each manager/TL/senior manager gets a push covering only their `_subtree_ids` team, Admin/Super Admin get everyone. Title "Noon check: N staff still have M overdue follow-ups", body "Name (n), … · not cleared after the 9 AM reminder", url `/admin/follow-ups?scope=overdue`, kind `noon_followup_check`. Once/day (cron_runs job noon_check_done).
- Cron `noon-followup-check` → `POST /api/cron/noon-followup-check`; admin `POST /push/noon-check/send-now`; setting `noon_check_enabled` + `noon_check_last` row in SystemSettingsCard; shown in Push Delivery Log.
