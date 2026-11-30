# Vendora AI: Change Log

## Unreleased: design round 3 (visual refresh)

- New look across the app: a soft lavender background, white rounded cards, lime green for primary actions and the current page, pastel colours for KPI tiles, and soft filled status pills without symbol prefixes. Text and pill colours meet WCAG 2.1 AA contrast.
- Font: Poppins (Google Fonts, already allowed by the content security policy) replaces Plus Jakarta Sans and Inter in the app, the careers page and the offer page.
- Icons: one outline icon set (`VIcon` in `client/theme.js`) for the navigation, the top bar and button icons. Leading emoji in buttons (add, upload, download, calendar and similar) are shown as outline icons.
- Sidebar: a slim icon rail that expands with labels and section names on hover or keyboard focus. A "Keep menu open" button pins it open (remembered in the browser). Sign out is at the bottom of the rail. The phone drawer is unchanged.
- Top bar: account chip with name and role, notification and search controls restyled.
- Main dashboard (Admin, Recruiter, HR, Management) rebuilt: KPI tiles with this-month and last-month counts, a weekly hiring activity chart (new candidates, interviews held and interviews already scheduled ahead), a submitted vs progressed chart for open requirements, a hiring-in-progress card per open requirement, items needing attention under the greeting, recent candidates, hiring pipeline, top vendors, upcoming interviews and recent activity.
- `GET /api/stats` (unscoped roles only) returns a new read-only `dashboard` block: weekly counts, this-month and last-month counts, and open requirements with submitted, progressed and hired counts. Scoped roles (vendor partner, hiring manager) and employees are unchanged.
- Fix: the Workspace section header lost its collapse chevron after sign-in.
- Careers and offer pages use the same palette and font.

## Unreleased: security Phase 1 (audit actions)

- Demo accounts are created only when `VENDORA_DEMO=1` (`start.py` sets it for local use). Their default passwords must be changed at first sign-in. With demo mode off, a demo account still on its default password is deactivated at start-up. The printed default admin password is removed from the console output.
- Administrator: `VENDORA_ADMIN_EMAIL` and `VENDORA_ADMIN_PASSWORD` create the first administrator and restore one if none is active.
- Manual candidates are no longer given a random AI score. The score stays blank until a CV is analysed or the team enters one.
- Careers consent records now store the privacy notice version shown to the applicant. Editing the consent wording or notice creates a new version automatically; the wording of every version is kept on record.
- Responses carry a Content-Security-Policy, `nosniff`, a referrer policy and a permissions policy. CORS is limited to the origins in `VENDORA_CORS_ORIGINS`. The Caddy configuration sends Strict-Transport-Security. Note: the policy allows inline scripts and styles because the single-page app uses them; removing that is planned work.
- Passwords must be at least 10 characters and must not be on a short list of common passwords.
- Sign-in throttling no longer locks an account for 15 minutes after five failures. After five failures an account waits 5 seconds, doubling with each further failure up to 5 minutes; an address is paused for 15 minutes after 30 failures. Administrators can clear a wait with the new unlock endpoint `POST /api/users/{id}/unlock`.
- NRIC and work-pass numbers use AES-256-GCM from the `cryptography` package, with the key in `VENDORA_FIELD_KEY` instead of the database. Values saved by earlier builds are upgraded automatically at the first start with the key set, and the old key row is removed.
- CSV exports neutralise spreadsheet formulas: cells starting with `=`, `+`, `-`, `@`, tab or carriage return are prefixed with an apostrophe.
- New checks: `qa-tests/policy_test.py` (34 Phase 1 checks on its own temporary servers) and `qa-tests/prepare_db.py` (resets demo passwords in a QA database before a suite).

## Unreleased: design round 2 (navigation, accessibility, phone layout)

- Sidebar sections (Workspace, My Workspace, People, Reports, Admin and Singapore Compliance) can be collapsed and expanded. The state is remembered in each browser, and a section that contains the current page always opens.
- Demo sign-in panel: the panel is shown only when the server reports that demo logins are enabled (`VENDORA_DEMO`). The login form is no longer prefilled.
- Accessibility: muted text and status badges meet WCAG 2.1 AA contrast; form controls and icon buttons have accessible names; the login screen, navigation, and main content are landmarks; navigation items and top-bar controls work with the keyboard (Enter and Space); a visible focus outline; reduced-motion support; decorative icons are hidden from screen readers. An automated axe-core scan reports no violations on the login, careers, dashboard, candidates and requirements pages at 1280 px and 390 px (previously 2 to 7 rule types per page).
- Phone layout (600 px and narrower): the sidebar opens as a drawer from a menu button, wide tables scroll horizontally within their card, and the top bar and dialogs fit the screen.

## Version 1.7.0: Singapore MOM employment compliance (November 2026)

A native extension of the Employees module covering Singapore Ministry of Manpower (MOM) Employment Act
requirements: a dedicated compliance profile per employee, attendance with device integration, statutory
overtime and rest-day pay, a public holiday calendar, statutory leave entitlement reporting, employment
records and retention, itemised payslips, a compliance dashboard and a versioned rules engine. Full detail,
including what is and is not independently validated, is in **`SINGAPORE_MOM_COMPLIANCE.md`** - read that
before relying on this module for a real payroll run.

**New backend module (`server/sgc.py`)**

| Module | What it does |
|---|---|
| A - Compliance profile | NRIC/work-pass (field-encrypted), salary basis, contractual hours, workman/manager classification, and a computed Employment Act Part IV eligibility flag with a fully-logged, reversible admin override. |
| B - Attendance & devices | Clock-in/out/break events from manual entry, self-service, or a device webhook (biometric/RFID/PIN/kiosk/mobile), authenticated by a per-device key, idempotent on a dedup key, with correction and dispute workflows. Overnight shifts are grouped under the date the shift started. |
| C/D - Hours & overtime | Normal/overtime split against the lower of contractual or statutory daily hours, at least 1.5x hourly basic rate, a 72-hour monthly cap with an early-warning threshold, and an approve/reject/exempt/mark-paid lifecycle. |
| E - Rest days | Employer- vs employee-initiated rest-day work paid by the statutory day-multiple table, with an alert when the gap between genuine rest days exceeds the statutory maximum. |
| F - Public holidays | A separate Singapore public-holiday calendar (11 gazetted days/year); the 4 fixed-date holidays are seeded automatically, the 7 lunar/Islamic-calendar holidays must be confirmed by an admin each year; a year can be locked once confirmed. |
| G - Statutory leave | Annual and sick/hospitalisation leave entitlement by completed service, reported alongside (never replacing) the existing company leave policy. |
| H - Employment records | Completeness check against the MOM-required field list, and a retention calculation (current vs former employee) that blocks hard-deleting an employee still inside the retention window. |
| I - Payslips | Itemised, printable payslips that pull already-approved overtime/rest-day/holiday pay into one document - not a payroll or CPF engine. |
| J - Dashboard | Informational flags: incomplete records, expiring work passes, missing attendance, overtime approaching/over the cap, pending approvals, missing payslips, upcoming holidays, retention alerts and rules due for review. |
| K - Rules engine | Every MOM figure (salary caps, hour limits, the OT multiplier, pay tables, leave tables, retention periods) is a versioned, dated, sourced row - never a hardcoded constant - so changing a rule never rewrites a calculation already made under an earlier version. |

**New frontend ("Singapore Compliance" nav section + "My SG Compliance" self-service page)** - compliance
dashboard, SG profiles with a tabbed detail view (profile, attendance, overtime, rest days, leave, records),
attendance & devices, overtime & rest-day approval queues, the public holiday calendar, payslips, and an
admin-only rules editor.

**Testing** - `qa-tests/sgc_test.py` (102 checks): every module, the full RBAC matrix, boundary/rounding
cases (salary-cap edges, OT/rest-day band edges, leave-proration half-up rounding), timezone/date-arithmetic
edge cases (overnight and year-boundary shifts, a leap-day retention calculation), and rule-versioning
history. The existing 480-check `api_test.py` suite was re-run in full and shows no regressions.

**Known limitations** (see `SINGAPORE_MOM_COMPLIANCE.md` for the complete gap report) - NRIC/work-pass
encryption is a documented stopgap (HMAC-keystream, not a vetted AEAD cipher); lunar-calendar holidays need
a human to confirm the exact date each year; this is not a payroll/CPF engine; and nothing in this module
has been reviewed by MOM or an employment lawyer - see the validation-status statement before relying on it
for a real pay run.

## Version 1.6.1: QA review fixes (November 2026)

A full feature review (480 API checks, 140 browser workflow checks and every page for all seven roles) found the issues below. All are fixed; existing databases upgrade automatically and no data changes are needed.

**Critical**
- Vendor Partners could not submit candidates at all. The server requires the candidate's data privacy consent for vendor submissions, but the Upload CVs dialog and the Add Candidate form had no consent box, so every vendor upload and manual submission failed. Both forms now show a required consent box for Vendor Partners and send the confirmation with the request.

**High**
- Dates were checked only for their shape, so impossible dates such as 30 February or month 13 were accepted. Leave requests and offboarding with such a date caused a server error; offers, holidays, placements and requisitions stored them; an offer with such a joining date could later fail when accepted. Interviews accepted any text as a date (for example "next tuesday"), which broke calendar invites. Every date is now validated as a real calendar date, and interview times must be a real time (10:00 AM, 14:30 or TBD).
- A Recruiter could mark a candidate as Placed from the status buttons, the edit form or bulk update. Placed is the Hired stage, so this created an employee record and onboarding checklist and bypassed the rule that only HR or Admin may hire. The same rule now applies to the status (server and UI); Recruiters use the offer workflow.
- After five failed sign-ins, the lockout message tells people to reset their password, but a successful reset (by email link or by an Admin) did not lift the lockout for 15 minutes. A reset now lifts it.

**Medium and low**
- Interview clash check returned a server error for a non-numeric duration.
- Notifications and audit trail returned a server error for non-numeric paging values; they now return a clear message.
- Deleting a placement, holiday or leave adjustment that does not exist reported success; it now returns "not found".
- Deleting an employee left their leave adjustments behind.
- Queued emails could wait up to 10 seconds before the SMTP worker picked them up (the worker was woken before the email was saved). They now go out within about a second.
- Calendar (.ics) download for an interview saved with an invalid date by an earlier version now explains the problem instead of failing.
- Vendor Partners saw an empty AI Score column and score ring; these are now hidden for them.
- New invoice: clicking Preview again (for example after changing the period) cleared the billing address, email and tax ID already typed; they are now kept.

## Version 1.6.0: Notifications, audit trail, data privacy, ATS and HR extensions

**Platform foundation**
- In-app notifications with an unread counter, plus optional email copies per user.
- Email outbox for every email the platform creates; SMTP delivery (with retries and a test button) is configured in Admin Settings.
- Field-level audit trail (old and new values, user, role, IP), including sign-ins, failed sign-ins, downloads, exports and privacy actions. Filters, CSV export and per-record history.
- Data privacy: consent capture on the careers page and for vendor submissions, retention period with review or automatic anonymisation, data subject requests with due dates, JSON export and anonymisation. Pay details are limited to HR and Admin.
- Account security: forgot password by email link, forced change of temporary passwords, lockout after five failed sign-ins.
- New Admin Settings page (company, email delivery, offer letter, privacy, leave policy, invoicing, recruiting rules) and Email Templates page.

**ATS**
- Job requisitions with headcount, budget, justification and approval; approval creates the requirement. Optional rule that requirements must come from a requisition.
- Offer letters from an editable template, sent with a secure link; the candidate signs online (typed name, time and IP recorded) or declines. Signed copies are emailed and viewable.
- Interview calendar invites (.ics) with meeting links for the panel, other attendees and the candidate; updates and cancellations are sent automatically; clash, leave, holiday and weekend warnings; reschedule screen.
- Candidate emails from templates with full history; acknowledgement on application; optional rejection email when rejecting.
- Talent pool search with ranking for a requirement and re-engagement.
- Recruitment reports: source and vendor funnels, time to hire, stage durations, offer acceptance, ageing and rejection reasons.
- Requirements now have a headcount.

**HR**
- Holiday calendar; holidays are excluded from leave days.
- Reminders: interviews tomorrow (panel and hiring manager) and overdue onboarding tasks (new joiner).
- Leave policy with pro-rata allocation for joiners and carry forward to the next year (counted from the year the platform is installed, or a year set in Admin Settings). HR can enter opening balances and corrections as leave adjustments.
- New Employee role with self-service portal (profile, onboarding tasks, documents, leave, timesheets); HR invites employees with a temporary password. Demo login: consultant@vendora.ai / demo123.
- Employee documents with verification, rejection reasons and expiry reminders.
- Offboarding checklists; completion marks the employee Exited, ends placements and switches off the login.
- Client invoicing from approved timesheets with tax, numbering, issue, email, payment and cancellation; invoiced timesheets are locked.

**Fixes**
- Careers applications with CVs larger than about 750 KB were rejected ("Request body too large"); the limit is now 10 MB.

## Version 1.5.0: Role based login, ATS and HR modules

**Roles and users**
- Six roles with server-side permission checks on every API request: Admin, Recruiter, HR Manager, Hiring Manager, Vendor Partner and Management (read-only).
- Demo users for each role (see README). The login screen lists them; click one to fill the form.
- New Users & Roles page (Admin): create and edit users, change roles, link a user to an employee or vendor record, deactivate and reset passwords. Deactivating a user or changing their role signs them out.
- Vendor Partners only see their own company's requirements and candidates; AI scores and internal notes are never sent to them. Hiring Managers only see requirements where they are the hiring manager.
- The sidebar, pages and buttons adapt to the signed-in role.

**ATS**
- Hiring pipeline kanban with drag and drop, stage history and team notes on every candidate.
- Interview scorecards (four ratings and a recommendation) with averages; interviews can be linked to a platform user.
- Offer management with an approval step, then sent, accepted or declined. Accepting an offer hires the candidate and starts onboarding automatically.
- Public careers page (`careers.html`) for requirements marked as public; applications are read and scored like uploaded CVs.
- Requirements now have a hiring manager, an employment type and a "Publish on the careers page" option.

**HR**
- Employees directory and onboarding checklists (created automatically for new hires).
- Leave management with balances, half days, approvals and cancellation.
- Placements and contracts with bill rate, pay rate, margin and end-date alerts.
- Weekly timesheets with submit, approve and reject.

**Other**
- Role specific dashboards for Vendor Partners and Hiring Managers; HR, offer and pipeline summary on the main dashboard.
- Existing databases are upgraded automatically on start; existing data is kept.
- `.js` files are always served with the JavaScript content type (some Windows setups map them to plain text).

## Version 1.4.0: CV viewer and update safety

- New "View CV" button (candidate details, AI assessment panel, upload results and the CV badge in the table) opens the original CV inside the platform. PDFs use the browser's PDF viewer; Word files are shown as a faithful preview; TXT files as plain text. Download and Open in new tab are available.
- Fixed: on Windows, starting the app while an older copy was still running let both share the same port, so the old code kept answering and fixes did not take effect. The server now binds its ports exclusively and `start.py` stops with a clear message if another copy is running.
- The running version is shown on the login screen and in the sidebar (red if the server is out of date).

## Support for company profile CV format

- Profile-style CVs (first name only in the Title style, no email or phone, PORTFOLIO section) are now read correctly.
- "Portfolio", "Project details" and "Case studies" are recognised as sections, so project names are no longer mistaken for the candidate name and project text no longer counts as skills.
- Re-uploading a CV without an email updates the existing candidate when the name and title (or file name) match.
- Added two fictional sample CVs in this format: `Sample_CV_Riya_Same_Format.docx` and `Sample_CV_Riya_Recommended.docx`.

## Fix: Candidate names on designed CV templates

- Names were saved as "Unnamed Candidate" for most template-based CVs (Canva, Word templates, job portal formats).
- The reader now handles letter-spaced names ("P R U T H V I R A J"), first and last name on separate lines, names in a sidebar or header, names on the same line as the job title, honorifics and credentials ("CA", "Dr.", ", PMP"), five-word names and single first names.
- The largest text on the page is now used as a strong signal for the name, alongside the email address and file name.
- If a name genuinely cannot be read (for example when it is part of an image or logo), the candidate is saved as "Unnamed (file name)" with an "Add name" prompt in the upload results; editing the name clears the warning.
- Upper-case job titles are tidied ("PROJECT MANAGER" becomes "Project Manager").

## New Feature: CV Upload with Automatic AI Scoring

- "Upload CVs" on the Candidates page (and on each requirement) accepts several PDF, DOCX or TXT files at once.
- Each CV is read offline, the candidate is created automatically with all fields filled, and no manual entry is needed.
- Every CV receives a role fit score, a CV quality score, an overall AI score, a verdict, strengths, gaps and an itemised breakdown.
- CVs are auto-matched to the best open requirement when the fit is 50 or above; the vendor is taken from that requirement unless one is chosen.
- Duplicate CVs (same email) update the existing candidate; the original file can be downloaded from the candidate record.
- Scores refresh automatically when a candidate's requirement changes or a requirement's criteria are edited; a manual "Re-score" button is also available.
- New files: `server/cv_extract.py`, `server/cv_analyzer.py`, `sample-cvs/`. The database is migrated automatically on start.

## Review Fixes (October 2026)

Summary of defects found during the platform review and how each was resolved.

## Critical

| # | Area | Issue found | Resolution |
|---|------|-------------|------------|
| 1 | Backend, Delete | Deleting a vendor, requirement or candidate that had related records failed with "FOREIGN KEY constraint failed". | Related records are unlinked (vendor, requirement) or removed (a candidate's interviews) before the delete. |
| 2 | Security | Bulk update accepted arbitrary column names, allowing SQL injection (for example renaming every vendor). | Bulk update now accepts only the status field with validated values. |
| 3 | Security | No HTML escaping anywhere. Any name, note or feedback containing HTML was executed in the browser (stored XSS). Names with quotes broke buttons. | All API data is escaped before rendering; inline handler arguments are safely quoted; toasts render as text. |
| 4 | Frontend, Forms | Every validation and login error message was hidden by CSS, so failed logins and empty required fields gave no feedback. | Error messages now display correctly. |
| 5 | Auth | Sessions were held in memory; any server restart left the UI stuck on "Unauthorized" errors. A 401 toast also appeared on the login screen every 60 seconds. | Sessions are stored in SQLite; an expired session returns the user to the login screen with a message; background polling stops when signed out. |

## Functional

| # | Area | Issue found | Resolution |
|---|------|-------------|------------|
| 6 | Vendors | Switching from Grid back to Table did not work (the table was destroyed). Grid view ignored the size filter. | Separate grid container; both views and all filters work. |
| 7 | Vendors | Table headers were misaligned with the compare checkbox column. | Header column added. |
| 8 | Vendors | Edit form could not change experience or USP; "500+" size missing from filter. | Fields and option added. |
| 9 | Requirements | The search box lost focus after every keystroke (only one character could be typed). Search ignored the selected status chip. | List-only refresh; search and status combine. |
| 10 | Requirements | Returning to the page after Kanban needed two clicks to get back to cards. | View state resets correctly. |
| 11 | Navigation | Saving from a modal (for example Add Vendor on the Dashboard, Schedule on Candidates) replaced the current page with another page while the sidebar still showed the old one. | The current page is refreshed instead, and filters are kept on Candidates. |
| 12 | Interviews | The Calendar button never appeared, and the calendar only showed the current month. | Button added to the header; previous, next and today navigation added. |
| 13 | Interviews | "View Candidate" only opened the Candidates list. | Opens the specific candidate. Requirement and vendor links now filter the candidate list. |
| 14 | Analytics | "Top Vendors by Placements" opened the wrong vendor (used the list position as the ID). | Uses the vendor ID. |
| 15 | Settings | Profile and Settings items in the avatar menu did nothing; preference toggles reset on reload; passwords of any length accepted; duplicate email returned a server error. | Menu items work, preferences persist on the device, minimum 6 characters, clear duplicate email message. |
| 16 | Data | Vendor placements and requirement submissions never changed when candidates were placed or added. | Counts stay in sync, including bulk updates and deletes. |
| 17 | Data | Seed dates were in early 2025, so "upcoming" interviews were all in the past and the calendar was empty. | Seed dates are relative to the date the database is created. |
| 18 | Dates | Dates could display one day early for users west of UTC. | Dates are parsed as local dates. |
| 19 | Edit modals | Editing a requirement or candidate linked to an inactive vendor silently removed the vendor. | All vendors listed, inactive ones labelled. |
| 20 | Export | CSV exports would contain escaped characters and omitted stack and skills. | Clean UTF-8 CSV including all fields. |

## Robustness and Housekeeping

- Input validation on the API (required fields, status and priority values, rating 0 to 5, AI score 0 to 100, valid vendor and requirement references); invalid IDs return 404 instead of a server error.
- Salted PBKDF2 password hashing; existing SHA-256 hashes upgrade automatically on next login.
- Threaded server; the API also serves the frontend so the app works from a single port.
- `start.py` runs both servers in one process, shuts down cleanly on Ctrl+C, and reports a clear message if a port is busy.
- Logout revokes the token on the server.
- Light-theme fixes for elements still styled for the old dark theme (bulk and compare bars, search icons, calendar chips, rating stars).
- Collapsed sidebar now shows icons only on small screens.
- Removed `package.json`, which described a Node/Fastify/React build that does not exist in this project.

## Not Changed (for awareness)

- AI score for new candidates is still a random number between 70 and 95 when none is entered; there is no AI model behind it yet.
- Platform preference toggles are stored in the browser only and do not drive notifications.
- `VendoraAI.jsx` and `vendora-ai-v2.html` from the original upload are earlier standalone prototypes with mock data and are not part of this build.
