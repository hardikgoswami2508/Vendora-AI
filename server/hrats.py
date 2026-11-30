"""
Vendora AI - ATS and HR modules, role scoping, demo users.

ATS: hiring pipeline (stages, history, notes), offers with approval, interview scorecards, public careers page.
HR : employees (auto-created on hire), onboarding checklists, leave with balances, placements/contracts, timesheets.
Admin: user management. Every route here is also checked by rbac.ROUTE_RULES before it runs.
"""
import json
import re
import time
from datetime import date, datetime, timedelta

import rbac
import config
import security

X = None  # the main server module (bound at start-up to reuse its helpers)
NOT_HANDLED = object()


def bind(module):
    global X
    X = module


# ════════════════════════════════════════════════════════════════════════════
# Constants
# ════════════════════════════════════════════════════════════════════════════
STAGES = ["sourced", "screening", "shortlisted", "interview", "offer", "hired", "rejected"]
STAGE_LABELS = {"sourced": "Sourced", "screening": "Screening", "shortlisted": "Shortlisted",
                "interview": "Interview", "offer": "Offer", "hired": "Hired", "rejected": "Rejected"}
STAGE_TO_STATUS = {"sourced": "active", "screening": "active", "shortlisted": "review", "interview": "review",
                   "offer": "review", "hired": "placed", "rejected": "rejected"}
HM_STAGES = {"screening", "shortlisted", "interview", "rejected"}  # stages a hiring manager may set

OFFER_STATUSES = ["draft", "pending_approval", "approved", "rejected", "sent", "accepted", "declined", "withdrawn"]
OFFER_TYPES = ["Full-time", "Contract"]
COMP_UNITS = ["per hour", "per day", "per month", "per annum"]
RECOMMENDATIONS = ["strong_yes", "yes", "no", "strong_no"]
LEAVE_TYPES = {"casual": ("Casual Leave", 8), "sick": ("Sick Leave", 8), "earned": ("Earned Leave", 15),
               "unpaid": ("Unpaid Leave", None)}
EMP_TYPES = ["Full-time", "Contract", "Consultant", "Intern"]
EMP_STATUSES = ["onboarding", "active", "on_notice", "exited"]
PLACEMENT_STATUSES = ["active", "ended", "cancelled"]
RATE_UNITS = ["hour", "day", "month"]
TS_STATUSES = ["draft", "submitted", "approved", "rejected"]

ONBOARDING_TEMPLATE = [
    ("Offer letter signed and returned", "Documents"),
    ("ID and address proof collected", "Documents"),
    ("Educational certificates verified", "Documents"),
    ("Background verification completed", "Compliance"),
    ("Bank and payroll details collected", "Payroll"),
    ("Laptop and company email set up", "IT"),
    ("Access to tools granted (Jira, Git, Slack)", "IT"),
    ("Induction and policy walkthrough", "Induction"),
    ("Manager or buddy assigned", "Induction"),
]
CONSULTANT_EXTRA = [("Client onboarding and access completed", "Client"), ("Timesheet process explained", "Client")]

DEMO_USERS = [
    # email, name, role, password, title, vendor_id
    ("recruiter@vendora.ai", "Neha Shah", "recruiter", "demo123", "Senior Recruiter", None),
    ("hr@vendora.ai", "Kavita Desai", "hr", "demo123", "HR Manager", None),
    ("manager@vendora.ai", "Rohit Mehta", "hiring_manager", "demo123", "Engineering Manager", None),
    ("vendor@nexustech.io", "Arjun Mehta", "vendor", "demo123", "Account Manager, Nexus Tech Solutions", 1),
    ("leadership@vendora.ai", "Sanjay Kapoor", "management", "demo123", "Director", None),
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS app_meta (key TEXT PRIMARY KEY, value TEXT);

CREATE TABLE IF NOT EXISTS stage_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidate_id INTEGER NOT NULL,
    from_stage TEXT, to_stage TEXT NOT NULL, note TEXT,
    user_id INTEGER, user_name TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS candidate_notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidate_id INTEGER NOT NULL, body TEXT NOT NULL,
    user_id INTEGER, user_name TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS offers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidate_id INTEGER NOT NULL, requirement_id INTEGER,
    offer_type TEXT DEFAULT 'Full-time', compensation REAL, compensation_unit TEXT DEFAULT 'per annum',
    currency TEXT DEFAULT 'INR', bill_rate REAL, joining_date TEXT, notes TEXT,
    status TEXT DEFAULT 'pending_approval',
    created_by INTEGER, approved_by INTEGER, approved_at DATETIME, decision_note TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS scorecards (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    interview_id INTEGER NOT NULL, candidate_id INTEGER, user_id INTEGER, user_name TEXT,
    technical INTEGER, communication INTEGER, problem_solving INTEGER, culture_fit INTEGER,
    recommendation TEXT, comments TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(interview_id, user_id)
);
CREATE TABLE IF NOT EXISTS employees (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_code TEXT, name TEXT NOT NULL, email TEXT, phone TEXT,
    designation TEXT, department TEXT, employment_type TEXT DEFAULT 'Full-time',
    status TEXT DEFAULT 'onboarding', join_date TEXT, exit_date TEXT, location TEXT,
    manager_name TEXT, compensation TEXT, candidate_id INTEGER, notes TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS onboarding_tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER NOT NULL, title TEXT NOT NULL, category TEXT, due_date TEXT,
    done INTEGER DEFAULT 0, done_at DATETIME, done_by TEXT, sort INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS leaves (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER NOT NULL, leave_type TEXT NOT NULL, start_date TEXT NOT NULL, end_date TEXT NOT NULL,
    days REAL, reason TEXT, status TEXT DEFAULT 'pending',
    applied_by INTEGER, decided_by INTEGER, decided_by_name TEXT, decided_at DATETIME, decision_note TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS placements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER, candidate_id INTEGER, requirement_id INTEGER, vendor_id INTEGER,
    client TEXT, role TEXT, start_date TEXT, end_date TEXT,
    bill_rate REAL, pay_rate REAL, rate_unit TEXT DEFAULT 'hour', currency TEXT DEFAULT 'USD',
    status TEXT DEFAULT 'active', notes TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS timesheets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    placement_id INTEGER NOT NULL, week_start TEXT NOT NULL, hours TEXT DEFAULT '[0,0,0,0,0,0,0]',
    total REAL DEFAULT 0, status TEXT DEFAULT 'draft', note TEXT,
    submitted_by INTEGER, approved_by INTEGER, approved_by_name TEXT, decided_at DATETIME,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(placement_id, week_start)
);
"""


# ════════════════════════════════════════════════════════════════════════════
# Migration and demo data
# ════════════════════════════════════════════════════════════════════════════
def _cols(c, table):
    return {r[1] for r in c.execute(f"PRAGMA table_info({table})").fetchall()}


def _add_cols(c, table, cols):
    have = _cols(c, table)
    for col, ddl in cols:
        if col not in have:
            c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")


def migrate_and_seed(conn):
    c = conn.cursor()
    c.executescript(SCHEMA)
    _add_cols(c, "users", [("vendor_id", "INTEGER"), ("employee_id", "INTEGER"), ("active", "INTEGER DEFAULT 1"),
                           ("title", "TEXT"), ("last_login", "DATETIME")])
    _add_cols(c, "candidates", [("stage", "TEXT"), ("source", "TEXT"), ("stage_changed_at", "DATETIME")])
    _add_cols(c, "requirements", [("hiring_manager_id", "INTEGER"), ("is_public", "INTEGER DEFAULT 0"),
                                  ("employment_type", "TEXT DEFAULT 'Contract'")])
    _add_cols(c, "interviews", [("interviewer_user_id", "INTEGER")])
    c.execute("UPDATE users SET active=1 WHERE active IS NULL")
    # Pipeline stage from the existing status
    for status, stage in (("active", "screening"), ("review", "shortlisted"), ("placed", "hired"), ("rejected", "rejected")):
        c.execute("UPDATE candidates SET stage=? WHERE stage IS NULL AND status=?", (stage, status))
    c.execute("UPDATE candidates SET stage='sourced' WHERE stage IS NULL")
    c.execute("UPDATE candidates SET source=COALESCE(source, CASE WHEN cv_file IS NOT NULL THEN 'cv_upload' ELSE 'manual' END)")
    c.execute("UPDATE candidates SET stage_changed_at=COALESCE(stage_changed_at, updated_at, created_at)")
    # Interviews in the "Interview" stage for candidates with upcoming interviews
    c.execute("""UPDATE candidates SET stage='interview' WHERE stage IN ('screening','shortlisted') AND id IN
                 (SELECT candidate_id FROM interviews WHERE status IN ('scheduled','pending'))""")

    done = c.execute("SELECT value FROM app_meta WHERE key='seed_roles_v1'").fetchone()
    if not done and config.DEMO:  # demo users and records only
        _seed(c)
        c.execute("INSERT OR REPLACE INTO app_meta (key, value) VALUES ('seed_roles_v1', ?)", (datetime.now().isoformat(),))


def _seed(c):
    today = date.today()
    d = lambda n: (today + timedelta(days=n)).isoformat()
    users = {}
    for email, name, role, pw, title, vendor_id in DEMO_USERS:
        row = c.execute("SELECT id FROM users WHERE LOWER(email)=?", (email,)).fetchone()
        if vendor_id and not c.execute("SELECT 1 FROM vendors WHERE id=?", (vendor_id,)).fetchone():
            vendor_id = c.execute("SELECT id FROM vendors ORDER BY id LIMIT 1").fetchone()
            vendor_id = vendor_id[0] if vendor_id else None
            if vendor_id is None:
                continue
        if row:
            users[role] = row[0]
            continue
        c.execute("INSERT INTO users (name, email, password_hash, role, title, vendor_id, active) VALUES (?,?,?,?,?,?,1)",
                  (name, email, X.hash_password(pw), role, title, vendor_id))
        users[role] = c.lastrowid
    admin = c.execute("SELECT id, name FROM users WHERE role='admin' ORDER BY id LIMIT 1").fetchone()
    c.execute("UPDATE users SET title=COALESCE(title,'Operations Head') WHERE role='admin'")
    hm = users.get("hiring_manager")

    # Hiring manager on the two engineering requirements; publish open requirements on the careers page
    if hm:
        for rid in (1, 2):
            c.execute("UPDATE requirements SET hiring_manager_id=? WHERE id=? AND hiring_manager_id IS NULL", (hm, rid))
        c.execute("UPDATE interviews SET interviewer_user_id=? WHERE requirement_id IN (1,2) AND interviewer_user_id IS NULL", (hm,))
    if not c.execute("SELECT 1 FROM requirements WHERE is_public=1").fetchone():
        c.execute("UPDATE requirements SET is_public=1 WHERE status='open'")

    if c.execute("SELECT COUNT(*) FROM employees").fetchone()[0] == 0:
        staff = [("Admin User", "admin@vendora.ai", "Operations Head", "Operations", "admin", d(-900)),
                 ("Neha Shah", "recruiter@vendora.ai", "Senior Recruiter", "Talent Acquisition", "recruiter", d(-500)),
                 ("Kavita Desai", "hr@vendora.ai", "HR Manager", "Human Resources", "hr", d(-700)),
                 ("Rohit Mehta", "manager@vendora.ai", "Engineering Manager", "Engineering", "hiring_manager", d(-600)),
                 ("Sanjay Kapoor", "leadership@vendora.ai", "Director", "Leadership", "management", d(-1200))]
        n = 0
        for name, email, desig, dept, role, joined in staff:
            n += 1
            c.execute("""INSERT INTO employees (employee_code, name, email, designation, department, employment_type,
                         status, join_date, location) VALUES (?,?,?,?,?,'Full-time','active',?, 'Ahmedabad, India')""",
                      (f"VND-{1000 + n}", name, email, desig, dept, joined))
            eid = c.lastrowid
            uid = admin[0] if role == "admin" and admin else users.get(role)
            if uid:
                c.execute("UPDATE users SET employee_id=? WHERE id=? AND employee_id IS NULL", (eid, uid))
        emp_ids = {r["email"]: r["id"] for r in c.execute("SELECT id, email FROM employees").fetchall()}

        # Placed consultant (Rahul Dev, candidate 5) who joined recently: onboarding in progress + placement
        cand = c.execute("SELECT * FROM candidates WHERE id=5 AND status='placed'").fetchone()
        consultant_ids = []
        if cand:
            n += 1
            c.execute("""INSERT INTO employees (employee_code, name, email, phone, designation, department, employment_type,
                         status, join_date, location, manager_name, compensation, candidate_id)
                         VALUES (?,?,?,?,?, 'Delivery', 'Consultant', 'onboarding', ?, ?, 'Rohit Mehta', '$95/hr', 5)""",
                      (f"VND-{1000 + n}", cand["name"], cand["email"], cand["phone"], cand["role"], d(-9), cand["location"]))
            rahul = c.lastrowid
            _create_onboarding(c, rahul, "Consultant", d(-9), done_upto=5)
            c.execute("""INSERT INTO placements (employee_id, candidate_id, requirement_id, vendor_id, client, role,
                         start_date, end_date, bill_rate, pay_rate, rate_unit, currency, status)
                         VALUES (?,5,?,?,?,?,?,?,120,95,'hour','USD','active')""",
                      (rahul, cand["requirement_id"], cand["vendor_id"], "CloudFirst", cand["role"], d(-9), d(170)))
            consultant_ids.append(c.lastrowid)
        # A consultant whose contract ends soon (renewal alert)
        n += 1
        c.execute("""INSERT INTO employees (employee_code, name, email, phone, designation, department, employment_type,
                     status, join_date, location, manager_name, compensation)
                     VALUES (?, 'Ankit Rao', 'ankit.rao@example.com', '+91 98250 77881', 'Senior QA Engineer', 'Delivery',
                     'Consultant', 'active', ?, 'Pune, India', 'Rohit Mehta', '$60/hr')""", (f"VND-{1000 + n}", d(-160)))
        ankit = c.lastrowid
        _create_onboarding(c, ankit, "Consultant", d(-160), done_upto=99)
        c.execute("""INSERT INTO placements (employee_id, client, role, start_date, end_date, bill_rate, pay_rate,
                     rate_unit, currency, status) VALUES (?, 'TechCorp Inc.', 'Senior QA Engineer', ?, ?, 78, 60, 'hour', 'USD', 'active')""",
                  (ankit, d(-160), d(18)))
        consultant_ids.append(c.lastrowid)

        # Timesheets: last week approved/submitted, current week draft
        monday = today - timedelta(days=today.weekday())
        last = (monday - timedelta(days=7)).isoformat()
        for i, pid in enumerate(consultant_ids):
            hrs = [8, 8, 8, 8, 8, 0, 0] if i == 0 else [8, 8, 7.5, 8, 8, 0, 0]
            c.execute("""INSERT INTO timesheets (placement_id, week_start, hours, total, status, submitted_by, approved_by,
                         approved_by_name) VALUES (?,?,?,?,?,?,?,?)""",
                      (pid, last, json.dumps(hrs), sum(hrs), "approved" if i == 0 else "submitted",
                       users.get("hr"), users.get("hr") if i == 0 else None, "Kavita Desai" if i == 0 else None))
            cur = [8, 8, 0, 0, 0, 0, 0]
            c.execute("INSERT INTO timesheets (placement_id, week_start, hours, total, status) VALUES (?,?,?,?, 'draft')",
                      (pid, monday.isoformat(), json.dumps(cur), sum(cur)))

        # Leave requests
        neha, rohit = emp_ids.get("recruiter@vendora.ai"), emp_ids.get("manager@vendora.ai")
        if neha:
            s, e = _next_weekday(today + timedelta(days=5)), None
            e = _next_weekday(s + timedelta(days=1))
            c.execute("""INSERT INTO leaves (employee_id, leave_type, start_date, end_date, days, reason, status, applied_by)
                         VALUES (?, 'casual', ?, ?, ?, 'Family function', 'pending', ?)""",
                      (neha, s.isoformat(), e.isoformat(), working_days(s.isoformat(), e.isoformat()), users.get("recruiter")))
        if rohit:
            s = _prev_weekday(today - timedelta(days=6))
            c.execute("""INSERT INTO leaves (employee_id, leave_type, start_date, end_date, days, reason, status, applied_by,
                         decided_by, decided_by_name, decided_at) VALUES (?, 'sick', ?, ?, 1, 'Fever', 'approved', ?, ?, 'Kavita Desai', CURRENT_TIMESTAMP)""",
                      (rohit, s.isoformat(), s.isoformat(), users.get("hiring_manager"), users.get("hr")))

    # Offers and scorecards on the demo candidates
    if c.execute("SELECT COUNT(*) FROM offers").fetchone()[0] == 0:
        if c.execute("SELECT 1 FROM candidates WHERE id=5").fetchone():
            c.execute("""INSERT INTO offers (candidate_id, requirement_id, offer_type, compensation, compensation_unit, currency,
                         bill_rate, joining_date, status, created_by, approved_by, approved_at)
                         VALUES (5, 3, 'Contract', 95, 'per hour', 'USD', 120, ?, 'accepted', ?, ?, CURRENT_TIMESTAMP)""",
                      (d(-9), users.get("recruiter"), users.get("hr")))
        if c.execute("SELECT 1 FROM candidates WHERE id=2").fetchone():
            c.execute("""INSERT INTO offers (candidate_id, requirement_id, offer_type, compensation, compensation_unit, currency,
                         bill_rate, joining_date, notes, status, created_by)
                         VALUES (2, 1, 'Contract', 105, 'per hour', 'USD', 130, ?, 'Client confirmed budget; 6-month contract.',
                         'pending_approval', ?)""", (d(21), users.get("recruiter")))
            c.execute("UPDATE candidates SET stage='offer' WHERE id=2 AND stage NOT IN ('hired','rejected')")
    if hm and c.execute("SELECT COUNT(*) FROM scorecards").fetchone()[0] == 0:
        iv = c.execute("SELECT id, candidate_id FROM interviews WHERE id=2").fetchone()
        if iv:
            c.execute("""INSERT INTO scorecards (interview_id, candidate_id, user_id, user_name, technical, communication,
                         problem_solving, culture_fit, recommendation, comments)
                         VALUES (?,?,?, 'Rohit Mehta', 4, 5, 4, 5, 'strong_yes', 'Clear communicator, strong React depth.')""",
                      (iv["id"], iv["candidate_id"], hm))
    # Initial history entry for every candidate
    for r in c.execute("""SELECT id, stage FROM candidates WHERE id NOT IN (SELECT candidate_id FROM stage_history)""").fetchall():
        c.execute("INSERT INTO stage_history (candidate_id, from_stage, to_stage, note, user_name) VALUES (?, NULL, ?, 'Imported', 'System')",
                  (r["id"], r["stage"]))


def _next_weekday(dt):
    while dt.weekday() >= 5:
        dt += timedelta(days=1)
    return dt


def _prev_weekday(dt):
    while dt.weekday() >= 5:
        dt -= timedelta(days=1)
    return dt


def _create_onboarding(c, employee_id, emp_type, join_date, done_upto=0):
    tasks = list(ONBOARDING_TEMPLATE) + (CONSULTANT_EXTRA if emp_type in ("Consultant", "Contract") else [])
    try:
        base = date.fromisoformat(join_date) if join_date else date.today()
    except ValueError:
        base = date.today()
    for i, (title, cat) in enumerate(tasks):
        due = (base + timedelta(days=-3 if cat in ("Documents", "Compliance") else 3 if cat != "Client" else 5)).isoformat()
        done = 1 if i < done_upto else 0
        c.execute("""INSERT INTO onboarding_tasks (employee_id, title, category, due_date, done, done_at, done_by, sort)
                     VALUES (?,?,?,?,?,?,?,?)""",
                  (employee_id, title, cat, due, done, datetime.now().isoformat(timespec="seconds") if done else None,
                   "Kavita Desai" if done else None, i))


def working_days(start, end):
    s, e = date.fromisoformat(start), date.fromisoformat(end)
    n, cur = 0, s
    while cur <= e:
        if cur.weekday() < 5:
            n += 1
        cur += timedelta(days=1)
    return float(n)


# ════════════════════════════════════════════════════════════════════════════
# Scoping helpers (Vendor and Hiring Manager see only their own records)
# ════════════════════════════════════════════════════════════════════════════
def req_scope(s, a="r"):
    if s["role"] == "vendor":
        return f" AND {a}.vendor_id=?", [s.get("vendor_id") or -1]
    if s["role"] == "hiring_manager":
        return f" AND {a}.hiring_manager_id=?", [s["user_id"]]
    return "", []


def cand_scope(s, a="c"):
    if s["role"] == "vendor":
        return f" AND {a}.vendor_id=?", [s.get("vendor_id") or -1]
    if s["role"] == "hiring_manager":
        return f" AND {a}.requirement_id IN (SELECT id FROM requirements WHERE hiring_manager_id=?)", [s["user_id"]]
    return "", []


def int_scope(s, a="i"):
    if s["role"] == "vendor":
        return f" AND {a}.vendor_id=?", [s.get("vendor_id") or -1]
    if s["role"] == "hiring_manager":
        return (f" AND ({a}.interviewer_user_id=? OR {a}.requirement_id IN "
                f"(SELECT id FROM requirements WHERE hiring_manager_id=?))", [s["user_id"], s["user_id"]])
    return "", []


def vendor_scope(s, a="v"):
    if s["role"] == "vendor":
        return f" AND {a}.id=?", [s.get("vendor_id") or -1]
    return "", []


def offer_scope(s, a="o"):
    if s["role"] == "hiring_manager":
        return f" AND {a}.requirement_id IN (SELECT id FROM requirements WHERE hiring_manager_id=?)", [s["user_id"]]
    if s["role"] == "vendor":
        return " AND 1=0", []
    return "", []


def visible(conn, s, kind, eid):
    """True if the record exists and this user may see it."""
    table, alias, fn = {"candidate": ("candidates", "c", cand_scope), "requirement": ("requirements", "r", req_scope),
                        "interview": ("interviews", "i", int_scope), "vendor": ("vendors", "v", vendor_scope),
                        "offer": ("offers", "o", offer_scope)}[kind]
    sql, params = fn(s, alias)
    return conn.execute(f"SELECT 1 FROM {table} {alias} WHERE {alias}.id=?{sql}", [eid] + params).fetchone() is not None


def must_see(conn, s, kind, eid):
    if not visible(conn, s, kind, eid):
        raise X.ApiError(f"{kind.title()} not found", 404)


VENDOR_HIDDEN = {"ai_assessment", "notes", "quality_score", "fit_score", "score", "cv_filename_internal"}


def sanitize_for(s, data):
    """Remove internal evaluation fields from responses for vendor users."""
    if s.get("role") != "vendor":
        return data
    if isinstance(data, list):
        return [sanitize_for(s, x) for x in data]
    if isinstance(data, dict):
        is_candidate = "skills" in data and ("vendor_id" in data or "requirement_id" in data)
        out = {}
        for k, v in data.items():
            if is_candidate and k in VENDOR_HIDDEN:
                continue
            out[k] = sanitize_for(s, v)
        return out
    return data


def user_label(conn, uid):
    r = conn.execute("SELECT name FROM users WHERE id=?", (uid,)).fetchone() if uid else None
    return r["name"] if r else None


# ════════════════════════════════════════════════════════════════════════════
# Pipeline
# ════════════════════════════════════════════════════════════════════════════
def set_stage(conn, s, cid, stage, note="", via_offer=False):
    stage = X.check_enum(stage, set(STAGES), "stage")
    c = conn.execute("SELECT * FROM candidates WHERE id=?", (cid,)).fetchone()
    if not c:
        raise X.ApiError("Candidate not found", 404)
    old = c["stage"] or "sourced"
    if old == stage:
        return False
    role = s["role"]
    if role == "hiring_manager" and (stage not in HM_STAGES or old in ("offer", "hired")):
        raise X.ApiError("Hiring managers can move candidates between Screening, Shortlisted, Interview and Rejected only", 403)
    if stage == "hired" and not via_offer and not (rbac.has(s, "hr.write")):
        raise X.ApiError("Only HR or Admin can mark a candidate as hired (or accept their offer)", 403)
    new_status = STAGE_TO_STATUS[stage]
    conn.execute("UPDATE candidates SET stage=?, status=?, stage_changed_at=CURRENT_TIMESTAMP, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                 (stage, new_status, cid))
    if new_status != c["status"]:
        X.apply_candidate_change(conn, c, new_status, None, None)
    conn.execute("INSERT INTO stage_history (candidate_id, from_stage, to_stage, note, user_id, user_name) VALUES (?,?,?,?,?,?)",
                 (cid, old, stage, (note or "")[:1000], s["user_id"], s["name"]))
    X.log_activity(conn, "placed" if stage == "hired" else "updated", "candidate", cid,
                   f"{c['name']} moved from {STAGE_LABELS.get(old, old)} to {STAGE_LABELS[stage]}", s["user_id"])
    if stage == "hired":
        on_hired(conn, s, cid)
    return True


def check_can_place(s, new_status, old_status=None):
    """Status 'placed' means the Hired stage (employee record and onboarding are created), so the same rule applies."""
    if new_status == "placed" and old_status != "placed" and not rbac.has(s, "hr.write"):
        raise X.ApiError("Only HR or Admin can mark a candidate as placed (hired). Create an offer instead, or ask HR.", 403)


def sync_stage_from_status(conn, s, cid, old_row, new_status):
    """Legacy status changes (status buttons, bulk update) keep the pipeline stage in line."""
    if not new_status or new_status == old_row["status"]:
        return
    cur = old_row["stage"] or "sourced"
    target = {"active": cur if cur in ("sourced", "screening") else "screening",
              "review": cur if cur in ("shortlisted", "interview", "offer") else "shortlisted",
              "placed": "hired", "rejected": "rejected"}.get(new_status, cur)
    if target != cur:
        conn.execute("UPDATE candidates SET stage=?, stage_changed_at=CURRENT_TIMESTAMP WHERE id=?", (target, cid))
        conn.execute("INSERT INTO stage_history (candidate_id, from_stage, to_stage, note, user_id, user_name) VALUES (?,?,?,?,?,?)",
                     (cid, cur, target, "Status changed", s["user_id"], s["name"]))
        if target == "hired":
            on_hired(conn, s, cid)


def on_hired(conn, s, cid):
    """Hired candidate -> employee record, onboarding checklist and (for contracts) a placement."""
    c = conn.execute("SELECT * FROM candidates WHERE id=?", (cid,)).fetchone()
    if not c or conn.execute("SELECT 1 FROM employees WHERE candidate_id=?", (cid,)).fetchone():
        return
    offer = conn.execute("""SELECT * FROM offers WHERE candidate_id=? AND status IN ('accepted','sent','approved')
                            ORDER BY (status='accepted') DESC, id DESC LIMIT 1""", (cid,)).fetchone()
    req = conn.execute("SELECT * FROM requirements WHERE id=?", (c["requirement_id"],)).fetchone() if c["requirement_id"] else None
    emp_type = "Consultant" if (offer and offer["offer_type"] == "Contract") or (not offer and req) else "Full-time"
    join = offer["joining_date"] if offer and X.is_iso_date(offer["joining_date"]) else date.today().isoformat()
    comp = None
    if offer and offer["compensation"]:
        comp = f"{offer['currency'] or ''} {offer['compensation']:g} {offer['compensation_unit'] or ''}".strip()
    code_n = conn.execute("SELECT COUNT(*) FROM employees").fetchone()[0] + 1001
    conn.execute("""INSERT INTO employees (employee_code, name, email, phone, designation, department, employment_type,
                    status, join_date, location, compensation, candidate_id, manager_name)
                    VALUES (?,?,?,?,?,?,?, 'onboarding', ?,?,?,?,?)""",
                 (f"VND-{code_n}", c["name"], c["email"], c["phone"], c["role"] or (req["title"] if req else ""),
                  "Delivery" if emp_type == "Consultant" else "Engineering", emp_type, join, c["location"], comp, cid,
                  user_label(conn, req["hiring_manager_id"]) if req and req["hiring_manager_id"] else None))
    eid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    _create_onboarding(conn, eid, emp_type, join)
    if emp_type == "Consultant" and req:
        conn.execute("""INSERT INTO placements (employee_id, candidate_id, requirement_id, vendor_id, client, role, start_date,
                        end_date, bill_rate, pay_rate, rate_unit, currency, status)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?,?, 'active')""",
                     (eid, cid, req["id"], c["vendor_id"], req["client"], c["role"] or req["title"], join,
                      (date.fromisoformat(join) + timedelta(days=180)).isoformat() if X.is_iso_date(join or "") else None,
                      offer["bill_rate"] if offer else None, offer["compensation"] if offer else None,
                      {"per hour": "hour", "per day": "day", "per month": "month"}.get(offer["compensation_unit"] if offer else "", "hour"),
                      offer["currency"] if offer else "USD"))
    X.log_activity(conn, "created", "employee", eid, f"{c['name']} added to Employees with an onboarding checklist", s["user_id"])


def pipeline(conn, s, qs):
    rid = qs.get("requirement", [""])[0]
    rsql, rparams = req_scope(s, "r")
    reqs = X.rows_dict(conn.execute(f"""SELECT r.id, r.title, r.client, r.status,
        (SELECT COUNT(*) FROM candidates c WHERE c.requirement_id=r.id) AS cand_count
        FROM requirements r WHERE r.status != 'closed'{rsql} ORDER BY r.id DESC""", rparams).fetchall())
    csql, cparams = cand_scope(s, "c")
    sql = f"""SELECT c.id, c.name, c.role, c.score, c.stage, c.status, c.experience, c.cv_filename, c.source,
        c.stage_changed_at, c.requirement_id, c.vendor_id, v.name AS vendor_name, r.title AS req_title,
        (SELECT COUNT(*) FROM interviews i WHERE i.candidate_id=c.id) AS interview_count,
        (SELECT ROUND(AVG((technical+communication+problem_solving+culture_fit)/4.0),1) FROM scorecards sc WHERE sc.candidate_id=c.id) AS scorecard_avg,
        (SELECT status FROM offers o WHERE o.candidate_id=c.id ORDER BY o.id DESC LIMIT 1) AS offer_status
        FROM candidates c LEFT JOIN vendors v ON v.id=c.vendor_id LEFT JOIN requirements r ON r.id=c.requirement_id
        WHERE 1=1{csql}"""
    params = list(cparams)
    if rid and rid != "all":
        sql += " AND c.requirement_id=?"
        params.append(X.parse_id(rid))
    sql += " ORDER BY c.score DESC, c.id DESC"
    cands = X.rows_dict(conn.execute(sql, params).fetchall())
    now = datetime.utcnow()
    for cd in cands:
        try:
            cd["days_in_stage"] = max(0, (now - datetime.fromisoformat(str(cd.get("stage_changed_at"))[:19])).days)
        except (TypeError, ValueError):
            cd["days_in_stage"] = None
    cols = [{"key": st, "label": STAGE_LABELS[st], "candidates": [x for x in cands if (x["stage"] or "sourced") == st]}
            for st in STAGES]
    return {"stages": cols, "requirements": reqs, "allowed_stages": sorted(HM_STAGES) if s["role"] == "hiring_manager" else STAGES}


def timeline(conn, s, cid):
    items = []
    for h in conn.execute("SELECT * FROM stage_history WHERE candidate_id=? ORDER BY id", (cid,)).fetchall():
        items.append({"type": "stage", "at": h["created_at"], "by": h["user_name"],
                      "text": (f"Moved from {STAGE_LABELS.get(h['from_stage'], h['from_stage'])} to {STAGE_LABELS.get(h['to_stage'], h['to_stage'])}"
                               if h["from_stage"] else f"Added to pipeline as {STAGE_LABELS.get(h['to_stage'], h['to_stage'])}"),
                      "note": h["note"] if h["note"] not in ("Imported", "Status changed") else None})
    if s["role"] != "vendor":
        for n in conn.execute("SELECT * FROM candidate_notes WHERE candidate_id=? ORDER BY id", (cid,)).fetchall():
            items.append({"type": "note", "at": n["created_at"], "by": n["user_name"], "text": n["body"]})
        for o in conn.execute("SELECT * FROM offers WHERE candidate_id=? ORDER BY id", (cid,)).fetchall():
            items.append({"type": "offer", "at": o["updated_at"] or o["created_at"], "by": user_label(conn, o["created_by"]),
                          "text": f"Offer {o['status'].replace('_', ' ')}: {o['offer_type']} {o['currency'] or ''} {o['compensation'] or ''} {o['compensation_unit'] or ''}".strip()})
        for sc in conn.execute("SELECT * FROM scorecards WHERE candidate_id=? ORDER BY id", (cid,)).fetchall():
            items.append({"type": "scorecard", "at": sc["updated_at"] or sc["created_at"], "by": sc["user_name"],
                          "text": f"Scorecard: {sc['recommendation'].replace('_', ' ')} (avg {((sc['technical'] or 0) + (sc['communication'] or 0) + (sc['problem_solving'] or 0) + (sc['culture_fit'] or 0)) / 4:.1f}/5)",
                          "note": sc["comments"]})
    for i in conn.execute("SELECT * FROM interviews WHERE candidate_id=? ORDER BY id", (cid,)).fetchall():
        items.append({"type": "interview", "at": i["created_at"], "by": None,
                      "text": f"{i['interview_type']} interview {i['status']} for {i['interview_date']} {i['interview_time'] or ''}".strip()})
    items.sort(key=lambda x: str(x["at"] or ""), reverse=True)
    return items


# ════════════════════════════════════════════════════════════════════════════
# Offers
# ════════════════════════════════════════════════════════════════════════════
OFFER_SELECT = """SELECT o.*, c.name AS candidate_name, c.stage AS candidate_stage, r.title AS req_title, r.client AS req_client,
    (SELECT name FROM users WHERE id=o.created_by) AS created_by_name,
    (SELECT name FROM users WHERE id=o.approved_by) AS approved_by_name
    FROM offers o LEFT JOIN candidates c ON c.id=o.candidate_id LEFT JOIN requirements r ON r.id=o.requirement_id"""


def offer_fields(conn, body, partial=False):
    f = {}
    if "offer_type" in body or not partial:
        f["offer_type"] = X.check_enum(body.get("offer_type") or "Full-time", set(OFFER_TYPES), "offer type")
    if "compensation" in body or not partial:
        f["compensation"] = X.to_float(body.get("compensation"), "Compensation", 0) if body.get("compensation") not in (None, "") else None
        if f["compensation"] is None and not partial:
            raise X.ApiError("Compensation is required")
    if "compensation_unit" in body or not partial:
        f["compensation_unit"] = X.check_enum(body.get("compensation_unit") or "per annum", set(COMP_UNITS), "compensation unit")
    if "currency" in body or not partial:
        cur = str(body.get("currency") or "INR").upper()[:5]
        f["currency"] = re.sub(r"[^A-Z]", "", cur) or "INR"
    if "bill_rate" in body or not partial:
        f["bill_rate"] = X.to_float(body.get("bill_rate"), "Bill rate", 0) if body.get("bill_rate") not in (None, "") else None
    if "joining_date" in body or not partial:
        jd = str(body.get("joining_date") or "")
        if jd and not X.is_iso_date(jd):
            raise X.ApiError("Joining date must be YYYY-MM-DD")
        f["joining_date"] = jd or None
    if "notes" in body:
        f["notes"] = str(body.get("notes") or "")[:2000]
    return f


def offer_action(conn, s, oid, action, body):
    o = conn.execute("SELECT * FROM offers WHERE id=?", (oid,)).fetchone()
    if not o:
        raise X.ApiError("Offer not found", 404)
    must_see(conn, s, "offer", oid)
    allowed = {"submit": {"draft", "rejected"}, "approve": {"pending_approval"}, "reject": {"pending_approval"},
               "send": {"approved"}, "accept": {"sent", "approved"}, "decline": {"sent", "approved"},
               "withdraw": {"draft", "pending_approval", "approved", "sent"}}
    target = {"submit": "pending_approval", "approve": "approved", "reject": "rejected", "send": "sent",
              "accept": "accepted", "decline": "declined", "withdraw": "withdrawn"}[action]
    if o["status"] not in allowed[action]:
        raise X.ApiError(f"Cannot {action} an offer that is {o['status'].replace('_', ' ')}")
    if action in ("approve", "reject") and o["created_by"] == s["user_id"] and s["role"] != "admin":
        raise X.ApiError("You cannot approve or reject an offer you created", 403)
    extra, params = "", [target]
    if action in ("approve", "reject"):
        extra = ", approved_by=?, approved_at=CURRENT_TIMESTAMP, decision_note=?"
        params += [s["user_id"], str(body.get("note") or "")[:1000]]
    conn.execute(f"UPDATE offers SET status=?{extra}, updated_at=CURRENT_TIMESTAMP WHERE id=?", params + [oid])
    cand = conn.execute("SELECT name FROM candidates WHERE id=?", (o["candidate_id"],)).fetchone()
    X.log_activity(conn, "updated", "offer", oid, f"Offer for {cand['name'] if cand else 'candidate'} {target.replace('_', ' ')}", s["user_id"])
    if action == "accept":
        set_stage(conn, s, o["candidate_id"], "hired", "Offer accepted", via_offer=True)
    elif action == "decline":
        conn.execute("INSERT INTO candidate_notes (candidate_id, body, user_id, user_name) VALUES (?,?,?,?)",
                     (o["candidate_id"], "Offer declined by candidate. " + str(body.get("note") or ""), s["user_id"], s["name"]))
    conn.commit()
    return X.row_dict(conn.execute(OFFER_SELECT + " WHERE o.id=?", (oid,)).fetchone())


# ════════════════════════════════════════════════════════════════════════════
# Leave
# ════════════════════════════════════════════════════════════════════════════
def leave_balance(conn, employee_id, year=None):
    year = year or date.today().year
    out = {}
    for key, (label, alloc) in LEAVE_TYPES.items():
        used = conn.execute("""SELECT COALESCE(SUM(days),0) FROM leaves WHERE employee_id=? AND leave_type=? AND status='approved'
                               AND substr(start_date,1,4)=?""", (employee_id, key, str(year))).fetchone()[0]
        pending = conn.execute("""SELECT COALESCE(SUM(days),0) FROM leaves WHERE employee_id=? AND leave_type=? AND status='pending'
                                  AND substr(start_date,1,4)=?""", (employee_id, key, str(year))).fetchone()[0]
        out[key] = {"label": label, "allocated": alloc, "used": used, "pending": pending,
                    "available": None if alloc is None else max(alloc - used - pending, 0)}
    return out


LEAVE_SELECT = """SELECT l.*, e.name AS employee_name, e.designation, e.employee_code
    FROM leaves l LEFT JOIN employees e ON e.id=l.employee_id"""


# ════════════════════════════════════════════════════════════════════════════
# Placements / timesheets
# ════════════════════════════════════════════════════════════════════════════
def placement_enrich(p):
    d = dict(p)
    br, pr = d.get("bill_rate"), d.get("pay_rate")
    d["margin"] = round(br - pr, 2) if br is not None and pr is not None else None
    d["margin_pct"] = round((br - pr) / br * 100, 1) if br and pr is not None else None
    d["days_left"] = None
    if d.get("end_date"):
        try:
            d["days_left"] = (date.fromisoformat(d["end_date"]) - date.today()).days
        except ValueError:
            pass
    d["ending_soon"] = d["status"] == "active" and d["days_left"] is not None and 0 <= d["days_left"] <= 30
    d["overdue_end"] = d["status"] == "active" and d["days_left"] is not None and d["days_left"] < 0
    return d


PLACEMENT_SELECT = """SELECT p.*, e.name AS employee_name, e.employee_code, v.name AS vendor_name, r.title AS req_title
    FROM placements p LEFT JOIN employees e ON e.id=p.employee_id LEFT JOIN vendors v ON v.id=p.vendor_id
    LEFT JOIN requirements r ON r.id=p.requirement_id"""


def monday_of(s):
    try:
        dt = date.fromisoformat(s) if s else date.today()
    except ValueError:
        raise X.ApiError("Week must be a date (YYYY-MM-DD)")
    return dt - timedelta(days=dt.weekday())


def timesheet_week(conn, qs):
    mon = monday_of(qs.get("week", [""])[0])
    sun = mon + timedelta(days=6)
    rows = []
    for p in conn.execute(PLACEMENT_SELECT + """ WHERE p.status='active' AND (p.start_date IS NULL OR p.start_date<=?)
                          AND (p.end_date IS NULL OR p.end_date>=?) ORDER BY e.name""", (sun.isoformat(), mon.isoformat())).fetchall():
        p = placement_enrich(p)
        ts = conn.execute("SELECT * FROM timesheets WHERE placement_id=? AND week_start=?", (p["id"], mon.isoformat())).fetchone()
        t = dict(ts) if ts else {"id": None, "hours": "[0,0,0,0,0,0,0]", "total": 0, "status": "draft", "note": None}
        try:
            t["hours"] = json.loads(t["hours"])
        except (TypeError, ValueError):
            t["hours"] = [0] * 7
        amount = None
        if p["bill_rate"] is not None:
            amount = round(t["total"] * p["bill_rate"], 2) if p["rate_unit"] == "hour" else (
                round(t["total"] / 8 * p["bill_rate"], 2) if p["rate_unit"] == "day" else None)
        rows.append({"placement": p, "timesheet": t, "billable_amount": amount})
    days = [(mon + timedelta(days=i)).isoformat() for i in range(7)]
    return {"week_start": mon.isoformat(), "days": days, "rows": rows,
            "totals": {"hours": sum(r["timesheet"]["total"] for r in rows),
                       "billable": round(sum(r["billable_amount"] or 0 for r in rows), 2),
                       "submitted": sum(1 for r in rows if r["timesheet"]["status"] == "submitted")}}


# ════════════════════════════════════════════════════════════════════════════
# Dashboards
# ════════════════════════════════════════════════════════════════════════════
def my_dashboard(conn, s):
    role = s["role"]
    one = lambda sql, p=(): conn.execute(sql, p).fetchone()[0]
    out = {"role": role}
    if role == "vendor":
        v = s.get("vendor_id") or -1
        out["vendor"] = X.row_dict(conn.execute("SELECT id, name, rating, status FROM vendors WHERE id=?", (v,)).fetchone())
        out["counts"] = {
            "requirements": one("SELECT COUNT(*) FROM requirements WHERE vendor_id=? AND status!='closed'", (v,)),
            "submitted": one("SELECT COUNT(*) FROM candidates WHERE vendor_id=?", (v,)),
            "in_process": one("SELECT COUNT(*) FROM candidates WHERE vendor_id=? AND stage IN ('shortlisted','interview','offer')", (v,)),
            "interviews": one("SELECT COUNT(*) FROM interviews WHERE vendor_id=? AND status IN ('scheduled','pending')", (v,)),
            "hired": one("SELECT COUNT(*) FROM candidates WHERE vendor_id=? AND stage='hired'", (v,)),
        }
        out["requirements"] = X.rows_dict(conn.execute("""SELECT r.id, r.title, r.client, r.location, r.budget, r.stack, r.deadline,
            r.priority, r.status, (SELECT COUNT(*) FROM candidates c WHERE c.requirement_id=r.id AND c.vendor_id=?) AS my_submissions
            FROM requirements r WHERE r.vendor_id=? AND r.status!='closed' ORDER BY r.id DESC""", (v, v)).fetchall())
        out["candidates"] = X.rows_dict(conn.execute("""SELECT c.id, c.name, c.role, c.stage, c.submitted_date, r.title AS req_title
            FROM candidates c LEFT JOIN requirements r ON r.id=c.requirement_id WHERE c.vendor_id=? ORDER BY c.id DESC LIMIT 8""", (v,)).fetchall())
        out["interviews"] = X.rows_dict(conn.execute("""SELECT i.id, i.interview_type, i.interview_date, i.interview_time, i.mode, i.status,
            c.name AS candidate_name FROM interviews i LEFT JOIN candidates c ON c.id=i.candidate_id
            WHERE i.vendor_id=? AND i.status IN ('scheduled','pending') ORDER BY i.interview_date LIMIT 6""", (v,)).fetchall())
    elif role == "hiring_manager":
        u = s["user_id"]
        out["requirements"] = X.rows_dict(conn.execute("""SELECT r.id, r.title, r.client, r.status, r.priority, r.deadline,
            (SELECT COUNT(*) FROM candidates c WHERE c.requirement_id=r.id) AS total,
            (SELECT COUNT(*) FROM candidates c WHERE c.requirement_id=r.id AND c.stage='shortlisted') AS shortlisted,
            (SELECT COUNT(*) FROM candidates c WHERE c.requirement_id=r.id AND c.stage='interview') AS interviewing,
            (SELECT COUNT(*) FROM candidates c WHERE c.requirement_id=r.id AND c.stage IN ('offer','hired')) AS offers
            FROM requirements r WHERE r.hiring_manager_id=? ORDER BY r.status, r.id DESC""", (u,)).fetchall())
        out["to_review"] = X.rows_dict(conn.execute("""SELECT c.id, c.name, c.role, c.score, c.stage, r.title AS req_title
            FROM candidates c JOIN requirements r ON r.id=c.requirement_id
            WHERE r.hiring_manager_id=? AND c.stage IN ('screening','shortlisted') ORDER BY c.score DESC LIMIT 10""", (u,)).fetchall())
        out["interviews"] = X.rows_dict(conn.execute("""SELECT i.id, i.interview_type, i.interview_date, i.interview_time, i.status,
            c.name AS candidate_name, r.title AS req_title FROM interviews i LEFT JOIN candidates c ON c.id=i.candidate_id
            LEFT JOIN requirements r ON r.id=i.requirement_id
            WHERE (i.interviewer_user_id=? OR r.hiring_manager_id=?) AND i.status IN ('scheduled','pending')
            ORDER BY i.interview_date LIMIT 8""", (u, u)).fetchall())
        out["pending_scorecards"] = X.rows_dict(conn.execute("""SELECT i.id, i.interview_type, i.interview_date, c.name AS candidate_name
            FROM interviews i LEFT JOIN candidates c ON c.id=i.candidate_id
            WHERE i.interviewer_user_id=? AND (i.status='completed' OR i.interview_date < date('now'))
            AND NOT EXISTS (SELECT 1 FROM scorecards sc WHERE sc.interview_id=i.id AND sc.user_id=?)
            ORDER BY i.interview_date DESC LIMIT 8""", (u, u)).fetchall())
    if rbac.has(s, "hr.read"):
        out["hr"] = {
            "headcount": one("SELECT COUNT(*) FROM employees WHERE status!='exited'"),
            "consultants": one("SELECT COUNT(*) FROM placements WHERE status='active'"),
            "onboarding": one("SELECT COUNT(*) FROM employees WHERE status='onboarding'"),
            "pending_leaves": one("SELECT COUNT(*) FROM leaves WHERE status='pending'"),
            "timesheets_to_approve": one("SELECT COUNT(*) FROM timesheets WHERE status='submitted'"),
            "contracts_ending": one("""SELECT COUNT(*) FROM placements WHERE status='active' AND end_date IS NOT NULL
                                       AND end_date BETWEEN date('now') AND date('now','+30 day')"""),
        }
    if rbac.has(s, "offers.read") and role != "hiring_manager":
        out["offers"] = {"pending_approval": one("SELECT COUNT(*) FROM offers WHERE status='pending_approval'"),
                         "awaiting_candidate": one("SELECT COUNT(*) FROM offers WHERE status IN ('approved','sent')")}
    if role in ("admin", "recruiter", "management", "hr"):
        out["pipeline"] = {st: one("SELECT COUNT(*) FROM candidates WHERE stage=?", (st,)) for st in STAGES}
    return out


# ════════════════════════════════════════════════════════════════════════════
# Router
# ════════════════════════════════════════════════════════════════════════════
_apply_log = {}


def public_route(handler, method, path, body):
    """Careers page API (no sign-in)."""
    conn = X.get_db()
    try:
        if method == "GET" and path == "/api/public/jobs":
            rows = conn.execute("""SELECT id, title, location, stack, description, employment_type, posted_date, deadline
                FROM requirements WHERE is_public=1 AND status IN ('open','inprogress') ORDER BY id DESC""").fetchall()
            return X.rows_dict(rows)
        m = re.match(r"^/api/public/jobs/(\d+)$", path)
        if method == "GET" and m:
            r = conn.execute("""SELECT id, title, location, stack, description, employment_type, posted_date, deadline
                FROM requirements WHERE id=? AND is_public=1 AND status IN ('open','inprogress')""", (int(m.group(1)),)).fetchone()
            if not r:
                raise X.ApiError("This job is no longer open", 404)
            return X.row_dict(r)
        if method == "POST" and path == "/api/public/apply":
            if body.get("website"):  # honeypot field: bots fill it, people never see it
                return {"success": True, "message": "Thank you for applying."}
            ip = handler.client_ip()
            now = time.time()
            recent = [t for t in _apply_log.get(ip, []) if now - t < 3600]
            if len(recent) >= 10:
                raise X.ApiError("Too many applications from this connection. Please try again later.", 429)
            job = conn.execute("SELECT * FROM requirements WHERE id=? AND is_public=1 AND status IN ('open','inprogress')",
                               (X.to_int(body.get("job_id"), "Job"),)).fetchone()
            if not job:
                raise X.ApiError("This job is no longer open", 404)
            name = str(body.get("name") or "").strip()[:100]
            email = str(body.get("email") or "").strip().lower()[:150]
            phone = str(body.get("phone") or "").strip()[:40]
            if not name or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
                raise X.ApiError("Please enter your name and a valid email address")
            if not body.get("content"):
                raise X.ApiError("Please attach your CV (PDF, DOCX or TXT)")
            sys_session = {"user_id": None, "name": "Careers page", "role": "admin"}
            res = X.process_cv_upload(conn, {"filename": body.get("filename"), "content": body.get("content"),
                                             "requirement_id": job["id"]}, None,
                                      overrides={"name": name, "email": email, "phone": phone,
                                                 "cover_note": str(body.get("cover_note") or "")[:2000]},
                                      source="careers", stage="sourced", session=sys_session)
            _apply_log[ip] = recent + [now]
            return {"success": True, "message": f"Thank you, {name}. Your application for {job['title']} has been received.",
                    "reference": f"APP-{res['candidate']['id']:05d}"}
        raise X.ApiError("Not found", 404)
    finally:
        conn.close()


def route(handler, conn, method, path, qs, body, s):
    parts = path.split("/")
    pid = lambda i: X.parse_id(parts[i])
    q1 = lambda k, d="": qs.get(k, [d])[0]

    # ── meta / dashboard ──
    if method == "GET" and path == "/api/meta":
        meta = {"stages": [{"key": k, "label": STAGE_LABELS[k]} for k in STAGES], "offer_types": OFFER_TYPES,
                "comp_units": COMP_UNITS, "leave_types": {k: v[0] for k, v in LEAVE_TYPES.items()},
                "employment_types": EMP_TYPES, "roles": rbac.ROLES, "recommendations": RECOMMENDATIONS}
        if s["role"] != "vendor":
            meta["users"] = X.rows_dict(conn.execute(
                "SELECT id, name, role, title FROM users WHERE active=1 AND role!='vendor' ORDER BY name").fetchall())
        return meta
    if method == "GET" and path == "/api/my-dashboard":
        return my_dashboard(conn, s)

    # ── pipeline ──
    if method == "GET" and path == "/api/pipeline":
        return pipeline(conn, s, qs)
    if len(parts) == 5 and parts[2] == "candidates" and parts[4] in ("stage", "notes", "timeline", "scorecards"):
        cid = pid(3)
        must_see(conn, s, "candidate", cid)
        if parts[4] == "stage" and method == "POST":
            changed = set_stage(conn, s, cid, body.get("stage"), body.get("note"))
            conn.commit()
            return {"changed": changed, "candidate": X.row_dict(conn.execute(X.CAND_JOIN_SELECT, (cid,)).fetchone())}
        if parts[4] == "notes" and method == "POST":
            text = str(body.get("body") or "").strip()
            if not text:
                raise X.ApiError("Note cannot be empty")
            conn.execute("INSERT INTO candidate_notes (candidate_id, body, user_id, user_name) VALUES (?,?,?,?)",
                         (cid, text[:4000], s["user_id"], s["name"]))
            conn.commit()
            return {"success": True}
        if parts[4] == "notes" and method == "GET":
            if s["role"] == "vendor":
                return []
            return X.rows_dict(conn.execute("SELECT * FROM candidate_notes WHERE candidate_id=? ORDER BY id DESC", (cid,)).fetchall())
        if parts[4] == "timeline" and method == "GET":
            return timeline(conn, s, cid)
        if parts[4] == "scorecards" and method == "GET":
            if s["role"] == "vendor":
                return []
            return X.rows_dict(conn.execute("""SELECT sc.*, i.interview_type, i.interview_date FROM scorecards sc
                LEFT JOIN interviews i ON i.id=sc.interview_id WHERE sc.candidate_id=? ORDER BY sc.id DESC""", (cid,)).fetchall())

    # ── scorecards ──
    if len(parts) == 5 and parts[2] == "interviews" and parts[4] == "scorecards":
        iid = pid(3)
        must_see(conn, s, "interview", iid)
        if method == "GET":
            if s["role"] == "vendor":
                return {"scorecards": [], "averages": None}
            rows = X.rows_dict(conn.execute("SELECT * FROM scorecards WHERE interview_id=? ORDER BY id", (iid,)).fetchall())
            avg = None
            if rows:
                keys = ("technical", "communication", "problem_solving", "culture_fit")
                avg = {k: round(sum(r[k] or 0 for r in rows) / len(rows), 1) for k in keys}
                avg["overall"] = round(sum(avg.values()) / 4, 1)
            return {"scorecards": rows, "averages": avg}
        if method == "POST":
            iv = conn.execute("SELECT * FROM interviews WHERE id=?", (iid,)).fetchone()
            vals = {k: X.to_int(body.get(k), k.replace("_", " ").title(), 1, 5)
                    for k in ("technical", "communication", "problem_solving", "culture_fit")}
            rec = X.check_enum(body.get("recommendation"), set(RECOMMENDATIONS), "recommendation")
            comments = str(body.get("comments") or "")[:3000]
            conn.execute("""INSERT INTO scorecards (interview_id, candidate_id, user_id, user_name, technical, communication,
                problem_solving, culture_fit, recommendation, comments) VALUES (?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(interview_id, user_id) DO UPDATE SET technical=excluded.technical, communication=excluded.communication,
                problem_solving=excluded.problem_solving, culture_fit=excluded.culture_fit, recommendation=excluded.recommendation,
                comments=excluded.comments, updated_at=CURRENT_TIMESTAMP""",
                         (iid, iv["candidate_id"], s["user_id"], s["name"], vals["technical"], vals["communication"],
                          vals["problem_solving"], vals["culture_fit"], rec, comments))
            cand = conn.execute("SELECT name FROM candidates WHERE id=?", (iv["candidate_id"],)).fetchone()
            X.log_activity(conn, "feedback", "interview", iid,
                           f"Scorecard by {s['name']} for {cand['name'] if cand else 'candidate'}: {rec.replace('_', ' ')}", s["user_id"])
            conn.commit()
            return {"success": True}

    # ── offers ──
    if parts[2:3] == ["offers"]:
        if method == "GET" and len(parts) == 3:
            sql, params = offer_scope(s, "o")
            q = OFFER_SELECT + " WHERE 1=1" + sql
            if q1("status"):
                q += " AND o.status=?"
                params.append(q1("status"))
            if q1("candidate"):
                q += " AND o.candidate_id=?"
                params.append(X.parse_id(q1("candidate")))
            return X.rows_dict(conn.execute(q + " ORDER BY o.id DESC", params).fetchall())
        if method == "GET" and len(parts) == 4:
            must_see(conn, s, "offer", pid(3))
            return X.row_dict(conn.execute(OFFER_SELECT + " WHERE o.id=?", (pid(3),)).fetchone())
        if method == "POST" and len(parts) == 3:
            cid = X.to_int(body.get("candidate_id"), "Candidate")
            must_see(conn, s, "candidate", cid)
            c = conn.execute("SELECT * FROM candidates WHERE id=?", (cid,)).fetchone()
            if c["stage"] in ("hired", "rejected"):
                raise X.ApiError(f"Cannot create an offer for a candidate who is {c['stage']}")
            if conn.execute("SELECT 1 FROM offers WHERE candidate_id=? AND status IN ('draft','pending_approval','approved','sent')", (cid,)).fetchone():
                raise X.ApiError("This candidate already has an open offer")
            f = offer_fields(conn, body)
            status = "draft" if body.get("draft") else "pending_approval"
            cols = ["candidate_id", "requirement_id", "status", "created_by"] + list(f)
            vals = [cid, c["requirement_id"], status, s["user_id"]] + list(f.values())
            cur = conn.execute(f"INSERT INTO offers ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", vals)
            if c["stage"] != "offer":
                set_stage(conn, s, cid, "offer", "Offer created")
            X.log_activity(conn, "created", "offer", cur.lastrowid, f"Offer created for {c['name']} ({status.replace('_', ' ')})", s["user_id"])
            conn.commit()
            return X.row_dict(conn.execute(OFFER_SELECT + " WHERE o.id=?", (cur.lastrowid,)).fetchone()), 201
        if method == "PATCH" and len(parts) == 4:
            oid = pid(3)
            must_see(conn, s, "offer", oid)
            o = conn.execute("SELECT * FROM offers WHERE id=?", (oid,)).fetchone()
            if o["status"] not in ("draft", "pending_approval", "rejected"):
                raise X.ApiError("Only draft, pending or rejected offers can be edited")
            f = offer_fields(conn, body, partial=True)
            if f:
                conn.execute(f"UPDATE offers SET {', '.join(k + '=?' for k in f)}, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                             list(f.values()) + [oid])
                if o["status"] == "rejected":
                    conn.execute("UPDATE offers SET status='pending_approval' WHERE id=?", (oid,))
                conn.commit()
            return X.row_dict(conn.execute(OFFER_SELECT + " WHERE o.id=?", (oid,)).fetchone())
        if method == "POST" and len(parts) == 5:
            return offer_action(conn, s, pid(3), parts[4], body)

    # ── employees & onboarding ──
    if parts[2:3] == ["employees"]:
        if method == "GET" and len(parts) == 3:
            sql = """SELECT e.*, (SELECT COUNT(*) FROM onboarding_tasks t WHERE t.employee_id=e.id) AS tasks_total,
                (SELECT COUNT(*) FROM onboarding_tasks t WHERE t.employee_id=e.id AND t.done=1) AS tasks_done,
                (SELECT client FROM placements p WHERE p.employee_id=e.id AND p.status='active' ORDER BY p.id DESC LIMIT 1) AS current_client,
                (SELECT id FROM users u WHERE u.employee_id=e.id LIMIT 1) AS user_id
                FROM employees e WHERE 1=1"""
            params = []
            if q1("status"):
                sql += " AND e.status=?"
                params.append(q1("status"))
            if q1("type"):
                sql += " AND e.employment_type=?"
                params.append(q1("type"))
            q = q1("q").strip().lower()
            if q:
                sql += " AND (LOWER(e.name) LIKE ? OR LOWER(e.designation) LIKE ? OR LOWER(e.department) LIKE ? OR LOWER(e.employee_code) LIKE ?)"
                params += [f"%{q}%"] * 4
            return X.rows_dict(conn.execute(sql + " ORDER BY e.status='exited', e.name", params).fetchall())
        if method == "GET" and len(parts) == 4:
            eid = pid(3)
            e = conn.execute("SELECT * FROM employees WHERE id=?", (eid,)).fetchone()
            if not e:
                raise X.ApiError("Employee not found", 404)
            out = X.row_dict(e)
            out["onboarding"] = X.rows_dict(conn.execute("SELECT * FROM onboarding_tasks WHERE employee_id=? ORDER BY done, sort, id", (eid,)).fetchall())
            out["leaves"] = X.rows_dict(conn.execute("SELECT * FROM leaves WHERE employee_id=? ORDER BY start_date DESC LIMIT 20", (eid,)).fetchall())
            out["leave_balance"] = leave_balance(conn, eid)
            out["placements"] = [placement_enrich(p) for p in conn.execute(PLACEMENT_SELECT + " WHERE p.employee_id=? ORDER BY p.id DESC", (eid,)).fetchall()]
            return out
        if method in ("POST", "PATCH") and len(parts) in (3, 4):
            spec = {"name": str, "email": str, "phone": str, "designation": str, "department": str, "location": str,
                    "manager_name": str, "compensation": str, "notes": str, "employee_code": str}
            f = {k: str(body[k]).strip()[:200] for k in spec if k in body and body[k] is not None}
            if "employment_type" in body:
                f["employment_type"] = X.check_enum(body["employment_type"], set(EMP_TYPES), "employment type")
            if "status" in body:
                f["status"] = X.check_enum(body["status"], set(EMP_STATUSES), "status")
            for k in ("join_date", "exit_date"):
                if k in body:
                    v = str(body[k] or "")
                    if v and not X.is_iso_date(v):
                        raise X.ApiError(f"{k.replace('_', ' ').title()} must be YYYY-MM-DD")
                    f[k] = v or None
            if method == "POST":
                if not f.get("name"):
                    raise X.ApiError("Employee name is required")
                f.setdefault("status", "onboarding")
                f.setdefault("employment_type", "Full-time")
                f.setdefault("join_date", date.today().isoformat())
                if not f.get("employee_code"):
                    f["employee_code"] = f"VND-{conn.execute('SELECT COUNT(*) FROM employees').fetchone()[0] + 1001}"
                cur = conn.execute(f"INSERT INTO employees ({','.join(f)}) VALUES ({','.join('?' * len(f))})", list(f.values()))
                eid = cur.lastrowid
                if body.get("create_onboarding", True) and f["status"] == "onboarding":
                    _create_onboarding(conn, eid, f["employment_type"], f["join_date"])
                X.log_activity(conn, "created", "employee", eid, f"Employee {f['name']} added", s["user_id"])
                conn.commit()
                return X.row_dict(conn.execute("SELECT * FROM employees WHERE id=?", (eid,)).fetchone()), 201
            eid = pid(3)
            if not conn.execute("SELECT 1 FROM employees WHERE id=?", (eid,)).fetchone():
                raise X.ApiError("Employee not found", 404)
            if "name" in f and not f["name"]:
                raise X.ApiError("Employee name cannot be empty")
            if f:
                conn.execute(f"UPDATE employees SET {', '.join(k + '=?' for k in f)}, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                             list(f.values()) + [eid])
                conn.commit()
            return X.row_dict(conn.execute("SELECT * FROM employees WHERE id=?", (eid,)).fetchone())
        if method == "DELETE" and len(parts) == 4:
            eid = pid(3)
            e = conn.execute("SELECT * FROM employees WHERE id=?", (eid,)).fetchone()
            if not e:
                raise X.ApiError("Employee not found", 404)
            for t in ("onboarding_tasks", "leaves"):
                conn.execute(f"DELETE FROM {t} WHERE employee_id=?", (eid,))
            conn.execute("DELETE FROM timesheets WHERE placement_id IN (SELECT id FROM placements WHERE employee_id=?)", (eid,))
            conn.execute("DELETE FROM placements WHERE employee_id=?", (eid,))
            conn.execute("UPDATE users SET employee_id=NULL WHERE employee_id=?", (eid,))
            conn.execute("DELETE FROM employees WHERE id=?", (eid,))
            X.log_activity(conn, "deleted", "employee", eid, f"Employee '{e['name']}' deleted", s["user_id"])
            conn.commit()
            return {"success": True}
        if method == "POST" and len(parts) == 5 and parts[4] == "onboarding":
            eid = pid(3)
            if not conn.execute("SELECT 1 FROM employees WHERE id=?", (eid,)).fetchone():
                raise X.ApiError("Employee not found", 404)
            title = str(body.get("title") or "").strip()
            if not title:
                raise X.ApiError("Task title is required")
            conn.execute("INSERT INTO onboarding_tasks (employee_id, title, category, due_date, sort) VALUES (?,?,?,?,99)",
                         (eid, title[:200], str(body.get("category") or "Other")[:40], X.to_date(body.get("due_date"), "Due date")))
            conn.execute("UPDATE employees SET status='onboarding' WHERE id=? AND status='active'", (eid,))
            conn.commit()
            return {"success": True}

    if parts[2:3] == ["onboarding"]:
        if method == "GET" and len(parts) == 3:
            rows = X.rows_dict(conn.execute("""SELECT e.id, e.name, e.designation, e.employment_type, e.join_date, e.status,
                (SELECT COUNT(*) FROM onboarding_tasks t WHERE t.employee_id=e.id) AS tasks_total,
                (SELECT COUNT(*) FROM onboarding_tasks t WHERE t.employee_id=e.id AND t.done=1) AS tasks_done,
                (SELECT COUNT(*) FROM onboarding_tasks t WHERE t.employee_id=e.id AND t.done=0 AND t.due_date < date('now')) AS overdue
                FROM employees e WHERE e.status='onboarding' ORDER BY e.join_date DESC""").fetchall())
            return rows
        if len(parts) == 4:
            tid = pid(3)
            t = conn.execute("SELECT * FROM onboarding_tasks WHERE id=?", (tid,)).fetchone()
            if not t:
                raise X.ApiError("Task not found", 404)
            if method == "DELETE":
                conn.execute("DELETE FROM onboarding_tasks WHERE id=?", (tid,))
                conn.commit()
                return {"success": True}
            if method == "PATCH":
                if "done" in body:
                    done = 1 if body["done"] else 0
                    conn.execute("UPDATE onboarding_tasks SET done=?, done_at=?, done_by=? WHERE id=?",
                                 (done, datetime.now().isoformat(timespec="seconds") if done else None, s["name"] if done else None, tid))
                if "title" in body and str(body["title"]).strip():
                    conn.execute("UPDATE onboarding_tasks SET title=? WHERE id=?", (str(body["title"]).strip()[:200], tid))
                if "due_date" in body:
                    conn.execute("UPDATE onboarding_tasks SET due_date=? WHERE id=?", (X.to_date(body["due_date"], "Due date"), tid))
                left = conn.execute("SELECT COUNT(*) FROM onboarding_tasks WHERE employee_id=? AND done=0", (t["employee_id"],)).fetchone()[0]
                completed = False
                if left == 0:
                    emp = conn.execute("SELECT * FROM employees WHERE id=?", (t["employee_id"],)).fetchone()
                    if emp and emp["status"] == "onboarding":
                        conn.execute("UPDATE employees SET status='active' WHERE id=?", (emp["id"],))
                        X.log_activity(conn, "completed", "employee", emp["id"], f"Onboarding completed for {emp['name']}", s["user_id"])
                        completed = True
                conn.commit()
                return {"success": True, "onboarding_completed": completed}

    # ── leave ──
    if parts[2:3] == ["leaves"]:
        my_emp = s.get("employee_id")
        if method == "GET" and len(parts) == 3:
            sql, params = LEAVE_SELECT + " WHERE 1=1", []
            if not rbac.has(s, "hr.read") or q1("mine") == "1":
                sql += " AND l.employee_id=?"
                params.append(my_emp or -1)
            if q1("status"):
                sql += " AND l.status=?"
                params.append(q1("status"))
            rows = X.rows_dict(conn.execute(sql + " ORDER BY l.status='pending' DESC, l.start_date DESC", params).fetchall())
            return {"leaves": rows, "my_balance": leave_balance(conn, my_emp) if my_emp else None,
                    "my_employee_id": my_emp, "can_approve": rbac.has(s, "leave.approve"),
                    "can_apply_for_others": rbac.has(s, "hr.write")}
        if method == "POST" and len(parts) == 3:
            target = body.get("employee_id")
            target = X.to_int(target, "Employee") if target not in (None, "") else my_emp
            if target != my_emp and not rbac.has(s, "hr.write"):
                raise X.ApiError("You can only apply for your own leave", 403)
            if target is None:
                raise X.ApiError("Your user account is not linked to an employee record. Ask HR to link it.")
            if target == my_emp and not rbac.has(s, "leave.apply") and not rbac.has(s, "hr.write"):
                raise X.ApiError("Your role cannot apply for leave", 403)
            if not conn.execute("SELECT 1 FROM employees WHERE id=?", (target,)).fetchone():
                raise X.ApiError("Employee not found", 404)
            lt = X.check_enum(body.get("leave_type"), set(LEAVE_TYPES), "leave type")
            sd, ed = str(body.get("start_date") or ""), str(body.get("end_date") or body.get("start_date") or "")
            if not (X.is_iso_date(sd) and X.is_iso_date(ed)):
                raise X.ApiError("Please choose valid start and end dates")
            if ed < sd:
                raise X.ApiError("End date cannot be before start date")
            days = working_days(sd, ed)
            if body.get("half_day") and sd == ed:
                days = 0.5
            if days <= 0:
                raise X.ApiError("The selected dates fall on a weekend")
            overlap = conn.execute("""SELECT 1 FROM leaves WHERE employee_id=? AND status IN ('pending','approved')
                                      AND NOT (end_date < ? OR start_date > ?)""", (target, sd, ed)).fetchone()
            if overlap:
                raise X.ApiError("These dates overlap with another leave request")
            bal = leave_balance(conn, target, int(sd[:4]))[lt]
            if bal["available"] is not None and days > bal["available"]:
                raise X.ApiError(f"Not enough {bal['label']} balance ({bal['available']:g} day(s) available)")
            status = "approved" if body.get("auto_approve") and rbac.has(s, "leave.approve") and target != my_emp else "pending"
            cur = conn.execute("""INSERT INTO leaves (employee_id, leave_type, start_date, end_date, days, reason, status, applied_by,
                                  decided_by, decided_by_name, decided_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                               (target, lt, sd, ed, days, str(body.get("reason") or "")[:500], status, s["user_id"],
                                s["user_id"] if status == "approved" else None, s["name"] if status == "approved" else None,
                                datetime.now().isoformat(timespec="seconds") if status == "approved" else None))
            emp = conn.execute("SELECT name FROM employees WHERE id=?", (target,)).fetchone()
            X.log_activity(conn, "created", "leave", cur.lastrowid, f"{LEAVE_TYPES[lt][0]} requested for {emp['name']} ({days:g} day(s))", s["user_id"])
            conn.commit()
            return X.row_dict(conn.execute(LEAVE_SELECT + " WHERE l.id=?", (cur.lastrowid,)).fetchone()), 201
        if method == "POST" and len(parts) == 5:
            lid = pid(3)
            l = conn.execute("SELECT * FROM leaves WHERE id=?", (lid,)).fetchone()
            if not l:
                raise X.ApiError("Leave request not found", 404)
            act = parts[4]
            if act == "cancel":
                if l["employee_id"] != my_emp and not rbac.has(s, "hr.write"):
                    raise X.ApiError("You can only cancel your own leave", 403)
                if l["status"] not in ("pending", "approved"):
                    raise X.ApiError("This leave request is already closed")
                conn.execute("UPDATE leaves SET status='cancelled' WHERE id=?", (lid,))
            else:
                if l["status"] != "pending":
                    raise X.ApiError("Only pending requests can be approved or rejected")
                if l["employee_id"] == my_emp and s["role"] != "admin":
                    raise X.ApiError("You cannot approve your own leave", 403)
                conn.execute("""UPDATE leaves SET status=?, decided_by=?, decided_by_name=?, decided_at=CURRENT_TIMESTAMP,
                                decision_note=? WHERE id=?""",
                             ("approved" if act == "approve" else "rejected", s["user_id"], s["name"], str(body.get("note") or "")[:500], lid))
            emp = conn.execute("SELECT name FROM employees WHERE id=?", (l["employee_id"],)).fetchone()
            X.log_activity(conn, "updated", "leave", lid, f"Leave for {emp['name'] if emp else 'employee'} {act}d" if act != "cancel" else f"Leave for {emp['name'] if emp else 'employee'} cancelled", s["user_id"])
            conn.commit()
            return X.row_dict(conn.execute(LEAVE_SELECT + " WHERE l.id=?", (lid,)).fetchone())

    # ── placements ──
    if parts[2:3] == ["placements"]:
        if method == "GET" and len(parts) == 3:
            sql, params = PLACEMENT_SELECT + " WHERE 1=1", []
            if q1("status"):
                sql += " AND p.status=?"
                params.append(q1("status"))
            rows = [placement_enrich(p) for p in conn.execute(sql + " ORDER BY p.status, p.end_date", params).fetchall()]
            act = [r for r in rows if r["status"] == "active"]
            summary = {"active": len(act), "ending_soon": sum(1 for r in act if r["ending_soon"]),
                       "avg_margin_pct": round(sum(r["margin_pct"] or 0 for r in act if r["margin_pct"] is not None) /
                                               max(1, sum(1 for r in act if r["margin_pct"] is not None)), 1)}
            return {"placements": rows, "summary": summary}
        if method == "GET" and len(parts) == 4:
            p = conn.execute(PLACEMENT_SELECT + " WHERE p.id=?", (pid(3),)).fetchone()
            if not p:
                raise X.ApiError("Placement not found", 404)
            return placement_enrich(p)
        if method in ("POST", "PATCH"):
            f = {}
            for k in ("client", "role", "notes"):
                if k in body:
                    f[k] = str(body[k] or "").strip()[:200]
            for k in ("bill_rate", "pay_rate"):
                if k in body:
                    f[k] = X.to_float(body[k], k.replace("_", " ").title(), 0) if body[k] not in (None, "") else None
            for k in ("start_date", "end_date"):
                if k in body:
                    v = str(body[k] or "")
                    if v and not X.is_iso_date(v):
                        raise X.ApiError(f"{k.replace('_', ' ').title()} must be YYYY-MM-DD")
                    f[k] = v or None
            if "rate_unit" in body:
                f["rate_unit"] = X.check_enum(body["rate_unit"], set(RATE_UNITS), "rate unit")
            if "currency" in body:
                f["currency"] = re.sub(r"[^A-Z]", "", str(body["currency"] or "USD").upper())[:5] or "USD"
            if "status" in body:
                f["status"] = X.check_enum(body["status"], set(PLACEMENT_STATUSES), "status")
            for k, table in (("employee_id", "employees"), ("vendor_id", "vendors"), ("requirement_id", "requirements")):
                if k in body:
                    v = body[k]
                    if v in (None, ""):
                        f[k] = None
                    else:
                        v = X.to_int(v, k)
                        if not conn.execute(f"SELECT 1 FROM {table} WHERE id=?", (v,)).fetchone():
                            raise X.ApiError(f"Selected {table[:-1]} does not exist")
                        f[k] = v
            if f.get("start_date") and f.get("end_date") and f["end_date"] < f["start_date"]:
                raise X.ApiError("End date cannot be before start date")
            if method == "POST" and len(parts) == 3:
                if not f.get("employee_id") or not f.get("client"):
                    raise X.ApiError("Employee and client are required")
                cur = conn.execute(f"INSERT INTO placements ({','.join(f)}) VALUES ({','.join('?' * len(f))})", list(f.values()))
                X.log_activity(conn, "created", "placement", cur.lastrowid, f"Placement at {f['client']} created", s["user_id"])
                conn.commit()
                return placement_enrich(conn.execute(PLACEMENT_SELECT + " WHERE p.id=?", (cur.lastrowid,)).fetchone()), 201
            if method == "PATCH" and len(parts) == 4:
                plid = pid(3)
                if not conn.execute("SELECT 1 FROM placements WHERE id=?", (plid,)).fetchone():
                    raise X.ApiError("Placement not found", 404)
                if f:
                    conn.execute(f"UPDATE placements SET {', '.join(k + '=?' for k in f)}, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                                 list(f.values()) + [plid])
                    conn.commit()
                return placement_enrich(conn.execute(PLACEMENT_SELECT + " WHERE p.id=?", (plid,)).fetchone())
        if method == "DELETE" and len(parts) == 4:
            plid = pid(3)
            if not conn.execute("SELECT 1 FROM placements WHERE id=?", (plid,)).fetchone():
                raise X.ApiError("Placement not found", 404)
            conn.execute("DELETE FROM timesheets WHERE placement_id=?", (plid,))
            conn.execute("DELETE FROM placements WHERE id=?", (plid,))
            conn.commit()
            return {"success": True}

    # ── timesheets ──
    if parts[2:3] == ["timesheets"]:
        if method == "GET" and len(parts) == 3:
            return timesheet_week(conn, qs)
        if method == "POST" and len(parts) == 3:
            plid = X.to_int(body.get("placement_id"), "Placement")
            if not conn.execute("SELECT 1 FROM placements WHERE id=?", (plid,)).fetchone():
                raise X.ApiError("Placement not found", 404)
            week = monday_of(body.get("week_start")).isoformat()
            hrs = body.get("hours") or []
            if not isinstance(hrs, list) or len(hrs) != 7:
                raise X.ApiError("Hours must be a list of 7 days")
            hours = [X.to_float(h if h not in (None, "") else 0, "Hours", 0, 24) for h in hrs]
            ex = conn.execute("SELECT * FROM timesheets WHERE placement_id=? AND week_start=?", (plid, week)).fetchone()
            if ex and ex["status"] in ("submitted", "approved"):
                raise X.ApiError(f"This timesheet is already {ex['status']}")
            status = "submitted" if body.get("submit") else "draft"
            if ex:
                conn.execute("""UPDATE timesheets SET hours=?, total=?, status=?, note=?, submitted_by=?, updated_at=CURRENT_TIMESTAMP
                                WHERE id=?""", (json.dumps(hours), sum(hours), status, str(body.get("note") or "")[:500],
                                                s["user_id"] if status == "submitted" else None, ex["id"]))
                tid = ex["id"]
            else:
                tid = conn.execute("""INSERT INTO timesheets (placement_id, week_start, hours, total, status, note, submitted_by)
                    VALUES (?,?,?,?,?,?,?)""", (plid, week, json.dumps(hours), sum(hours), status, str(body.get("note") or "")[:500],
                                                s["user_id"] if status == "submitted" else None)).lastrowid
            conn.commit()
            return {"success": True, "id": tid, "status": status}
        if method == "POST" and len(parts) == 5:
            tid = pid(3)
            t = conn.execute("SELECT * FROM timesheets WHERE id=?", (tid,)).fetchone()
            if not t:
                raise X.ApiError("Timesheet not found", 404)
            act = parts[4]
            if act == "submit":
                if t["status"] not in ("draft", "rejected"):
                    raise X.ApiError(f"This timesheet is already {t['status']}")
                conn.execute("UPDATE timesheets SET status='submitted', submitted_by=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (s["user_id"], tid))
            else:
                if t["status"] != "submitted":
                    raise X.ApiError("Only submitted timesheets can be approved or rejected")
                conn.execute("""UPDATE timesheets SET status=?, approved_by=?, approved_by_name=?, decided_at=CURRENT_TIMESTAMP,
                                note=COALESCE(?, note), updated_at=CURRENT_TIMESTAMP WHERE id=?""",
                             ("approved" if act == "approve" else "rejected", s["user_id"], s["name"], body.get("note"), tid))
            conn.commit()
            return {"success": True}

    # ── users (admin) ──
    if parts[2:3] == ["users"]:
        USER_SELECT = """SELECT u.id, u.name, u.email, u.role, u.title, u.vendor_id, u.employee_id, u.active, u.last_login, u.created_at,
            v.name AS vendor_name, e.name AS employee_name FROM users u LEFT JOIN vendors v ON v.id=u.vendor_id
            LEFT JOIN employees e ON e.id=u.employee_id"""
        if method == "GET":
            return X.rows_dict(conn.execute(USER_SELECT + " ORDER BY u.active DESC, u.role, u.name").fetchall())
        if method == "POST" and len(parts) == 5 and parts[4] == "reset-password":
            uid = pid(3)
            pw = str(body.get("password") or "")
            problem = security.password_problem(pw)
            if problem:
                raise X.ApiError(problem)
            if not conn.execute("SELECT 1 FROM users WHERE id=?", (uid,)).fetchone():
                raise X.ApiError("User not found", 404)
            conn.execute("UPDATE users SET password_hash=? WHERE id=?", (X.hash_password(pw), uid))
            conn.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
            conn.execute("DELETE FROM login_attempts WHERE email=(SELECT LOWER(email) FROM users WHERE id=?) AND success=0", (uid,))
            conn.commit()
            return {"success": True}
        if method == "POST" and len(parts) == 5 and parts[4] == "unlock":
            uid = pid(3)
            row = conn.execute("SELECT email FROM users WHERE id=?", (uid,)).fetchone()
            if not row:
                raise X.ApiError("User not found", 404)
            X.ops.unlock_account(conn, row["email"])
            X.ops.audit(conn, s, "unlocked", "users", uid, row["email"])
            conn.commit()
            return {"success": True}
        if method in ("POST", "PATCH"):
            f = {}
            if "name" in body:
                f["name"] = str(body["name"] or "").strip()[:100]
                if not f["name"]:
                    raise X.ApiError("Name is required")
            if "email" in body:
                em = str(body["email"] or "").strip().lower()
                if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", em):
                    raise X.ApiError("Please enter a valid email address")
                f["email"] = em
            if "role" in body:
                f["role"] = X.check_enum(body["role"], set(rbac.ROLES), "role")
            if "title" in body:
                f["title"] = str(body["title"] or "").strip()[:100]
            for k, table in (("vendor_id", "vendors"), ("employee_id", "employees")):
                if k in body:
                    v = body[k]
                    if v in (None, ""):
                        f[k] = None
                    else:
                        v = X.to_int(v, k)
                        if not conn.execute(f"SELECT 1 FROM {table} WHERE id=?", (v,)).fetchone():
                            raise X.ApiError(f"Selected {table[:-1]} does not exist")
                        f[k] = v
            if "active" in body:
                f["active"] = 1 if body["active"] else 0
            if method == "POST":
                for req in ("name", "email", "role"):
                    if not f.get(req):
                        raise X.ApiError(f"{req.title()} is required")
                pw = str(body.get("password") or "")
                problem = security.password_problem(pw)
                if problem:
                    raise X.ApiError(problem)
                if f["role"] == "vendor" and not f.get("vendor_id"):
                    raise X.ApiError("Choose the vendor company for a Vendor Partner user")
                if conn.execute("SELECT 1 FROM users WHERE LOWER(email)=?", (f["email"],)).fetchone():
                    raise X.ApiError("A user with this email already exists", 409)
                f["password_hash"] = X.hash_password(pw)
                f.setdefault("active", 1)
                cur = conn.execute(f"INSERT INTO users ({','.join(f)}) VALUES ({','.join('?' * len(f))})", list(f.values()))
                X.log_activity(conn, "created", "user", cur.lastrowid, f"User {f['name']} ({rbac.ROLES[f['role']]}) created", s["user_id"])
                conn.commit()
                return X.row_dict(conn.execute(USER_SELECT + " WHERE u.id=?", (cur.lastrowid,)).fetchone()), 201
            uid = pid(3)
            u = conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
            if not u:
                raise X.ApiError("User not found", 404)
            if uid == s["user_id"] and (f.get("active") == 0 or (f.get("role") and f["role"] != u["role"])):
                raise X.ApiError("You cannot deactivate your own account or change your own role", 400)
            new_role = f.get("role", u["role"])
            new_active = f.get("active", u["active"])
            if u["role"] == "admin" and (new_role != "admin" or not new_active):
                admins = conn.execute("SELECT COUNT(*) FROM users WHERE role='admin' AND active=1 AND id!=?", (uid,)).fetchone()[0]
                if admins == 0:
                    raise X.ApiError("There must be at least one active Admin")
            if new_role == "vendor" and not f.get("vendor_id", u["vendor_id"]):
                raise X.ApiError("Choose the vendor company for a Vendor Partner user")
            if "email" in f and conn.execute("SELECT 1 FROM users WHERE LOWER(email)=? AND id!=?", (f["email"], uid)).fetchone():
                raise X.ApiError("A user with this email already exists", 409)
            if f:
                conn.execute(f"UPDATE users SET {', '.join(k + '=?' for k in f)} WHERE id=?", list(f.values()) + [uid])
                if f.get("active") == 0 or ("role" in f and f["role"] != u["role"]):
                    conn.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
                conn.commit()
            return X.row_dict(conn.execute(USER_SELECT + " WHERE u.id=?", (uid,)).fetchone())

    return NOT_HANDLED
