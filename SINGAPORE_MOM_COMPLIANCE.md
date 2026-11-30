# Singapore MOM Employment Compliance Module (v1.7.0)

This document is the full record for the "Implement Singapore MOM Employment Compliance in Vendora AI"
task: what was audited, what was built, how it maps to the Ministry of Manpower (MOM) requirements, what
was tested, what is **not** covered or **not** independently validated, and what to check before relying on
this module for a real pay run. Read the **Validation status** section before anything else.

---

## 1. A note on the original task brief vs. the real codebase

The task brief that started this work described the target platform as a **Django + PostgreSQL + React
modular monolith**. That description does not match Vendora AI. The real application is:

- Backend: **Python 3 standard library only** (`http.server` + `sqlite3`) - zero pip dependencies.
- Frontend: **vanilla JavaScript**, no framework, no build step.
- A set of hand-rolled modules (`hrats.py`, `ops.py`, `ats2.py`, `hr2.py`) bound into one dispatch chain via
  a shared `NOT_HANDLED` sentinel, each owning its own SQL schema and `route()`/`public_route()` functions.
- **Single-tenant**: one deployment serves one company. There is no tenant/organisation/account concept
  anywhere in the schema (verified directly - see §7, "Tenant isolation").

This was confirmed with the product owner before any code was written (rather than guessed at, or built
against the brief's fictional stack and discarded). Every design decision below follows the *real*
architecture's own conventions, not the brief's.

## 2. Existing-feature audit (before this work)

Vendora AI 1.6.1 already had a generic, India/global-oriented HR layer that this module had to extend
without duplicating:

| Already existed | Module K/this work's relationship to it |
|---|---|
| `employees` table, onboarding, offboarding, placements | SG profile is a **separate table** (`sg_employee_profile`) keyed on `employee_id` - a 1:1 extension, not a schema change to `employees`. |
| `holidays` table (generic company holidays) | A **separate** `sg_public_holidays` table - avoids a `UNIQUE(holiday_date)` collision (a company holiday and an SG gazetted holiday can legitimately fall on the same date) and keeps the MOM-specific gazetted/locked/substitute-holiday semantics isolated. |
| `leaves` / `LEAVE_TYPES` / leave balance and approval workflow | **Not replaced.** Statutory annual/sick leave entitlement is computed and reported **alongside** the existing company leave policy (`/api/sg/employees/:id/leave-entitlement`), so HR can see whether company policy already meets or exceeds the legal minimum. |
| `employees` hard-delete (`DELETE /api/employees/:id`) | Intercepted (mirroring `hr2.py`'s existing "protect invoiced timesheets" pattern) to block deletion while SG attendance/overtime/rest-day/payslip records are still inside the retention window - see §6. |
| Timesheets, invoicing, offboarding checklists | Untouched. This module does not touch timesheets/invoicing logic at all. |
| RBAC (`rbac.py`: roles, `ALL_PERMS`, `ROUTE_RULES`) | Extended with four new permissions (`sg.read`, `sg.write`, `sg.rules.manage`, `sg.devices.manage`) and ~39 new route rules, following the exact existing pattern - no new role was created. |

No existing feature was rewritten, renamed, or had its behaviour changed by this work (confirmed by the
480-check pre-existing regression suite passing unchanged - see §8).

## 3. MOM requirement → feature mapping

Every MOM figure below is a **versioned row in the rules engine** (`sg_rules`/`sg_rule_history`), sourced
from the URL shown, not a hardcoded constant in the code. "As fetched" means the live page was read via web
search at build time (November 2026); MOM can and does update these pages, which is exactly why they are
versioned, dated records rather than constants - see §9 for how to update one.

| Module | MOM requirement | Where it lives | Source (as fetched, Nov 2026) |
|---|---|---|---|
| **A** | Employment Act Part IV coverage (workman ≤S$4,500/mo, non-workman ≤S$2,600/mo; managers/executives generally excluded) | `sgc.py: compute_part4()`, rules `part4.workman_salary_cap`, `part4.non_workman_salary_cap` | [Who is covered](https://www.mom.gov.sg/employment-practices/employment-act/who-is-covered) |
| **B** | Accurate, auditable attendance records, incl. device-based clock-in | `sgc.py: record_event()`, `sg_attendance_events`, `sg_devices`, `sg_device_logs` | (general record-keeping duty; no single MOM "attendance API" standard exists - device integration follows the brief's own "generic interface" instruction, not a specific MOM format) |
| **C/D** | Normal hours (9h/day or 44h/week over ≤5 days; 8h/day over >5 days), OT ≥1.5× hourly basic rate, 72h/month OT cap, meal-break rules | `sgc.py: normal_daily_hours_for()`, `hourly_basic_rate()`, `split_normal_ot()`; rules `hours.*`, `overtime.*` | [Hours of work, overtime and rest days](https://www.mom.gov.sg/employment-practices/hours-of-work-overtime-and-rest-days) |
| **E** | Rest-day pay by portion of normal hours worked and who initiated the work | `sgc.py: calc_and_record_restday()`, `band_for_hours()`; rule `restday.pay_table` | Same as C/D (same MOM page covers rest days) |
| **F** | 11 gazetted public holidays/year; holiday pay for required work | `sgc.py: seed_gazetted_holidays()`, `holiday_pay_for_work()`; rule `public_holiday.gazetted_count` | [Public holidays: entitlement and pay](https://www.mom.gov.sg/employment-practices/public-holidays-entitlement-and-pay) |
| **G** | Statutory annual leave (7-14 days by year of service, first-year pro-rated) and paid sick/hospitalisation leave (by completed months of service) | `sgc.py: statutory_annual_leave()`, `statutory_sick_leave()`; rules `annual_leave.*`, `sick_leave.*` | [Annual leave](https://www.mom.gov.sg/employment-practices/leave/annual-leave/eligibility-and-entitlement), [Sick leave](https://www.mom.gov.sg/employment-practices/leave/sick-leave/eligibility-and-entitlement) |
| **H** | Mandatory employment-record fields; retention (2 years current, 1 year after exit) | `sgc.py: record_completeness()`, `retention_status()`, `export_employment_record()`; rule `records.retention` | [Employment records](https://www.mom.gov.sg/employment-practices/employment-records) |
| **I** | Itemised payslip with mandated line items, issued with payment or within 3 working days | `sgc.py: generate_payslip()`, `payslip_html()`; rule `payslip.issue_deadline_days` | [Itemised payslips](https://www.mom.gov.sg/employment-practices/salary/itemised-payslips) |
| **J** | (Internal requirement, not a MOM page) Compliance oversight/dashboard | `sgc.py: dashboard()` | - |
| **K** | (Internal requirement) Rules must be versioned, dated, sourced, auditable, never retroactive | `sgc.py: SEED_RULES`, `get_rule()`, `set_rule()`, `sg_rules`/`sg_rule_history` | - |

## 4. Technical implementation

**Schema.** One new module file, `server/sgc.py` (~1,560 lines), following the existing modular-monolith
convention exactly: its own `SCHEMA`/`migrate(conn)`, bound into the shared namespace via `bind(module)`,
and chained into `index.py`'s dispatch loop using the *same* `NOT_HANDLED` sentinel object the other
modules alias (`ops.NOT_HANDLED`) - this is a correctness-critical detail in this codebase, since dispatch
checks identity (`is not ops.NOT_HANDLED`), not equality.

**Rules engine (Module K).** Every rule is `(rule_key, version, params JSON, effective_from, effective_to,
status, source, calc_method, description)`. Editing a rule (`POST /api/sg/rules`, Admin only) creates a
**new version** effective from a chosen date; the previous version's `effective_to` is set to the day
before, and the change is written to `sg_rule_history`. Every calculation record (`sg_overtime_records`,
`sg_restday_requests`, `sg_payslips`, …) stores the `rule_version` it used. A rule change is therefore never
retroactive - confirmed by test `SGK-02` (a rule effective in the far future does not affect a calculation
made today).

**Field encryption.** NRIC and work-pass numbers are encrypted with AES-256-GCM (the `cryptography` package), keyed from `VENDORA_FIELD_KEY`. The earlier HMAC-keystream cipher is no longer used for new values.
(Superseded: the text below describes the original stopgap, kept for the record.)
**Original note.** NRIC and work-pass numbers were first stored via a home-rolled HMAC-SHA256-keystream cipher
(`encrypt_field`/`decrypt_field`), because the project has zero external dependencies and no vetted AEAD
library is available offline. **This is an explicitly documented stopgap, not production-grade encryption**
- see §7.

**Device integration (Module B).** A single public (non-session) webhook,
`POST /api/public/sg/devices/events`, authenticated by a per-device API key (SHA-256 hashed at rest, shown
once at registration) via the `X-Device-Key` header. Idempotent on a `dedup_key` (defaults to
`employee:event_type:minute-truncated-timestamp`) so a device's retried submission is reported as a
duplicate, never double-counted. Every inbound event - success or failure - is written to
`sg_device_logs` for audit, **except** a request that never identifies a device at all (wrong/missing key),
which is rejected 401 before any log row exists (there is nothing yet to attribute the log to).

**Overnight shifts.** `record_event()` groups a `clock_out` (or `break_start`/`break_end`) under the work
date of the most recent still-open `clock_in` for that employee, not the calendar date of the event itself
- so a 22:00→06:00 shift, or one that crosses a year boundary, is correctly attributed as one 8-hour day
under the start date. Verified by tests `SGB-02` through `SGB-04`.

**Payslips (Module I).** Printable HTML, generated the same way the existing `hr2.invoice_html()` feature
works (there is no PDF library in this dependency-free project; the user prints/saves as PDF from their
browser). Payslip generation **pulls** already-approved overtime/rest-day/holiday-pay figures into one
itemised document - it is explicitly **not** a payroll or CPF engine, per the brief's own instruction not to
build one from scratch.

## 5. Frontend

A new `client/sgc.js`, loaded after `modules2.js`, following the exact existing convention (IIFE nav
injection via `insertAdjacentHTML`, `PAGE_ACCESS`/`registerPage`/`goTo` page system, shared `esc`/`apiFetch`/
`openModal`/`toast`/`badge` helpers). Adds a "Singapore Compliance" nav section (dashboard, SG profiles,
attendance & devices, overtime & rest days, public holidays, payslips, and an admin-only rules editor) and a
compact "My SG Compliance" self-service page (clock in/out, statutory leave entitlement, own payslips).
Verified with a headless-browser pass (Playwright) across every new page and role combination: zero
JavaScript console/page errors, correct role-based nav visibility (confirmed for `hr`, and that `vendor`
sees none of it), and working create/edit/approve flows for a profile, a device, an SG holiday and a
payslip.

## 6. Reports and exports

- **Payslip HTML** (`GET /api/sg/payslips/:id/html`, `GET /api/my/sg/payslips/:id/html`) - itemised,
  printable, matches the existing invoice-HTML pattern.
- **Employment record export** (`GET /api/sg/employees/:id/records-export`) - a JSON bundle of identity,
  work pass, employment dates, working hours, public holidays worked, leave records, payslip history and
  current retention status, for a MOM audit or request.
- **Compliance dashboard** (`GET /api/sg/dashboard`) - informational flags only (incomplete records,
  expiring work passes, missing attendance, overtime approaching/over the cap, pending approvals, missing
  payslips, upcoming holidays, retention alerts, rules due for review). The API itself labels these as
  informational flags, not legal findings - the UI repeats that framing verbatim.

## 7. Outstanding gaps and findings (read before go-live)

These are flagged deliberately rather than papered over, per the brief's own instruction to flag unclear
items for specialist review instead of inventing an interpretation:

1. **NRIC/work-pass encryption (resolved in Phase 1 security work).** The original HMAC-SHA256-keystream XOR, with its key in
   `app_meta`, not a vetted AEAD cipher (e.g. AES-GCM). It is adequate to avoid storing these fields in
   plaintext, but should be upgraded before this is treated as meeting a formal data-protection standard.
2. **Lunar/Islamic-calendar public holidays are not computed.** Chinese New Year, Hari Raya Puasa, Hari Raya
   Haji, Vesak Day and Deepavali follow non-Gregorian calendars; MOM gazettes the exact date close to the
   year in question. Only the 4 fixed-date holidays are seeded automatically - an administrator must add
   and confirm the other 7 every year via **SG Public Holidays** before holiday-pay calculations for those
   dates can be trusted. A year's calendar can be locked once confirmed.
3. **Not a payroll/CPF engine.** No tax, CPF, or other statutory-contribution calculation exists anywhere
   in this module, by design (per the brief). Payslips net overtime/rest-day/holiday pay against basic
   salary only.
4. **The absolute daily-hours ceiling (12h, or 14h with an MOM exemption) is recorded as a rule
   (`hours.max_daily_absolute`) but is not enforced anywhere in the code** - nothing currently blocks or
   warns when a submitted `worked_hours` exceeds it. Worth adding if this module is extended further.
5. **FINDING - `overtime.non_workman_calc_cap` may be unreachable in practice.** Its `salary_cap` (S$2,600)
   is numerically identical to `part4.non_workman_salary_cap`, the figure that *gates* Part-IV eligibility
   for a non-workman in `compute_part4()`. Since overtime calculation is blocked outright (409) for anyone
   not Part-IV-eligible, a non-workman can never reach the overtime endpoint with a salary above S$2,600 in
   the first place - so the rate-capping branch in `ot_hourly_rate_for_non_workman()` is architecturally
   dead code as currently wired. Confirmed by test `SGC-07`. Either the two S$2,600 figures are meant to
   diverge in some circumstance not yet modelled, or this capping logic needs rethinking - a specialist
   should confirm which.
6. **Tenant isolation does not apply.** The original brief assumed a multi-tenant SaaS architecture.
   Confirmed directly against the live schema (test `SGT-01`): no table anywhere has a tenant/organisation/
   company-scoping column. This is a single-tenant application; per-tenant data isolation is not an
   applicable requirement here.
7. **Rest-day and holiday-work pay formulas follow MOM's general pay-formula structure** (hourly basic rate
   × normal daily hours = one day's salary) but were **not checked against a MOM-published worked numeric
   example** for rest-day or holiday pay specifically (none was found at the cited source during this
   build). The overtime hourly-rate formula **was** cross-checked against MOM's own published formula
   `(12 × monthly basic salary) ÷ (52 × 44)` and matches exactly (test `SGC-01`).
8. **MOM page content can change.** The figures in §3 were fetched in November 2026. Before every new tax/
   policy year, an administrator should re-check each source URL and, if a figure changed, add a new rule
   version effective from the date it takes effect (never edit a past version) - the system is designed
   for exactly this, and never silently rewrites a calculation already made.

## 8. Testing

| Suite | Checks | Result |
|---|---|---|
| `qa-tests/sgc_test.py` (new, this task) | 102 | **102 passed, 0 failed** |
| `qa-tests/api_test.py` (pre-existing, full regression) | 480 | **480 passed, 0 failed** (no regression from this work) |

`sgc_test.py` covers every module (A-K), the full RBAC matrix (admin/hr/management/recruiter/hiring-manager/
vendor/employee), explicit boundary and rounding-behaviour cases (salary-cap edges to the cent, OT/rest-day
band edges, annual-leave proration's half-up rounding at an exact `.5` boundary, the monthly-OT-cap
edge), timezone/date-arithmetic edge cases (an overnight shift, a shift crossing a calendar-year boundary, a
Feb-29 leap-day retention calculation), rule-versioning history, and the two findings in §7 (`SGC-07`,
`SGT-01`) - reported as findings, not silently asserted around.

## 9. Deployment / operations notes

- No new dependency, no migration step beyond the normal one: `sgc.migrate(conn)` runs automatically inside
  `init_db()` on first start after upgrading, exactly like every other module.
- No new environment variable is required. The module uses the same `VENDORA_DB` the rest of the app uses.
- First-time setup for a Singapore deployment: see README.md "First-time setup" step 5.
- To change a MOM figure (e.g. a new overtime cap for a new year): **Singapore Compliance → Compliance
  Rules → New version**, supply the new JSON params and an effective-from date. Past calculations are
  untouched; only calculations made on or after that date use the new value.
- To add next year's public holidays: **SG Public Holidays**, confirm/add the 7 lunar/Islamic-calendar dates
  once MOM gazettes them, then lock the calendar.

## 10. Validation status statement

**This module is a software implementation of publicly available MOM guidance as understood and
implemented by an AI coding assistant. It has not been reviewed, certified, or approved by MOM, by Vendora
AI's own legal counsel, or by an independent Singapore employment-law specialist.** No part of this document
or the module itself should be read as a legal opinion, a guarantee of statutory compliance, or
certification of any kind.

What **has** been validated, and how:
- Every formula and table in §3 traces to a live MOM page fetched during this build (URLs cited above).
- The overtime hourly-basic-rate formula was independently cross-checked against MOM's own published
  formula and matches to four decimal places (test `SGC-01`).
- All documented boundary, rounding, timezone and versioning behaviour in §8 was tested and passes.
- The pre-existing application's behaviour is provably unchanged (480/480 regression).

What has **not** been validated:
- Rest-day and public-holiday pay calculations against a MOM-published worked numeric example (§7, item 7).
- Any of this against an actual MOM audit, inspection, or dispute.
- The encryption approach against a formal security/data-protection review (§7, item 1).

**Before relying on this module for a real payroll run, a specialist (an employment lawyer or a MOM-
familiar payroll professional) should review at minimum**: the two findings in §7 (items 5 and 6 are
architectural, not legal, but items 2, 3, 4 and 7 are substantive legal/process gaps), the lunar-holiday
confirmation process, and the rest-day/holiday-pay formulas against real worked examples from current MOM
guidance or a payroll specialist.
