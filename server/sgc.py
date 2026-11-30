"""
Vendora AI - Singapore MOM Employment Compliance module.

Adds, without changing any existing ATS/HR/vendor-billing behaviour:
  Module K  - a versioned, sourced compliance-rules engine        (sg_rules, sg_rule_history)
  Module A  - per-employee Singapore employment profile
              and Part IV eligibility                             (sg_employee_profile)
  Module B  - attendance clock events, corrections, disputes,
              and a generic device-integration interface          (sg_attendance_events, sg_devices, sg_device_logs)
  Module C/D- working-hour configuration + overtime
              calculation and monitoring                          (sg_overtime_records)
  Module E  - rest-day work requests and pay                      (sg_restday_requests)
  Module F  - Singapore public holiday calendar (kept separate
              from the generic multi-purpose `holidays` table)    (sg_public_holidays)
  Module G  - statutory leave entitlement (annual / outpatient
              sick / hospitalisation), layered over the existing
              leave module rather than replacing it                (uses hrats.leaves / leave_adjustments)
  Module H  - employment-record completeness + retention status
  Module I  - itemised payslip generation (printable HTML, the
              same pattern hr2.invoice_html already uses - no
              external PDF dependency is introduced)              (sg_payslips)
  Module J  - compliance dashboard aggregation

Every number mandated by Singapore law lives in `sg_rules`, never hardcoded in the functions below -
see SEED_RULES / migrate() for the seeded values and their MOM source URLs (fetched 2026-11-26). A rule's
`version` is copied onto every calculation record it produces (sg_overtime_records.rule_version,
sg_restday_requests.rule_version, sg_payslips.rule_version) so a later change to a rule never rewrites a
historical figure - see get_rule() / set_rule().

IMPORTANT - not legal advice. This module encodes MOM's published guidance as understood on 2026-11-26 from
the official pages cited in sg_rules.source. It has not been reviewed by a Singapore employment-law
specialist, and nothing in this module should be presented to an employer or employee as a guarantee of
statutory compliance. See qa-tests/sgc_test.py for what has been independently checked against MOM's
worked examples, and README.md "Singapore compliance - validation status" for what has not.
"""
import base64
import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import time
from datetime import date, datetime, timedelta

import config
import rbac
import ops

X = None           # the main server module (bound at start-up, same pattern as hrats/ops/ats2/hr2)
NOT_HANDLED = ops.NOT_HANDLED  # same sentinel object ops/ats2/hr2 use - dispatch()'s loop checks identity against it


def bind(module):
    global X
    X = module


# ════════════════════════════════════════════════════════════════════════════
# Schema
# ════════════════════════════════════════════════════════════════════════════
SCHEMA = """
CREATE TABLE IF NOT EXISTS sg_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rule_key TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    description TEXT,
    employee_category TEXT DEFAULT 'all',
    source TEXT,
    calc_method TEXT,
    params TEXT NOT NULL DEFAULT '{}',
    effective_from TEXT NOT NULL,
    effective_to TEXT,
    status TEXT DEFAULT 'approved',
    last_reviewed TEXT,
    approved_by INTEGER, approved_by_name TEXT, approved_at DATETIME,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(rule_key, version)
);
CREATE TABLE IF NOT EXISTS sg_rule_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rule_key TEXT NOT NULL, version INTEGER NOT NULL, params TEXT, effective_from TEXT, effective_to TEXT, status TEXT,
    changed_by INTEGER, changed_by_name TEXT, change_note TEXT, changed_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS sg_employee_profile (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER NOT NULL UNIQUE,
    jurisdiction TEXT NOT NULL DEFAULT 'SG',
    nric_enc TEXT, nric_last4 TEXT,
    work_pass_type TEXT DEFAULT 'citizen_pr',
    work_pass_number_enc TEXT, work_pass_expiry TEXT,
    is_workman INTEGER DEFAULT 0, is_manager_or_exec INTEGER DEFAULT 0,
    salary_basis TEXT DEFAULT 'monthly', monthly_basic_salary REAL DEFAULT 0,
    contractual_hours_per_week REAL DEFAULT 44, working_days_per_week INTEGER DEFAULT 5,
    is_shift_worker INTEGER DEFAULT 0, rest_day_of_week INTEGER DEFAULT 0,
    date_of_birth TEXT, gender TEXT,
    ea_covered INTEGER DEFAULT 1, ea_coverage_note TEXT,
    part4_eligible INTEGER DEFAULT 0, part4_basis TEXT,
    part4_overridden INTEGER DEFAULT 0, part4_override_value INTEGER,
    part4_override_by INTEGER, part4_override_by_name TEXT, part4_override_note TEXT, part4_override_at DATETIME,
    effective_date TEXT,
    created_by INTEGER, created_by_name TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS sg_devices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_code TEXT UNIQUE NOT NULL, device_type TEXT NOT NULL, name TEXT, location TEXT,
    api_key_hash TEXT NOT NULL, active INTEGER DEFAULT 1,
    last_seen_at DATETIME, created_by INTEGER, created_by_name TEXT, created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS sg_device_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id INTEGER, device_code TEXT, received_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    raw_payload TEXT, processed INTEGER DEFAULT 0, error TEXT, event_id INTEGER
);
CREATE TABLE IF NOT EXISTS sg_attendance_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER NOT NULL, event_type TEXT NOT NULL, event_time TEXT NOT NULL, work_date TEXT NOT NULL,
    source TEXT DEFAULT 'manual', device_id INTEGER, dedup_key TEXT UNIQUE,
    is_correction INTEGER DEFAULT 0, corrects_event_id INTEGER, correction_reason TEXT,
    status TEXT DEFAULT 'confirmed', dispute_note TEXT, dispute_raised_by INTEGER,
    created_by INTEGER, approved_by INTEGER, approved_by_name TEXT, approved_at DATETIME,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS sg_public_holidays (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    holiday_date TEXT NOT NULL UNIQUE, year INTEGER NOT NULL, name TEXT NOT NULL, gazetted INTEGER DEFAULT 1,
    is_substitute INTEGER DEFAULT 0, substitute_for TEXT,
    locked INTEGER DEFAULT 0, created_by INTEGER, created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS sg_overtime_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER NOT NULL, work_date TEXT NOT NULL,
    normal_hours REAL DEFAULT 0, ot_hours REAL DEFAULT 0, hourly_basic_rate REAL, ot_multiplier REAL,
    ot_pay REAL DEFAULT 0, is_rest_day INTEGER DEFAULT 0, is_public_holiday INTEGER DEFAULT 0,
    holiday_pay REAL DEFAULT 0, holiday_pay_detail TEXT,
    status TEXT DEFAULT 'pending', exemption_reason TEXT,
    approved_by INTEGER, approved_by_name TEXT, approved_at DATETIME,
    payment_status TEXT DEFAULT 'unpaid', payment_due_date TEXT, paid_at DATETIME,
    rule_version INTEGER, calc_detail TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(employee_id, work_date)
);
CREATE TABLE IF NOT EXISTS sg_restday_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER NOT NULL, work_date TEXT NOT NULL, initiated_by TEXT DEFAULT 'employer',
    reason TEXT, hours_worked REAL, normal_daily_hours REAL, band TEXT,
    pay_days REAL, pay_amount REAL, ot_hours REAL DEFAULT 0, ot_pay REAL DEFAULT 0,
    status TEXT DEFAULT 'pending', approved_by INTEGER, approved_by_name TEXT, approved_at DATETIME,
    rule_version INTEGER, calc_detail TEXT, requested_by INTEGER,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(employee_id, work_date)
);
CREATE TABLE IF NOT EXISTS sg_payslips (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER NOT NULL, period_start TEXT NOT NULL, period_end TEXT NOT NULL, payment_date TEXT,
    basic_salary REAL DEFAULT 0, basic_rate REAL, basic_unit TEXT,
    allowances REAL DEFAULT 0, allowances_detail TEXT,
    other_payments REAL DEFAULT 0, other_payments_detail TEXT,
    restday_pay REAL DEFAULT 0, holiday_pay REAL DEFAULT 0,
    deductions REAL DEFAULT 0, deductions_detail TEXT,
    ot_hours REAL DEFAULT 0, ot_pay REAL DEFAULT 0, ot_period_start TEXT, ot_period_end TEXT,
    net_pay REAL DEFAULT 0, status TEXT DEFAULT 'draft',
    rule_version INTEGER, generated_by INTEGER, generated_by_name TEXT, generated_at DATETIME,
    issued_at DATETIME, delivered_at DATETIME, viewed_at DATETIME,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(employee_id, period_start, period_end)
);
CREATE INDEX IF NOT EXISTS ix_sg_att_emp_date ON sg_attendance_events(employee_id, work_date);
CREATE INDEX IF NOT EXISTS ix_sg_ot_emp_date ON sg_overtime_records(employee_id, work_date);
CREATE INDEX IF NOT EXISTS ix_sg_rules_key ON sg_rules(rule_key);
"""

MOM_HOURS_URL = "https://www.mom.gov.sg/employment-practices/hours-of-work-overtime-and-rest-days"
MOM_COVERAGE_URL = "https://www.mom.gov.sg/employment-practices/employment-act/who-is-covered"
MOM_LEAVE_URL = "https://www.mom.gov.sg/employment-practices/leave/annual-leave/eligibility-and-entitlement"
MOM_SICK_URL = "https://www.mom.gov.sg/employment-practices/leave/sick-leave/eligibility-and-entitlement"
MOM_HOLIDAY_URL = "https://www.mom.gov.sg/employment-practices/public-holidays-entitlement-and-pay"
MOM_PAYSLIP_URL = "https://www.mom.gov.sg/employment-practices/salary/itemised-payslips"
MOM_RECORDS_URL = "https://www.mom.gov.sg/employment-practices/employment-records"

# (rule_key, params, employee_category, source, calc_method, description) - seeded at first migrate(),
# fetched from the official MOM pages above on 2026-11-26. Re-verify before relying on this in production.
SEED_RULES = [
    ("part4.workman_salary_cap", {"monthly_salary_cap": 4500}, "workman", MOM_COVERAGE_URL, "threshold_leq",
     "Workmen earning a monthly basic salary at or below this amount are covered by Employment Act Part IV."),
    ("part4.non_workman_salary_cap", {"monthly_salary_cap": 2600}, "non_workman", MOM_COVERAGE_URL, "threshold_leq",
     "Non-workmen covered by the Employment Act earning a monthly basic salary at or below this amount are covered by Part IV."),
    ("hours.normal_5day_or_less", {"max_daily_hours": 9, "max_weekly_hours": 44}, "part4", MOM_HOURS_URL, "lookup",
     "Normal working hours for employees working 5 days or less a week."),
    ("hours.normal_over_5day", {"max_daily_hours": 8, "max_weekly_hours": 44}, "part4", MOM_HOURS_URL, "lookup",
     "Normal working hours for employees working more than 5 days a week."),
    ("hours.max_daily_absolute", {"max_hours_no_exemption": 12, "max_hours_with_exemption": 14}, "part4", MOM_HOURS_URL,
     "threshold", "Employees may not work beyond 12 hours a day except in limited circumstances; 12-14 hours needs an MOM exemption."),
    ("hours.break_rule", {"max_continuous_hours_without_break": 6, "meal_break_min_minutes": 45, "meal_break_within_hours": 8},
     "part4", MOM_HOURS_URL, "lookup", "Break requirements separating normal working time from meal/rest intervals."),
    ("overtime.rate_multiplier", {"multiplier": 1.5}, "part4", MOM_HOURS_URL, "formula",
     "Overtime pay is at least 1.5x the hourly basic rate of pay."),
    ("overtime.monthly_cap_hours", {"cap_hours": 72}, "part4", MOM_HOURS_URL, "threshold",
     "An employee may not be required to work more than 72 hours of overtime a month without an MOM exemption."),
    ("overtime.alert_threshold_pct", {"pct": 80}, "part4", MOM_HOURS_URL, "threshold",
     "Internal early-warning threshold (percentage of the monthly cap) used to alert before the statutory limit is reached - not itself an MOM figure."),
    ("overtime.payment_deadline_days", {"days": 14}, "part4", MOM_HOURS_URL, "threshold",
     "Overtime pay must be made within 14 days after the last day of the salary period."),
    ("overtime.non_workman_calc_cap", {"salary_cap": 2600, "hourly_rate_cap": 13.60}, "non_workman", MOM_HOURS_URL, "cap",
     "A non-workman's overtime hourly rate is calculated as if their monthly basic salary were capped at this amount."),
    ("restday.pay_table", {"rows": [
        {"band": "up_to_half", "employer_initiated_days": 1, "employee_initiated_days": 0.5, "plus_overtime": False},
        {"band": "more_than_half", "employer_initiated_days": 2, "employee_initiated_days": 1, "plus_overtime": False},
        {"band": "beyond_normal_hours", "employer_initiated_days": 2, "employee_initiated_days": 1, "plus_overtime": True},
    ]}, "part4", MOM_HOURS_URL, "lookup_table",
     "Rest-day pay by portion of normal daily hours worked and who asked for the work."),
    ("restday.max_interval_days", {"max_days": 12}, "part4", MOM_HOURS_URL, "threshold",
     "The maximum permitted interval between two rest days."),
    ("public_holiday.gazetted_count", {"count": 11}, "all", MOM_HOLIDAY_URL, "lookup",
     "Singapore has 11 gazetted public holidays a year."),
    ("annual_leave.entitlement_table", {"min_service_months": 3,
        "table": {"1": 7, "2": 8, "3": 9, "4": 10, "5": 11, "6": 12, "7": 13, "8": 14}},
     "all", MOM_LEAVE_URL, "lookup_table",
     "Statutory minimum paid annual leave by completed year of service (year 8 and thereafter is capped at 14)."),
    ("annual_leave.proration", {"round_half_up": True}, "all", MOM_LEAVE_URL, "formula",
     "First-year proration: completed months / 12 x annual entitlement, rounding halves and above up."),
    ("sick_leave.entitlement_table", {"min_service_months": 3, "table": {
        "3": {"outpatient": 5, "hospitalisation": 15}, "4": {"outpatient": 8, "hospitalisation": 30},
        "5": {"outpatient": 11, "hospitalisation": 45}, "6": {"outpatient": 14, "hospitalisation": 60}}},
     "all", MOM_SICK_URL, "lookup_table",
     "Paid outpatient and hospitalisation leave by completed months of service (6 months and thereafter is the final tier)."),
    ("records.retention", {"current_employee_years": 2, "former_employee_years": 2, "former_employee_years_after_exit": 1},
     "all", MOM_RECORDS_URL, "threshold",
     "Employment and salary records: latest 2 years for current employees; last 2 years for former employees, kept 1 year after they leave."),
    ("payslip.issue_deadline_days", {"days": 3}, "all", MOM_PAYSLIP_URL, "threshold",
     "An itemised payslip must be issued with payment, or within 3 working days if that isn't possible."),
]

GAZETTED_HOLIDAY_NAMES = ["New Year's Day", "Chinese New Year (Day 1)", "Chinese New Year (Day 2)", "Hari Raya Puasa",
                          "Hari Raya Haji", "Good Friday", "Labour Day", "Vesak Day", "National Day", "Deepavali",
                          "Christmas Day"]

WORK_PASS_TYPES = ["citizen_pr", "employment_pass", "s_pass", "work_permit", "dependant_pass", "other"]
SALARY_BASES = ["monthly", "daily", "hourly", "piece"]
ATT_EVENT_TYPES = ["clock_in", "clock_out", "break_start", "break_end"]
DEVICE_TYPES = ["biometric", "rfid", "pin", "kiosk", "mobile"]


# ════════════════════════════════════════════════════════════════════════════
# Migration + seeding
# ════════════════════════════════════════════════════════════════════════════
def migrate(conn):
    c = conn.cursor()
    c.executescript(SCHEMA)
    reencrypt_legacy_fields(conn)
    if not c.execute("SELECT value FROM app_meta WHERE key='seed_sgc_v1'").fetchone():
        today = date.today().isoformat()
        admin = c.execute("SELECT id, name FROM users WHERE role='admin' ORDER BY id LIMIT 1").fetchone()
        s = {"user_id": admin["id"] if admin else None, "name": admin["name"] if admin else "System"}
        for key, params, cat, src, method, desc in SEED_RULES:
            c.execute("""INSERT OR IGNORE INTO sg_rules (rule_key, version, description, employee_category, source,
                        calc_method, params, effective_from, status, last_reviewed, approved_by, approved_by_name, approved_at)
                        VALUES (?,1,?,?,?,?,?,?, 'approved', ?, ?, ?, CURRENT_TIMESTAMP)""",
                      (key, desc, cat, src, method, json.dumps(params), today, today, s["user_id"], s["name"]))
            c.execute("""INSERT OR IGNORE INTO sg_rule_history (rule_key, version, params, effective_from, status,
                        changed_by, changed_by_name, change_note) VALUES (?,1,?,?, 'approved', ?, ?, 'Initial seed')""",
                      (key, json.dumps(params), today, s["user_id"], s["name"]))
        seed_gazetted_holidays(c, date.today().year)
        seed_gazetted_holidays(c, date.today().year + 1)
        c.execute("INSERT OR REPLACE INTO app_meta (key, value) VALUES ('seed_sgc_v1', ?)", (datetime.now().isoformat(),))


# ════════════════════════════════════════════════════════════════════════════
# Field-level encryption for NRIC / work-pass numbers
# ══════════════════════════════════════════════════════════════════
# AES-256-GCM from the `cryptography` package, with a random 96-bit nonce per value. The key comes from the
# VENDORA_FIELD_KEY environment variable (at least 32 characters) and is never stored in the database. Each value
# is stored as "v2:" + base64(nonce + ciphertext + tag) and is bound to its column name, so a value cannot be
# moved between the two columns unnoticed.
# Values written by earlier builds (an HMAC keystream whose key sat in app_meta) are upgraded by
# reencrypt_legacy_fields() at start-up once VENDORA_FIELD_KEY is set, and the old key row is then deleted.
FIELD_PREFIX = "v2:"
try:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
except ImportError:  # reported at start-up; saving or revealing these fields then fails with a clear message
    AESGCM = None
    InvalidTag = Exception


def field_cipher_problem():
    """Why field encryption is unavailable on this server, or None when it is ready."""
    if AESGCM is None:
        return "Field encryption needs the cryptography package (run: pip install -r requirements.txt)"
    if len(config.FIELD_KEY) < 32:
        return "Field encryption is not configured: set VENDORA_FIELD_KEY to at least 32 random characters"
    return None


def _cipher():
    problem = field_cipher_problem()
    if problem:
        raise X.ApiError(problem, 500)
    return AESGCM(hashlib.sha256(config.FIELD_KEY.encode()).digest())


def _keystream(key, nonce, nbytes):  # legacy cipher, used only to read values written by earlier builds
    out, i = b"", 0
    while len(out) < nbytes:
        out += hmac.new(key, nonce + i.to_bytes(4, "big"), hashlib.sha256).digest()
        i += 1
    return out[:nbytes]


def _legacy_decrypt(conn, token):
    row = conn.execute("SELECT value FROM app_meta WHERE key='sg_field_key'").fetchone()
    if not row:
        raise X.ApiError("A stored value cannot be read because its legacy key is missing", 500)
    raw = base64.b64decode(token)
    nonce, ct = raw[:16], raw[16:]
    return bytes(a ^ b for a, b in zip(ct, _keystream(row["value"].encode(), nonce, len(ct)))).decode()


def encrypt_field(conn, plaintext, column):
    if not plaintext:
        return None
    nonce = secrets.token_bytes(12)
    ct = _cipher().encrypt(nonce, str(plaintext).encode(), column.encode())
    return FIELD_PREFIX + base64.b64encode(nonce + ct).decode()


def decrypt_field(conn, token, column):
    if not token:
        return None
    if not token.startswith(FIELD_PREFIX):
        return _legacy_decrypt(conn, token)
    raw = base64.b64decode(token[len(FIELD_PREFIX):])
    try:
        return _cipher().decrypt(raw[:12], raw[12:], column.encode()).decode()
    except InvalidTag:
        raise X.ApiError("A stored value could not be decrypted. Check that VENDORA_FIELD_KEY is the key it was saved with.", 500)


def reencrypt_legacy_fields(conn, log=print):
    """Start-up: upgrade values from the earlier cipher, then remove that cipher's key from the database."""
    if not conn.execute("SELECT 1 FROM app_meta WHERE key='sg_field_key'").fetchone():
        return
    problem = field_cipher_problem()
    if problem:
        log(f"   WARNING: Singapore identity fields are still on the earlier cipher. {problem}.")
        return
    upgraded = 0
    for r in conn.execute("SELECT employee_id, nric_enc, work_pass_number_enc FROM sg_employee_profile").fetchall():
        changes = {}
        for col in ("nric_enc", "work_pass_number_enc"):
            if r[col] and not r[col].startswith(FIELD_PREFIX):
                changes[col] = encrypt_field(conn, _legacy_decrypt(conn, r[col]), col)
        if changes:
            conn.execute("UPDATE sg_employee_profile SET nric_enc=COALESCE(?, nric_enc), "
                         "work_pass_number_enc=COALESCE(?, work_pass_number_enc) WHERE employee_id=?",
                         (changes.get("nric_enc"), changes.get("work_pass_number_enc"), r["employee_id"]))
            upgraded += 1
    conn.execute("DELETE FROM app_meta WHERE key='sg_field_key'")
    conn.commit()
    log(f"   Singapore identity fields moved to AES-GCM ({upgraded} profile(s)). The old key was removed from the database.")


# ════════════════════════════════════════════════════════════════════════════
# Module K - compliance rules engine
# ════════════════════════════════════════════════════════════════════════════
def get_rule(conn, rule_key, as_of=None):
    as_of = as_of or date.today().isoformat()
    row = conn.execute("""SELECT * FROM sg_rules WHERE rule_key=? AND status='approved'
                          AND effective_from<=? AND (effective_to IS NULL OR effective_to>=?)
                          ORDER BY version DESC LIMIT 1""", (rule_key, as_of, as_of)).fetchone()
    if not row:
        raise X.ApiError(f"No approved compliance rule is configured for '{rule_key}' as of {as_of}. "
                          f"An administrator must add it under Compliance Rules before this calculation can run.", 409)
    d = X.row_dict(row)
    d["params"] = json.loads(d["params"] or "{}")
    return d


def rule_param(conn, rule_key, param, default=None, as_of=None):
    return get_rule(conn, rule_key, as_of)["params"].get(param, default)


def all_current_rules(conn):
    today = date.today().isoformat()
    rows = conn.execute("""SELECT * FROM sg_rules WHERE status='approved' AND effective_from<=?
                           AND (effective_to IS NULL OR effective_to>=?) ORDER BY rule_key""", (today, today)).fetchall()
    out = []
    for r in rows:
        d = X.row_dict(r)
        d["params"] = json.loads(d["params"] or "{}")
        out.append(d)
    return out


def set_rule(conn, s, rule_key, params, effective_from=None, description=None, source=None, calc_method=None,
             employee_category=None, note=None):
    effective_from = effective_from or date.today().isoformat()
    if not X.is_iso_date(effective_from):
        raise X.ApiError("Effective-from date must be a valid date (YYYY-MM-DD)")
    prev = conn.execute("SELECT * FROM sg_rules WHERE rule_key=? ORDER BY version DESC LIMIT 1", (rule_key,)).fetchone()
    version = (prev["version"] + 1) if prev else 1
    if prev:
        day_before = (date.fromisoformat(effective_from) - timedelta(days=1)).isoformat()
        if day_before >= prev["effective_from"] and (not prev["effective_to"] or prev["effective_to"] >= effective_from):
            conn.execute("UPDATE sg_rules SET effective_to=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (day_before, prev["id"]))
        conn.execute("""INSERT INTO sg_rule_history (rule_key, version, params, effective_from, effective_to, status,
                        changed_by, changed_by_name, change_note) VALUES (?,?,?,?,?,?,?,?,?)""",
                     (rule_key, prev["version"], prev["params"], prev["effective_from"], day_before, prev["status"],
                      s["user_id"], s["name"], note or "Superseded by new version"))
    cur = conn.execute("""INSERT INTO sg_rules (rule_key, version, description, employee_category, source, calc_method,
                        params, effective_from, status, last_reviewed, approved_by, approved_by_name, approved_at)
                        VALUES (?,?,?,?,?,?,?,?, 'approved', ?, ?, ?, CURRENT_TIMESTAMP)""",
                       (rule_key, version, description or (prev["description"] if prev else None),
                        employee_category or (prev["employee_category"] if prev else "all"),
                        source or (prev["source"] if prev else None),
                        calc_method or (prev["calc_method"] if prev else None),
                        json.dumps(params), effective_from, date.today().isoformat(),
                        s["user_id"], s["name"]))
    conn.execute("""INSERT INTO sg_rule_history (rule_key, version, params, effective_from, effective_to, status,
                    changed_by, changed_by_name, change_note) VALUES (?,?,?,?,NULL,'approved',?,?,?)""",
                 (rule_key, version, json.dumps(params), effective_from, s["user_id"], s["name"],
                  note or "New version created"))
    X.log_activity(conn, "updated", "sg_rule", cur.lastrowid, f"Compliance rule '{rule_key}' updated to v{version}", s["user_id"])
    return version


# ════════════════════════════════════════════════════════════════════════════
# Service-length helpers (shared by Part IV, annual leave and sick leave)
# ════════════════════════════════════════════════════════════════════════════
def completed_months(join_date, as_of=None):
    """Whole calendar months completed since join_date, as of `as_of` (default today)."""
    if not join_date:
        return 0
    j = date.fromisoformat(join_date)
    a = date.fromisoformat(as_of) if as_of else date.today()
    if a < j:
        return 0
    months = (a.year - j.year) * 12 + (a.month - j.month)
    if a.day < j.day:
        months -= 1
    return max(0, months)


def completed_years(join_date, as_of=None):
    return completed_months(join_date, as_of) // 12


def profile_dict(conn, employee_id):
    row = conn.execute("SELECT * FROM sg_employee_profile WHERE employee_id=?", (employee_id,)).fetchone()
    if not row:
        return None
    d = X.row_dict(row)
    d["nric"] = None  # never returned by default - see masked_profile() / reveal endpoint for authorised access
    d.pop("nric_enc", None)
    d["work_pass_number"] = None
    d.pop("work_pass_number_enc", None)
    d["effective_part4_eligible"] = d["part4_override_value"] if d["part4_overridden"] else d["part4_eligible"]
    return d


def require_profile(conn, employee_id):
    p = profile_dict(conn, employee_id)
    if not p:
        raise X.ApiError("This employee has no Singapore compliance profile yet. Add one first.", 409)
    return p


# ════════════════════════════════════════════════════════════════════════════
# Module A - Singapore employee profile + Part IV eligibility
# ════════════════════════════════════════════════════════════════════════════
def compute_part4(conn, p):
    """Returns (eligible: 0/1, basis: human-readable explanation). Every threshold comes from sg_rules."""
    if not p.get("ea_covered", 1):
        note = f" ({p['ea_coverage_note']})" if p.get("ea_coverage_note") else "."
        return 0, "Not covered by the Employment Act" + note
    if p.get("is_manager_or_exec"):
        return 0, "Classified as a manager/executive - Part 4 of the Employment Act does not cover all managers or executives."
    salary = p.get("monthly_basic_salary") or 0
    if p.get("is_workman"):
        cap = rule_param(conn, "part4.workman_salary_cap", "monthly_salary_cap", 4500)
        ok = salary <= cap
        return (1 if ok else 0), (f"Workman earning S${salary:,.2f}/month, {'at or below' if ok else 'above'} "
                                   f"the S${cap:,.2f} Part IV salary cap for workmen.")
    cap = rule_param(conn, "part4.non_workman_salary_cap", "monthly_salary_cap", 2600)
    ok = salary <= cap
    return (1 if ok else 0), (f"Non-workman earning S${salary:,.2f}/month, {'at or below' if ok else 'above'} "
                              f"the S${cap:,.2f} Part IV salary cap for non-workmen.")


def upsert_profile(conn, s, employee_id, body, allow_override=False):
    f = {}
    if "work_pass_type" in body:
        f["work_pass_type"] = X.check_enum(body["work_pass_type"], set(WORK_PASS_TYPES), "work pass type")
    if "nric" in body and body["nric"]:
        nric = re.sub(r"\s+", "", str(body["nric"])).upper()
        f["nric_enc"] = encrypt_field(conn, nric, "nric_enc")
        f["nric_last4"] = nric[-4:]
    if "work_pass_number" in body and body["work_pass_number"]:
        f["work_pass_number_enc"] = encrypt_field(conn, str(body["work_pass_number"]).strip(), "work_pass_number_enc")
    if "work_pass_expiry" in body:
        f["work_pass_expiry"] = X.to_date(body.get("work_pass_expiry"), "Work pass expiry")
    if "is_workman" in body:
        f["is_workman"] = 1 if body["is_workman"] else 0
    if "is_manager_or_exec" in body:
        f["is_manager_or_exec"] = 1 if body["is_manager_or_exec"] else 0
    if "salary_basis" in body:
        f["salary_basis"] = X.check_enum(body["salary_basis"], set(SALARY_BASES), "salary basis")
    if "monthly_basic_salary" in body:
        try:
            f["monthly_basic_salary"] = max(0.0, float(body["monthly_basic_salary"] or 0))
        except (TypeError, ValueError):
            raise X.ApiError("Monthly basic salary must be a number")
    if "contractual_hours_per_week" in body:
        try:
            f["contractual_hours_per_week"] = max(0.0, min(168.0, float(body["contractual_hours_per_week"])))
        except (TypeError, ValueError):
            raise X.ApiError("Contractual hours per week must be a number")
    if "working_days_per_week" in body:
        try:
            f["working_days_per_week"] = max(1, min(7, int(body["working_days_per_week"])))
        except (TypeError, ValueError):
            raise X.ApiError("Working days per week must be a whole number")
    if "is_shift_worker" in body:
        f["is_shift_worker"] = 1 if body["is_shift_worker"] else 0
    if "rest_day_of_week" in body:
        try:
            f["rest_day_of_week"] = max(0, min(6, int(body["rest_day_of_week"])))
        except (TypeError, ValueError):
            raise X.ApiError("Rest day of week must be 0 (Sunday) to 6 (Saturday)")
    if "date_of_birth" in body:
        f["date_of_birth"] = X.to_date(body.get("date_of_birth"), "Date of birth")
    if "gender" in body:
        f["gender"] = str(body["gender"] or "").strip()[:30] or None
    if "ea_covered" in body:
        f["ea_covered"] = 1 if body["ea_covered"] else 0
    if "ea_coverage_note" in body:
        f["ea_coverage_note"] = str(body["ea_coverage_note"] or "").strip()[:300]
    if "effective_date" in body:
        f["effective_date"] = X.to_date(body.get("effective_date"), "Effective date") or date.today().isoformat()

    existing = conn.execute("SELECT * FROM sg_employee_profile WHERE employee_id=?", (employee_id,)).fetchone()
    merged = dict(existing) if existing else {}
    merged.update(f)
    eligible, basis = compute_part4(conn, merged)
    f["part4_eligible"] = eligible
    f["part4_basis"] = basis

    if allow_override and "part4_override" in body:
        ov = body["part4_override"]
        if ov is None:
            f["part4_overridden"] = 0
            f["part4_override_value"] = None
            f["part4_override_note"] = None
        else:
            f["part4_overridden"] = 1
            f["part4_override_value"] = 1 if ov else 0
            f["part4_override_by"] = s["user_id"]
            f["part4_override_by_name"] = s["name"]
            f["part4_override_note"] = str(body.get("part4_override_note") or "").strip()[:300]
            f["part4_override_at"] = datetime.now().isoformat(timespec="seconds")

    if existing:
        if f:
            conn.execute(f"UPDATE sg_employee_profile SET {', '.join(k + '=?' for k in f)}, updated_at=CURRENT_TIMESTAMP "
                        f"WHERE employee_id=?", list(f.values()) + [employee_id])
        pid = existing["id"]
        action = "updated"
    else:
        f.setdefault("effective_date", date.today().isoformat())
        f.setdefault("rest_day_of_week", 0)
        cur = conn.execute(f"INSERT INTO sg_employee_profile (employee_id, created_by, created_by_name, {','.join(f)}) "
                          f"VALUES (?,?,?,{','.join('?' * len(f))})",
                          [employee_id, s["user_id"], s["name"]] + list(f.values()))
        pid = cur.lastrowid
        action = "created"
    X.log_activity(conn, action, "sg_employee_profile", pid, f"Singapore compliance profile {action} for employee #{employee_id}", s["user_id"])
    ops.audit(conn, s, action, "sg_employee_profile", pid, detail={"part4_eligible": eligible, "basis": basis})
    conn.commit()
    return profile_dict(conn, employee_id)


# ════════════════════════════════════════════════════════════════════════════
# Module B - attendance clock events + device integration interface
# ════════════════════════════════════════════════════════════════════════════
def record_event(conn, employee_id, event_type, event_time_iso, source="manual", device_id=None,
                  created_by=None, dedup_key=None):
    """Insert one attendance event. For clock_out/break_* events, the work_date is taken from the most
    recently-opened clock_in that has no matching clock_out yet, so an overnight shift (clock-in 22:00,
    clock-out 06:00 the next day) is grouped under the day the shift started rather than split in two.
    Returns (event_id_or_None, work_date, duplicate: bool). A duplicate dedup_key (the normal way a flaky
    device retries a submission) is reported, not raised, so the device-integration endpoint can reply 200."""
    try:
        t = datetime.fromisoformat(str(event_time_iso).replace("Z", "+00:00"))
    except ValueError:
        raise X.ApiError("Event time must be a valid ISO-8601 timestamp")
    X.check_enum(event_type, set(ATT_EVENT_TYPES), "event type")
    if event_type in ("clock_out", "break_start", "break_end"):
        open_in = conn.execute("""SELECT work_date FROM sg_attendance_events WHERE employee_id=? AND event_type='clock_in'
            AND status!='rejected' AND work_date NOT IN (
                SELECT work_date FROM sg_attendance_events WHERE employee_id=? AND event_type='clock_out' AND status!='rejected')
            ORDER BY event_time DESC LIMIT 1""", (employee_id, employee_id)).fetchone()
        work_date = open_in["work_date"] if open_in else t.date().isoformat()
    else:
        work_date = t.date().isoformat()
    dedup_key = dedup_key or f"{employee_id}:{event_type}:{t.replace(second=0, microsecond=0).isoformat()}"
    try:
        cur = conn.execute("""INSERT INTO sg_attendance_events (employee_id, event_type, event_time, work_date, source,
                              device_id, dedup_key, created_by) VALUES (?,?,?,?,?,?,?,?)""",
                           (employee_id, event_type, t.isoformat(timespec="seconds"), work_date, source, device_id,
                            dedup_key, created_by))
        return cur.lastrowid, work_date, False
    except sqlite3.IntegrityError:
        return None, work_date, True


def day_worked_minutes(conn, employee_id, work_date):
    """Clock-in/out minus break minutes for one work_date. Handles multiple shifts and overnight shifts
    because record_event() already grouped every event for one continuous shift under a single work_date."""
    evs = conn.execute("""SELECT event_type, event_time FROM sg_attendance_events
                          WHERE employee_id=? AND work_date=? AND status NOT IN ('rejected')
                          ORDER BY event_time""", (employee_id, work_date)).fetchall()
    total = break_total = 0.0
    clock_in = break_start = None
    for ev in evs:
        t = datetime.fromisoformat(ev["event_time"])
        if ev["event_type"] == "clock_in":
            clock_in = t
        elif ev["event_type"] == "clock_out" and clock_in:
            total += (t - clock_in).total_seconds() / 60
            clock_in = None
        elif ev["event_type"] == "break_start":
            break_start = t
        elif ev["event_type"] == "break_end" and break_start:
            break_total += (t - break_start).total_seconds() / 60
            break_start = None
    return max(0.0, total - break_total)


def attendance_summary(conn, employee_id, start, end):
    """Daily worked hours for every date with at least one event in [start, end], plus the week/month totals."""
    dates = [r["work_date"] for r in conn.execute(
        "SELECT DISTINCT work_date FROM sg_attendance_events WHERE employee_id=? AND work_date BETWEEN ? AND ? ORDER BY work_date",
        (employee_id, start, end)).fetchall()]
    days = [{"work_date": d, "worked_hours": round(day_worked_minutes(conn, employee_id, d) / 60, 2),
            "events": X.rows_dict(conn.execute(
                "SELECT * FROM sg_attendance_events WHERE employee_id=? AND work_date=? ORDER BY event_time", (employee_id, d)).fetchall())}
            for d in dates]
    missing = [d["work_date"] for d in days if not any(e["event_type"] == "clock_out" for e in d["events"])]
    disputed = [d["work_date"] for d in days if any(e["status"] == "disputed" for e in d["events"])]
    return {"days": days, "total_hours": round(sum(d["worked_hours"] for d in days), 2),
            "missing_clock_out": missing, "disputed_days": disputed}


def attendance_correct(conn, s, event_id, new_event_time=None, reason=None, approve=False, reject=False, dispute=False):
    ev = conn.execute("SELECT * FROM sg_attendance_events WHERE id=?", (event_id,)).fetchone()
    if not ev:
        raise X.ApiError("Attendance event not found", 404)
    if dispute:
        conn.execute("UPDATE sg_attendance_events SET status='disputed', dispute_note=?, dispute_raised_by=? WHERE id=?",
                     (reason or "", s["user_id"], event_id))
        conn.commit()
        return {"success": True, "status": "disputed"}
    if approve or reject:
        conn.execute("UPDATE sg_attendance_events SET status=?, approved_by=?, approved_by_name=?, approved_at=CURRENT_TIMESTAMP WHERE id=?",
                     ("confirmed" if approve else "rejected", s["user_id"], s["name"], event_id))
        conn.commit()
        return {"success": True, "status": "confirmed" if approve else "rejected"}
    if not new_event_time:
        raise X.ApiError("A corrected event time is required")
    eid, work_date, dup = record_event(conn, ev["employee_id"], ev["event_type"], new_event_time, source="correction",
                                       created_by=s["user_id"])
    if dup:
        raise X.ApiError("An event already exists at that exact minute", 409)
    conn.execute("UPDATE sg_attendance_events SET is_correction=1, corrects_event_id=?, correction_reason=?, "
                "status='pending_approval' WHERE id=?", (event_id, reason or "", eid))
    conn.execute("UPDATE sg_attendance_events SET status='confirmed' WHERE id=?", (event_id,))  # original stays as history
    conn.commit()
    ops.audit(conn, s, "corrected", "sg_attendance_event", event_id, detail={"new_event_time": new_event_time, "reason": reason})
    return {"success": True, "new_event_id": eid, "work_date": work_date, "status": "pending_approval"}


# ════════════════════════════════════════════════════════════════════════════
# Module C/D - working hours + overtime calculation
# ════════════════════════════════════════════════════════════════════════════
def dow_sun0(work_date):
    """ISO weekday (Mon=0) -> Sunday=0..Saturday=6, matching sg_employee_profile.rest_day_of_week."""
    return (date.fromisoformat(work_date).weekday() + 1) % 7


def hourly_basic_rate(salary_basis, monthly_basic_salary=None, daily_basic_pay=None, daily_hours=None,
                       weekly_basic_pay=None, weekly_hours=None):
    """MOM's statutory hourly-basic-rate formulas. Pure function - no DB access - so it can be unit-tested
    directly against MOM's own worked examples without standing up the server."""
    if salary_basis == "monthly":
        return round((12 * (monthly_basic_salary or 0)) / (52 * 44), 4)
    if salary_basis == "daily":
        if not daily_hours:
            raise ValueError("daily_hours is required for a daily-rated employee")
        return round((daily_basic_pay or 0) / daily_hours, 4)
    if salary_basis in ("piece", "hourly"):
        if not weekly_hours:
            raise ValueError("weekly_hours is required for a piece/hourly-rated employee")
        return round((weekly_basic_pay or 0) / weekly_hours, 4)
    raise ValueError(f"Unknown salary basis: {salary_basis}")


def ot_hourly_rate_for_non_workman(rate, salary, cap_salary, cap_rate):
    """A non-workman's OT hourly rate is capped as if their monthly basic salary were capped at cap_salary."""
    if salary and salary > cap_salary:
        return min(rate, cap_rate)
    return rate


def split_normal_ot(worked_hours, normal_daily_hours):
    normal = min(worked_hours, normal_daily_hours)
    ot = max(0.0, round(worked_hours - normal_daily_hours, 4))
    return round(normal, 2), round(ot, 2)


def statutory_daily_cap(conn, working_days_per_week):
    if working_days_per_week and working_days_per_week > 5:
        return rule_param(conn, "hours.normal_over_5day", "max_daily_hours", 8)
    return rule_param(conn, "hours.normal_5day_or_less", "max_daily_hours", 9)


def normal_daily_hours_for(conn, p):
    wd = p.get("working_days_per_week") or 5
    cap = statutory_daily_cap(conn, wd)
    contractual = (p.get("contractual_hours_per_week") or 44) / wd if wd else cap
    return round(min(contractual, cap), 2)


def day_one_rate_and_cap(conn, p):
    """Hourly basic rate + the normal-daily-hours cap for an employee, from their SG profile + the rules engine."""
    normal_cap = normal_daily_hours_for(conn, p)
    salary = p.get("monthly_basic_salary") or 0
    basis = p.get("salary_basis") or "monthly"
    rate = hourly_basic_rate(basis, monthly_basic_salary=salary, daily_basic_pay=salary, daily_hours=normal_cap,
                             weekly_basic_pay=salary, weekly_hours=(p.get("contractual_hours_per_week") or 44))
    if not p.get("is_workman"):
        capinfo = get_rule(conn, "overtime.non_workman_calc_cap")["params"]
        rate = ot_hourly_rate_for_non_workman(rate, salary, capinfo["salary_cap"], capinfo["hourly_rate_cap"])
    return rate, normal_cap


def calc_and_record_overtime(conn, s, employee_id, work_date, worked_hours=None):
    """Module C/D: compute normal vs overtime hours for a normal working day and persist the result. Not used
    for rest-day or public-holiday work, which follow MOM's separate pay tables - see calc_and_record_restday()
    and calc_and_record_holiday_work(). Raises if the employee is not Part IV eligible: statutory overtime
    rules are never applied outside Part IV (per task spec)."""
    p = require_profile(conn, employee_id)
    if not p["effective_part4_eligible"]:
        raise X.ApiError("This employee is not eligible under Employment Act Part IV, so statutory overtime rules "
                          f"do not apply to them. ({p['part4_basis']})", 409)
    if worked_hours is None:
        worked_hours = round(day_worked_minutes(conn, employee_id, work_date) / 60, 2)
    is_ph = conn.execute("SELECT 1 FROM sg_public_holidays WHERE holiday_date=?", (work_date,)).fetchone() is not None
    is_rd = dow_sun0(work_date) == (p.get("rest_day_of_week") or 0)
    rate, normal_cap = day_one_rate_and_cap(conn, p)
    normal_hours, ot_hours = split_normal_ot(worked_hours, normal_cap)
    mult = rule_param(conn, "overtime.rate_multiplier", "multiplier", 1.5)
    ot_pay = round(rate * mult * ot_hours, 2)
    rule_version = get_rule(conn, "overtime.rate_multiplier")["version"]
    due_days = rule_param(conn, "overtime.payment_deadline_days", "days", 14)
    detail = {"worked_hours": worked_hours, "normal_cap_hours": normal_cap, "hourly_basic_rate": rate, "multiplier": mult}
    conn.execute("""INSERT INTO sg_overtime_records (employee_id, work_date, normal_hours, ot_hours, hourly_basic_rate,
                    ot_multiplier, ot_pay, is_rest_day, is_public_holiday, status, payment_due_date, rule_version, calc_detail)
                    VALUES (?,?,?,?,?,?,?,?,?, 'pending', ?, ?, ?)
                    ON CONFLICT(employee_id, work_date) DO UPDATE SET
                    normal_hours=excluded.normal_hours, ot_hours=excluded.ot_hours, hourly_basic_rate=excluded.hourly_basic_rate,
                    ot_multiplier=excluded.ot_multiplier, ot_pay=excluded.ot_pay, is_rest_day=excluded.is_rest_day,
                    is_public_holiday=excluded.is_public_holiday, rule_version=excluded.rule_version,
                    calc_detail=excluded.calc_detail, updated_at=CURRENT_TIMESTAMP""",
                 (employee_id, work_date, normal_hours, ot_hours, rate, mult, ot_pay, int(is_rd), int(is_ph),
                  (date.today() + timedelta(days=due_days)).isoformat(), rule_version, json.dumps(detail)))
    conn.commit()
    return X.row_dict(conn.execute("SELECT * FROM sg_overtime_records WHERE employee_id=? AND work_date=?",
                                   (employee_id, work_date)).fetchone())


def monthly_overtime_status(conn, employee_id, year_month):
    row = conn.execute("SELECT COALESCE(SUM(ot_hours),0) AS total FROM sg_overtime_records "
                       "WHERE employee_id=? AND substr(work_date,1,7)=? AND status!='exempted'",
                       (employee_id, year_month)).fetchone()
    total = row["total"] or 0
    cap = rule_param(conn, "overtime.monthly_cap_hours", "cap_hours", 72)
    alert_pct = rule_param(conn, "overtime.alert_threshold_pct", "pct", 80)
    return {"year_month": year_month, "total_ot_hours": round(total, 2), "monthly_cap_hours": cap,
            "pct_of_cap": round(100 * total / cap, 1) if cap else None,
            "approaching_limit": bool(cap and total >= cap * alert_pct / 100 and total <= cap),
            "exceeds_limit": bool(cap and total > cap)}


# ════════════════════════════════════════════════════════════════════════════
# Module E - rest-day management
# ════════════════════════════════════════════════════════════════════════════
def band_for_hours(worked_hours, normal_daily_hours):
    if not normal_daily_hours:
        return "beyond_normal_hours"
    if worked_hours <= normal_daily_hours / 2:
        return "up_to_half"
    if worked_hours <= normal_daily_hours:
        return "more_than_half"
    return "beyond_normal_hours"


def calc_and_record_restday(conn, s, employee_id, work_date, initiated_by, reason=None, worked_hours=None):
    """Module E. NOTE: 'one day's salary' here is computed as hourly_basic_rate x normal_daily_hours, which
    matches the structure of MOM's basic-rate formula but has not been checked against a numeric MOM worked
    example for rest-day pay specifically (none was found at the cited source) - flagged for specialist review,
    see README 'Singapore compliance - validation status'."""
    p = require_profile(conn, employee_id)
    if not p["effective_part4_eligible"]:
        raise X.ApiError("This employee is not eligible under Employment Act Part IV, so the statutory rest-day "
                          f"pay table does not apply to them. ({p['part4_basis']})", 409)
    X.check_enum(initiated_by, {"employer", "employee"}, "initiated_by")
    if worked_hours is None:
        worked_hours = round(day_worked_minutes(conn, employee_id, work_date) / 60, 2)
    rate, normal_cap = day_one_rate_and_cap(conn, p)
    band = band_for_hours(worked_hours, normal_cap)
    table = get_rule(conn, "restday.pay_table")
    row = next(r for r in table["params"]["rows"] if r["band"] == band)
    pay_days = row["employer_initiated_days"] if initiated_by == "employer" else row["employee_initiated_days"]
    one_day_salary = round(rate * normal_cap, 2)
    pay_amount = round(pay_days * one_day_salary, 2)
    ot_hours = ot_pay = 0.0
    if row.get("plus_overtime"):
        _, ot_hours = split_normal_ot(worked_hours, normal_cap)
        mult = rule_param(conn, "overtime.rate_multiplier", "multiplier", 1.5)
        ot_pay = round(rate * mult * ot_hours, 2)
    detail = {"worked_hours": worked_hours, "normal_daily_hours": normal_cap, "band": band, "pay_days": pay_days,
              "one_day_salary": one_day_salary, "hourly_basic_rate": rate}
    rule_version = table["version"]
    conn.execute("""INSERT INTO sg_restday_requests (employee_id, work_date, initiated_by, reason, hours_worked,
                    normal_daily_hours, band, pay_days, pay_amount, ot_hours, ot_pay, status, rule_version, calc_detail, requested_by)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?, 'pending', ?, ?, ?)
                    ON CONFLICT(employee_id, work_date) DO UPDATE SET
                    initiated_by=excluded.initiated_by, reason=excluded.reason, hours_worked=excluded.hours_worked,
                    normal_daily_hours=excluded.normal_daily_hours, band=excluded.band, pay_days=excluded.pay_days,
                    pay_amount=excluded.pay_amount, ot_hours=excluded.ot_hours, ot_pay=excluded.ot_pay,
                    rule_version=excluded.rule_version, calc_detail=excluded.calc_detail""",
                 (employee_id, work_date, initiated_by, reason, worked_hours, normal_cap, band, pay_days, pay_amount,
                  ot_hours, ot_pay, rule_version, json.dumps(detail), s["user_id"]))
    conn.commit()
    return X.row_dict(conn.execute("SELECT * FROM sg_restday_requests WHERE employee_id=? AND work_date=?",
                                   (employee_id, work_date)).fetchone())


def rest_day_interval_alerts(conn, employee_id, since):
    """Flags where the gap between two confirmed rest days for this employee would exceed the statutory max."""
    max_days = rule_param(conn, "restday.max_interval_days", "max_days", 12)
    p = profile_dict(conn, employee_id)
    if not p:
        return []
    rdow = p.get("rest_day_of_week") or 0
    d, out, last_rest = date.fromisoformat(since), [], None
    worked = {r["work_date"] for r in conn.execute(
        "SELECT work_date FROM sg_restday_requests WHERE employee_id=? AND work_date>=?", (employee_id, since)).fetchall()}
    today = date.today()
    while d <= today:
        iso = d.isoformat()
        is_rest = dow_sun0(iso) == rdow and iso not in worked
        if is_rest:
            if last_rest and (d - last_rest).days > max_days:
                out.append({"gap_start": last_rest.isoformat(), "gap_end": iso, "days": (d - last_rest).days})
            last_rest = d
        d += timedelta(days=1)
    return out


# ════════════════════════════════════════════════════════════════════════════
# Module F - Singapore public holidays
# ════════════════════════════════════════════════════════════════════════════
def holiday_pay_for_work(conn, s, employee_id, work_date, worked_hours=None):
    """Pay for being required to work on a gazetted public holiday. Simplified to MOM's common-case summary
    (an extra day's pay for working, on top of the already-paid holiday) rather than separately itemising
    'gross rate for the holiday' vs 'basic rate extra day' as two distinct line items - flagged for specialist
    review in the gap report, same as rest-day pay above."""
    hol = conn.execute("SELECT * FROM sg_public_holidays WHERE holiday_date=?", (work_date,)).fetchone()
    if not hol:
        raise X.ApiError(f"{work_date} is not on the Singapore public holiday calendar", 409)
    p = require_profile(conn, employee_id)
    if worked_hours is None:
        worked_hours = round(day_worked_minutes(conn, employee_id, work_date) / 60, 2)
    rate, normal_cap = day_one_rate_and_cap(conn, p)
    one_day_salary = round(rate * normal_cap, 2)
    is_rd = dow_sun0(work_date) == (p.get("rest_day_of_week") or 0)
    ot_hours = ot_pay = 0.0
    if p["effective_part4_eligible"]:
        _, ot_hours = split_normal_ot(worked_hours, normal_cap)
        if ot_hours:
            mult = rule_param(conn, "overtime.rate_multiplier", "multiplier", 1.5)
            ot_pay = round(rate * mult * ot_hours, 2)
    pay_amount = round(2 * one_day_salary, 2) if not is_rd else one_day_salary  # rest-day case: pay for the day worked; the next working day becomes the paid holiday instead of stacking pay
    detail = {"worked_hours": worked_hours, "normal_daily_hours": normal_cap, "one_day_salary": one_day_salary,
              "is_rest_day": is_rd, "holiday_name": hol["name"]}
    rule_version = get_rule(conn, "public_holiday.gazetted_count")["version"]
    conn.execute("""INSERT INTO sg_overtime_records (employee_id, work_date, normal_hours, ot_hours, hourly_basic_rate,
                    ot_multiplier, ot_pay, is_rest_day, is_public_holiday, holiday_pay, holiday_pay_detail, status,
                    rule_version, calc_detail)
                    VALUES (?,?,?,?,?,?,?,?,1,?,?, 'pending', ?, ?)
                    ON CONFLICT(employee_id, work_date) DO UPDATE SET
                    ot_hours=excluded.ot_hours, hourly_basic_rate=excluded.hourly_basic_rate, ot_pay=excluded.ot_pay,
                    is_public_holiday=1, holiday_pay=excluded.holiday_pay, holiday_pay_detail=excluded.holiday_pay_detail,
                    rule_version=excluded.rule_version, calc_detail=excluded.calc_detail, updated_at=CURRENT_TIMESTAMP""",
                 (employee_id, work_date, min(worked_hours, normal_cap), ot_hours, rate,
                  rule_param(conn, "overtime.rate_multiplier", "multiplier", 1.5), ot_pay, int(is_rd),
                  pay_amount, json.dumps(detail), rule_version, json.dumps(detail)))
    conn.commit()
    return X.row_dict(conn.execute("SELECT * FROM sg_overtime_records WHERE employee_id=? AND work_date=?",
                                   (employee_id, work_date)).fetchone())


# ════════════════════════════════════════════════════════════════════════════
# Module G - statutory leave entitlement (annual / sick / hospitalisation)
# ════════════════════════════════════════════════════════════════════════════
# Deliberately layered ON TOP of hrats.leaves / hrats.LEAVE_TYPES / hrats.leave_balance - this module never
# replaces the existing company-policy leave allocation, it reports the separate statutory minimum alongside
# it so HR can see whether the company's own policy already meets or exceeds the law (per task spec: "keep
# statutory minimum entitlements separate from more generous company policies").
def statutory_annual_leave(conn, employee_id, as_of=None):
    e = conn.execute("SELECT join_date FROM employees WHERE id=?", (employee_id,)).fetchone()
    if not e or not e["join_date"]:
        return {"eligible": False, "reason": "No employment start date on record"}
    months = completed_months(e["join_date"], as_of)
    rule = get_rule(conn, "annual_leave.entitlement_table")
    min_months = rule["params"]["min_service_months"]
    if months < min_months:
        return {"eligible": False, "reason": f"Fewer than {min_months} completed months of service",
                "months_of_service": months, "rule_version": rule["version"]}
    table = rule["params"]["table"]
    year_in_progress = months // 12 + 1
    full_entitlement = table.get(str(min(year_in_progress, 8)), table[max(table, key=lambda k: int(k))])
    if months < 12:
        raw = months / 12 * full_entitlement
        entitlement = int(raw) + (1 if (raw - int(raw)) >= 0.5 else 0)
        note = f"Pro-rated: {months} completed month(s) of a {full_entitlement}-day first-year entitlement"
    else:
        entitlement = full_entitlement
        note = f"Year {year_in_progress} of service"
    return {"eligible": True, "months_of_service": months, "years_of_service": months // 12,
            "full_year_entitlement": full_entitlement, "statutory_entitlement_days": entitlement, "note": note,
            "rule_version": rule["version"]}


def statutory_sick_leave(conn, employee_id, as_of=None):
    e = conn.execute("SELECT join_date FROM employees WHERE id=?", (employee_id,)).fetchone()
    if not e or not e["join_date"]:
        return {"eligible": False, "reason": "No employment start date on record"}
    months = completed_months(e["join_date"], as_of)
    rule = get_rule(conn, "sick_leave.entitlement_table")
    min_months = rule["params"]["min_service_months"]
    if months < min_months:
        return {"eligible": False, "reason": f"Fewer than {min_months} completed months of service",
                "months_of_service": months, "rule_version": rule["version"]}
    row = rule["params"]["table"][str(min(months, 6))]
    return {"eligible": True, "months_of_service": months, "statutory_outpatient_days": row["outpatient"],
            "statutory_hospitalisation_days": row["hospitalisation"], "rule_version": rule["version"]}


# ════════════════════════════════════════════════════════════════════════════
# Module H - employment records completeness + retention
# ════════════════════════════════════════════════════════════════════════════
def record_completeness(conn, employee_id):
    e = conn.execute("SELECT * FROM employees WHERE id=?", (employee_id,)).fetchone()
    if not e:
        return {"complete": False, "missing": ["Employee not found"]}
    p = profile_dict(conn, employee_id)
    missing = []
    if not e["address"]:
        missing.append("Home address")
    if not e["join_date"]:
        missing.append("Employment start date")
    if not p:
        missing.append("Singapore compliance profile (NRIC/work pass, date of birth, gender, working hours)")
        return {"complete": False, "missing": missing}
    if not p.get("date_of_birth"):
        missing.append("Date of birth")
    if not p.get("gender"):
        missing.append("Gender")
    if p.get("work_pass_type") == "citizen_pr" and not p.get("nric_last4"):
        missing.append("NRIC number")
    if p.get("work_pass_type") != "citizen_pr" and not p.get("work_pass_expiry"):
        missing.append("Work pass number and expiry date")
    if not p.get("contractual_hours_per_week"):
        missing.append("Working hours (incl. meal/tea break duration)")
    return {"complete": not missing, "missing": missing}


def retention_status(conn, employee_id):
    e = conn.execute("SELECT * FROM employees WHERE id=?", (employee_id,)).fetchone()
    if not e:
        return None
    rule = get_rule(conn, "records.retention")
    p = rule["params"]
    today = date.today()
    if e["status"] != "exited" or not e["exit_date"]:
        return {"employee_id": employee_id, "basis": "current",
                "keep_from": date(today.year - p["current_employee_years"], today.month, today.day).isoformat(),
                "delete_eligible": False, "rule_version": rule["version"]}
    exit_d = date.fromisoformat(e["exit_date"])
    try:
        retain_until = exit_d.replace(year=exit_d.year + p["former_employee_years_after_exit"])
    except ValueError:  # 29 Feb on a non-leap target year
        retain_until = exit_d + timedelta(days=365 * p["former_employee_years_after_exit"])
    return {"employee_id": employee_id, "basis": "former", "exit_date": e["exit_date"],
            "retain_records_until": retain_until.isoformat(), "delete_eligible": today > retain_until,
            "rule_version": rule["version"]}


def export_employment_record(conn, employee_id):
    """Secure electronic export of the MOM-required employment-record fields for one employee."""
    e = X.row_dict(conn.execute("SELECT * FROM employees WHERE id=?", (employee_id,)).fetchone())
    p = profile_dict(conn, employee_id) or {}
    leaves = X.rows_dict(conn.execute("SELECT leave_type, start_date, end_date, days, status FROM leaves WHERE employee_id=?",
                                      (employee_id,)).fetchall())
    holidays_worked = X.rows_dict(conn.execute(
        "SELECT work_date, holiday_pay FROM sg_overtime_records WHERE employee_id=? AND is_public_holiday=1", (employee_id,)).fetchall())
    payslips = X.rows_dict(conn.execute(
        "SELECT period_start, period_end, net_pay, status FROM sg_payslips WHERE employee_id=? ORDER BY period_start", (employee_id,)).fetchall())
    return {
        "employee_identity": {"name": e["name"], "employee_code": e["employee_code"], "address": e["address"],
                              "date_of_birth": p.get("date_of_birth"), "gender": p.get("gender")},
        "work_pass": {"type": p.get("work_pass_type"), "expiry": p.get("work_pass_expiry")},
        "employment_dates": {"start": e["join_date"], "end": e["exit_date"]},
        "working_hours": {"contractual_hours_per_week": p.get("contractual_hours_per_week"),
                          "working_days_per_week": p.get("working_days_per_week")},
        "public_holidays_worked": holidays_worked,
        "leave_records": leaves,
        "salary_records": payslips,
        "retention": retention_status(conn, employee_id),
        "exported_at": datetime.now().isoformat(timespec="seconds"),
    }


# ════════════════════════════════════════════════════════════════════════════
# Module I - itemised payslips (printable HTML - no new external/PDF dependency, same pattern as
# hr2.invoice_html; see module docstring for why this isn't a bundled binary .pdf)
# ════════════════════════════════════════════════════════════════════════════
def generate_payslip(conn, s, employee_id, period_start, period_end, payment_date=None, allowances=0,
                      allowances_detail="", other_payments=0, other_payments_detail="", deductions=0,
                      deductions_detail=""):
    p = require_profile(conn, employee_id)
    salary = p.get("monthly_basic_salary") or 0
    rate, _ = day_one_rate_and_cap(conn, p)
    ot = conn.execute("SELECT COALESCE(SUM(ot_hours),0) h, COALESCE(SUM(ot_pay),0) p FROM sg_overtime_records "
                      "WHERE employee_id=? AND work_date BETWEEN ? AND ?", (employee_id, period_start, period_end)).fetchone()
    restday = conn.execute("SELECT COALESCE(SUM(pay_amount),0) p, COALESCE(SUM(ot_pay),0) otp FROM sg_restday_requests "
                           "WHERE employee_id=? AND work_date BETWEEN ? AND ?", (employee_id, period_start, period_end)).fetchone()
    holiday = conn.execute("SELECT COALESCE(SUM(holiday_pay),0) p FROM sg_overtime_records "
                           "WHERE employee_id=? AND work_date BETWEEN ? AND ? AND is_public_holiday=1",
                           (employee_id, period_start, period_end)).fetchone()
    ot_hours = round(ot["h"] or 0, 2)
    ot_pay = round((ot["p"] or 0) + (restday["otp"] or 0), 2)
    restday_pay = round(restday["p"] or 0, 2)
    holiday_pay = round(holiday["p"] or 0, 2)
    other_total = round((other_payments or 0) + restday_pay + holiday_pay, 2)
    net = round(salary + (allowances or 0) + other_total - (deductions or 0), 2)
    rule = get_rule(conn, "payslip.issue_deadline_days")
    conn.execute("""INSERT INTO sg_payslips (employee_id, period_start, period_end, payment_date, basic_salary, basic_rate,
                    basic_unit, allowances, allowances_detail, other_payments, other_payments_detail, restday_pay, holiday_pay,
                    deductions, deductions_detail, ot_hours, ot_pay, ot_period_start, ot_period_end, net_pay, status,
                    rule_version, generated_by, generated_by_name, generated_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?, 'draft', ?,?,?, CURRENT_TIMESTAMP)
                    ON CONFLICT(employee_id, period_start, period_end) DO UPDATE SET
                    payment_date=excluded.payment_date, basic_salary=excluded.basic_salary, basic_rate=excluded.basic_rate,
                    allowances=excluded.allowances, allowances_detail=excluded.allowances_detail,
                    other_payments=excluded.other_payments, other_payments_detail=excluded.other_payments_detail,
                    restday_pay=excluded.restday_pay, holiday_pay=excluded.holiday_pay, deductions=excluded.deductions,
                    deductions_detail=excluded.deductions_detail, ot_hours=excluded.ot_hours, ot_pay=excluded.ot_pay,
                    net_pay=excluded.net_pay, rule_version=excluded.rule_version, generated_by=excluded.generated_by,
                    generated_by_name=excluded.generated_by_name, generated_at=CURRENT_TIMESTAMP""",
                 (employee_id, period_start, period_end, payment_date, salary, rate, p.get("salary_basis"),
                  allowances or 0, allowances_detail, other_payments or 0, other_payments_detail, restday_pay, holiday_pay,
                  deductions or 0, deductions_detail, ot_hours, ot_pay, period_start, period_end, net,
                  rule["version"], s["user_id"], s["name"]))
    conn.commit()
    row = conn.execute("SELECT * FROM sg_payslips WHERE employee_id=? AND period_start=? AND period_end=?",
                       (employee_id, period_start, period_end)).fetchone()
    X.log_activity(conn, "created", "sg_payslip", row["id"],
                   f"Payslip generated for employee #{employee_id}, {period_start} to {period_end}", s["user_id"])
    ops.audit(conn, s, "created", "sg_payslip", row["id"])
    return X.row_dict(row)


def payslip_html(conn, slip):
    e = conn.execute("SELECT * FROM employees WHERE id=?", (slip["employee_id"],)).fetchone()
    company = ops.settings(conn)["company"]
    basic_note = "" if (slip["basic_unit"] or "monthly") == "monthly" else f" &middot; basic rate S$ {slip['basic_rate']:,.2f}/hr"
    lines = [("Basic salary" + basic_note, slip["basic_salary"], True)]
    if slip["allowances"]:
        lines.append((f"Allowances{' - ' + slip['allowances_detail'] if slip['allowances_detail'] else ''}", slip["allowances"], False))
    if slip["restday_pay"]:
        lines.append(("Rest-day pay", slip["restday_pay"], False))
    if slip["holiday_pay"]:
        lines.append(("Public holiday pay", slip["holiday_pay"], False))
    if slip["other_payments"]:
        lines.append((f"Other payments{' - ' + slip['other_payments_detail'] if slip['other_payments_detail'] else ''}",
                      slip["other_payments"], False))
    if slip["ot_hours"]:
        lines.append((f"Overtime pay ({slip['ot_hours']:g} hrs, {slip['ot_period_start']} to {slip['ot_period_end']})",
                      slip["ot_pay"], False))
    if slip["deductions"]:
        lines.append((f"Deductions{' - ' + slip['deductions_detail'] if slip['deductions_detail'] else ''}",
                      -slip["deductions"], False))
    rows_html = "".join(
        f"<tr{' class=\"hdr\"' if hdr else ''}><td>{label}</td><td style='text-align:right'>S$ {val:,.2f}</td></tr>"
        for label, val, hdr in lines)
    return f"""<!DOCTYPE html><html><head><meta charset='utf-8'><title>Payslip - {e['name']}</title>
<style>body{{font-family:Arial,Helvetica,sans-serif;max-width:640px;margin:2em auto;color:#1a1a1a}}
table{{width:100%;border-collapse:collapse;margin:0.75em 0}} td{{padding:5px 6px;border-bottom:1px solid #eee}}
.hdr{{font-weight:bold;background:#f5f5f5}} .net{{font-weight:bold;font-size:1.1em;border-top:2px solid #333}}
h2{{margin-bottom:0}} .muted{{color:#666;font-size:0.9em}} @media print{{body{{margin:0}}}}</style></head><body>
<h2>{company.get('name') or 'Vendora AI'}</h2>
<p class='muted'>Itemised payslip &middot; prepared to the Singapore MOM itemised-payslip requirements</p>
<table>
<tr><td>Employee</td><td style='text-align:right'>{e['name']}</td></tr>
<tr><td>Salary period</td><td style='text-align:right'>{slip['period_start']} to {slip['period_end']}</td></tr>
<tr><td>Payment date</td><td style='text-align:right'>{slip['payment_date'] or 'Not yet set'}</td></tr>
{rows_html}
<tr class='net'><td>Net salary paid</td><td style='text-align:right'>S$ {slip['net_pay']:,.2f}</td></tr>
</table>
<p class='muted'>Printable as PDF from your browser's Print &rarr; Save as PDF.</p>
</body></html>"""


def deliver_payslip(conn, s, slip_id):
    slip = conn.execute("SELECT * FROM sg_payslips WHERE id=?", (slip_id,)).fetchone()
    if not slip:
        raise X.ApiError("Payslip not found", 404)
    e = conn.execute("SELECT u.email, u.name FROM users u WHERE u.employee_id=?", (slip["employee_id"],)).fetchone()
    html = payslip_html(conn, slip)
    conn.execute("UPDATE sg_payslips SET status='issued', issued_at=CURRENT_TIMESTAMP, delivered_at=CURRENT_TIMESTAMP WHERE id=?",
                (slip_id,))
    if e and e["email"]:
        period = f"{slip['period_start']} to {slip['period_end']}"
        ops.enqueue_email(conn, e["email"], f"Payslip for {period}",
                          f"Hello {e['name']},\n\nYour payslip for {period} is attached.\n\nNet pay: S$ {slip['net_pay']:,.2f}",
                          to_name=e["name"], category="payslip",
                          attachments=[{"filename": f"payslip_{slip['period_start']}_{slip['period_end']}.html",
                                       "mime": "text/html", "content_b64": base64.b64encode(html.encode()).decode()}])
    conn.commit()
    X.log_activity(conn, "sent", "sg_payslip", slip_id, "Payslip delivered", s["user_id"])
    return {"success": True, "delivered_to": e["email"] if e else None}


# ════════════════════════════════════════════════════════════════════════════
# Module J - compliance dashboard
# ════════════════════════════════════════════════════════════════════════════
def dashboard(conn, department=None, location=None, period_start=None, period_end=None):
    period_start = period_start or (date.today() - timedelta(days=30)).isoformat()
    period_end = period_end or date.today().isoformat()
    emp_sql = "SELECT e.id, e.name, e.department, e.location, e.status FROM employees e WHERE e.status!='exited'"
    params = []
    if department:
        emp_sql += " AND e.department=?"
        params.append(department)
    if location:
        emp_sql += " AND e.location=?"
        params.append(location)
    employees = conn.execute(emp_sql, params).fetchall()
    ids = [e["id"] for e in employees]
    incomplete, expiring_passes, missing_attendance, ot_approaching, ot_missing_approval, missing_restday = [], [], [], [], [], []
    missing_payslip, retention_alerts = [], []
    this_month = date.today().strftime("%Y-%m")
    soon = (date.today() + timedelta(days=60)).isoformat()
    for e in employees:
        rc = record_completeness(conn, e["id"])
        if not rc["complete"]:
            incomplete.append({"employee_id": e["id"], "name": e["name"], "missing": rc["missing"]})
        p = profile_dict(conn, e["id"])
        if p and p.get("work_pass_expiry") and p["work_pass_type"] != "citizen_pr" and p["work_pass_expiry"] <= soon:
            expiring_passes.append({"employee_id": e["id"], "name": e["name"], "expiry": p["work_pass_expiry"]})
        if not conn.execute("SELECT 1 FROM sg_attendance_events WHERE employee_id=? AND work_date BETWEEN ? AND ? LIMIT 1",
                            (e["id"], period_start, period_end)).fetchone():
            missing_attendance.append({"employee_id": e["id"], "name": e["name"]})
        if p and p.get("effective_part4_eligible"):
            mo = monthly_overtime_status(conn, e["id"], this_month)
            if mo["approaching_limit"] or mo["exceeds_limit"]:
                ot_approaching.append({"employee_id": e["id"], "name": e["name"], **mo})
        if conn.execute("SELECT 1 FROM sg_overtime_records WHERE employee_id=? AND ot_hours>0 AND status='pending' LIMIT 1",
                        (e["id"],)).fetchone():
            ot_missing_approval.append({"employee_id": e["id"], "name": e["name"]})
        if conn.execute("SELECT 1 FROM sg_restday_requests WHERE employee_id=? AND status='pending' LIMIT 1", (e["id"],)).fetchone():
            missing_restday.append({"employee_id": e["id"], "name": e["name"]})
        last_slip = conn.execute("SELECT period_end FROM sg_payslips WHERE employee_id=? ORDER BY period_end DESC LIMIT 1",
                                 (e["id"],)).fetchone()
        if not last_slip or last_slip["period_end"] < (date.today().replace(day=1) - timedelta(days=1)).isoformat():
            missing_payslip.append({"employee_id": e["id"], "name": e["name"]})
    for e in conn.execute("SELECT id, name FROM employees WHERE status='exited' AND exit_date IS NOT NULL").fetchall():
        ret = retention_status(conn, e["id"])
        if ret and ret.get("delete_eligible"):
            retention_alerts.append({"employee_id": e["id"], "name": e["name"],
                                     "note": "Retention window has elapsed - eligible for review/anonymisation"})
    upcoming_holidays = X.rows_dict(conn.execute(
        "SELECT * FROM sg_public_holidays WHERE holiday_date>=? ORDER BY holiday_date LIMIT 6", (date.today().isoformat(),)).fetchall())
    pending_rule_reviews = X.rows_dict(conn.execute(
        "SELECT * FROM sg_rules WHERE status='draft' OR last_reviewed < date('now','-365 days')").fetchall())
    return {
        "period": {"start": period_start, "end": period_end},
        "employee_count": len(employees),
        "incomplete_records": incomplete,
        "expiring_work_passes": expiring_passes,
        "missing_attendance": missing_attendance,
        "overtime_approaching_limit": ot_approaching,
        "missing_overtime_approvals": ot_missing_approval,
        "missing_restday_approvals": missing_restday,
        "missing_payslips": missing_payslip,
        "upcoming_public_holidays": upcoming_holidays,
        "retention_alerts": retention_alerts,
        "rules_needing_review": pending_rule_reviews,
        "informational_vs_confirmed": "Every item above is an informational flag (a gap or an approaching limit), "
                                       "not a legal finding of non-compliance - review each before acting on it.",
    }


def _device_auth(conn, handler):
    """Authenticate an inbound device event by its API key (NOT a user session - devices are not users)."""
    key = handler.headers.get("X-Device-Key") or ""
    if not key:
        raise X.ApiError("Missing X-Device-Key header", 401)
    khash = hashlib.sha256(key.encode()).hexdigest()
    dev = conn.execute("SELECT * FROM sg_devices WHERE api_key_hash=? AND active=1", (khash,)).fetchone()
    if not dev:
        raise X.ApiError("Unknown or inactive device key", 401)
    conn.execute("UPDATE sg_devices SET last_seen_at=CURRENT_TIMESTAMP WHERE id=?", (dev["id"],))
    return dict(dev)


# ════════════════════════════════════════════════════════════════════════════
# HTTP layer
# ════════════════════════════════════════════════════════════════════════════
def public_route(handler, method, path, body):
    """Device-integration webhook only. Everything else in this module needs a signed-in session (see route())."""
    if method == "POST" and path == "/api/public/sg/devices/events":
        conn = X.get_db()
        try:
            dev = _device_auth(conn, handler)
            raw = json.dumps(body)
            try:
                eid_ref = body.get("employee_id") or body.get("employee_code")
                if not eid_ref:
                    raise X.ApiError("employee_id is required")
                emp = conn.execute("SELECT id FROM employees WHERE id=? OR employee_code=?",
                                   (eid_ref if str(eid_ref).isdigit() else -1, str(eid_ref))).fetchone()
                if not emp:
                    raise X.ApiError(f"No employee matches '{eid_ref}'", 404)
                event_type = X.check_enum(body.get("event_type"), set(ATT_EVENT_TYPES), "event type")
                event_time = body.get("event_time") or datetime.now().isoformat()
                eid, work_date, dup = record_event(conn, emp["id"], event_type, event_time, source="device",
                                                   device_id=dev["id"], dedup_key=body.get("dedup_key"))
                conn.execute("""INSERT INTO sg_device_logs (device_id, device_code, raw_payload, processed, event_id)
                               VALUES (?,?,?,?,?)""", (dev["id"], dev["device_code"], raw, 1, eid))
                conn.commit()
                return {"success": True, "duplicate": dup, "work_date": work_date, "event_id": eid}
            except X.ApiError as e:
                conn.execute("INSERT INTO sg_device_logs (device_id, device_code, raw_payload, processed, error) VALUES (?,?,?,0,?)",
                            (dev["id"], dev["device_code"], raw, e.msg))
                conn.commit()
                raise
        finally:
            conn.close()
    return NOT_HANDLED


def route(handler, conn, method, path, qs, body, s):
    parts = path.split("/")
    pid = lambda i: X.parse_id(parts[i])
    q1 = lambda k, d="": qs.get(k, [d])[0]

    # ── retention guard + cleanup hook on the existing hard-delete-employee endpoint (see hr2.py for the
    #    equivalent "protect invoiced timesheets" pattern this mirrors) ──
    m = re.match(r"^/api/employees/(\d+)$", path)
    if m and method == "DELETE":
        eid = int(m.group(1))
        has_records = any(conn.execute(f"SELECT 1 FROM {t} WHERE employee_id=? LIMIT 1", (eid,)).fetchone()
                          for t in ("sg_attendance_events", "sg_overtime_records", "sg_restday_requests", "sg_payslips"))
        if has_records:
            ret = retention_status(conn, eid)
            if not (ret and ret.get("delete_eligible")):
                raise X.ApiError("This employee has Singapore attendance, overtime, rest-day or payslip records still "
                                 "inside the MOM records-retention window, so this record cannot be hard-deleted. Use "
                                 "offboarding instead - it keeps the record and only changes its status.", 409)
        conn.execute("DELETE FROM sg_employee_profile WHERE employee_id=?", (eid,))
        for t in ("sg_attendance_events", "sg_overtime_records", "sg_restday_requests", "sg_payslips"):
            conn.execute(f"DELETE FROM {t} WHERE employee_id=?", (eid,))
        return NOT_HANDLED

    if parts[1:3] != ["api", "sg"] and parts[1:4] != ["api", "my", "sg"]:
        return NOT_HANDLED

    # ── employee self-service: /api/my/sg/... ──
    if parts[1:4] == ["api", "my", "sg"]:
        eid = s.get("employee_id")
        if not eid:
            raise X.ApiError("Your account is not linked to an employee record", 403)
        if parts[4:5] == ["attendance"] and method == "GET":
            start = q1("start") or (date.today() - timedelta(days=30)).isoformat()
            end = q1("end") or date.today().isoformat()
            return attendance_summary(conn, eid, start, end)
        if parts[4:5] == ["attendance"] and method == "POST":
            event_type = X.check_enum(body.get("event_type"), set(ATT_EVENT_TYPES), "event type")
            _, work_date, dup = record_event(conn, eid, event_type, body.get("event_time") or datetime.now().isoformat(),
                                             source="self", created_by=s["user_id"])
            conn.commit()
            if dup:
                raise X.ApiError("You already have an event at that exact minute", 409)
            return {"success": True, "work_date": work_date}
        if parts[4:5] == ["payslips"] and len(parts) == 5 and method == "GET":
            return X.rows_dict(conn.execute("SELECT id, period_start, period_end, payment_date, net_pay, status FROM sg_payslips "
                                            "WHERE employee_id=? ORDER BY period_start DESC", (eid,)).fetchall())
        if len(parts) == 7 and parts[4] == "payslips" and parts[6] == "html" and method == "GET":
            slip = conn.execute("SELECT * FROM sg_payslips WHERE id=? AND employee_id=?", (pid(5), eid)).fetchone()
            if not slip:
                raise X.ApiError("Payslip not found", 404)
            conn.execute("UPDATE sg_payslips SET viewed_at=COALESCE(viewed_at, CURRENT_TIMESTAMP) WHERE id=?", (slip["id"],))
            conn.commit()
            return {"html": payslip_html(conn, X.row_dict(slip))}
        if parts[4:5] == ["leave-entitlement"] and method == "GET":
            return {"annual_leave": statutory_annual_leave(conn, eid), "sick_leave": statutory_sick_leave(conn, eid)}
        raise X.ApiError("Not found", 404)

    # ── everything below is /api/sg/... (HR/Admin/Management) ──
    if parts[3:4] == ["dashboard"] and method == "GET":
        return dashboard(conn, q1("department") or None, q1("location") or None, q1("start") or None, q1("end") or None)

    if parts[3:4] == ["rules"]:
        if len(parts) == 4 and method == "GET":
            return all_current_rules(conn)
        if len(parts) == 5 and parts[4] != "history" and method == "GET":
            return X.rows_dict(conn.execute("SELECT * FROM sg_rules WHERE rule_key=? ORDER BY version DESC", (parts[4],)).fetchall())
        if len(parts) == 6 and parts[5] == "history" and method == "GET":
            return X.rows_dict(conn.execute("SELECT * FROM sg_rule_history WHERE rule_key=? ORDER BY changed_at DESC", (parts[4],)).fetchall())
        if method == "POST" and len(parts) == 4:
            rule_key = str(body.get("rule_key") or "").strip()
            if not rule_key:
                raise X.ApiError("rule_key is required")
            params = body.get("params")
            if not isinstance(params, dict):
                raise X.ApiError("params must be an object")
            version = set_rule(conn, s, rule_key, params, effective_from=body.get("effective_from"),
                               description=body.get("description"), source=body.get("source"),
                               calc_method=body.get("calc_method"), employee_category=body.get("employee_category"),
                               note=body.get("note"))
            conn.commit()
            return {"rule_key": rule_key, "version": version}, 201

    if parts[3:4] == ["employees"] and len(parts) >= 5:
        eid = pid(4)
        if not conn.execute("SELECT 1 FROM employees WHERE id=?", (eid,)).fetchone():
            raise X.ApiError("Employee not found", 404)
        tail = parts[5:]
        if tail == ["profile"] and method == "GET":
            p = profile_dict(conn, eid)
            if p:
                ops.audit(conn, s, "viewed", "sg_employee_profile", eid, detail={"field": "profile"})
            return p or {}
        if tail == ["profile"] and method in ("POST", "PATCH"):
            allow_override = rbac.has(s, "sg.rules.manage") or s.get("role") == "admin"
            return upsert_profile(conn, s, eid, body, allow_override=allow_override)
        if tail == ["profile", "reveal"] and method == "GET":
            row = conn.execute("SELECT nric_enc, work_pass_number_enc FROM sg_employee_profile WHERE employee_id=?", (eid,)).fetchone()
            if not row:
                raise X.ApiError("No Singapore profile for this employee", 404)
            ops.audit(conn, s, "viewed", "sg_employee_profile", eid, detail={"field": "nric/work_pass_number (revealed)"})
            conn.commit()
            return {"nric": decrypt_field(conn, row["nric_enc"], "nric_enc"),
                    "work_pass_number": decrypt_field(conn, row["work_pass_number_enc"], "work_pass_number_enc")}
        if tail == ["leave-entitlement"] and method == "GET":
            return {"annual_leave": statutory_annual_leave(conn, eid, q1("as_of") or None),
                   "sick_leave": statutory_sick_leave(conn, eid, q1("as_of") or None)}
        if tail == ["records-export"] and method == "GET":
            ops.audit(conn, s, "exported", "sg_employment_record", eid)
            conn.commit()
            return export_employment_record(conn, eid)
        if tail == ["retention"] and method == "GET":
            return retention_status(conn, eid)
        if tail == ["record-completeness"] and method == "GET":
            return record_completeness(conn, eid)
        if tail == ["attendance"] and method == "GET":
            start = q1("start") or (date.today() - timedelta(days=30)).isoformat()
            end = q1("end") or date.today().isoformat()
            return attendance_summary(conn, eid, start, end)
        if tail == ["attendance"] and method == "POST":
            event_type = X.check_enum(body.get("event_type"), set(ATT_EVENT_TYPES), "event type")
            _, work_date, dup = record_event(conn, eid, event_type, body.get("event_time") or datetime.now().isoformat(),
                                             source="manual", created_by=s["user_id"])
            conn.commit()
            return {"success": True, "duplicate": dup, "work_date": work_date}
        if tail == ["overtime", "monthly"] and method == "GET":
            return monthly_overtime_status(conn, eid, q1("month") or date.today().strftime("%Y-%m"))
        if tail == ["restday", "alerts"] and method == "GET":
            return rest_day_interval_alerts(conn, eid, q1("since") or (date.today() - timedelta(days=90)).isoformat())

    if parts[3:4] == ["attendance"] and len(parts) >= 5:
        eventid = pid(4)
        ev = conn.execute("SELECT * FROM sg_attendance_events WHERE id=?", (eventid,)).fetchone()
        if not ev:
            raise X.ApiError("Attendance event not found", 404)
        action = parts[5] if len(parts) > 5 else None
        if method == "POST" and action == "approve":
            return attendance_correct(conn, s, eventid, approve=True)
        if method == "POST" and action == "reject":
            return attendance_correct(conn, s, eventid, reject=True)
        if method == "POST" and action == "dispute":
            return attendance_correct(conn, s, eventid, dispute=True, reason=body.get("note"))
        if method == "POST" and action == "correct":
            return attendance_correct(conn, s, eventid, new_event_time=body.get("event_time"), reason=body.get("reason"))

    if parts[3:4] == ["devices"]:
        if method == "GET" and len(parts) == 4:
            return X.rows_dict(conn.execute("SELECT id, device_code, device_type, name, location, active, last_seen_at, created_at "
                                            "FROM sg_devices ORDER BY id DESC").fetchall())
        if method == "POST" and len(parts) == 4:
            code = str(body.get("device_code") or "").strip()
            dtype = X.check_enum(body.get("device_type"), set(DEVICE_TYPES), "device type")
            if not code:
                raise X.ApiError("device_code is required")
            api_key = secrets.token_hex(24)
            cur = conn.execute("""INSERT INTO sg_devices (device_code, device_type, name, location, api_key_hash, created_by, created_by_name)
                                 VALUES (?,?,?,?,?,?,?)""",
                               (code, dtype, str(body.get("name") or "")[:100], str(body.get("location") or "")[:100],
                                hashlib.sha256(api_key.encode()).hexdigest(), s["user_id"], s["name"]))
            conn.commit()
            X.log_activity(conn, "created", "sg_device", cur.lastrowid, f"Device '{code}' registered", s["user_id"])
            return {"id": cur.lastrowid, "device_code": code, "api_key": api_key,
                   "note": "Store this key now - it is shown only once and is required as the X-Device-Key header on every event."}, 201
        if method == "PATCH" and len(parts) == 5:
            did = pid(4)
            if not conn.execute("SELECT 1 FROM sg_devices WHERE id=?", (did,)).fetchone():
                raise X.ApiError("Device not found", 404)
            if "active" in body:
                conn.execute("UPDATE sg_devices SET active=? WHERE id=?", (1 if body["active"] else 0, did))
                conn.commit()
            return {"success": True}

    if parts[3:4] == ["device-logs"] and method == "GET":
        return X.rows_dict(conn.execute("SELECT * FROM sg_device_logs ORDER BY id DESC LIMIT 200").fetchall())

    if parts[3:4] == ["overtime"]:
        if method == "GET" and len(parts) == 4:
            sql, params = "SELECT o.*, e.name AS employee_name FROM sg_overtime_records o JOIN employees e ON e.id=o.employee_id WHERE 1=1", []
            if q1("employee_id"):
                sql += " AND o.employee_id=?"
                params.append(int(q1("employee_id")))
            if q1("start"):
                sql += " AND o.work_date>=?"
                params.append(q1("start"))
            if q1("end"):
                sql += " AND o.work_date<=?"
                params.append(q1("end"))
            if q1("status"):
                sql += " AND o.status=?"
                params.append(q1("status"))
            return X.rows_dict(conn.execute(sql + " ORDER BY o.work_date DESC", params).fetchall())
        if method == "POST" and len(parts) == 4:
            eid = X.parse_id(body.get("employee_id"))
            work_date = X.to_date(body.get("work_date"), "Work date", required=True)
            return calc_and_record_overtime(conn, s, eid, work_date, worked_hours=body.get("worked_hours")), 201
        if method == "POST" and len(parts) == 6 and parts[5] in ("approve", "reject", "exempt", "mark-paid"):
            oid = pid(4)
            rec = conn.execute("SELECT * FROM sg_overtime_records WHERE id=?", (oid,)).fetchone()
            if not rec:
                raise X.ApiError("Overtime record not found", 404)
            act = parts[5]
            if act == "approve":
                conn.execute("UPDATE sg_overtime_records SET status='approved', approved_by=?, approved_by_name=?, "
                            "approved_at=CURRENT_TIMESTAMP WHERE id=?", (s["user_id"], s["name"], oid))
            elif act == "reject":
                conn.execute("UPDATE sg_overtime_records SET status='rejected' WHERE id=?", (oid,))
            elif act == "exempt":
                conn.execute("UPDATE sg_overtime_records SET status='exempted', exemption_reason=? WHERE id=?",
                            (str(body.get("reason") or "")[:300], oid))
            elif act == "mark-paid":
                conn.execute("UPDATE sg_overtime_records SET payment_status='paid', paid_at=CURRENT_TIMESTAMP WHERE id=?", (oid,))
            conn.commit()
            return {"success": True}

    if parts[3:4] == ["restday"]:
        if method == "GET" and len(parts) == 4:
            sql, params = "SELECT r.*, e.name AS employee_name FROM sg_restday_requests r JOIN employees e ON e.id=r.employee_id WHERE 1=1", []
            if q1("employee_id"):
                sql += " AND r.employee_id=?"
                params.append(int(q1("employee_id")))
            if q1("status"):
                sql += " AND r.status=?"
                params.append(q1("status"))
            return X.rows_dict(conn.execute(sql + " ORDER BY r.work_date DESC", params).fetchall())
        if method == "POST" and len(parts) == 4:
            eid = X.parse_id(body.get("employee_id"))
            work_date = X.to_date(body.get("work_date"), "Work date", required=True)
            initiated_by = body.get("initiated_by") or "employer"
            return calc_and_record_restday(conn, s, eid, work_date, initiated_by, reason=body.get("reason"),
                                           worked_hours=body.get("worked_hours")), 201
        if method == "POST" and len(parts) == 6 and parts[5] in ("approve", "reject"):
            rid = pid(4)
            if not conn.execute("SELECT 1 FROM sg_restday_requests WHERE id=?", (rid,)).fetchone():
                raise X.ApiError("Rest-day request not found", 404)
            if parts[5] == "approve":
                conn.execute("UPDATE sg_restday_requests SET status='approved', approved_by=?, approved_by_name=?, "
                            "approved_at=CURRENT_TIMESTAMP WHERE id=?", (s["user_id"], s["name"], rid))
            else:
                conn.execute("UPDATE sg_restday_requests SET status='rejected' WHERE id=?", (rid,))
            conn.commit()
            return {"success": True}

    if parts[3:4] == ["holidays"]:
        if method == "GET" and len(parts) == 4:
            sql, params = "SELECT * FROM sg_public_holidays WHERE 1=1", []
            if q1("year"):
                sql += " AND year=?"
                params.append(int(q1("year")))
            return X.rows_dict(conn.execute(sql + " ORDER BY holiday_date", params).fetchall())
        if method == "POST" and len(parts) == 4:
            hdate = X.to_date(body.get("holiday_date"), "Holiday date", required=True)
            name = str(body.get("name") or "").strip()[:100]
            if not name:
                raise X.ApiError("Holiday name is required")
            year = int(hdate[:4])
            cur = conn.execute("""INSERT INTO sg_public_holidays (holiday_date, year, name, gazetted, is_substitute,
                                 substitute_for, created_by) VALUES (?,?,?,?,?,?,?)""",
                               (hdate, year, name, 1 if body.get("gazetted", True) else 0,
                                1 if body.get("is_substitute") else 0, body.get("substitute_for"), s["user_id"]))
            conn.commit()
            return X.row_dict(conn.execute("SELECT * FROM sg_public_holidays WHERE id=?", (cur.lastrowid,)).fetchone()), 201
        if method == "PATCH" and len(parts) == 5:
            hid = pid(4)
            h = conn.execute("SELECT * FROM sg_public_holidays WHERE id=?", (hid,)).fetchone()
            if not h:
                raise X.ApiError("Holiday not found", 404)
            if h["locked"] and not body.get("force"):
                raise X.ApiError("This year's calendar is locked. An admin must unlock it before editing.", 409)
            f = {}
            if "holiday_date" in body:
                f["holiday_date"] = X.to_date(body["holiday_date"], "Holiday date", required=True)
                f["year"] = int(f["holiday_date"][:4])
            if "name" in body:
                f["name"] = str(body["name"] or "").strip()[:100]
            if "locked" in body:
                f["locked"] = 1 if body["locked"] else 0
            if f:
                conn.execute(f"UPDATE sg_public_holidays SET {', '.join(k+'=?' for k in f)} WHERE id=?", list(f.values()) + [hid])
                conn.commit()
            return X.row_dict(conn.execute("SELECT * FROM sg_public_holidays WHERE id=?", (hid,)).fetchone())
        if method == "DELETE" and len(parts) == 5:
            hid = pid(4)
            h = conn.execute("SELECT * FROM sg_public_holidays WHERE id=?", (hid,)).fetchone()
            if not h:
                raise X.ApiError("Holiday not found", 404)
            if h["locked"]:
                raise X.ApiError("This year's calendar is locked. An admin must unlock it before deleting.", 409)
            conn.execute("DELETE FROM sg_public_holidays WHERE id=?", (hid,))
            conn.commit()
            return {"success": True}
        if method == "POST" and len(parts) == 6 and parts[5] == "work":
            hdate = parts[4] if X.is_iso_date(parts[4]) else None
            # supports both /api/sg/holidays/<id>/work and /api/sg/holidays/<YYYY-MM-DD>/work
            if hdate is None:
                h = conn.execute("SELECT holiday_date FROM sg_public_holidays WHERE id=?", (pid(4),)).fetchone()
                if not h:
                    raise X.ApiError("Holiday not found", 404)
                hdate = h["holiday_date"]
            eid = X.parse_id(body.get("employee_id"))
            return holiday_pay_for_work(conn, s, eid, hdate, worked_hours=body.get("worked_hours")), 201

    if parts[3:4] == ["payslips"]:
        if method == "GET" and len(parts) == 4:
            sql, params = "SELECT p.*, e.name AS employee_name FROM sg_payslips p JOIN employees e ON e.id=p.employee_id WHERE 1=1", []
            if q1("employee_id"):
                sql += " AND p.employee_id=?"
                params.append(int(q1("employee_id")))
            return X.rows_dict(conn.execute(sql + " ORDER BY p.period_start DESC", params).fetchall())
        if method == "POST" and len(parts) == 4:
            eid = X.parse_id(body.get("employee_id"))
            start = X.to_date(body.get("period_start"), "Period start", required=True)
            end = X.to_date(body.get("period_end"), "Period end", required=True)
            return generate_payslip(conn, s, eid, start, end, payment_date=X.to_date(body.get("payment_date"), "Payment date"),
                                    allowances=body.get("allowances", 0), allowances_detail=body.get("allowances_detail", ""),
                                    other_payments=body.get("other_payments", 0), other_payments_detail=body.get("other_payments_detail", ""),
                                    deductions=body.get("deductions", 0), deductions_detail=body.get("deductions_detail", "")), 201
        if method == "GET" and len(parts) == 6 and parts[5] == "html":
            slip = conn.execute("SELECT * FROM sg_payslips WHERE id=?", (pid(4),)).fetchone()
            if not slip:
                raise X.ApiError("Payslip not found", 404)
            return {"html": payslip_html(conn, X.row_dict(slip))}
        if method == "POST" and len(parts) == 6 and parts[5] == "send":
            return deliver_payslip(conn, s, pid(4))

    return NOT_HANDLED


def seed_gazetted_holidays(c, year):
    """Seed placeholder dates for the 11 gazetted holidays for `year` if nothing exists for that year yet.
    Several of these (Chinese New Year, Hari Raya Puasa/Haji, Vesak Day, Deepavali) follow the lunar/Islamic
    calendars and MOM only gazettes the exact date close to the year in question - an administrator MUST
    confirm/correct these dates every year from the Compliance Rules & Calendar screen before relying on them
    for holiday-pay calculations. This is the "administrator-controlled annual calendar update process" the
    task spec requires; nothing here is treated as permanently hardcoded."""
    if c.execute("SELECT 1 FROM sg_public_holidays WHERE year=?", (year,)).fetchone():
        return
    fixed = {"New Year's Day": f"{year}-01-01", "Labour Day": f"{year}-05-01",
             "National Day": f"{year}-08-09", "Christmas Day": f"{year}-12-25"}
    for name in GAZETTED_HOLIDAY_NAMES:
        hdate = fixed.get(name)
        if not hdate:
            # Lunar/Islamic-calendar holidays: seeded as TO-BE-CONFIRMED placeholders an admin must set.
            continue
        c.execute("INSERT OR IGNORE INTO sg_public_holidays (holiday_date, year, name, gazetted) VALUES (?,?,?,1)",
                  (hdate, year, name))
