# Vendora AI: Full Stack Platform

AI-powered vendor intelligence platform for staffing companies.

## Quick Start

```bash
python3 start.py
```

The app opens at **http://localhost:3000** (the API also serves the app at **http://localhost:8000**).

**Login (local demo):** `admin@vendora.ai` / `admin123` (other demo roles below). Each demo account must choose a new password at its first sign-in. The public careers page is at **http://localhost:3000/careers.html**.

### Demo logins

| Role | Email | Password | What they see |
|------|-------|----------|---------------|
| Admin | admin@vendora.ai | admin123 | Everything, including Users & Roles |
| Recruiter | recruiter@vendora.ai | demo123 | Vendors, requirements, candidates, CV upload, pipeline, interviews, offers (cannot approve) |
| HR Manager | hr@vendora.ai | demo123 | Offer approval, employees, onboarding, leave, placements, timesheets; read-only recruiting |
| Hiring Manager | manager@vendora.ai | demo123 | Only their own requirements: review candidates, move stages, scorecards, own leave |
| Vendor Partner | vendor@nexustech.io | demo123 | Portal for Nexus Tech Solutions: assigned requirements, own candidates, submit CVs (no AI scores or internal notes) |
| Management | leadership@vendora.ai | demo123 | Read-only view of every module, analytics, audit trail and invoices |
| Employee | consultant@vendora.ai | demo123 | Self-service for the consultant Rahul Dev: profile, onboarding tasks, documents, leave and timesheets |

The login screen lists these accounts; click one to fill the form. The public careers page is `careers.html` and candidates sign offers on `offer.html` (opened from the link in the offer email).

### First-time setup (Admin Settings)

1. **Company:** company name, address, offer letter signatory and the public address of the app (used in email links). Set the time zone offset (default +05:30) so calendar invites show the right time.
2. **Email delivery:** enter SMTP details (Gmail, Microsoft 365 or a company mail server; use an app password) and send a test email. Until SMTP is on, every email is kept in **Email Outbox** and nothing is sent.
3. **Holidays:** add regional and festival holidays (national fixed-date holidays are pre-filled).
4. Review the leave policy, privacy notice and retention period, invoice tax and bank details.
5. **Singapore Compliance (if you employ staff in Singapore):** under **Singapore Compliance → SG Profiles**, add each Singapore-based employee's compliance profile (NRIC/work pass, salary basis, contractual hours). Under **SG Public Holidays**, confirm this year's lunar/Islamic-calendar holiday dates (Chinese New Year, Hari Raya, Vesak Day, Deepavali) - only the 4 fixed-date holidays are pre-filled. Register any clock-in devices under **Attendance & Devices**. See `SINGAPORE_MOM_COMPLIANCE.md` for the full setup and validation notes.

Requirements: Python 3.8 or later and a modern browser. One package is needed: `pip install -r requirements.txt` (the `cryptography` package, which encrypts the Singapore NRIC and work-pass fields). No npm installs are needed.

Optional environment variables:

| Variable | Default | Purpose |
|----------|---------|---------|
| `VENDORA_API_PORT` | 8000 | API port |
| `VENDORA_WEB_PORT` | 3000 | Frontend port |
| `VENDORA_DB` | `server/vendora.db` | SQLite database file |
| `VENDORA_UPLOADS` | `server/uploads` | Folder for uploaded CV files |
| `VENDORA_DEMO` | `1` with `start.py`, otherwise off | Demo accounts (admin@, recruiter@, hr@, manager@, leadership@, consultant@, vendor@) and the demo sign-in panel. They are created only when this is `1`; their passwords must be changed at first sign-in. With it off, any demo account still using its demo password is deactivated at start-up. Never enable it on a hosted instance. |
| `VENDORA_ADMIN_EMAIL` / `VENDORA_ADMIN_PASSWORD` | (unset) | Administrator for a new database. Also restores an administrator if none is active (for example after the demo accounts are switched off). The password must be at least 10 characters and not a common one. |
| `VENDORA_FIELD_KEY` | (unset) | Key for the Singapore NRIC and work-pass fields (AES-256-GCM). At least 32 random characters. Keep a copy somewhere safe: without it those fields cannot be read. `start.py` uses a development key on your computer only. |
| `VENDORA_CORS_ORIGINS` | (empty) | Browser addresses allowed to call the API directly, comma-separated. A hosted instance serves the app from the same address and needs none. |
| `VENDORA_TRUST_PROXY` | `0` | Set to `1` behind the Caddy reverse proxy, so sign-in throttling and audit logs use the visitor's real address. |
| `VENDORA_NO_BROWSER` | (unset) | Set to `1` to skip opening a browser |

To run only the API (which also serves the frontend): `python3 server/index.py`

---

## Updating to a New Version

1. Stop the running app: press Ctrl + C in its window, or close that window.
2. Replace the `vendora` folder with the new one, but keep `server/vendora.db` and the `server/uploads` folder.
3. Run `python start.py` again.
4. Check the version under your name in the sidebar (and on the login screen). It must match the version printed by `start.py`. Your existing data is kept: new tables and columns are added automatically, and the demo users, employees and HR records are added once. If it shows in red or says "older version", an old copy is still running: close it (or end the `python` process in Task Manager) and start again.

`start.py` now refuses to start while another copy is running, so an old version can no longer keep serving requests in the background.

## Architecture

```
vendora/
├── start.py              Single launcher (run this)
├── server/
│   ├── index.py          Python REST API + static file server (port 8000)
│   ├── cv_extract.py     Offline CV text extraction (PDF, DOCX, TXT)
│   ├── cv_analyzer.py    Offline CV parsing and scoring engine
│   ├── cv_preview.py     In-browser preview of Word and text CVs
│   ├── rbac.py           Roles, permissions and the route permission table
│   ├── hrats.py          ATS (pipeline, offers, scorecards), HR modules, users, careers API
│   ├── ops.py            Settings, email outbox and SMTP, notifications, audit trail, data privacy, password flows
│   ├── ats2.py           Requisitions, offer letters and e-signature, interview invites, talent pool, reports
│   ├── hr2.py            Holidays, leave policy, self-service, documents, offboarding, invoicing
│   ├── sgc.py            Singapore MOM employment compliance (profiles, attendance, overtime, rest days,
│   │                     public holidays, statutory leave, records/retention, payslips, dashboard, rules engine)
│   ├── uploads/          Uploaded CV files (auto-created)
│   └── vendora.db        SQLite database (auto-created and seeded on first run)
├── sample-cvs/           Fictional CVs for trying the upload feature
├── qa-tests/             Automated regression suites (see qa-tests/README.md)
└── client/
    ├── index.html        Frontend (served on port 3000 and on port 8000)
    ├── modules.js        Role based UI, ATS and HR pages
    ├── modules2.js       Notifications, admin and compliance pages, ATS and HR extensions
    ├── sgc.js             Singapore Compliance nav section + "My SG Compliance" self-service page
    ├── theme.js          Visual theme: icon set, expanding icon sidebar, top bar, pastel tiles and status pills
    ├── dashboard.js      Main dashboard (KPI tiles, hiring charts, hiring-in-progress card)
    ├── careers.html      Public careers page with consent and data requests (no sign-in)
    └── offer.html        Public offer page where candidates read and sign their offer
```

**Singapore MOM employment compliance (v1.7.0):** see **[`SINGAPORE_MOM_COMPLIANCE.md`](SINGAPORE_MOM_COMPLIANCE.md)**
for the full module-by-module requirement mapping, technical design, known gaps and the validation-status
statement - read the validation statement before relying on this module for a real pay run.

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Frontend | Vanilla JS + CSS (no framework), Poppins font from Google Fonts, outline SVG icons |
| Backend | Python 3 standard library (threaded http.server) |
| Database | SQLite via sqlite3 |
| Auth | Bearer tokens stored in SQLite (survive restarts, 7 day expiry), salted PBKDF2 passwords |

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | /api/auth/login | Login |
| POST | /api/auth/logout | Revoke the current token |
| GET | /api/health | Health check (no auth) |
| GET/PATCH | /api/me | Current user profile, update name, email, password |
| GET | /api/stats | Dashboard KPIs |
| GET | /api/analytics | Analytics page data |
| GET | /api/search?q= | Global search |
| GET | /api/activity?limit= | Activity log |
| GET/POST | /api/vendors | List (q, status, size filters) / create vendors |
| GET/PATCH/DELETE | /api/vendors/:id | Vendor operations |
| GET | /api/vendors/:id/stats | Vendor comparison metrics |
| GET/POST | /api/requirements | List (q, status filters) / create requirements |
| GET/PATCH/DELETE | /api/requirements/:id | Requirement operations |
| GET/POST | /api/candidates | List (q, status, requirement, vendor filters) / create candidates |
| GET/PATCH/DELETE | /api/candidates/:id | Candidate operations |
| POST | /api/candidates/upload-cv | Upload a CV (JSON: filename, base64 content, requirement_id "auto"/"none"/id, vendor_id); creates or updates the candidate with an AI assessment |
| GET | /api/candidates/:id/cv | Download the original CV file |
| GET | /api/candidates/:id/cv/preview | Preview data for the in-app CV viewer (PDF shown natively, DOCX/TXT rendered as HTML) |
| POST | /api/candidates/:id/rescore | Re-run the AI assessment against the current requirement |
| GET/POST | /api/interviews | List / schedule interviews |
| GET/PATCH/DELETE | /api/interviews/:id | Interview operations |
| PATCH | /api/bulk | Bulk status update (status field only) |

### Roles, ATS and HR endpoints (version 1.5.0)

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | /api/meta | Stages, offer types, leave types, roles and the list of internal users |
| GET | /api/my-dashboard | Role specific dashboard data |
| GET | /api/pipeline?requirement= | Candidates grouped by hiring stage |
| POST | /api/candidates/:id/stage | Move a candidate to a stage (with an optional note) |
| GET/POST | /api/candidates/:id/notes | Team notes |
| GET | /api/candidates/:id/timeline | Stage history, notes, offers, scorecards and interviews |
| GET/POST | /api/interviews/:id/scorecards | Scorecards and averages; submit or update your own scorecard |
| GET/POST/PATCH | /api/offers, /api/offers/:id | Offers |
| POST | /api/offers/:id/(submit, approve, reject, send, accept, decline, withdraw) | Offer workflow |
| GET/POST/PATCH/DELETE | /api/employees, /api/employees/:id | Employees (detail includes onboarding, leave balance and placements) |
| GET, PATCH/DELETE | /api/onboarding, /api/onboarding/:taskId | Onboarding tracker and checklist tasks |
| GET/POST | /api/leaves | Leave requests and balance |
| POST | /api/leaves/:id/(approve, reject, cancel) | Leave decisions |
| GET/POST/PATCH/DELETE | /api/placements, /api/placements/:id | Client placements with rates and margin |
| GET/POST | /api/timesheets?week= | Weekly timesheet grid; save or submit hours |
| POST | /api/timesheets/:id/(submit, approve, reject) | Timesheet workflow |
| GET/POST/PATCH | /api/users, /api/users/:id | User management (Admin only) |
| POST | /api/users/:id/reset-password | Reset a user's password |
| GET | /api/public/jobs, /api/public/jobs/:id | Careers page jobs (no sign-in; client and budget are never returned) |
| POST | /api/public/apply | Careers page application with CV (no sign-in, rate limited) |

### Version 1.6.0 endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | /api/auth/forgot, /api/auth/reset | Password reset by email link (no sign-in) |
| GET / POST | /api/notifications, /api/notifications/read | In-app notifications; mark as read |
| GET / PATCH | /api/me/preferences | Email copies of notifications on or off |
| GET / PATCH | /api/settings | Admin settings (company, SMTP, privacy, leave policy, invoicing, offer letter) |
| POST | /api/settings/test-email | Send an SMTP test email |
| GET / POST | /api/outbox, /api/outbox/:id/retry | Email outbox and retry |
| GET | /api/audit | Audit trail with filters (record, action, user, dates, search) |
| GET / POST / PATCH | /api/privacy/overview, /api/privacy/requests(/:id) | Consent, retention and data subject requests |
| GET / POST | /api/privacy/candidates/:id/export, /anonymise | Data export (JSON) and anonymisation |
| POST | /api/privacy/retention/run | Anonymise records past the retention period |
| GET / POST / PATCH / DELETE | /api/email-templates(/:id), /:id/render | Email templates |
| GET / POST | /api/candidates/:id/communications, /email | Candidate email history; send an email |
| GET / POST / PATCH | /api/requisitions(/:id), /:id/(submit, approve, reject, cancel) | Job requisitions with approval |
| GET / POST | /api/talent, /api/talent/:id/reengage | Talent pool search and re-engagement |
| GET | /api/reports/recruitment | Funnel, source, vendor, time to hire, stage durations |
| GET / POST | /api/offers/:id/letter, /send, /resend-link | Offer letter, send with signing link |
| GET / POST | /api/public/offer/:token, /accept, /decline | Candidate offer page (no sign-in) |
| GET / POST | /api/interviews/:id/ics, /send-invite, /api/interviews/check-clash | Calendar invites and clash checks |
| GET / POST / PATCH / DELETE | /api/holidays(/:id) | Holiday calendar |
| GET / PATCH / POST | /api/my/dashboard, /profile, /timesheets, /tasks/:id, /documents | Employee self-service |
| GET / POST / PATCH / DELETE | /api/employees/:id/documents, /api/documents/:id(/file) | Employee documents and verification |
| POST | /api/employees/:id/invite | Create an employee portal login |
| GET / POST / DELETE | /api/employees/:id/leave-adjustments, /api/leave-adjustments/:id | Opening balances and corrections |
| GET / POST / PATCH | /api/employees/:id/offboarding, /api/offboarding(/:id), /api/offboarding-tasks/:id | Offboarding checklists |
| GET / POST / PATCH / DELETE | /api/invoices(/:id), /preview, /:id/(issue, paid, cancel, email), /:id/html | Client invoices |
| GET / POST / PATCH | /api/clients(/:id) | Client billing details |
| GET / POST | /api/public/privacy, /api/public/privacy-request | Privacy notice and data requests from the careers page |

### Version 1.7.0 endpoints (Singapore MOM employment compliance)

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | /api/sg/dashboard | Compliance dashboard: informational gaps and upcoming items, optionally filtered by department/location/period |
| GET / POST | /api/sg/rules(/:key)(/history) | The versioned compliance rules engine (Admin only to write) |
| GET / POST | /api/sg/employees/:id/profile, /profile/reveal | Compliance profile (Part IV eligibility, work pass, salary basis, hours); reveal returns the decrypted NRIC/work-pass number |
| GET | /api/sg/employees/:id/(leave-entitlement, records-export, retention, record-completeness) | Statutory leave, employment-record export, retention status, completeness check |
| GET / POST | /api/sg/employees/:id/attendance | Attendance summary / manual clock event |
| POST | /api/sg/attendance/:id/(approve, reject, dispute, correct) | Attendance correction workflow |
| GET / POST / PATCH | /api/sg/devices(/:id) | Clock-in device registration (returns a one-time API key) and status |
| GET | /api/sg/device-logs | Every inbound device event, success or failure |
| POST | /api/public/sg/devices/events | Device webhook (no session; authenticated by the `X-Device-Key` header) |
| GET / POST | /api/sg/overtime, /:id/(approve, reject, exempt, mark-paid) | Overtime calculation and approval lifecycle |
| GET | /api/sg/employees/:id/overtime/monthly | Monthly overtime total vs the statutory cap |
| GET / POST | /api/sg/restday, /:id/(approve, reject) | Rest-day pay calculation and approval |
| GET | /api/sg/employees/:id/restday/alerts | Rest-day interval alerts |
| GET / POST / PATCH / DELETE | /api/sg/holidays(/:id), /:date-or-id/work | Singapore public holiday calendar and holiday-work pay |
| GET / POST | /api/sg/payslips(/:id/html), /:id/send | Itemised payslip generation, printable HTML and delivery |
| GET / POST | /api/my/sg/attendance, /leave-entitlement, /payslips(/:id/html) | Employee self-service equivalents |

Every request is checked on the server against the role's permissions (`server/rbac.py`). Vendor Partner users only receive their own company's records, and Hiring Managers only receive requirements where they are the hiring manager.

Deleting a vendor or requirement unlinks its related records; deleting a candidate also removes that candidate's interviews, notes, scorecards and offers.

---

## Features

### Dashboard
- Pastel KPI tiles (vendors, open requirements, candidates, interviews) with this-month and last-month counts
- Hiring activity chart: new candidates and interviews per week, with interviews already scheduled for the next two weeks
- Submitted vs progressed chart for open requirements, nearest deadline first
- Hiring in progress card for each open requirement (furthest stage reached, deadline), upcoming interviews, recent candidates, hiring pipeline, top vendors and recent activity
- Items waiting for the signed-in user (offers to approve, leave, timesheets, contracts ending, new joiners) shown under the greeting
- Vendor partners, hiring managers and employees keep their own dashboards

### Vendors
- Full CRUD, active/inactive toggle, search and filters by status and size
- Table and grid views, star rating, side-by-side comparison of up to 3 vendors

### Requirements
- Post, edit and delete requirements with vendor assignment
- Status chips combined with search, card and kanban views
- Submission count increases automatically when a candidate is added to a requirement

### Candidates
- AI score rings, status workflow (active, review, placed, rejected)
- Filters by status and requirement, bulk status update
- Vendor placement counts stay in sync when candidates are placed or moved off placed

### CV Upload and AI Scoring
- Drag and drop one or many CVs (PDF, DOCX, TXT, up to 10 MB each) on the Candidates page, or from a requirement
- The platform reads each CV and fills in the candidate automatically: name, email, phone, current title, location, total experience, skills, salary expectation and an assessment summary
- Each CV is matched to the best open requirement (or the one you choose) and scored:
  - **Role fit (0 to 100):** required skills (50), experience level (20), role alignment (15), job description keywords (10), location (5)
  - **CV quality (0 to 100):** contact details, structure, skills depth, experience, education, measurable impact, certifications, length
  - **Overall AI score:** 65% role fit + 35% CV quality (CV quality only when no requirement is linked)
- Verdict (Strong, Good, Partial or Weak match), strengths, gaps and a full score breakdown are shown on the candidate
- "View CV" shows the original CV inside the platform: PDFs in the browser's PDF viewer, Word files as a faithful preview (fonts, colours, bullets, tables and photos), with Download and Open in new tab options
- Re-uploading a CV with an email already in the system updates that candidate instead of creating a duplicate
- Changing a candidate's requirement, or editing a requirement's skills or description, re-scores linked candidates automatically
- Runs fully offline with the Python standard library; no API key or internet connection is needed. Scanned (image-only) PDFs cannot be read

### Interviews
- Kanban board, full table, monthly calendar with month navigation
- Feedback entry marks the interview as completed

### Role based access
- Six roles: Admin, Recruiter, HR Manager, Hiring Manager, Vendor Partner and Management (read-only)
- The sidebar, pages and buttons adapt to the role; the server enforces the same rules on every request
- Admins manage users under **Users & Roles**: create, edit, change role, link to an employee or vendor, deactivate and reset passwords

### ATS: Hiring pipeline
- Kanban board with seven stages (Sourced, Screening, Shortlisted, Interview, Offer, Hired, Rejected), filterable by requirement
- Drag cards between stages; rejecting asks for a reason; dropping on Offer opens the offer form
- Candidate details show the stage, a full timeline (stage moves, notes, offers, scorecards, interviews) and team notes

### ATS: Interview scorecards
- Interviews can be linked to a platform user (panel member), who sees them on their dashboard
- Each interviewer rates technical skills, communication, problem solving and culture fit (1 to 5) with a recommendation; averages are shown per interview

### ATS: Offers
- Create offers (full-time or contract, compensation, bill rate, joining date) and send them for approval
- HR Managers or Admins approve or reject (nobody approves their own offer, except an Admin); then mark as sent, accepted or declined
- Accepting an offer marks the candidate as Hired, creates the employee record with an onboarding checklist and, for contracts, a client placement
- Only HR and Admin can mark a candidate as Hired or Placed directly (pipeline, status buttons or bulk update); Recruiters use the offer workflow

### Careers page
- Public page listing requirements marked "Publish on the careers page" (client name and budget are never shown)
- Candidates apply with their CV; the application is read and scored automatically and appears in the Sourced column with the cover note

### HR: Employees and onboarding
- Employee directory with status (Onboarding, Active, On notice, Exited), type and current client
- Onboarding checklist (documents, compliance, payroll, IT, induction, plus client tasks for consultants); the employee becomes Active when every task is done

### HR: Leave
- Casual (8), sick (8) and earned (15) days per year plus unpaid leave; weekends are not counted; half days supported
- Employees apply for their own leave; HR approves or rejects and can record leave for anyone

### HR: Placements and timesheets
- Placements hold bill rate, pay rate, margin and contract dates, with alerts for contracts ending within 30 days
- Weekly timesheets per consultant: save, submit, approve or reject; billable amount is calculated from the bill rate

### Notifications and email
- Bell with unread count: approvals, interviews, scorecards due, leave and timesheet decisions, new applications, document uploads, contract and document expiry, overdue invoices, privacy deadlines
- Each notification can also be emailed (users can switch this off); all emails are listed in the Email Outbox
- SMTP delivery with retries; without SMTP the platform works fully and keeps emails in the outbox

### Audit trail
- Field-level history of every change (old and new value), with user, role, time and IP address
- Sign-ins, failed sign-ins, CV and document downloads, data exports and anonymisation are recorded
- Filters, CSV export, and a History button on candidates, employees and requisitions

### Data privacy
- Consent box and privacy notice on the careers page; consent time, IP and wording are stored
- Vendor partners must tick the consent box (Upload CVs and Add Candidate) before a candidate is submitted
- Retention period (default 24 months) with review list or automatic anonymisation
- Data subject requests (copy, correction, erasure) from the careers page or logged by staff, with due dates, JSON export and anonymisation
- Employee pay details are visible only to HR and Admin

### Account security
- Forgot password with a one-hour email link; temporary passwords must be changed at first sign-in
- Five failed sign-ins lock the account for 15 minutes; a password reset (by email link or by an Admin) lifts the lock
- Every date is checked as a real calendar date (YYYY-MM-DD) and interview times as a real time (10:00 AM, 14:30 or TBD)

### ATS additions
- **Requisitions:** request headcount with budget and justification; HR or Admin approves and an open requirement is created
- **Offer letters:** generated from an editable template; the candidate receives a secure link to read, sign (typed name) or decline; signature, time and IP are recorded and a signed copy is emailed
- **Interviews:** meeting link, calendar invites (.ics) for panel, extra attendees and candidate; updated and cancelled invites; clash, leave, holiday and weekend warnings
- **Candidate communication:** templates with placeholders, send from the candidate record, full email history; acknowledgement on application and optional rejection email
- **Talent pool:** search all past candidates by keyword, skills, location and experience; rank for a requirement; re-engage
- **Recruitment reports:** source and vendor funnels, time to hire, days in each stage, offer acceptance, requirement ageing, rejection reasons, CSV export

### HR additions
- **Holiday calendar:** excluded from leave days and shown on timesheets and interview scheduling
- **Leave policy:** allocations, pro-rata for joiners and carry forward limits per leave type; HR can add opening balances or corrections as adjustments on an employee's Leave tab
- **Employee self-service:** portal invitations with temporary passwords; employees complete onboarding tasks, upload documents, apply for leave and submit timesheets
- **Documents:** upload, verify or reject with a reason, expiry dates and reminders
- **Offboarding:** exit checklist (plus client tasks for consultants); completing it marks the employee Exited, ends placements and switches off the login
- **Invoicing:** invoices from approved timesheets per client and period, tax, issue, email, mark paid, cancel; each timesheet is billed only once

### Analytics and Settings
- Pipeline, requirement, stack and score distribution charts, CSV export
- Profile and password update, CSV export of vendors, candidates and requirements

---

## Default Seed Data

Created on first run (dates are relative to the day the database is created):

- 10 vendors, 6 requirements, 8 candidates, 6 interviews, activity log
- Seven demo users (one per role), 7 employees, 2 consultant placements (one ending within 30 days), sample offers, leave requests, timesheets and a scorecard
- A pending requisition, national holidays, and built-in email templates

To reset the demo data, stop the app and delete `server/vendora.db`.
