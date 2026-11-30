#!/usr/bin/env python3
"""
Vendora AI — Backend API Server
Python 3 + SQLite | One dependency: cryptography (see requirements.txt)
Runs on port 8000
"""

import base64
import socket
import sqlite3
import json
import hashlib
import hmac
import mimetypes
mimetypes.add_type("application/javascript", ".js")  # Windows registries sometimes map .js to text/plain
import re
import secrets
import os
import sys
import time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, unquote
from datetime import datetime, timedelta, date

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("VENDORA_DB", os.path.join(BASE_DIR, "vendora.db"))
CLIENT_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "client"))
UPLOAD_DIR = os.environ.get("VENDORA_UPLOADS", os.path.join(BASE_DIR, "uploads"))
MAX_CV_BYTES = 10 * 1024 * 1024  # 10 MB per CV

if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)
import cv_extract   # noqa: E402  (offline CV text extraction)
import cv_analyzer  # noqa: E402  (offline CV parsing and scoring)
import cv_preview   # noqa: E402  (in-browser preview of Word / text CVs)
import config       # noqa: E402  (environment settings)
import security     # noqa: E402  (passwords, demo accounts, bootstrap admin)
from security import hash_password, verify_password, security_headers  # noqa: E402
import rbac         # noqa: E402  (roles and permissions)
import hrats        # noqa: E402  (ATS, HR, users)
import ops          # noqa: E402  (settings, notifications, email, audit, privacy)
import ats2         # noqa: E402  (requisitions, offer letters, invites, talent pool, reports)
import hr2          # noqa: E402  (holidays, self-service, documents, offboarding, invoices)
import sgc          # noqa: E402  (Singapore MOM employment compliance)
# Hosting platforms (Render, Railway, Heroku) assign the port through PORT; locally the default is 8000
PORT = int(os.environ.get("VENDORA_API_PORT") or os.environ.get("PORT") or "8000")
APP_VERSION = "1.7.0"
APP_BUILD = "2026-11-26 (Singapore MOM employment compliance: profiles, attendance, overtime, rest days, holidays, leave, records, payslips)"
SESSION_TTL = 86400 * 7  # 7 days

# Allowed values for enumerated fields
VENDOR_STATUSES = {"active", "inactive"}
REQ_STATUSES = {"open", "inprogress", "closed"}
PRIORITIES = {"high", "medium", "low"}
CAND_STATUSES = {"active", "review", "placed", "rejected"}
INT_STATUSES = {"scheduled", "pending", "completed"}


class ApiError(Exception):
    """Raised inside handlers to return a clean JSON error."""
    def __init__(self, msg, status=400):
        super().__init__(msg)
        self.msg = msg
        self.status = status


# ─── Sessions (persisted in SQLite so a server restart does not log users out) ─
def create_session(user):
    token = secrets.token_hex(32)
    conn = get_db()
    try:
        conn.execute("DELETE FROM sessions WHERE expires < ?", (time.time(),))
        conn.execute("INSERT INTO sessions (token, user_id, expires) VALUES (?,?,?)",
                     (token, user["id"], time.time() + SESSION_TTL))
        conn.commit()
    finally:
        conn.close()
    return token


def get_session(token):
    if not token:
        return None
    conn = get_db()
    try:
        row = conn.execute("""SELECT s.token, s.expires, u.id AS user_id, u.email, u.name, u.role, u.title,
                              u.vendor_id, u.employee_id, COALESCE(u.active, 1) AS active, v.name AS vendor_name,
                              COALESCE(u.must_change_password, 0) AS must_change_password
                              FROM sessions s JOIN users u ON u.id = s.user_id LEFT JOIN vendors v ON v.id = u.vendor_id
                              WHERE s.token=?""", (token,)).fetchone()
        if not row or not row["active"]:
            return None
        if row["expires"] < time.time():
            conn.execute("DELETE FROM sessions WHERE token=?", (token,))
            conn.commit()
            return None
        return dict(row)
    finally:
        conn.close()


def delete_session(token):
    conn = get_db()
    try:
        conn.execute("DELETE FROM sessions WHERE token=?", (token,))
        conn.commit()
    finally:
        conn.close()


# Password hashing and the account policy live in security.py


# ─── Input helpers ───────────────────────────────────────────────────────────
def to_int(value, field, minimum=None, maximum=None, allow_none=False):
    if value in (None, ""):
        if allow_none:
            return None
        raise ApiError(f"{field} is required")
    try:
        n = int(float(value))
    except (TypeError, ValueError):
        raise ApiError(f"{field} must be a number")
    if minimum is not None and n < minimum:
        raise ApiError(f"{field} must be at least {minimum}")
    if maximum is not None and n > maximum:
        raise ApiError(f"{field} must be at most {maximum}")
    return n


def to_float(value, field, minimum=None, maximum=None):
    try:
        n = float(value)
    except (TypeError, ValueError):
        raise ApiError(f"{field} must be a number")
    if minimum is not None and n < minimum:
        raise ApiError(f"{field} must be at least {minimum}")
    if maximum is not None and n > maximum:
        raise ApiError(f"{field} must be at most {maximum}")
    return round(n, 1)


def check_enum(value, allowed, field):
    if value not in allowed:
        raise ApiError(f"Invalid {field}: {value}")
    return value


def is_iso_date(value):
    """True for a real calendar date written as YYYY-MM-DD (rejects 2026-02-30 and 2026-13-01)."""
    s = str(value or "").strip()
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", s):
        return False
    try:
        date.fromisoformat(s)
        return True
    except ValueError:
        return False


def to_date(value, field, required=False):
    """Validate an optional (or required) YYYY-MM-DD date; returns the date text or None."""
    s = str(value or "").strip()
    if not s:
        if required:
            raise ApiError(f"{field} is required")
        return None
    if not is_iso_date(s):
        raise ApiError(f"{field} must be a valid date (YYYY-MM-DD)")
    return s


def clean_time(value):
    """Interview time: empty or 'TBD', or a real clock time such as '10:00 AM' or '14:30'."""
    s = str(value or "").strip()
    if not s or s.upper() == "TBD":
        return "TBD"
    m = re.match(r"^(\d{1,2})(?::(\d{2}))?\s*([AaPp][Mm])?$", s)
    if not m:
        raise ApiError("Interview time must look like 10:00 AM or 14:30")
    h, mi, ap = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "").upper()
    if mi > 59 or (ap and not 1 <= h <= 12) or (not ap and h > 23):
        raise ApiError("Interview time must look like 10:00 AM or 14:30")
    return s


def clean_list(value):
    if isinstance(value, str):
        value = value.split(",")
    if not isinstance(value, list):
        return []
    return [str(v).strip() for v in value if str(v).strip()]


def parse_id(segment):
    try:
        return int(segment)
    except (TypeError, ValueError):
        raise ApiError("Not found", 404)


def ref_exists(conn, table, rid):
    if rid is None:
        return None
    rid = to_int(rid, f"{table[:-1]} id")
    if not conn.execute(f"SELECT 1 FROM {table} WHERE id=?", (rid,)).fetchone():
        raise ApiError(f"Selected {table[:-1]} does not exist")
    return rid

# ─── Database Setup ──────────────────────────────────────────────────────────
def get_db():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn

def init_db():
    conn = get_db()
    c = conn.cursor()

    c.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT DEFAULT 'admin',
        avatar TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS vendors (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        contact TEXT,
        email TEXT,
        phone TEXT,
        size TEXT,
        location TEXT,
        stack TEXT DEFAULT '[]',
        experience INTEGER DEFAULT 0,
        rating REAL DEFAULT 4.0,
        status TEXT DEFAULT 'active',
        usp TEXT,
        notes TEXT,
        placements INTEGER DEFAULT 0,
        joined_date TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS requirements (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        client TEXT NOT NULL,
        vendor_id INTEGER REFERENCES vendors(id),
        budget TEXT,
        location TEXT,
        stack TEXT DEFAULT '[]',
        status TEXT DEFAULT 'open',
        priority TEXT DEFAULT 'medium',
        deadline TEXT,
        submissions INTEGER DEFAULT 0,
        description TEXT,
        posted_date TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS candidates (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT,
        phone TEXT,
        role TEXT,
        vendor_id INTEGER REFERENCES vendors(id),
        requirement_id INTEGER REFERENCES requirements(id),
        experience TEXT,
        skills TEXT DEFAULT '[]',
        score INTEGER DEFAULT 75,
        status TEXT DEFAULT 'active',
        location TEXT,
        salary TEXT,
        notes TEXT,
        submitted_date TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS interviews (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        candidate_id INTEGER REFERENCES candidates(id),
        requirement_id INTEGER REFERENCES requirements(id),
        vendor_id INTEGER REFERENCES vendors(id),
        interview_type TEXT DEFAULT 'Technical',
        status TEXT DEFAULT 'scheduled',
        interview_date TEXT,
        interview_time TEXT,
        duration INTEGER DEFAULT 60,
        mode TEXT DEFAULT 'Video Call',
        interviewer TEXT,
        client TEXT,
        notes TEXT,
        feedback TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS activity_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        action TEXT NOT NULL,
        entity TEXT,
        entity_id INTEGER,
        description TEXT,
        user_id INTEGER,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS sessions (
        token TEXT PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        expires REAL NOT NULL
    );
    """)

    # Seed dates are relative to today so the demo always has upcoming work
    today = date.today()
    def d(days):
        return (today + timedelta(days=days)).isoformat()
    def pd(days):
        return (today + timedelta(days=days)).strftime("%b %d, %Y")

    # First-start accounts. The demo admin exists only when VENDORA_DEMO is on; its forced password change
    # is applied by security.apply_account_policy at the end of init_db.
    if config.DEMO:
        c.execute("INSERT OR IGNORE INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
                  ("Admin User", "admin@vendora.ai", hash_password("admin123"), "admin"))
    # Bootstrap administrator from VENDORA_ADMIN_EMAIL / VENDORA_ADMIN_PASSWORD, only while no administrator exists.
    if (config.ADMIN_EMAIL and not security.password_problem(config.ADMIN_PASSWORD)
            and not c.execute("SELECT 1 FROM users WHERE role='admin'").fetchone()):
        c.execute("INSERT OR IGNORE INTO users (name, email, password_hash, role) VALUES ('Administrator', ?, ?, 'admin')",
                  (config.ADMIN_EMAIL, hash_password(config.ADMIN_PASSWORD)))

    # Seed vendors
    c.execute("SELECT COUNT(*) FROM vendors")
    if config.DEMO and c.fetchone()[0] == 0:  # demo data only
        vendors = [
            ("Nexus Tech Solutions", "Arjun Mehta", "arjun@nexustech.io", "+1 415-920-3340", "51-200", "San Francisco, CA",
             '["React","Node.js","AWS","TypeScript"]', 8, 4.8, "active",
             "Deep expertise in scalable cloud-native applications.", "Preferred fintech partner. Fast turnaround.", 12, "Jan 2024"),
            ("Brightwave Labs", "Sana Qureshi", "sana@brightwave.io", "+1 512-774-9921", "11-50", "Austin, TX",
             '["Python","Django","GCP","TensorFlow"]', 5, 4.5, "active",
             "AI/ML integration specialists.", "Great for ML pipelines. Slightly expensive.", 7, "Mar 2024"),
            ("Cloudforge Inc.", "Marcus Lin", "marcus@cloudforge.dev", "+1 206-881-5500", "201-500", "Seattle, WA",
             '["Java","Spring Boot","Kubernetes","AWS"]', 12, 4.2, "active",
             "Enterprise-grade backend systems.", "Solid for enterprise. Long onboarding.", 19, "Feb 2023"),
            ("Pixelcraft Studios", "Priya Nair", "priya@pixelcraft.co", "+44 20-7946-0123", "1-10", "London, UK",
             '["Vue.js","Nuxt","Firebase"]', 4, 3.9, "inactive",
             "Award-winning UI/UX.", "Small team. Capacity issues in Q4.", 3, "Jun 2024"),
            ("DataPulse Analytics", "Kevin O'Brien", "kevin@datapulse.ai", "+1 617-330-7754", "51-200", "Boston, MA",
             '["Python","Spark","Snowflake","Tableau"]', 7, 4.6, "active",
             "Real-time analytics and BI solutions.", "Best-in-class data warehousing.", 10, "Nov 2023"),
            ("StealthOps", "Yuki Tanaka", "yuki@stealthops.io", "+81 3-6709-2200", "11-50", "Tokyo, Japan",
             '["Go","Rust","Docker","Terraform","Kafka"]', 6, 4.4, "active",
             "Low-latency systems and DevOps.", "Top quality. Timezone overlap challenging.", 8, "Apr 2024"),
            ("Luminary Digital", "Fatima Hassan", "fatima@luminary.com", "+971 4-385-9001", "201-500", "Dubai, UAE",
             '["React","GraphQL","PostgreSQL","Azure"]', 9, 4.1, "inactive",
             "Full-stack product teams.", "On hold — compliance review.", 14, "Aug 2023"),
            ("Greenleaf Software", "Thomas Walker", "thomas@greenleaf.dev", "+1 303-598-4412", "1-10", "Denver, CO",
             '["Ruby on Rails","Heroku","React"]', 3, 3.7, "active",
             "Rapid MVP development.", "Affordable and fast. Not for large scale.", 4, "Sep 2024"),
            ("CoreMatrix Systems", "Elena Vasquez", "elena@corematrix.io", "+34 91-543-2200", "51-200", "Madrid, Spain",
             '["Angular",".NET","SQL Server","Azure","Redis"]', 11, 4.3, "active",
             "Enterprise CRM and ERP integration.", "Strong Microsoft stack. Good for EU.", 22, "Jan 2023"),
            ("Orbit Mobile", "Rahul Sharma", "rahul@orbitmobile.in", "+91 98201-55321", "11-50", "Bangalore, India",
             '["React Native","Flutter","Node.js","FastAPI"]', 6, 4.7, "active",
             "Cross-platform mobile apps.", "Best cost-quality ratio for mobile.", 9, "Feb 2024"),
        ]
        c.executemany("""INSERT INTO vendors
            (name,contact,email,phone,size,location,stack,experience,rating,status,usp,notes,placements,joined_date)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", vendors)

        # Seed requirements
        reqs = [
            ("Senior React Developer", "TechCorp Inc.", 1, "$120-140/hr", "Remote",
             '["React","TypeScript","AWS"]', "open", "high", d(26), 4,
             "We need an experienced React developer to lead frontend architecture for a fintech application.", pd(-21)),
            ("Python ML Engineer", "DataDriven Co.", 2, "$130-160/hr", "Boston, MA",
             '["Python","TensorFlow","GCP"]', "inprogress", "high", d(10), 6,
             "Build and deploy machine learning models for real-time recommendation engine.", pd(-29)),
            ("DevOps Lead", "CloudFirst", 6, "$110-130/hr", "Remote",
             '["Kubernetes","Docker","Terraform","Go"]', "open", "medium", d(40), 2,
             "Architect and maintain CI/CD pipelines for a microservices platform.", pd(-16)),
            ("Full Stack .NET Developer", "EnterpriseMax", 9, "$90-110/hr", "Madrid, Spain",
             '["Angular",".NET","SQL Server"]', "closed", "low", d(-5), 8,
             "Develop and maintain enterprise CRM integrations.", pd(-60)),
            ("Mobile App Developer", "StartupXYZ", 10, "$80-100/hr", "Remote",
             '["React Native","Flutter"]', "inprogress", "medium", d(35), 3,
             "Build cross-platform mobile app for e-commerce startup.", pd(-13)),
            ("Data Engineer", "InsightCo", 5, "$115-135/hr", "Remote",
             '["Spark","Snowflake","Python"]', "open", "high", d(21), 1,
             "Design and build scalable data pipelines for real-time analytics.", pd(-10)),
        ]
        c.executemany("""INSERT INTO requirements
            (title,client,vendor_id,budget,location,stack,status,priority,deadline,submissions,description,posted_date)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""", reqs)

        # Seed candidates
        cands = [
            ("Aarav Singh", "aarav@email.com", "+1 415-111-2222", "Senior React Developer", 1, 1,
             "7 yrs", '["React","TypeScript","GraphQL","Redux"]', 92, "review", "San Francisco, CA", "$130/hr",
             "Strong portfolio. Led 3 enterprise React projects.", pd(-8)),
            ("Priya Krishnan", "priya.k@email.com", "+1 415-333-4444", "Senior React Developer", 1, 1,
             "9 yrs", '["React","Next.js","AWS","TypeScript"]', 88, "active", "Remote", "$125/hr",
             "Excellent communication. Open source contributor.", pd(-9)),
            ("Liam Chen", "liam@email.com", "+1 617-555-6666", "Python ML Engineer", 2, 2,
             "5 yrs", '["Python","TensorFlow","GCP","Pandas"]', 85, "active", "Boston, MA", "$140/hr",
             "Published 2 ML papers. Strong fundamentals.", pd(-10)),
            ("Sophie Müller", "sophie@email.com", "+49 555-7777", "Python ML Engineer", 2, 2,
             "6 yrs", '["Python","PyTorch","Kubernetes","Docker"]', 79, "review", "Berlin, Germany", "$135/hr",
             "Strong MLOps experience. Will need visa sponsorship.", pd(-11)),
            ("Rahul Dev", "rahul.d@email.com", "+81 3-9999-0000", "DevOps Lead", 6, 3,
             "8 yrs", '["Kubernetes","Terraform","Go","Docker","Kafka"]', 94, "placed", "Remote", "$120/hr",
             "Perfect fit. Successfully placed!", pd(-19)),
            ("Isabella Torres", "isabella@email.com", "+1 303-888-9999", "Mobile App Developer", 10, 5,
             "4 yrs", '["React Native","Flutter","Node.js","Firebase"]', 81, "active", "Denver, CO", "$90/hr",
             "Shipped 5 mobile apps on App Store.", pd(-7)),
            ("Noah Kim", "noah@email.com", "+1 617-222-3333", "Data Engineer", 5, 6,
             "6 yrs", '["Spark","Snowflake","Python","Airflow","dbt"]', 90, "review", "Boston, MA", "$125/hr",
             "Deep Spark expertise. Great communication.", pd(-6)),
            ("Aisha Patel", "aisha@email.com", "+1 212-444-5555", "Senior React Developer", 1, 1,
             "10 yrs", '["React","Vue.js","TypeScript","Node.js"]', 76, "rejected", "New York, NY", "$150/hr",
             "Strong but over budget. Rejected by client.", pd(-12)),
        ]
        c.executemany("""INSERT INTO candidates
            (name,email,phone,role,vendor_id,requirement_id,experience,skills,score,status,location,salary,notes,submitted_date)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", cands)

        # Seed interviews
        interviews = [
            (1, 1, 1, "Technical", "scheduled", d(2), "10:00 AM", 60, "Video Call",
             "Mike Johnson", "TechCorp Inc.", "Round 1 — Frontend architecture deep dive.", None),
            (2, 1, 1, "HR", "completed", d(-2), "2:00 PM", 45, "Video Call",
             "Sarah Lee", "TechCorp Inc.", "Great rapport. Strong culture fit.",
             "Excellent candidate. Strongly recommend."),
            (3, 2, 2, "Technical", "scheduled", d(4), "11:00 AM", 90, "In-Person",
             "Dr. Raj Patel", "DataDriven Co.", "ML system design round.", None),
            (5, 3, 6, "Final", "completed", d(-9), "3:00 PM", 60, "Video Call",
             "CTO David Park", "CloudFirst", "Final round. Placement confirmed.",
             "Exceptional. Offered position immediately."),
            (6, 5, 10, "Technical", "pending", d(7), "9:00 AM", 60, "Video Call",
             "Alex Rivera", "StartupXYZ", "Portfolio review + live coding.", None),
            (7, 6, 5, "Technical", "scheduled", d(5), "1:00 PM", 75, "Video Call",
             "Emily Zhang", "InsightCo", "Data pipeline architecture discussion.", None),
        ]
        c.executemany("""INSERT INTO interviews
            (candidate_id,requirement_id,vendor_id,interview_type,status,interview_date,interview_time,
             duration,mode,interviewer,client,notes,feedback)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""", interviews)

        # Seed activity log
        logs = [
            ("placed", "candidate", 5, "Rahul Dev placed as DevOps Lead at CloudFirst", 1),
            ("created", "requirement", 6, "New requirement: Data Engineer posted", 1),
            ("submitted", "candidate", 7, "Noah Kim submitted for Data Engineer review", 1),
            ("updated", "vendor", 10, "Orbit Mobile rating updated to 4.7", 1),
            ("completed", "interview", 2, "Interview with Priya Krishnan completed — HR Round", 1),
            ("submitted", "candidate", 6, "Isabella Torres submitted by Orbit Mobile", 1),
            ("created", "vendor", 10, "Orbit Mobile added to vendor network", 1),
        ]
        c.executemany("""INSERT INTO activity_log (action, entity, entity_id, description, user_id)
                         VALUES (?,?,?,?,?)""", logs)

    # ── Migrations for CV upload / AI assessment (safe to run repeatedly) ──
    existing_cols = {r[1] for r in c.execute("PRAGMA table_info(candidates)").fetchall()}
    for col, ddl in (("cv_filename", "TEXT"), ("cv_file", "TEXT"), ("cv_text", "TEXT"),
                     ("ai_assessment", "TEXT"), ("quality_score", "INTEGER"), ("fit_score", "INTEGER")):
        if col not in existing_cols:
            c.execute(f"ALTER TABLE candidates ADD COLUMN {col} {ddl}")

    hrats.migrate_and_seed(conn)  # roles, ATS and HR tables + demo users
    ops.migrate(conn)
    ats2.migrate(conn)
    hr2.migrate(conn)
    sgc.migrate(conn)
    security.apply_account_policy(conn)

    conn.commit()
    conn.close()
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    print(f"✅ Database initialized at {DB_PATH}")

# ─── Helper: row to dict ─────────────────────────────────────────────────────
def row_dict(row):
    if row is None:
        return None
    d = dict(row)
    # Internal-only columns never leave the server
    d.pop("cv_text", None)
    d.pop("cv_file", None)
    if isinstance(d.get("ai_assessment"), str):
        try:
            d["ai_assessment"] = json.loads(d["ai_assessment"])
        except (ValueError, TypeError):
            d["ai_assessment"] = None
    # Parse JSON fields
    for field in ["stack", "skills"]:
        if field in d and isinstance(d[field], str):
            try:
                d[field] = json.loads(d[field])
            except (ValueError, TypeError):
                d[field] = []
    return d

def rows_dict(rows):
    return [row_dict(r) for r in rows]

def log_activity(conn, action, entity, entity_id, description, user_id=1):
    conn.execute("""INSERT INTO activity_log (action,entity,entity_id,description,user_id)
                    VALUES (?,?,?,?,?)""", (action, entity, entity_id, description, user_id))

# ─── Dashboard trend data (design round 3) ───────────────────────────────────
def _as_date(value):
    try:
        return date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


def dashboard_extras(conn, weeks_back=7, weeks_ahead=2):
    """Read-only figures for the dashboard charts. Organisation-wide, so only the unscoped stats branch uses it.

    weekly: candidates added, interviews (held and scheduled) and hires per week, from weeks_back weeks
            before the current week to weeks_ahead weeks after it.
    month:  counts for this calendar month and the previous one, for the KPI tile trend lines.
    requirements: open and in-progress requirements (nearest deadline first) with submitted,
            progressed (shortlisted or later) and hired counts, and the furthest stage reached.
    """
    today = date.today()
    start = today - timedelta(days=today.weekday()) - timedelta(weeks=weeks_back)
    n = weeks_back + weeks_ahead + 1
    end = start + timedelta(weeks=n)
    rng = (start.isoformat(), end.isoformat())

    def weekly(sql):
        out = [0] * n
        for (d,) in conn.execute(sql, rng).fetchall():
            dd = _as_date(d)
            if dd:
                i = (dd - start).days // 7
                if 0 <= i < n:
                    out[i] += 1
        return out

    trend = {
        "weeks": [(start + timedelta(weeks=i)).isoformat() for i in range(n)],
        "current": weeks_back,
        "candidates": weekly("SELECT created_at FROM candidates WHERE date(created_at) >= ? AND date(created_at) < ?"),
        "interviews": weekly("SELECT interview_date FROM interviews WHERE interview_date >= ? AND interview_date < ?"),
        "hires": weekly("SELECT created_at FROM stage_history WHERE to_stage='hired' AND date(created_at) >= ? AND date(created_at) < ?"),
    }

    this_month = today.replace(day=1)
    last_month = (this_month - timedelta(days=1)).replace(day=1)
    next_month = (this_month + timedelta(days=32)).replace(day=1)

    def month_pair(sql):
        cur = conn.execute(sql, (this_month.isoformat(), next_month.isoformat())).fetchone()[0]
        prev = conn.execute(sql, (last_month.isoformat(), this_month.isoformat())).fetchone()[0]
        return [cur, prev]

    month = {
        "vendors": month_pair("SELECT COUNT(*) FROM vendors WHERE date(created_at) >= ? AND date(created_at) < ?"),
        "requirements": month_pair("SELECT COUNT(*) FROM requirements WHERE date(created_at) >= ? AND date(created_at) < ?"),
        "candidates": month_pair("SELECT COUNT(*) FROM candidates WHERE date(created_at) >= ? AND date(created_at) < ?"),
        "interviews": month_pair("SELECT COUNT(*) FROM interviews WHERE interview_date >= ? AND interview_date < ?"),
    }

    reqs = rows_dict(conn.execute("""SELECT r.id, r.title, r.client, r.status, r.priority, r.deadline,
            COALESCE(r.headcount, 1) AS headcount,
            (SELECT COUNT(*) FROM candidates c WHERE c.requirement_id=r.id) AS submitted,
            (SELECT COUNT(*) FROM candidates c WHERE c.requirement_id=r.id
                AND c.stage IN ('shortlisted','interview','offer','hired')) AS progressed,
            (SELECT COUNT(*) FROM candidates c WHERE c.requirement_id=r.id AND c.stage='hired') AS hired
        FROM requirements r WHERE r.status != 'closed'
        ORDER BY (r.deadline IS NULL OR r.deadline = ''), r.deadline, r.id LIMIT 6""").fetchall())
    order = {s: i for i, s in enumerate(hrats.STAGES)}
    for r in reqs:
        stages = [row[0] for row in conn.execute(
            "SELECT stage FROM candidates WHERE requirement_id=? AND stage IS NOT NULL AND stage != 'rejected'", (r["id"],)).fetchall()]
        stages = [s for s in stages if s in order]
        r["furthest_stage"] = max(stages, key=lambda s: order[s]) if stages else None
    return {"trend": trend, "month": month, "requirements": reqs}


# ─── Domain helpers ──────────────────────────────────────────────────────────
def adjust_placements(conn, vendor_id, delta):
    """Keep vendors.placements in step with candidates marked as placed."""
    if vendor_id:
        conn.execute("UPDATE vendors SET placements = MAX(COALESCE(placements,0) + ?, 0) WHERE id=?",
                     (delta, vendor_id))


def bump_submissions(conn, requirement_id, delta=1):
    if requirement_id:
        conn.execute("UPDATE requirements SET submissions = MAX(COALESCE(submissions,0) + ?, 0) WHERE id=?",
                     (delta, requirement_id))


def apply_candidate_change(conn, old, new_status=None, new_vendor=None, new_req=None):
    """Sync vendor placements and requirement submissions when a candidate changes.

    `old` is the candidate row before the update. Arguments left as None keep the old value.
    """
    old_status, old_vendor, old_req = old["status"], old["vendor_id"], old["requirement_id"]
    status = old_status if new_status is None else new_status
    vendor = old_vendor if new_vendor is None else new_vendor
    if old_status == "placed":
        adjust_placements(conn, old_vendor, -1)
    if status == "placed":
        adjust_placements(conn, vendor, +1)
    if new_req is not None and new_req != old_req:
        bump_submissions(conn, new_req, +1)


class FileResponse:
    def __init__(self, data, ctype, filename):
        self.data, self.ctype, self.filename = data, ctype, filename


# ─── CV upload & AI assessment ───────────────────────────────────────────────
CAND_JOIN_SELECT = """SELECT c.*, v.name as vendor_name, r.title as req_title
    FROM candidates c LEFT JOIN vendors v ON c.vendor_id=v.id
    LEFT JOIN requirements r ON c.requirement_id=r.id WHERE c.id=?"""


def _requirement_dict(conn, rid):
    if not rid:
        return None
    r = conn.execute("SELECT * FROM requirements WHERE id=?", (rid,)).fetchone()
    return row_dict(r) if r else None


def _assessment_record(a, auto_matched=False, best_alt=None):
    """The subset of an assessment stored on the candidate (and shown in the UI)."""
    p = a["profile"]
    return {
        "version": 1,
        "analyzed_at": datetime.now().isoformat(timespec="seconds"),
        "overall_score": a["overall_score"], "quality_score": a["quality_score"], "fit_score": a["fit_score"],
        "verdict": a["verdict"], "action": a["action"], "summary": a["summary"],
        "strengths": a["strengths"], "gaps": a["gaps"],
        "quality_breakdown": a["quality_breakdown"], "fit_breakdown": a["fit_breakdown"],
        "fit_detail": a["fit_detail"], "requirement_id": a["requirement_id"],
        "requirement_title": a["requirement_title"], "auto_matched": auto_matched,
        "best_alternative": best_alt,
        "profile": {k: p.get(k) for k in ("title", "experience_years", "experience_basis", "education",
                                          "certifications", "linkedin", "github", "sections", "word_count")},
        "achievements": p.get("achievements", [])[:5],
    }


def _fmt_years(y):
    if not y:
        return ""
    if y < 1:
        return "<1 yr"
    v = round(y)
    return f"{v} yr" + ("" if v == 1 else "s")


def save_cv_file(cid, filename, data, old_file=None):
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    ext = os.path.splitext(filename)[1].lower()
    if ext not in cv_extract.SUPPORTED_EXTENSIONS:
        ext = ".bin"
    stored = f"cand_{cid}_{secrets.token_hex(4)}{ext}"
    with open(os.path.join(UPLOAD_DIR, stored), "wb") as fh:
        fh.write(data)
    if old_file:
        remove_cv_file(old_file)
    return stored


def remove_cv_file(stored):
    if not stored:
        return
    path = os.path.abspath(os.path.join(UPLOAD_DIR, os.path.basename(stored)))
    try:
        if os.path.isfile(path):
            os.remove(path)
    except OSError:
        pass


def process_cv_upload(conn, body, uid, vendor_lock=None, req_scope_ids=None, overrides=None, source=None,
                      stage=None, session=None):
    """Read a CV, create or update the candidate and score it.

    vendor_lock / req_scope_ids restrict vendor users to their own company and requirements;
    overrides lets the careers page supply the applicant's own name, email and phone.
    """
    filename = os.path.basename(str(body.get("filename") or "cv").strip())[-150:] or "cv"
    content = body.get("content") or ""
    if not isinstance(content, str) or not content:
        raise ApiError("No file content received")
    if content.startswith("data:"):
        content = content.split(",", 1)[-1]
    try:
        data = base64.b64decode(content)
    except (ValueError, TypeError):
        raise ApiError("The file could not be read. Please try again.")
    if not data:
        raise ApiError("The file is empty")
    if len(data) > MAX_CV_BYTES:
        raise ApiError("File is too large. The maximum CV size is 10 MB.", 413)
    if not filename.lower().endswith(cv_extract.SUPPORTED_EXTENSIONS + (".doc",)):
        raise ApiError("Unsupported file type. Please upload a PDF, DOCX or TXT file.")
    try:
        text, hints = cv_extract.extract_text_and_hints(filename, data)
    except cv_extract.ExtractionError as e:
        raise ApiError(str(e), 422)

    # Which requirement to score against: "auto" (best open match), a specific id, or none
    mode = body.get("requirement_id")
    req, auto_matched, best_alt = None, False, None
    if mode is None or mode == "auto":
        open_reqs = rows_dict(conn.execute(
            "SELECT * FROM requirements WHERE status IN ('open','inprogress') ORDER BY id").fetchall())
        if req_scope_ids is not None:
            open_reqs = [r for r in open_reqs if r["id"] in req_scope_ids]
        best, best_fit = cv_analyzer.best_requirement(text, filename, open_reqs)
        if best is not None and best_fit >= 50:
            req, auto_matched = best, True
        elif best is not None:
            best_alt = {"id": best["id"], "title": best["title"], "fit_score": best_fit}
    elif mode not in ("", None, "none"):
        req = _requirement_dict(conn, to_int(mode, "Requirement"))
        if not req or (req_scope_ids is not None and req["id"] not in req_scope_ids):
            raise ApiError("Selected requirement does not exist")

    a = cv_analyzer.assess(text, filename, req, hints)
    p = a["profile"]
    record = _assessment_record(a, auto_matched, best_alt)
    record["name_detected"] = bool(p["name"])

    vendor_id = ref_exists(conn, "vendors", body.get("vendor_id") or None)
    if vendor_id is None and req and req.get("vendor_id") and source != "careers":
        vendor_id = req["vendor_id"]
    if vendor_lock is not None:
        vendor_id = vendor_lock
    req_id = req["id"] if req else None
    for k in ("name", "email", "phone"):  # details typed by an applicant win over what was parsed
        if overrides and overrides.get(k):
            p[k] = overrides[k]
    if overrides and overrides.get("name"):
        record["name_detected"] = True
        record["gaps"] = [g for g in record["gaps"] if not g.startswith("Candidate name could not")]

    name = p["name"] or f"Unnamed ({os.path.splitext(filename)[0][:40]})"
    existing = None
    if p["email"]:
        existing = conn.execute("SELECT * FROM candidates WHERE LOWER(email)=?", (p["email"].lower(),)).fetchone()
    elif p["name"]:
        # Profile-style CVs often have no email: treat the same name with the same title or file as the same person
        existing = conn.execute(
            """SELECT * FROM candidates WHERE LOWER(name)=? AND (COALESCE(email,'')='')
               AND (LOWER(COALESCE(role,''))=? OR cv_filename=?) ORDER BY id DESC LIMIT 1""",
            (p["name"].lower(), (p["title"] or "").lower(), filename)).fetchone()

    fields = {
        "name": name, "email": p["email"], "phone": p["phone"],
        "role": p["title"] or (req["title"] if req else ""),
        "experience": _fmt_years(p["experience_years"]),
        "skills": json.dumps(p["skills"][:25]), "score": a["overall_score"],
        "location": p["location"], "salary": p["salary"], "notes": a["summary"],
        "cv_filename": filename, "cv_text": text[:200_000], "ai_assessment": json.dumps(record),
        "quality_score": a["quality_score"], "fit_score": a["fit_score"],
    }

    if existing and vendor_lock is not None and existing["vendor_id"] != vendor_lock:
        raise ApiError("This candidate has already been submitted to us and cannot be submitted again.", 409)
    if existing:
        cid = existing["id"]
        try:
            prev_summary = (json.loads(existing["ai_assessment"] or "{}") or {}).get("summary")
        except ValueError:
            prev_summary = None
        if existing["notes"] and existing["notes"] != prev_summary:
            fields.pop("notes", None)  # never overwrite notes the team wrote
        # keep values the team already had if the CV did not provide them
        for keep in ("phone", "location", "salary", "role", "experience"):
            if not fields[keep] and existing[keep]:
                fields[keep] = existing[keep]
        new_vendor = vendor_id if vendor_id is not None else existing["vendor_id"]
        new_req = req_id if req_id is not None else existing["requirement_id"]
        fields["vendor_id"], fields["requirement_id"] = new_vendor, new_req
        sets = ", ".join(f"{k}=?" for k in fields) + ", updated_at=CURRENT_TIMESTAMP"
        conn.execute(f"UPDATE candidates SET {sets} WHERE id=?", list(fields.values()) + [cid])
        apply_candidate_change(conn, existing, existing["status"], new_vendor or 0,
                               new_req if new_req != existing["requirement_id"] else None)
        stored = save_cv_file(cid, filename, data, existing["cv_file"])
        created = False
    else:
        first_stage = stage or "sourced"
        fields.update(vendor_id=vendor_id, requirement_id=req_id, status="active",
                      submitted_date=datetime.now().strftime("%b %d, %Y"), stage=first_stage,
                      source=source or "cv_upload")
        cols = ", ".join(fields)
        cur = conn.execute(f"INSERT INTO candidates ({cols}, stage_changed_at) VALUES ({','.join('?' * len(fields))}, CURRENT_TIMESTAMP)",
                           list(fields.values()))
        cid = cur.lastrowid
        via = {"careers": "Applied on careers page", "vendor": "Submitted by vendor"}.get(source, "CV uploaded")
        conn.execute("INSERT INTO stage_history (candidate_id, from_stage, to_stage, note, user_id, user_name) VALUES (?,?,?,?,?,?)",
                     (cid, None, first_stage, via, uid, (session or {}).get("name") or "System"))
        bump_submissions(conn, req_id, +1)
        stored = save_cv_file(cid, filename, data)
        created = True
    conn.execute("UPDATE candidates SET cv_file=? WHERE id=?", (stored, cid))
    if overrides and overrides.get("cover_note"):
        conn.execute("INSERT INTO candidate_notes (candidate_id, body, user_name) VALUES (?,?,?)",
                     (cid, "Cover note from applicant: " + overrides["cover_note"], "Careers page"))

    target = f" for {req['title']}" if req else ""
    log_activity(conn, "submitted" if created else "updated", "candidate", cid,
                 f"CV {'uploaded' if created else 'updated'}: {name} scored {a['overall_score']}{target} ({a['verdict']})", uid)
    conn.commit()
    cand = row_dict(conn.execute(CAND_JOIN_SELECT, (cid,)).fetchone())
    return {"candidate": cand, "created": created, "auto_matched": auto_matched,
            "assessment": {k: record[k] for k in ("overall_score", "quality_score", "fit_score", "verdict",
                                                    "action", "summary", "requirement_title", "best_alternative")}}


def rescore_candidate(conn, cid, update_notes=True):
    """Re-run the assessment from the stored CV text against the candidate's current requirement."""
    c = conn.execute("SELECT * FROM candidates WHERE id=?", (cid,)).fetchone()
    if not c or not c["cv_text"]:
        return False
    req = _requirement_dict(conn, c["requirement_id"])
    a = cv_analyzer.assess(c["cv_text"], c["cv_filename"] or "", req)
    old = None
    try:
        old = json.loads(c["ai_assessment"] or "null")
    except ValueError:
        pass
    record = _assessment_record(a)
    # The candidate's name is not re-parsed on a re-score; only flag it while it is still a placeholder
    has_name = bool(c["name"]) and not c["name"].startswith("Unnamed")
    record["name_detected"] = has_name
    record["gaps"] = [g for g in record["gaps"] if not g.startswith("Candidate name could not")]
    if not has_name:
        record["gaps"].insert(0, "Candidate name could not be read from the CV (it may be an image or logo); please edit the name")
    params = [a["overall_score"], a["quality_score"], a["fit_score"], json.dumps(record)]
    sql = "UPDATE candidates SET score=?, quality_score=?, fit_score=?, ai_assessment=?"
    # Fill in years of experience for CVs saved before the parser could read them (never overwrite a value)
    exp_now = _fmt_years(a["profile"]["experience_years"])
    if exp_now and not (c["experience"] or "").strip():
        sql += ", experience=?"
        params.append(exp_now)
    # Only replace notes that still hold the previous AI summary (never overwrite the team's own notes)
    if update_notes and (not c["notes"] or (old and c["notes"] == old.get("summary"))):
        sql += ", notes=?"
        params.append(a["summary"])
    conn.execute(sql + ", updated_at=CURRENT_TIMESTAMP WHERE id=?", params + [cid])
    return True


VENDOR_SELECT = """SELECT v.*,
    (SELECT COUNT(*) FROM requirements r WHERE r.vendor_id=v.id) as req_count,
    (SELECT COUNT(*) FROM candidates c WHERE c.vendor_id=v.id) as cand_count
    FROM vendors v"""


# ─── Request Handler ─────────────────────────────────────────────────────────
class VendoraHandler(BaseHTTPRequestHandler):
    server_version = "VendoraAI/1.1"

    def log_message(self, format, *args):
        pass  # Suppress default logging

    # ── Response helpers ──
    def client_ip(self):
        """The visitor's address. Behind the reverse proxy (VENDORA_TRUST_PROXY=1) it is the address the proxy records."""
        if config.TRUST_PROXY:
            forwarded = [p.strip() for p in self.headers.get("X-Forwarded-For", "").split(",") if p.strip()]
            if forwarded:
                return forwarded[-1]
        return self.client_address[0]

    def end_headers(self):
        # Every response: security headers, and CORS only for origins listed in VENDORA_CORS_ORIGINS
        origin = self.headers.get("Origin", "")
        self.send_header("Vary", "Origin")
        if origin and origin in config.CORS_ORIGINS:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Methods", "GET,POST,PUT,PATCH,DELETE,OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type,Authorization")
        for name, value in security_headers():
            self.send_header(name, value)
        super().end_headers()

    def send_json(self, data, status=200):
        body = json.dumps(data, default=str).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_error_json(self, msg, status=400):
        self.send_json({"error": msg}, status)

    def send_file(self, f):
        self.send_response(200)
        self.send_header("Content-Type", f.ctype)
        self.send_header("Content-Length", str(len(f.data)))
        safe = "".join(ch for ch in f.filename if ch.isalnum() or ch in " ._-()") or "cv"
        self.send_header("Content-Disposition", f'attachment; filename="{safe}"')
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Expose-Headers", "Content-Disposition")
        self.end_headers()
        self.wfile.write(f.data)

    def do_OPTIONS(self):
        self.send_response(204)
        self.end_headers()

    def get_body(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
        except ValueError:
            length = 0
        if length <= 0:
            return {}
        big = (self.path.startswith("/api/candidates/upload-cv") or self.path.startswith("/api/public/apply")
               or self.path.startswith("/api/my/documents") or re.match(r"^/api/employees/\d+/documents", self.path))
        limit = 16_000_000 if big else 1_000_000
        if length > limit:
            raise ApiError("File is too large. The maximum file size is 10 MB." if limit > 1_000_000
                           else "Request body too large", 413)
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw)
        except (ValueError, UnicodeDecodeError):
            raise ApiError("Invalid JSON body")
        if not isinstance(data, dict):
            raise ApiError("JSON body must be an object")
        return data

    def get_token(self):
        auth = self.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            return auth[7:].strip() or None
        return None

    def require_auth(self):
        session = get_session(self.get_token())
        if not session:
            self.send_error_json("Session expired. Please sign in again.", 401)
            return None
        return session

    # ── Static frontend (lets the whole app run from one port) ──
    def serve_static(self, path):
        rel = unquote(path).lstrip("/") or "index.html"
        full = os.path.abspath(os.path.join(CLIENT_DIR, rel))
        if not full.startswith(CLIENT_DIR + os.sep) or not os.path.isfile(full):
            full = os.path.join(CLIENT_DIR, "index.html")
            if not os.path.isfile(full):
                return self.send_error_json("Not found", 404)
        with open(full, "rb") as f:
            body = f.read()
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/"):
            ctype += "; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    # ── Dispatcher ──
    def dispatch(self, method):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"

        if not path.startswith("/api"):
            if method == "GET":
                return self.serve_static(parsed.path)
            return self.send_error_json("Not found", 404)

        try:
            if method == "POST" and path == "/api/auth/login":
                return self.handle_login()
            if method == "GET" and path == "/api/health":
                return self.send_json({"status": "ok", "time": datetime.now().isoformat(),
                                       "version": APP_VERSION, "build": APP_BUILD, "app": "vendora", "demo_logins": config.DEMO})

            matched, perm = rbac.rule_for(method, path)
            if matched and perm == "public":
                body = self.get_body() if method == "POST" else {}
                for mod in (ops, ats2, sgc):
                    res = mod.public_route(self, method, path, body)
                    if res is not ops.NOT_HANDLED:
                        return self.send_json(res)
                return self.send_json(hrats.public_route(self, method, path, body))

            session = self.require_auth()
            if not session:
                return
            if not matched:
                raise ApiError("Not found", 404)
            if perm and not rbac.has(session, perm):
                raise ApiError("You do not have permission to do this", 403)
            body = self.get_body() if method in ("POST", "PATCH") else {}
            conn = get_db()
            try:
                qs = parse_qs(parsed.query)
                ops.before_request(conn, session, method, path, body)
                before = ops.before_snapshot(conn, method, path, session)
                result = ops.NOT_HANDLED
                for mod in (ops, ats2, hr2, sgc):
                    result = mod.route(self, conn, method, path, qs, body, session)
                    if result is not ops.NOT_HANDLED:
                        break
                if result is ops.NOT_HANDLED:
                    result = hrats.route(self, conn, method, path, qs, body, session)
                if result is hrats.NOT_HANDLED:
                    handler = getattr(self, f"handle_{method.lower()}")
                    result = handler(conn, path, qs, body, session)
                ops.after_request(conn, session, method, path, qs, body, before, result, self.client_ip())
                if isinstance(result, FileResponse):
                    return self.send_file(result)
                if isinstance(result, tuple):
                    result = (ops.filter_response(session, path, result[0]), result[1])
                else:
                    result = ops.filter_response(session, path, result)
                if isinstance(result, tuple):
                    result = (hrats.sanitize_for(session, result[0]), result[1])
                else:
                    result = hrats.sanitize_for(session, result)
                status = 200
                if isinstance(result, tuple):
                    result, status = result
                self.send_json(result, status)
            except sqlite3.IntegrityError as e:
                conn.rollback()
                raise ApiError(f"Data conflict: {e}", 409)
            finally:
                conn.close()
        except ApiError as e:
            self.send_error_json(e.msg, e.status)
        except Exception as e:  # pragma: no cover - last-resort guard
            print(f"{method} {path} error: {e!r}", flush=True)
            self.send_error_json("Internal server error", 500)

    def do_GET(self):
        self.dispatch("GET")

    def do_POST(self):
        self.dispatch("POST")

    def do_PATCH(self):
        self.dispatch("PATCH")

    def do_PUT(self):
        self.dispatch("PATCH")

    def do_DELETE(self):
        self.dispatch("DELETE")

    # ═══════════════════════════════════════════════════════════════════════
    # AUTH
    # ═══════════════════════════════════════════════════════════════════════
    def handle_login(self):
        body = self.get_body()
        email = str(body.get("email", "")).strip().lower()
        password = str(body.get("password", ""))
        if not email or not password:
            raise ApiError("Email and password are required")
        conn = get_db()
        ip = self.client_ip()
        try:
            wait = ops.login_wait(conn, email, ip)
            if wait:
                raise ApiError(f"Too many failed sign-in attempts. Please try again in {wait} seconds.", 429)
            user = conn.execute("SELECT * FROM users WHERE LOWER(email)=?", (email,)).fetchone()
            if not user or not verify_password(password, user["password_hash"]):
                ops.record_login(conn, email, ip, False, dict(user) if user else None)
                raise ApiError("Invalid email or password", 401)
            if "active" in user.keys() and user["active"] == 0:
                raise ApiError("Your account has been deactivated. Please contact your administrator.", 403)
            ops.record_login(conn, email, ip, True, dict(user))
            conn.execute("UPDATE users SET last_login=CURRENT_TIMESTAMP WHERE id=?", (user["id"],))
            conn.commit()
            if not user["password_hash"].startswith("pbkdf2$"):
                # Upgrade legacy hashes transparently on successful login
                conn.execute("UPDATE users SET password_hash=? WHERE id=?",
                             (hash_password(password), user["id"]))
                conn.commit()
        finally:
            conn.close()
        token = create_session(dict(user))
        self.send_json({"token": token, "user": self.user_payload(get_session(token))})

    @staticmethod
    def user_payload(s):
        return {"id": s["user_id"], "name": s["name"], "email": s["email"], "role": s["role"],
                "role_label": rbac.ROLES.get(s["role"], s["role"]), "title": s.get("title"),
                "vendor_id": s.get("vendor_id"), "vendor_name": s.get("vendor_name"),
                "employee_id": s.get("employee_id"), "must_change_password": bool(s.get("must_change_password")),
                "permissions": sorted(rbac.perms_for(s["role"]))}

    # ═══════════════════════════════════════════════════════════════════════
    # GET
    # ═══════════════════════════════════════════════════════════════════════
    def handle_get(self, conn, path, qs, body, session):
        q1 = lambda key, default="": qs.get(key, [default])[0]
        parts = path.split("/")  # ['', 'api', entity, id, sub]
        count = lambda sql, *p: conn.execute(sql, p).fetchone()[0]

        if path == "/api/me":
            me = row_dict(conn.execute("SELECT id, name, email, role, created_at FROM users WHERE id=?",
                                       (session["user_id"],)).fetchone())
            me.update(self.user_payload(session))
            return me

        if path == "/api/stats" and session["role"] in rbac.SCOPED_ROLES:
            rs, rp = hrats.req_scope(session, "r")
            cs, cp = hrats.cand_scope(session, "c")
            ins, ip = hrats.int_scope(session, "i")
            vs, vp = hrats.vendor_scope(session, "v")
            cnt = lambda sql, p: conn.execute(sql, p).fetchone()[0]
            return {
                "total_vendors": cnt(f"SELECT COUNT(*) FROM vendors v WHERE 1=1{vs}", vp) if session["role"] == "vendor" else 0,
                "active_vendors": 0, "inactive_vendors": 0, "top_rated_vendors": 0,
                "open_requirements": cnt(f"SELECT COUNT(*) FROM requirements r WHERE r.status='open'{rs}", rp),
                "inprogress_requirements": cnt(f"SELECT COUNT(*) FROM requirements r WHERE r.status='inprogress'{rs}", rp),
                "total_candidates": cnt(f"SELECT COUNT(*) FROM candidates c WHERE 1=1{cs}", cp),
                "placed_candidates": cnt(f"SELECT COUNT(*) FROM candidates c WHERE c.status='placed'{cs}", cp),
                "review_candidates": cnt(f"SELECT COUNT(*) FROM candidates c WHERE c.status='review'{cs}", cp),
                "total_interviews": cnt(f"SELECT COUNT(*) FROM interviews i WHERE 1=1{ins}", ip),
                "scheduled_interviews": cnt(f"SELECT COUNT(*) FROM interviews i WHERE i.status='scheduled'{ins}", ip),
                "completed_interviews": cnt(f"SELECT COUNT(*) FROM interviews i WHERE i.status='completed'{ins}", ip),
                "total_placements": 0, "top_vendors": [], "recent_candidates": [], "upcoming_interviews": [], "activity": [],
            }

        if path == "/api/stats":
            stats = {
                "total_vendors": count("SELECT COUNT(*) FROM vendors"),
                "active_vendors": count("SELECT COUNT(*) FROM vendors WHERE status='active'"),
                "inactive_vendors": count("SELECT COUNT(*) FROM vendors WHERE status='inactive'"),
                "top_rated_vendors": count("SELECT COUNT(*) FROM vendors WHERE rating>=4.5"),
                "open_requirements": count("SELECT COUNT(*) FROM requirements WHERE status='open'"),
                "inprogress_requirements": count("SELECT COUNT(*) FROM requirements WHERE status='inprogress'"),
                "total_candidates": count("SELECT COUNT(*) FROM candidates"),
                "placed_candidates": count("SELECT COUNT(*) FROM candidates WHERE status='placed'"),
                "review_candidates": count("SELECT COUNT(*) FROM candidates WHERE status='review'"),
                "total_interviews": count("SELECT COUNT(*) FROM interviews"),
                "scheduled_interviews": count("SELECT COUNT(*) FROM interviews WHERE status='scheduled'"),
                "completed_interviews": count("SELECT COUNT(*) FROM interviews WHERE status='completed'"),
                "total_placements": count("SELECT COALESCE(SUM(placements),0) FROM vendors"),
            }
            stats["top_vendors"] = rows_dict(conn.execute(
                VENDOR_SELECT + " ORDER BY v.rating DESC, v.placements DESC LIMIT 5").fetchall())
            stats["recent_candidates"] = rows_dict(conn.execute("""
                SELECT c.*, v.name as vendor_name, r.title as req_title
                FROM candidates c
                LEFT JOIN vendors v ON c.vendor_id=v.id
                LEFT JOIN requirements r ON c.requirement_id=r.id
                ORDER BY c.id DESC LIMIT 5""").fetchall())
            stats["upcoming_interviews"] = rows_dict(conn.execute("""
                SELECT i.*, c.name as candidate_name, v.name as vendor_name
                FROM interviews i
                LEFT JOIN candidates c ON i.candidate_id=c.id
                LEFT JOIN vendors v ON i.vendor_id=v.id
                WHERE i.status IN ('scheduled','pending')
                ORDER BY (i.interview_date < date('now','localtime')), i.interview_date ASC, i.id ASC
                LIMIT 5""").fetchall())
            stats["activity"] = rows_dict(conn.execute(
                "SELECT * FROM activity_log ORDER BY id DESC LIMIT 8").fetchall())
            stats["dashboard"] = dashboard_extras(conn)
            return stats

        if path == "/api/vendors":
            vs, vp = hrats.vendor_scope(session, "v")
            sql, params = VENDOR_SELECT + " WHERE 1=1" + vs, list(vp)
            if q1("status"):
                sql += " AND v.status=?"; params.append(q1("status"))
            if q1("size"):
                sql += " AND v.size=?"; params.append(q1("size"))
            q = q1("q").lower().strip()
            if q:
                sql += (" AND (LOWER(v.name) LIKE ? OR LOWER(v.location) LIKE ? OR LOWER(v.stack) LIKE ?"
                        " OR LOWER(v.contact) LIKE ?)")
                params += [f"%{q}%"] * 4
            sql += " ORDER BY v.rating DESC, v.name"
            return rows_dict(conn.execute(sql, params).fetchall())

        if len(parts) == 5 and parts[2] == "vendors" and parts[4] == "stats":
            vid = parse_id(parts[3])
            hrats.must_see(conn, session, "vendor", vid)
            if not conn.execute("SELECT 1 FROM vendors WHERE id=?", (vid,)).fetchone():
                raise ApiError("Vendor not found", 404)
            avg = conn.execute("SELECT AVG(score) FROM candidates WHERE vendor_id=?", (vid,)).fetchone()[0]
            return {
                "total_candidates": count("SELECT COUNT(*) FROM candidates WHERE vendor_id=?", vid),
                "placed_candidates": count("SELECT COUNT(*) FROM candidates WHERE vendor_id=? AND status='placed'", vid),
                "avg_score": round(avg or 0, 1),
                "open_requirements": count("SELECT COUNT(*) FROM requirements WHERE vendor_id=? AND status='open'", vid),
                "total_interviews": count("SELECT COUNT(*) FROM interviews WHERE vendor_id=?", vid),
            }

        if len(parts) == 4 and parts[2] == "vendors":
            vid = parse_id(parts[3])
            hrats.must_see(conn, session, "vendor", vid)
            v = conn.execute(VENDOR_SELECT + " WHERE v.id=?", (vid,)).fetchone()
            if not v:
                raise ApiError("Vendor not found", 404)
            vd = row_dict(v)
            vd["requirements"] = rows_dict(conn.execute(
                "SELECT * FROM requirements WHERE vendor_id=? ORDER BY id DESC", (vid,)).fetchall())
            vd["candidates"] = rows_dict(conn.execute(
                """SELECT c.*, r.title as req_title FROM candidates c
                   LEFT JOIN requirements r ON c.requirement_id=r.id
                   WHERE c.vendor_id=? ORDER BY c.score DESC""", (vid,)).fetchall())
            return vd

        if path == "/api/requirements":
            sql = """SELECT r.*, v.name as vendor_name, v.status as vendor_status,
                (SELECT COUNT(*) FROM candidates c WHERE c.requirement_id=r.id) as cand_count
                FROM requirements r LEFT JOIN vendors v ON r.vendor_id=v.id WHERE 1=1"""
            rs, params = hrats.req_scope(session, "r")
            sql += rs
            params = list(params)
            if q1("status") and q1("status") != "all":
                sql += " AND r.status=?"; params.append(q1("status"))
            q = q1("q").lower().strip()
            if q:
                sql += " AND (LOWER(r.title) LIKE ? OR LOWER(r.client) LIKE ? OR LOWER(r.stack) LIKE ?)"
                params += [f"%{q}%"] * 3
            sql += " ORDER BY r.id DESC"
            return rows_dict(conn.execute(sql, params).fetchall())

        if len(parts) == 4 and parts[2] == "requirements":
            rid = parse_id(parts[3])
            hrats.must_see(conn, session, "requirement", rid)
            r = conn.execute("""SELECT r.*, v.name as vendor_name, v.status as vendor_status
                FROM requirements r LEFT JOIN vendors v ON r.vendor_id=v.id
                WHERE r.id=?""", (rid,)).fetchone()
            if not r:
                raise ApiError("Requirement not found", 404)
            rd = row_dict(r)
            rd["candidates"] = rows_dict(conn.execute(
                """SELECT c.*, v.name as vendor_name FROM candidates c
                   LEFT JOIN vendors v ON c.vendor_id=v.id
                   WHERE c.requirement_id=?""" + hrats.cand_scope(session, "c")[0] + " ORDER BY c.score DESC",
                [rid] + hrats.cand_scope(session, "c")[1]).fetchall())
            rd["hiring_manager_name"] = hrats.user_label(conn, rd.get("hiring_manager_id"))
            return rd

        if path == "/api/candidates":
            sql = """SELECT c.*, v.name as vendor_name, r.title as req_title
                FROM candidates c
                LEFT JOIN vendors v ON c.vendor_id=v.id
                LEFT JOIN requirements r ON c.requirement_id=r.id
                WHERE 1=1"""
            cs, params = hrats.cand_scope(session, "c")
            sql += cs
            params = list(params)
            if q1("status"):
                sql += " AND c.status=?"; params.append(q1("status"))
            if q1("requirement"):
                sql += " AND c.requirement_id=?"; params.append(parse_id(q1("requirement")))
            if q1("vendor"):
                sql += " AND c.vendor_id=?"; params.append(parse_id(q1("vendor")))
            q = q1("q").lower().strip()
            if q:
                sql += " AND (LOWER(c.name) LIKE ? OR LOWER(c.role) LIKE ? OR LOWER(v.name) LIKE ?)"
                params += [f"%{q}%"] * 3
            sql += " ORDER BY c.score DESC"
            return rows_dict(conn.execute(sql, params).fetchall())

        if len(parts) == 6 and parts[2] == "candidates" and parts[4] == "cv" and parts[5] == "preview":
            cid = parse_id(parts[3])
            hrats.must_see(conn, session, "candidate", cid)
            c = conn.execute("SELECT cv_file, cv_filename, cv_text FROM candidates WHERE id=?", (cid,)).fetchone()
            if not c or not c["cv_file"]:
                raise ApiError("No CV on file for this candidate", 404)
            path_ = os.path.join(UPLOAD_DIR, os.path.basename(c["cv_file"]))
            if not os.path.isfile(path_):
                raise ApiError("The CV file is missing from the server", 404)
            name = c["cv_filename"] or os.path.basename(path_)
            ext = os.path.splitext(name)[1].lower() or os.path.splitext(path_)[1].lower()
            if ext == ".pdf":
                return {"kind": "pdf", "filename": name}
            with open(path_, "rb") as fh:
                data = fh.read()
            note = None
            try:
                if ext == ".docx":
                    page = cv_preview.docx_to_html(data)
                else:
                    page = cv_preview.text_to_html(cv_extract.decode_text(data))
            except Exception:
                page = cv_preview.text_to_html(c["cv_text"] or "")
                note = "The original layout could not be rendered, so the extracted text is shown instead."
            # html is returned raw on purpose: the client shows it in a sandboxed iframe (no scripts)
            return {"kind": "html", "filename": name, "html": page, "note": note}

        if len(parts) == 5 and parts[2] == "candidates" and parts[4] == "cv":
            cid = parse_id(parts[3])
            hrats.must_see(conn, session, "candidate", cid)
            c = conn.execute("SELECT cv_file, cv_filename FROM candidates WHERE id=?", (cid,)).fetchone()
            if not c or not c["cv_file"]:
                raise ApiError("No CV on file for this candidate", 404)
            path_ = os.path.join(UPLOAD_DIR, os.path.basename(c["cv_file"]))
            if not os.path.isfile(path_):
                raise ApiError("The CV file is missing from the server", 404)
            with open(path_, "rb") as fh:
                data = fh.read()
            name = c["cv_filename"] or os.path.basename(path_)
            ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
            return FileResponse(data, ctype, name)

        if len(parts) == 4 and parts[2] == "candidates":
            cid = parse_id(parts[3])
            hrats.must_see(conn, session, "candidate", cid)
            c = conn.execute("""SELECT c.*, v.name as vendor_name, r.title as req_title,
                r.client as req_client, r.status as req_status
                FROM candidates c
                LEFT JOIN vendors v ON c.vendor_id=v.id
                LEFT JOIN requirements r ON c.requirement_id=r.id
                WHERE c.id=?""", (cid,)).fetchone()
            if not c:
                raise ApiError("Candidate not found", 404)
            cd = row_dict(c)
            cd["interviews"] = rows_dict(conn.execute(
                "SELECT * FROM interviews WHERE candidate_id=? ORDER BY interview_date DESC, id DESC",
                (cid,)).fetchall())
            return cd

        if path == "/api/interviews":
            sql = """SELECT i.*, c.name as candidate_name, v.name as vendor_name,
                r.title as req_title
                FROM interviews i
                LEFT JOIN candidates c ON i.candidate_id=c.id
                LEFT JOIN vendors v ON i.vendor_id=v.id
                LEFT JOIN requirements r ON i.requirement_id=r.id
                WHERE 1=1"""
            ins, params = hrats.int_scope(session, "i")
            sql += ins
            params = list(params)
            if q1("status"):
                sql += " AND i.status=?"; params.append(q1("status"))
            sql += " ORDER BY i.interview_date ASC, i.id ASC"
            return rows_dict(conn.execute(sql, params).fetchall())

        if len(parts) == 4 and parts[2] == "interviews":
            iid = parse_id(parts[3])
            hrats.must_see(conn, session, "interview", iid)
            i = conn.execute("""SELECT i.*, c.name as candidate_name, c.role as candidate_role,
                v.name as vendor_name, r.title as req_title
                FROM interviews i
                LEFT JOIN candidates c ON i.candidate_id=c.id
                LEFT JOIN vendors v ON i.vendor_id=v.id
                LEFT JOIN requirements r ON i.requirement_id=r.id
                WHERE i.id=?""", (iid,)).fetchone()
            if not i:
                raise ApiError("Interview not found", 404)
            out = row_dict(i)
            out["interviewer_user_name"] = hrats.user_label(conn, out.get("interviewer_user_id"))
            if session["role"] == "vendor":
                for k in ("notes", "feedback"):
                    out.pop(k, None)
            return out

        if path == "/api/activity":
            limit = to_int(q1("limit", "20"), "limit", 1, 200)
            if session["role"] in rbac.SCOPED_ROLES:
                cs, cp = hrats.cand_scope(session, "c")
                rs, rp = hrats.req_scope(session, "r")
                ins, ip = hrats.int_scope(session, "i")
                return rows_dict(conn.execute(f"""SELECT * FROM activity_log a WHERE
                    (a.entity='candidate' AND a.entity_id IN (SELECT c.id FROM candidates c WHERE 1=1{cs}))
                    OR (a.entity='requirement' AND a.entity_id IN (SELECT r.id FROM requirements r WHERE 1=1{rs}))
                    OR (a.entity='interview' AND a.entity_id IN (SELECT i.id FROM interviews i WHERE 1=1{ins}))
                    ORDER BY a.id DESC LIMIT ?""", cp + rp + ip + [limit]).fetchall())
            return rows_dict(conn.execute(
                "SELECT * FROM activity_log ORDER BY id DESC LIMIT ?", (limit,)).fetchall())

        if path == "/api/search":
            q = q1("q").lower().strip()
            empty = {"vendors": [], "requirements": [], "candidates": [], "interviews": []}
            if not q:
                return empty
            like = f"%{q}%"
            vs, vp = hrats.vendor_scope(session, "v")
            rs, rp = hrats.req_scope(session, "r")
            cs, cp = hrats.cand_scope(session, "c")
            ins, ip = hrats.int_scope(session, "i")
            out = dict(empty)
            if rbac.has(session, "vendors.read"):
                out["vendors"] = rows_dict(conn.execute(f"""
                    SELECT v.id, v.name, v.contact, v.location, v.status, v.rating, v.stack FROM vendors v
                    WHERE (LOWER(v.name) LIKE ? OR LOWER(v.location) LIKE ? OR LOWER(v.stack) LIKE ? OR LOWER(v.contact) LIKE ?){vs}
                    LIMIT 5""", [like] * 4 + vp).fetchall())
            out["requirements"] = rows_dict(conn.execute(f"""
                SELECT r.id, r.title, r.client, r.status, r.priority, v.name as vendor_name
                FROM requirements r LEFT JOIN vendors v ON r.vendor_id=v.id
                WHERE (LOWER(r.title) LIKE ? OR LOWER(r.client) LIKE ?){rs}
                LIMIT 5""", [like] * 2 + rp).fetchall())
            out["candidates"] = rows_dict(conn.execute(f"""
                SELECT c.id, c.name, c.role, c.status, c.stage, c.score, v.name as vendor_name
                FROM candidates c LEFT JOIN vendors v ON c.vendor_id=v.id
                WHERE (LOWER(c.name) LIKE ? OR LOWER(c.role) LIKE ?){cs}
                LIMIT 5""", [like] * 2 + cp).fetchall())
            out["interviews"] = rows_dict(conn.execute(f"""
                SELECT i.id, i.interview_type, i.status, i.interview_date, c.name as candidate_name
                FROM interviews i LEFT JOIN candidates c ON i.candidate_id=c.id
                WHERE (LOWER(c.name) LIKE ? OR LOWER(i.interview_type) LIKE ?){ins}
                LIMIT 5""", [like] * 2 + ip).fetchall())
            if session["role"] == "vendor":
                for c in out["candidates"]:
                    c.pop("score", None)
            return out

        if path == "/api/analytics":
            return self.analytics(conn, count)

        raise ApiError("Not found", 404)

    def analytics(self, conn, count):
        data = {}
        data["vendors_by_status"] = {
            "active": count("SELECT COUNT(*) FROM vendors WHERE status='active'"),
            "inactive": count("SELECT COUNT(*) FROM vendors WHERE status='inactive'"),
        }
        sizes = conn.execute("SELECT size, COUNT(*) as cnt FROM vendors GROUP BY size ORDER BY cnt DESC").fetchall()
        data["vendors_by_size"] = [{"size": r["size"] or "Unknown", "count": r["cnt"]} for r in sizes]
        stack_counts = {}
        for row in conn.execute("SELECT stack FROM vendors").fetchall():
            try:
                for s in json.loads(row["stack"] or "[]"):
                    stack_counts[s] = stack_counts.get(s, 0) + 1
            except (ValueError, TypeError):
                pass
        data["top_stacks"] = sorted([{"stack": k, "count": v} for k, v in stack_counts.items()],
                                    key=lambda x: (-x["count"], x["stack"]))[:10]
        data["candidate_pipeline"] = {s: count("SELECT COUNT(*) FROM candidates WHERE status=?", s)
                                      for s in ("active", "review", "placed", "rejected")}
        avg_score = conn.execute("SELECT AVG(score) FROM candidates").fetchone()[0]
        data["avg_ai_score"] = round(avg_score or 0, 1)
        data["score_distribution"] = {
            "90-100": count("SELECT COUNT(*) FROM candidates WHERE score >= 90"),
            "80-89": count("SELECT COUNT(*) FROM candidates WHERE score >= 80 AND score < 90"),
            "70-79": count("SELECT COUNT(*) FROM candidates WHERE score >= 70 AND score < 80"),
            "below-70": count("SELECT COUNT(*) FROM candidates WHERE score < 70"),
        }
        data["requirements_by_status"] = {s: count("SELECT COUNT(*) FROM requirements WHERE status=?", s)
                                          for s in ("open", "inprogress", "closed")}
        data["requirements_by_priority"] = {p: count("SELECT COUNT(*) FROM requirements WHERE priority=?", p)
                                            for p in ("high", "medium", "low")}
        data["interviews_by_type"] = {r["interview_type"]: r["cnt"] for r in conn.execute(
            "SELECT interview_type, COUNT(*) as cnt FROM interviews GROUP BY interview_type").fetchall()}
        data["interviews_by_status"] = {s: count("SELECT COUNT(*) FROM interviews WHERE status=?", s)
                                        for s in ("scheduled", "pending", "completed")}
        data["top_vendors_placements"] = rows_dict(conn.execute(
            "SELECT id, name, placements, rating, location FROM vendors ORDER BY placements DESC LIMIT 6").fetchall())
        loc = conn.execute("""SELECT location, COUNT(*) as cnt FROM vendors
            WHERE location IS NOT NULL AND location != '' GROUP BY location ORDER BY cnt DESC LIMIT 6""").fetchall()
        data["vendors_by_location"] = [{"location": r["location"], "count": r["cnt"]} for r in loc]
        avg_rating = conn.execute("SELECT AVG(rating) FROM vendors WHERE status='active'").fetchone()[0]
        data["avg_vendor_rating"] = round(avg_rating or 0, 2)
        data["total_placements"] = count("SELECT COALESCE(SUM(placements), 0) FROM vendors")
        req_count = count("SELECT COUNT(*) FROM requirements")
        cand_count = count("SELECT COUNT(*) FROM candidates")
        data["avg_submissions_per_req"] = round(cand_count / max(req_count, 1), 1)
        return data

    # ═══════════════════════════════════════════════════════════════════════
    # POST (create)
    # ═══════════════════════════════════════════════════════════════════════
    def handle_post(self, conn, path, qs, body, session):
        uid = session["user_id"]

        if path == "/api/auth/logout":
            delete_session(self.get_token())
            return {"success": True}

        if path == "/api/vendors":
            name = str(body.get("name", "")).strip()
            if not name:
                raise ApiError("Company name is required")
            cur = conn.execute("""INSERT INTO vendors
                (name,contact,email,phone,size,location,stack,experience,rating,status,usp,notes,joined_date)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
                name, body.get("contact", ""), body.get("email", ""),
                body.get("phone", ""), body.get("size") or "51-200",
                body.get("location", ""), json.dumps(clean_list(body.get("stack", []))),
                to_int(body.get("experience") or 0, "Experience", 0, 100),
                to_float(body.get("rating", 4.0), "Rating", 0, 5),
                check_enum(body.get("status", "active"), VENDOR_STATUSES, "status"),
                body.get("usp", ""), body.get("notes", ""), datetime.now().strftime("%b %Y")))
            new_id = cur.lastrowid
            log_activity(conn, "created", "vendor", new_id, f"New vendor '{name}' added", uid)
            conn.commit()
            return row_dict(conn.execute(VENDOR_SELECT + " WHERE v.id=?", (new_id,)).fetchone()), 201

        if path == "/api/requirements":
            title = str(body.get("title", "")).strip()
            client = str(body.get("client", "")).strip()
            if not title or not client:
                raise ApiError("Title and client are required")
            cur = conn.execute("""INSERT INTO requirements
                (title,client,vendor_id,budget,location,stack,status,priority,deadline,description,posted_date,
                 hiring_manager_id,is_public,employment_type)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
                title, client, ref_exists(conn, "vendors", body.get("vendor_id")),
                body.get("budget") or "TBD", body.get("location") or "Remote",
                json.dumps(clean_list(body.get("stack", []))),
                check_enum(body.get("status", "open"), REQ_STATUSES, "status"),
                check_enum(body.get("priority", "medium"), PRIORITIES, "priority"),
                to_date(body.get("deadline"), "Deadline") or "", body.get("description", ""),
                datetime.now().strftime("%b %d, %Y"),
                self.hiring_manager(conn, body.get("hiring_manager_id")),
                1 if body.get("is_public") else 0,
                check_enum(body.get("employment_type") or "Contract", {"Contract", "Full-time", "Contract-to-hire"}, "employment type")))
            new_id = cur.lastrowid
            log_activity(conn, "created", "requirement", new_id, f"Requirement '{title}' posted for {client}", uid)
            conn.commit()
            return row_dict(conn.execute("""SELECT r.*, v.name as vendor_name FROM requirements r
                LEFT JOIN vendors v ON r.vendor_id=v.id WHERE r.id=?""", (new_id,)).fetchone()), 201

        if path == "/api/candidates/upload-cv":
            if session["role"] == "vendor":
                allowed = [r[0] for r in conn.execute(
                    "SELECT id FROM requirements WHERE vendor_id=? AND status!='closed'", (session.get("vendor_id") or -1,)).fetchall()]
                return process_cv_upload(conn, body, uid, vendor_lock=session.get("vendor_id") or -1,
                                         req_scope_ids=allowed, source="vendor", session=session), 201
            return process_cv_upload(conn, body, uid, session=session), 201

        parts = path.split("/")
        if len(parts) == 5 and parts[2] == "candidates" and parts[4] == "rescore":
            cid = parse_id(parts[3])
            c = conn.execute("SELECT id, name, cv_text FROM candidates WHERE id=?", (cid,)).fetchone()
            if not c:
                raise ApiError("Candidate not found", 404)
            if not c["cv_text"]:
                raise ApiError("This candidate has no uploaded CV to score")
            rescore_candidate(conn, cid)
            log_activity(conn, "updated", "candidate", cid, f"AI re-scored CV for {c['name']}", uid)
            conn.commit()
            return row_dict(conn.execute(CAND_JOIN_SELECT, (cid,)).fetchone())

        if path == "/api/candidates":
            name = str(body.get("name", "")).strip()
            if not name:
                raise ApiError("Candidate name is required")
            # Manual candidates stay unscored (NULL) until a CV is analysed or the team enters a score
            score = to_int(body.get("score"), "AI score", 0, 100, allow_none=True)
            status = check_enum(body.get("status", "active"), CAND_STATUSES, "status")
            if session["role"] != "vendor":
                hrats.check_can_place(session, status)
            vendor_id = ref_exists(conn, "vendors", body.get("vendor_id"))
            req_id = ref_exists(conn, "requirements", body.get("requirement_id"))
            source = "manual"
            if session["role"] == "vendor":  # vendors submit only for themselves and their requirements
                vendor_id, status, source = session.get("vendor_id"), "active", "vendor"
                if req_id and not hrats.visible(conn, session, "requirement", req_id):
                    raise ApiError("Selected requirement does not exist")
            stage = {"active": "sourced", "review": "shortlisted", "placed": "hired", "rejected": "rejected"}[status]
            cur = conn.execute("""INSERT INTO candidates
                (name,email,phone,role,vendor_id,requirement_id,experience,skills,score,status,location,salary,notes,submitted_date,
                 stage,source,stage_changed_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,CURRENT_TIMESTAMP)""", (
                name, body.get("email", ""), body.get("phone", ""), body.get("role", ""),
                vendor_id, req_id, body.get("experience", ""),
                json.dumps(clean_list(body.get("skills", []))), score, status,
                body.get("location", ""), body.get("salary", ""), body.get("notes", "") if session["role"] != "vendor" else "",
                datetime.now().strftime("%b %d, %Y"), stage, source))
            new_id = cur.lastrowid
            conn.execute("INSERT INTO stage_history (candidate_id, from_stage, to_stage, note, user_id, user_name) VALUES (?,?,?,?,?,?)",
                         (new_id, None, stage, "Added manually", session["user_id"], session["name"]))
            bump_submissions(conn, req_id, +1)
            if status == "placed":
                adjust_placements(conn, vendor_id, +1)
            log_activity(conn, "submitted", "candidate", new_id, f"Candidate '{name}' submitted", uid)
            conn.commit()
            return row_dict(conn.execute("""SELECT c.*, v.name as vendor_name, r.title as req_title
                FROM candidates c LEFT JOIN vendors v ON c.vendor_id=v.id
                LEFT JOIN requirements r ON c.requirement_id=r.id WHERE c.id=?""", (new_id,)).fetchone()), 201

        if path == "/api/interviews":
            cand_id = body.get("candidate_id")
            if not cand_id:
                raise ApiError("Candidate is required")
            cand = conn.execute("SELECT * FROM candidates WHERE id=?",
                                (to_int(cand_id, "Candidate"),)).fetchone()
            if not cand:
                raise ApiError("Candidate not found", 404)
            body["interview_date"] = to_date(body.get("interview_date"), "Interview date", required=True)
            body["interview_time"] = clean_time(body.get("interview_time"))
            iv_user = self.hiring_manager(conn, body.get("interviewer_user_id"))
            if iv_user and not body.get("interviewer"):
                body["interviewer"] = hrats.user_label(conn, iv_user)
            cur = conn.execute("""INSERT INTO interviews
                (candidate_id,requirement_id,vendor_id,interview_type,status,interview_date,
                 interview_time,duration,mode,interviewer,client,notes,interviewer_user_id)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
                cand["id"], cand["requirement_id"], cand["vendor_id"],
                body.get("interview_type") or "Technical",
                check_enum(body.get("status", "scheduled"), INT_STATUSES, "status"),
                body.get("interview_date"), body.get("interview_time") or "TBD",
                to_int(body.get("duration") or 60, "Duration", 5, 600),
                body.get("mode") or "Video Call", body.get("interviewer") or "TBD",
                body.get("client", ""), body.get("notes", ""), iv_user))
            new_id = cur.lastrowid
            if (cand["stage"] or "sourced") in ("sourced", "screening", "shortlisted"):
                hrats.set_stage(conn, {**session, "role": "admin"}, cand["id"], "interview", "Interview scheduled")
            log_activity(conn, "scheduled", "interview", new_id, f"Interview scheduled for {cand['name']}", uid)
            conn.commit()
            return row_dict(conn.execute("""SELECT i.*, c.name as candidate_name, v.name as vendor_name
                FROM interviews i LEFT JOIN candidates c ON i.candidate_id=c.id
                LEFT JOIN vendors v ON i.vendor_id=v.id WHERE i.id=?""", (new_id,)).fetchone()), 201

        raise ApiError("Not found", 404)

    # ═══════════════════════════════════════════════════════════════════════
    # PATCH (update)
    # ═══════════════════════════════════════════════════════════════════════
    @staticmethod
    def hiring_manager(conn, uid):
        if uid in (None, "", 0, "0"):
            return None
        uid = to_int(uid, "Hiring manager")
        u = conn.execute("SELECT role FROM users WHERE id=? AND COALESCE(active,1)=1", (uid,)).fetchone()
        if not u or u["role"] == "vendor":
            raise ApiError("Selected hiring manager is not an active internal user")
        return uid

    def build_updates(self, body, spec):
        """spec maps field -> converter(value) ; returns (sql_fragments, params)."""
        updates, params = [], []
        for field, conv in spec.items():
            if field in body:
                updates.append(f"{field}=?")
                params.append(conv(body[field]))
        return updates, params

    def handle_patch(self, conn, path, qs, body, session):
        uid = session["user_id"]
        parts = path.split("/")

        def required_text(label):
            def conv(v):
                v = str(v or "").strip()
                if not v:
                    raise ApiError(f"{label} cannot be empty")
                return v
            return conv

        text = lambda v: "" if v is None else str(v).strip()

        if path == "/api/bulk":
            return self.bulk_update(conn, body, uid, session)

        if path == "/api/me":
            updates, params = [], []
            if "name" in body:
                updates.append("name=?"); params.append(required_text("Name")(body["name"]))
            if "email" in body:
                email = required_text("Email")(body["email"]).lower()
                if "@" not in email:
                    raise ApiError("Please enter a valid email address")
                clash = conn.execute("SELECT 1 FROM users WHERE LOWER(email)=? AND id<>?",
                                     (email, uid)).fetchone()
                if clash:
                    raise ApiError("That email is already in use", 409)
                updates.append("email=?"); params.append(email)
            if body.get("password"):
                problem = security.password_problem(str(body["password"]))
                if problem:
                    raise ApiError(problem)
                updates.append("password_hash=?"); params.append(hash_password(str(body["password"])))
            if updates:
                params.append(uid)
                conn.execute(f"UPDATE users SET {','.join(updates)} WHERE id=?", params)
                conn.commit()
            return row_dict(conn.execute("SELECT id, name, email, role, created_at FROM users WHERE id=?",
                                         (uid,)).fetchone())

        if len(parts) != 4:
            raise ApiError("Not found", 404)
        entity, eid = parts[2], parse_id(parts[3])

        if entity == "vendors":
            v = conn.execute("SELECT * FROM vendors WHERE id=?", (eid,)).fetchone()
            if not v:
                raise ApiError("Vendor not found", 404)
            updates, params = self.build_updates(body, {
                "name": required_text("Company name"), "contact": text, "email": text, "phone": text,
                "size": text, "location": text, "usp": text, "notes": text,
                "experience": lambda x: to_int(x or 0, "Experience", 0, 100),
                "rating": lambda x: to_float(x, "Rating", 0, 5),
                "status": lambda x: check_enum(x, VENDOR_STATUSES, "status"),
                "placements": lambda x: to_int(x or 0, "Placements", 0),
            })
            if "stack" in body:
                updates.append("stack=?"); params.append(json.dumps(clean_list(body["stack"])))
            if updates:
                updates.append("updated_at=CURRENT_TIMESTAMP")
                conn.execute(f"UPDATE vendors SET {','.join(updates)} WHERE id=?", params + [eid])
                if "status" in body and body["status"] != v["status"] and len(body) == 1:
                    msg = f"Vendor '{v['name']}' status changed to {body['status']}"
                elif "rating" in body and len(body) == 1:
                    msg = f"Vendor '{v['name']}' rating updated to {to_float(body['rating'], 'Rating')}"
                else:
                    msg = f"Vendor '{v['name']}' profile updated"
                log_activity(conn, "updated", "vendor", eid, msg, uid)
                conn.commit()
            return row_dict(conn.execute(VENDOR_SELECT + " WHERE v.id=?", (eid,)).fetchone())

        if entity == "requirements":
            r = conn.execute("SELECT * FROM requirements WHERE id=?", (eid,)).fetchone()
            if not r:
                raise ApiError("Requirement not found", 404)
            updates, params = self.build_updates(body, {
                "title": required_text("Title"), "client": required_text("Client"),
                "vendor_id": lambda x: ref_exists(conn, "vendors", x or None),
                "budget": text, "location": text, "deadline": lambda x: to_date(x, "Deadline") or "", "description": text,
                "status": lambda x: check_enum(x, REQ_STATUSES, "status"),
                "priority": lambda x: check_enum(x, PRIORITIES, "priority"),
                "submissions": lambda x: to_int(x or 0, "Submissions", 0),
                "hiring_manager_id": lambda x: self.hiring_manager(conn, x),
                "is_public": lambda x: 1 if x else 0,
                "employment_type": lambda x: check_enum(x or "Contract", {"Contract", "Full-time", "Contract-to-hire"}, "employment type"),
            })
            if "stack" in body:
                updates.append("stack=?"); params.append(json.dumps(clean_list(body["stack"])))
            if updates:
                updates.append("updated_at=CURRENT_TIMESTAMP")
                conn.execute(f"UPDATE requirements SET {','.join(updates)} WHERE id=?", params + [eid])
                if any(k in body for k in ("title", "stack", "description", "location")):
                    # requirement criteria changed: refresh the fit score of linked candidates with CVs
                    for (cid,) in conn.execute("SELECT id FROM candidates WHERE requirement_id=? AND cv_text IS NOT NULL",
                                               (eid,)).fetchall():
                        rescore_candidate(conn, cid)
                log_activity(conn, "updated", "requirement", eid, f"Requirement '{r['title']}' updated", uid)
                conn.commit()
            return row_dict(conn.execute("""SELECT r.*, v.name as vendor_name FROM requirements r
                LEFT JOIN vendors v ON r.vendor_id=v.id WHERE r.id=?""", (eid,)).fetchone())

        if entity == "candidates":
            c = conn.execute("SELECT * FROM candidates WHERE id=?", (eid,)).fetchone()
            if not c:
                raise ApiError("Candidate not found", 404)
            if "status" in body:
                hrats.check_can_place(session, body["status"], c["status"])
            updates, params = self.build_updates(body, {
                "name": required_text("Name"), "email": text, "phone": text, "role": text,
                "experience": text, "location": text, "salary": text, "notes": text,
                "vendor_id": lambda x: ref_exists(conn, "vendors", x or None),
                "requirement_id": lambda x: ref_exists(conn, "requirements", x or None),
                "score": lambda x: to_int(x, "AI score", 0, 100, allow_none=True),
                "status": lambda x: check_enum(x, CAND_STATUSES, "status"),
            })
            if "skills" in body:
                updates.append("skills=?"); params.append(json.dumps(clean_list(body["skills"])))
            if updates:
                updates.append("updated_at=CURRENT_TIMESTAMP")
                conn.execute(f"UPDATE candidates SET {','.join(updates)} WHERE id=?", params + [eid])
                new = conn.execute("SELECT * FROM candidates WHERE id=?", (eid,)).fetchone()
                apply_candidate_change(conn, c, new["status"], new["vendor_id"] or 0,
                                       new["requirement_id"] if "requirement_id" in body else None)
                if "name" in body and c["ai_assessment"] and not str(new["name"]).startswith("Unnamed"):
                    try:  # the team has corrected the name: clear the "name not found" flag
                        rec = json.loads(c["ai_assessment"])
                        if rec.get("name_detected") is False:
                            rec["name_detected"] = True
                            rec["gaps"] = [g for g in rec.get("gaps", []) if not g.startswith("Candidate name could not")]
                            conn.execute("UPDATE candidates SET ai_assessment=? WHERE id=?", (json.dumps(rec), eid))
                    except ValueError:
                        pass
                if new["requirement_id"] != c["requirement_id"] and "score" not in body:
                    rescore_candidate(conn, eid)
                elif new["requirement_id"] != c["requirement_id"] and c["cv_text"]:
                    # score was edited by hand together with the requirement: keep the team's score
                    rescore_candidate(conn, eid, update_notes=False)
                    conn.execute("UPDATE candidates SET score=? WHERE id=?", (to_int(body["score"], "AI score", 0, 100, allow_none=True), eid))
                if "status" in body and body["status"] != c["status"]:
                    hrats.sync_stage_from_status(conn, session, eid, c, body["status"])
                    action = "placed" if body["status"] == "placed" else "updated"
                    log_activity(conn, action, "candidate", eid,
                                 f"Candidate '{c['name']}' status changed to {body['status']}", uid)
                else:
                    log_activity(conn, "updated", "candidate", eid, f"Candidate '{c['name']}' profile updated", uid)
                conn.commit()
            return row_dict(conn.execute("""SELECT c.*, v.name as vendor_name, r.title as req_title
                FROM candidates c LEFT JOIN vendors v ON c.vendor_id=v.id
                LEFT JOIN requirements r ON c.requirement_id=r.id WHERE c.id=?""", (eid,)).fetchone())

        if entity == "interviews":
            i = conn.execute("SELECT * FROM interviews WHERE id=?", (eid,)).fetchone()
            if not i:
                raise ApiError("Interview not found", 404)
            hrats.must_see(conn, session, "interview", eid)
            if not rbac.has(session, "interviews.write"):
                extra = set(body) - {"feedback", "status"}
                if extra:
                    raise ApiError("You can only add feedback or update the status of this interview", 403)
            if "interview_date" in body:
                body["interview_date"] = to_date(body["interview_date"], "Interview date", required=True)
            if "interview_time" in body:
                body["interview_time"] = clean_time(body["interview_time"])
            updates, params = self.build_updates(body, {
                "interview_type": text, "interview_date": text, "interview_time": text,
                "mode": text, "interviewer": text, "client": text, "notes": text, "feedback": text,
                "status": lambda x: check_enum(x, INT_STATUSES, "status"),
                "duration": lambda x: to_int(x, "Duration", 5, 600),
            })
            if updates:
                updates.append("updated_at=CURRENT_TIMESTAMP")
                conn.execute(f"UPDATE interviews SET {','.join(updates)} WHERE id=?", params + [eid])
                cand = conn.execute("SELECT name FROM candidates WHERE id=?", (i["candidate_id"],)).fetchone()
                who = cand["name"] if cand else "candidate"
                if "feedback" in body:
                    log_activity(conn, "feedback", "interview", eid, f"Feedback added for {who}", uid)
                elif "status" in body and body["status"] != i["status"]:
                    action = "completed" if body["status"] == "completed" else "updated"
                    log_activity(conn, action, "interview", eid,
                                 f"Interview with {who} marked {body['status']}", uid)
                else:
                    log_activity(conn, "updated", "interview", eid, f"Interview with {who} updated", uid)
                conn.commit()
            return row_dict(conn.execute("""SELECT i.*, c.name as candidate_name, v.name as vendor_name
                FROM interviews i LEFT JOIN candidates c ON i.candidate_id=c.id
                LEFT JOIN vendors v ON i.vendor_id=v.id WHERE i.id=?""", (eid,)).fetchone())

        raise ApiError("Not found", 404)

    def bulk_update(self, conn, body, uid, session=None):
        entity = body.get("entity")
        if session and entity in ("vendors", "requirements", "interviews"):
            need = {"vendors": "vendors.write", "requirements": "requirements.write", "interviews": "interviews.write"}[entity]
            if not rbac.has(session, need):
                raise ApiError("You do not have permission to do this", 403)
        ids = body.get("ids") or []
        updates = body.get("updates") or {}
        if not entity or not ids or not updates or not isinstance(updates, dict):
            raise ApiError("entity, ids, and updates required")
        # Only status changes are allowed in bulk, and only with valid values
        allowed = {"vendors": VENDOR_STATUSES, "requirements": REQ_STATUSES,
                   "candidates": CAND_STATUSES, "interviews": INT_STATUSES}
        if entity not in allowed:
            raise ApiError("Invalid entity")
        if set(updates) != {"status"}:
            raise ApiError("Only status can be updated in bulk")
        status = check_enum(updates["status"], allowed[entity], "status")
        if entity == "candidates" and session:
            hrats.check_can_place(session, status)
        ids = [to_int(x, "id") for x in ids]
        placeholders = ",".join("?" * len(ids))
        if entity == "candidates":
            olds = conn.execute(f"SELECT * FROM candidates WHERE id IN ({placeholders})", ids).fetchall()
            for old in olds:
                if old["status"] != status:
                    apply_candidate_change(conn, old, status, None, None)
        cur = conn.execute(f"UPDATE {entity} SET status=?, updated_at=CURRENT_TIMESTAMP WHERE id IN ({placeholders})",
                           [status] + ids)
        if entity == "candidates" and session:
            for old in olds:
                hrats.sync_stage_from_status(conn, session, old["id"], old, status)
        log_activity(conn, "bulk_update", entity, 0,
                     f"Bulk update: {cur.rowcount} {entity} set to {status}", uid)
        conn.commit()
        return {"success": True, "updated": cur.rowcount}

    # ═══════════════════════════════════════════════════════════════════════
    # DELETE
    # ═══════════════════════════════════════════════════════════════════════
    def handle_delete(self, conn, path, qs, body, session):
        parts = path.split("/")
        if len(parts) != 4 or parts[2] not in ("vendors", "requirements", "candidates", "interviews"):
            raise ApiError("Not found", 404)
        entity, eid = parts[2], parse_id(parts[3])
        row = conn.execute(f"SELECT * FROM {entity} WHERE id=?", (eid,)).fetchone()
        if not row:
            raise ApiError("Not found", 404)
        rd = dict(row)

        # Resolve dependent rows first so foreign keys never block a delete
        if entity == "vendors":
            for t in ("requirements", "candidates", "interviews", "placements"):
                conn.execute(f"UPDATE {t} SET vendor_id=NULL WHERE vendor_id=?", (eid,))
            conn.execute("UPDATE users SET active=0 WHERE vendor_id=? AND role='vendor'", (eid,))
        elif entity == "requirements":
            affected = [r[0] for r in conn.execute(
                "SELECT id FROM candidates WHERE requirement_id=? AND cv_text IS NOT NULL", (eid,)).fetchall()]
            for t in ("candidates", "interviews", "offers", "placements"):
                conn.execute(f"UPDATE {t} SET requirement_id=NULL WHERE requirement_id=?", (eid,))
            for cid in affected:  # their fit score no longer applies
                rescore_candidate(conn, cid)
        elif entity == "candidates":
            conn.execute("DELETE FROM scorecards WHERE candidate_id=? OR interview_id IN (SELECT id FROM interviews WHERE candidate_id=?)", (eid, eid))
            for t in ("stage_history", "candidate_notes", "offers"):
                conn.execute(f"DELETE FROM {t} WHERE candidate_id=?", (eid,))
            conn.execute("UPDATE employees SET candidate_id=NULL WHERE candidate_id=?", (eid,))
            conn.execute("UPDATE placements SET candidate_id=NULL WHERE candidate_id=?", (eid,))
            conn.execute("DELETE FROM interviews WHERE candidate_id=?", (eid,))
            remove_cv_file(rd.get("cv_file"))
            if rd.get("status") == "placed":
                adjust_placements(conn, rd.get("vendor_id"), -1)

        if entity == "interviews":
            conn.execute("DELETE FROM scorecards WHERE interview_id=?", (eid,))
        conn.execute(f"DELETE FROM {entity} WHERE id=?", (eid,))
        label = rd.get("name") or rd.get("title")
        if entity == "interviews":
            cand = conn.execute("SELECT name FROM candidates WHERE id=?", (rd.get("candidate_id"),)).fetchone()
            label = f"{rd.get('interview_type', '')} interview with {cand['name'] if cand else 'candidate'}"
        singular = entity[:-1].title()
        log_activity(conn, "deleted", entity[:-1], eid, f"{singular} '{label}' deleted", session["user_id"])
        conn.commit()
        return {"success": True, "id": eid}


# ─── Main ────────────────────────────────────────────────────────────────────
class VendoraServer(ThreadingHTTPServer):
    """Threaded server that refuses to share its port.

    On Windows, SO_REUSEADDR (Python's default for HTTPServer) lets a second copy bind the same port while an
    old copy keeps answering requests, so code updates silently never take effect. Use exclusive binding there.
    """
    daemon_threads = True
    allow_reuse_address = os.name != "nt"

    def server_bind(self):
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def running_instance(port):
    """Return the /api/health payload of a Vendora server already listening on `port`, else None."""
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=1.5) as r:
            data = json.loads(r.read() or b"{}")
            return data if isinstance(data, dict) else {"status": "unknown"}
    except Exception:
        return None


def run(port=PORT):
    other = running_instance(port)
    if other:
        sys.exit(f"❌ Another copy of Vendora AI (version {other.get('version', 'older than 1.4')}) is already running "
                 f"on port {port}.\n   Close that window/terminal (or end the python process) and start again.")
    init_db()
    server = VendoraServer(("0.0.0.0", port), VendoraHandler)
    print(f"🚀 Vendora AI {APP_VERSION} API running on http://localhost:{port}", flush=True)
    print(f"🚀 Vendora AI API running on http://localhost:{port}", flush=True)
    print(f"   Demo accounts: {'on (VENDORA_DEMO=1)' if config.DEMO else 'off'}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n🛑 Server stopped")
    finally:
        server.server_close()


# Give the ATS/HR module access to the shared helpers defined above
import types as _types  # noqa: E402
_bound = _types.SimpleNamespace(**{k: v for k, v in globals().items() if not k.startswith("__")})
for _m in (hrats, ops, ats2, hr2, sgc):
    _m.bind(_bound)


if __name__ == "__main__":
    run()
