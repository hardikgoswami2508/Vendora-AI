"""
Vendora AI 1.6.0 - platform foundation.

Settings, email outbox with optional SMTP delivery, in-app notifications (with email copies),
field-level audit trail, data privacy (consent, retention, export, anonymisation, requests)
and password flows (forced change, forgot and reset).
"""
import base64
import hashlib
import json
import re
import secrets
import smtplib
import ssl
import threading
import time
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

import rbac
import security

X = None             # index module (bound at import end of index.py)
NOT_HANDLED = object()
HOOKS = []           # extra after-request hooks registered by ats2 / hr2


def bind(module):
    global X
    X = module


# ════════════════════════════════════════════════════════════════════════════
# Schema
# ════════════════════════════════════════════════════════════════════════════
SCHEMA = """
CREATE TABLE IF NOT EXISTS app_settings (key TEXT PRIMARY KEY, value TEXT, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, type TEXT, title TEXT NOT NULL, body TEXT,
    link_page TEXT, link_id INTEGER, dedupe_key TEXT, read_at DATETIME, created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_notif_user ON notifications(user_id, read_at);
CREATE TABLE IF NOT EXISTS email_outbox (
    id INTEGER PRIMARY KEY AUTOINCREMENT, to_email TEXT NOT NULL, to_name TEXT, cc TEXT, subject TEXT NOT NULL,
    body_text TEXT, body_html TEXT, attachments TEXT, status TEXT DEFAULT 'queued', attempts INTEGER DEFAULT 0,
    error TEXT, category TEXT, candidate_id INTEGER, employee_id INTEGER, related TEXT, created_by INTEGER,
    created_by_name TEXT, created_at DATETIME DEFAULT CURRENT_TIMESTAMP, sent_at DATETIME
);
CREATE INDEX IF NOT EXISTS ix_outbox_status ON email_outbox(status);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT, at DATETIME DEFAULT CURRENT_TIMESTAMP, user_id INTEGER, user_name TEXT,
    role TEXT, ip TEXT, action TEXT NOT NULL, entity TEXT, entity_id INTEGER, entity_label TEXT, changes TEXT, detail TEXT
);
CREATE INDEX IF NOT EXISTS ix_audit_entity ON audit_log(entity, entity_id);
CREATE TABLE IF NOT EXISTS privacy_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT, request_type TEXT NOT NULL, name TEXT, email TEXT, details TEXT,
    status TEXT DEFAULT 'open', source TEXT, candidate_id INTEGER, handled_by INTEGER, handled_by_name TEXT,
    handled_at DATETIME, resolution_note TEXT, due_date TEXT, created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS password_resets (
    id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, token_hash TEXT NOT NULL, expires REAL NOT NULL,
    used INTEGER DEFAULT 0, created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS login_attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT, ip TEXT, success INTEGER, at REAL
);
CREATE TABLE IF NOT EXISTS email_templates (
    id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT UNIQUE, name TEXT NOT NULL, category TEXT, subject TEXT NOT NULL,
    body TEXT NOT NULL, is_system INTEGER DEFAULT 0, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
"""

DEFAULT_SETTINGS = {
    "company": {"name": "Vendora Staffing Pvt. Ltd.", "address": "Ahmedabad, Gujarat, India", "website": "",
                "email": "", "phone": "", "signatory_name": "Kavita Desai", "signatory_title": "HR Manager",
                "public_base_url": "http://localhost:3000", "utc_offset": "+05:30"},
    "smtp": {"enabled": False, "host": "", "port": 587, "security": "starttls", "username": "", "password": "",
             "from_email": "", "from_name": "Vendora AI"},
    "notifications": {"email_copies": True},
    "privacy": {"retention_months": 24, "auto_anonymise": False, "request_due_days": 30,
                "notice_version": "2026-11-27",  # changes automatically whenever the consent text or notice is edited
                "careers_consent_text": ("I agree that my personal data and CV will be processed to assess my application "
                                         "for this and similar roles, and kept for up to 24 months unless I ask for it to be deleted."),
                "privacy_notice": ("We collect the details you provide (name, contact details, CV and cover note) to assess your "
                                   "application. Your data is accessible only to our recruitment team and, where relevant, the "
                                   "hiring client. We keep it for up to 24 months after your last interaction, then anonymise it. "
                                   "You can ask us at any time for a copy of your data, a correction, or its deletion using the form "
                                   "on the careers page.")},
    "ats": {"ack_email_on_apply": True, "requisition_required": False, "offer_link_days": 14},
    "offer_letter": {"template": (
        "Dear {{candidate_name}},\n\n"
        "We are pleased to offer you the position of {{job_title}} with {{company_name}}"
        "{{client_clause}}.\n\n"
        "Employment type: {{offer_type}}\n"
        "Compensation: {{compensation}}\n"
        "Joining date: {{joining_date}}\n\n"
        "{{offer_notes}}\n\n"
        "This offer is subject to satisfactory verification of your documents and background. "
        "Please confirm your acceptance by {{response_deadline}} using the secure link provided with this letter.\n\n"
        "We look forward to welcoming you to the team.\n\n"
        "Yours sincerely,")},
    "leave_policy": {"prorate_joiners": True, "carry_from_year": None, "types": {
        "casual": {"allocation": 8, "carry_forward": 0},
        "sick": {"allocation": 8, "carry_forward": 0},
        "earned": {"allocation": 15, "carry_forward": 15},
        "unpaid": {"allocation": None, "carry_forward": 0}}},
    "invoice": {"prefix": "INV", "tax_label": "GST", "tax_pct": 18, "payment_terms_days": 30, "bank_details": "",
                "footer": "Thank you for your business."},
}

SYSTEM_TEMPLATES = [
    ("application_ack", "Application acknowledgement", "Candidate",
     "We received your application for {{job_title}}",
     "Dear {{candidate_first_name}},\n\nThank you for applying for the {{job_title}} role. Our team will review your "
     "profile and contact you if it matches the requirement.\n\nYour reference: {{reference}}\n\nBest regards,\n{{company_name}}"),
    ("interview_invite", "Interview invitation", "Candidate",
     "Interview invitation: {{job_title}} ({{interview_type}})",
     "Dear {{candidate_first_name}},\n\nWe would like to invite you to a {{interview_type}} interview for the {{job_title}} role.\n\n"
     "Date: {{interview_date}}\nTime: {{interview_time}}\nMode: {{interview_mode}}\nMeeting link: {{meeting_link}}\n\n"
     "A calendar invite is attached. Please let us know if you need to reschedule.\n\nBest regards,\n{{sender_name}}\n{{company_name}}"),
    ("shortlisted", "Shortlisted update", "Candidate",
     "Update on your application for {{job_title}}",
     "Dear {{candidate_first_name}},\n\nGood news: your profile has been shortlisted for the {{job_title}} role. "
     "We will be in touch shortly about the next steps.\n\nBest regards,\n{{sender_name}}\n{{company_name}}"),
    ("rejection", "Application not progressed", "Candidate",
     "Your application for {{job_title}}",
     "Dear {{candidate_first_name}},\n\nThank you for your interest in the {{job_title}} role and for the time you invested. "
     "After careful consideration, we will not be progressing your application at this time.\n\n"
     "We will keep your profile on file and may contact you about future roles that match your experience.\n\n"
     "Best regards,\n{{sender_name}}\n{{company_name}}"),
    ("offer_letter", "Offer letter", "Candidate",
     "Your offer from {{company_name}}: {{job_title}}",
     "Dear {{candidate_first_name}},\n\nCongratulations! Please find your offer letter for the {{job_title}} role at the secure "
     "link below. You can review and accept it online.\n\n{{offer_link}}\n\nThe link is valid until {{response_deadline}}.\n\n"
     "Best regards,\n{{sender_name}}\n{{company_name}}"),
    ("general", "General message", "Candidate", "{{job_title}}",
     "Dear {{candidate_first_name}},\n\n\n\nBest regards,\n{{sender_name}}\n{{company_name}}"),
]


def _add_cols(c, table, cols):
    have = {r[1] for r in c.execute(f"PRAGMA table_info({table})").fetchall()}
    for col, ddl in cols:
        if col not in have:
            c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")


def migrate(conn):
    c = conn.cursor()
    c.executescript(SCHEMA)
    _add_cols(c, "users", [("must_change_password", "INTEGER DEFAULT 0"), ("email_notifications", "INTEGER DEFAULT 1")])
    _add_cols(c, "candidates", [("consent_at", "DATETIME"), ("consent_source", "TEXT"), ("consent_text", "TEXT"),
                                ("consent_ip", "TEXT"), ("anonymised_at", "DATETIME"), ("consent_notice_version", "TEXT")])
    c.execute("""CREATE TABLE IF NOT EXISTS privacy_notice_versions (
                 version TEXT PRIMARY KEY, consent_text TEXT, privacy_notice TEXT, created_at DATETIME DEFAULT CURRENT_TIMESTAMP)""")
    # Careers consents recorded before notice versions existed: label them honestly rather than guess a version
    c.execute("UPDATE candidates SET consent_notice_version='unversioned' WHERE consent_source='careers' AND consent_notice_version IS NULL")
    for key, name, cat, subject, body in SYSTEM_TEMPLATES:
        if not c.execute("SELECT 1 FROM email_templates WHERE key=?", (key,)).fetchone():
            c.execute("INSERT INTO email_templates (key, name, category, subject, body, is_system) VALUES (?,?,?,?,?,1)",
                      (key, name, cat, subject, body))
    # Existing candidates: record how consent was obtained, so the privacy register is complete
    c.execute("""UPDATE candidates SET consent_source=COALESCE(consent_source, CASE WHEN source='careers' THEN 'careers'
                 WHEN source='vendor' THEN 'vendor' ELSE 'recruiter' END), consent_at=COALESCE(consent_at, created_at)
                 WHERE consent_source IS NULL""")
    start_worker()


# ════════════════════════════════════════════════════════════════════════════
# Settings
# ════════════════════════════════════════════════════════════════════════════
_settings_cache = {"at": 0, "data": None}


def _merge(base, over):
    out = dict(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def settings(conn=None, fresh=False):
    if not fresh and _settings_cache["data"] and time.time() - _settings_cache["at"] < 5:
        return _settings_cache["data"]
    own = conn is None
    conn = conn or X.get_db()
    try:
        rows = conn.execute("SELECT key, value FROM app_settings").fetchall()
    finally:
        if own:
            conn.close()
    stored = {}
    for r in rows:
        try:
            stored[r["key"]] = json.loads(r["value"])
        except (TypeError, ValueError):
            pass
    data = _merge(DEFAULT_SETTINGS, stored)
    _settings_cache.update(at=time.time(), data=data)
    return data


def record_notice_version(conn, privacy):
    """Keep the consent statement and privacy notice under their version, so each consent traces to the text shown."""
    version = privacy.get("notice_version")
    if version:
        conn.execute("INSERT OR IGNORE INTO privacy_notice_versions (version, consent_text, privacy_notice) VALUES (?,?,?)",
                     (version, privacy.get("careers_consent_text"), privacy.get("privacy_notice")))


def save_settings(conn, section, values):
    cur = settings(conn, fresh=True).get(section, {})
    merged = _merge(cur, values) if isinstance(cur, dict) and isinstance(values, dict) else values
    conn.execute("INSERT OR REPLACE INTO app_settings (key, value, updated_at) VALUES (?,?,CURRENT_TIMESTAMP)",
                 (section, json.dumps(merged)))
    _settings_cache["data"] = None


def public_settings(st):
    """Settings for the admin screen: the SMTP password is never sent back."""
    out = json.loads(json.dumps(st))
    out["smtp"]["password_set"] = bool(st["smtp"].get("password"))
    out["smtp"]["password"] = ""
    return out


def base_url():
    return (settings()["company"].get("public_base_url") or "http://localhost:3000").rstrip("/")


def utc_offset_minutes():
    m = re.match(r"^([+-])(\d{1,2}):?(\d{2})$", str(settings()["company"].get("utc_offset") or "+05:30").strip())
    if not m:
        return 330
    v = int(m.group(2)) * 60 + int(m.group(3))
    return v if m.group(1) == "+" else -v


# ════════════════════════════════════════════════════════════════════════════
# Email outbox and SMTP worker
# ════════════════════════════════════════════════════════════════════════════
def text_to_html(text):
    esc = lambda s: (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
    paras = [p for p in re.split(r"\n\s*\n", text or "")]
    body = "".join(f"<p>{esc(p).replace(chr(10), '<br>')}</p>" for p in paras)
    body = re.sub(r"(https?://[^\s<]+)", r'<a href="\1">\1</a>', body)
    return (f'<div style="font-family:Arial,Helvetica,sans-serif;font-size:14px;line-height:1.6;color:#1e2a4a">{body}</div>')


def enqueue_email(conn, to_email, subject, body_text, body_html=None, to_name=None, cc=None, attachments=None,
                  category=None, candidate_id=None, employee_id=None, related=None, session=None):
    """Store an email in the outbox. It is delivered by the worker when SMTP is configured."""
    to_email = (to_email or "").strip()
    if not to_email or "@" not in to_email:
        return None
    st = settings(conn)
    status = "queued" if st["smtp"].get("enabled") and st["smtp"].get("host") else "logged"
    cur = conn.execute("""INSERT INTO email_outbox (to_email, to_name, cc, subject, body_text, body_html, attachments, status,
        category, candidate_id, employee_id, related, created_by, created_by_name) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                       (to_email, to_name, cc, subject[:300], body_text, body_html or text_to_html(body_text),
                        json.dumps(attachments or []), status, category, candidate_id, employee_id, related,
                        (session or {}).get("user_id"), (session or {}).get("name")))
    if status == "queued":
        _wake.set()
        # The row is committed when the request finishes; wake the worker again shortly after so it
        # does not miss the new email and wait for its 10 second poll
        t = threading.Timer(0.8, _wake.set)
        t.daemon = True
        t.start()
    return cur.lastrowid


def _build_message(st, row):
    msg = EmailMessage()
    sender = st["smtp"].get("from_email") or st["smtp"].get("username")
    msg["From"] = formataddr((st["smtp"].get("from_name") or st["company"].get("name") or "Vendora AI", sender))
    msg["To"] = formataddr((row["to_name"] or "", row["to_email"]))
    if row["cc"]:
        msg["Cc"] = row["cc"]
    msg["Subject"] = row["subject"]
    msg["Message-ID"] = make_msgid(domain=(sender.split("@")[-1] if sender and "@" in sender else "vendora.local"))
    msg.set_content(row["body_text"] or "")
    msg.add_alternative(row["body_html"] or text_to_html(row["body_text"] or ""), subtype="html")
    for a in json.loads(row["attachments"] or "[]"):
        maintype, _, subtype = (a.get("mime") or "application/octet-stream").partition("/")
        params = {}
        if ";" in subtype:
            subtype, _, rest = subtype.partition(";")
            for kv in rest.split(";"):
                if "=" in kv:
                    k, v = kv.split("=", 1)
                    params[k.strip()] = v.strip()
        msg.add_attachment(base64.b64decode(a.get("content_b64") or ""), maintype=maintype, subtype=subtype.strip(),
                           filename=a.get("filename") or "attachment", params=params or None)
    return msg, sender


def smtp_send(st, row):
    sm = st["smtp"]
    msg, sender = _build_message(st, row)
    host, port, sec = sm.get("host"), int(sm.get("port") or 587), sm.get("security") or "starttls"
    ctx = ssl.create_default_context()
    if sec == "ssl":
        server = smtplib.SMTP_SSL(host, port, timeout=20, context=ctx)
    else:
        server = smtplib.SMTP(host, port, timeout=20)
    try:
        server.ehlo()
        if sec == "starttls":
            server.starttls(context=ctx)
            server.ehlo()
        if sm.get("username"):
            server.login(sm["username"], sm.get("password") or "")
        recipients = [row["to_email"]] + [x.strip() for x in (row["cc"] or "").split(",") if x.strip()]
        server.send_message(msg, from_addr=sender, to_addrs=recipients)
    finally:
        try:
            server.quit()
        except Exception:
            pass


_wake = threading.Event()
_worker = {"thread": None}


def _worker_loop():
    while True:
        _wake.wait(timeout=10)
        _wake.clear()
        try:
            conn = X.get_db()
            try:
                st = settings(conn, fresh=True)
                if not (st["smtp"].get("enabled") and st["smtp"].get("host")):
                    continue
                rows = conn.execute("SELECT * FROM email_outbox WHERE status='queued' AND attempts < 3 ORDER BY id LIMIT 20").fetchall()
                for row in rows:
                    try:
                        smtp_send(st, row)
                        conn.execute("UPDATE email_outbox SET status='sent', sent_at=CURRENT_TIMESTAMP, error=NULL, attempts=attempts+1 WHERE id=?", (row["id"],))
                    except Exception as e:  # network, auth, refused recipient
                        attempts = row["attempts"] + 1
                        conn.execute("UPDATE email_outbox SET attempts=?, error=?, status=? WHERE id=?",
                                     (attempts, str(e)[:500], "failed" if attempts >= 3 else "queued", row["id"]))
                    conn.commit()
            finally:
                conn.close()
        except Exception as e:  # pragma: no cover
            print("email worker:", repr(e), flush=True)


def start_worker():
    if _worker["thread"] and _worker["thread"].is_alive():
        return
    t = threading.Thread(target=_worker_loop, daemon=True, name="vendora-email")
    _worker["thread"] = t
    t.start()


# ════════════════════════════════════════════════════════════════════════════
# Templates
# ════════════════════════════════════════════════════════════════════════════
def render(text, ctx):
    return re.sub(r"\{\{\s*([a-z_]+)\s*\}\}", lambda m: str(ctx.get(m.group(1), "") if ctx.get(m.group(1)) is not None else ""), text or "")


def fmt_date(d):
    try:
        return date.fromisoformat(str(d)[:10]).strftime("%d %B %Y")
    except (TypeError, ValueError):
        return str(d or "")


def candidate_context(conn, cid, session=None, extra=None):
    c = conn.execute("""SELECT c.*, r.title AS req_title, r.client AS req_client FROM candidates c
                        LEFT JOIN requirements r ON r.id=c.requirement_id WHERE c.id=?""", (cid,)).fetchone()
    st = settings(conn)
    ctx = {"company_name": st["company"].get("name"), "sender_name": (session or {}).get("name") or st["company"].get("name"),
           "recruiter_name": (session or {}).get("name") or ""}
    if c:
        ctx.update(candidate_name=c["name"], candidate_first_name=(c["name"] or "").split(" ")[0], candidate_email=c["email"],
                   job_title=c["req_title"] or c["role"] or "the role", client=c["req_client"] or "",
                   reference=f"APP-{c['id']:05d}")
    iv = conn.execute("""SELECT * FROM interviews WHERE candidate_id=? AND status IN ('scheduled','pending')
                         ORDER BY interview_date LIMIT 1""", (cid,)).fetchone()
    if iv:
        ctx.update(interview_date=fmt_date(iv["interview_date"]), interview_time=iv["interview_time"] or "",
                   interview_type=iv["interview_type"] or "", interview_mode=iv["mode"] or "",
                   meeting_link=(iv["meeting_link"] if "meeting_link" in iv.keys() else "") or "Shared separately")
    ctx.update(extra or {})
    return ctx


# ════════════════════════════════════════════════════════════════════════════
# Notifications
# ════════════════════════════════════════════════════════════════════════════
def users_with(conn, perm, exclude=None):
    roles = [r for r, perms in rbac.ROLE_PERMS.items() if perm in perms]
    if not roles:
        return []
    q = f"SELECT id FROM users WHERE active=1 AND role IN ({','.join('?' * len(roles))})"
    return [r["id"] for r in conn.execute(q, roles).fetchall() if r["id"] != exclude]


def users_with_role(conn, *roles, exclude=None):
    q = f"SELECT id FROM users WHERE active=1 AND role IN ({','.join('?' * len(roles))})"
    return [r["id"] for r in conn.execute(q, roles).fetchall() if r["id"] != exclude]


def user_for_employee(conn, eid):
    r = conn.execute("SELECT id FROM users WHERE employee_id=? AND active=1", (eid,)).fetchone() if eid else None
    return r["id"] if r else None


PAGE_FOR = {"offer": "offers", "leave": "leave", "timesheet": "timesheets", "interview": "interviews", "candidate": "candidates",
            "requisition": "requisitions", "document": "employees", "employee": "employees", "placement": "placements",
            "privacy": "privacy", "invoice": "invoices", "offboarding": "offboarding", "profile": "myprofile"}


def notify(conn, user_ids, ntype, title, body="", link_page=None, link_id=None, dedupe_key=None, email=True):
    """Create in-app notifications (and email copies for users who keep them switched on)."""
    ids = sorted({u for u in (user_ids or []) if u})
    if not ids:
        return
    st = settings(conn)
    for uid in ids:
        if dedupe_key and conn.execute("SELECT 1 FROM notifications WHERE user_id=? AND dedupe_key=?", (uid, dedupe_key)).fetchone():
            continue
        conn.execute("""INSERT INTO notifications (user_id, type, title, body, link_page, link_id, dedupe_key)
                        VALUES (?,?,?,?,?,?,?)""", (uid, ntype, title[:200], (body or "")[:1000],
                                                    link_page or PAGE_FOR.get(ntype), link_id, dedupe_key))
        if email and st["notifications"].get("email_copies", True):
            u = conn.execute("SELECT name, email, email_notifications FROM users WHERE id=?", (uid,)).fetchone()
            if u and u["email_notifications"] != 0:
                link = f"{base_url()}/#{link_page or PAGE_FOR.get(ntype) or 'dashboard'}"
                enqueue_email(conn, u["email"], f"[{st['company'].get('name') or 'Vendora AI'}] {title}",
                              f"Hello {u['name']},\n\n{title}\n\n{body or ''}\n\nOpen Vendora AI: {link}\n\n"
                              "You receive this email because notification emails are switched on in your profile settings.",
                              to_name=u["name"], category="notification")


def hm_of_requirement(conn, rid):
    r = conn.execute("SELECT hiring_manager_id FROM requirements WHERE id=?", (rid,)).fetchone() if rid else None
    return r["hiring_manager_id"] if r else None


def notify_new_candidate(conn, cid, how, actor=None):
    c = conn.execute("SELECT c.*, r.title AS req_title, v.name AS vendor_name FROM candidates c LEFT JOIN requirements r ON r.id=c.requirement_id "
                     "LEFT JOIN vendors v ON v.id=c.vendor_id WHERE c.id=?", (cid,)).fetchone()
    if not c:
        return
    who = users_with_role(conn, "recruiter", exclude=actor) or users_with_role(conn, "admin", exclude=actor)
    hm = hm_of_requirement(conn, c["requirement_id"])
    src = {"careers": "applied on the careers page", "vendor": f"submitted by {c['vendor_name'] or 'a vendor'}"}.get(how, "added")
    notify(conn, who + ([hm] if hm and hm != actor else []), "candidate", f"New candidate: {c['name']}",
           f"{c['name']} {src} for {c['req_title'] or 'no specific requirement'}.", "candidates", cid)


# ════════════════════════════════════════════════════════════════════════════
# Audit trail
# ════════════════════════════════════════════════════════════════════════════
ENTITY_TABLES = {"vendors": "vendors", "requirements": "requirements", "candidates": "candidates", "interviews": "interviews",
                 "offers": "offers", "employees": "employees", "placements": "placements", "users": "users",
                 "leaves": "leaves", "timesheets": "timesheets", "onboarding": "onboarding_tasks",
                 "requisitions": "requisitions", "invoices": "invoices", "holidays": "holidays", "clients": "clients",
                 "email-templates": "email_templates", "documents": "employee_documents", "offboarding": "offboarding",
                 "offboarding-tasks": "offboarding_tasks", "outbox": "email_outbox",
                 "leave-adjustments": "leave_adjustments"}
SKIP_FIELDS = {"updated_at", "password_hash", "cv_text", "letter_html", "sign_token", "body_html", "attachments", "created_at",
               "stage_changed_at", "last_login"}
SECRET_KEYS = re.compile(r"password|content|token|secret", re.I)


def _label(row):
    if not row:
        return None
    for k in ("name", "title", "candidate_name", "employee_name", "subject", "number", "client", "email"):
        if k in row and row[k]:
            return str(row[k])[:120]
    return None


def _row(conn, table, rid):
    if not table or rid is None:
        return None
    try:
        r = conn.execute(f"SELECT * FROM {table} WHERE id=?", (rid,)).fetchone()
    except Exception:
        return None
    return dict(r) if r else None


def _short(v):
    if v is None:
        return None
    s = str(v)
    return s if len(s) <= 300 else s[:297] + "..."


def diff(before, after):
    out = {}
    keys = set((before or {}).keys()) | set((after or {}).keys())
    for k in sorted(keys):
        if k in SKIP_FIELDS:
            continue
        a, b = (before or {}).get(k), (after or {}).get(k)
        if a != b:
            if k == "ai_assessment":
                out[k] = ["(previous assessment)", "(new assessment)"]
            else:
                out[k] = [_short(a), _short(b)]
    return out


def safe_body(body):
    out = {}
    for k, v in (body or {}).items():
        if SECRET_KEYS.search(k):
            out[k] = "(hidden)"
        elif isinstance(v, (dict, list)):
            out[k] = _short(json.dumps(v))
        else:
            out[k] = _short(v)
    return out


def audit(conn, session, action, entity=None, entity_id=None, label=None, changes=None, detail=None, ip=None):
    s = session or {}
    conn.execute("""INSERT INTO audit_log (user_id, user_name, role, ip, action, entity, entity_id, entity_label, changes, detail)
                    VALUES (?,?,?,?,?,?,?,?,?,?)""",
                 (s.get("user_id"), s.get("name"), s.get("role"), ip, action, entity, entity_id, label,
                  json.dumps(changes) if changes else None, _short(json.dumps(detail)) if isinstance(detail, (dict, list)) else _short(detail)))


def parse_target(method, path, session):
    parts = path.split("/")
    if path == "/api/me" or path == "/api/me/preferences":
        return "users", "users", session.get("user_id"), "update"
    if path == "/api/settings":
        return "settings", None, None, "update"
    if len(parts) >= 3:
        ent = parts[2]
        table = ENTITY_TABLES.get(ent)
        if len(parts) >= 4 and parts[3].isdigit():
            action = parts[4] if len(parts) >= 5 else {"PATCH": "update", "DELETE": "delete", "POST": "update"}.get(method)
            if ent == "my" and len(parts) >= 5:
                return None
            return ent, table, int(parts[3]), action
        if len(parts) == 3:
            return ent, table, None, "create"
        if len(parts) >= 4:
            return ent, table, None, parts[3]
    return None


def before_snapshot(conn, method, path, session):
    if method not in ("POST", "PATCH", "DELETE"):
        return None
    t = parse_target(method, path, session)
    if not t:
        return None
    ent, table, rid, action = t
    snap = _row(conn, table, rid)
    if ent == "settings":
        snap = public_settings(settings(conn, fresh=True))
    return {"ent": ent, "table": table, "id": rid, "action": action, "row": snap}


AUDIT_SKIP_PATHS = re.compile(r"^/api/(notifications/read|interviews/check-clash|invoices/preview|email-templates/\d+/render|me/preferences)$")


def record_request(conn, session, method, path, body, before, result, ip):
    if method == "GET":
        m = re.match(r"^/api/candidates/(\d+)/cv$", path)
        if m:
            audit(conn, session, "download_cv", "candidates", int(m.group(1)), ip=ip)
        m = re.match(r"^/api/privacy/candidates/(\d+)/export$", path)
        if m:
            audit(conn, session, "privacy_export", "candidates", int(m.group(1)), ip=ip)
        m = re.match(r"^/api/documents/(\d+)/file$", path)
        if m:
            audit(conn, session, "download_document", "documents", int(m.group(1)), ip=ip)
        return
    if not before or AUDIT_SKIP_PATHS.match(path):
        return
    res = result[0] if isinstance(result, tuple) else result
    ent, table, rid = before["ent"], before["table"], before["id"]
    action = before["action"]
    after = None
    if rid is None and isinstance(res, dict):
        rid = res.get("id") if isinstance(res.get("id"), int) else None
        if rid is None and isinstance(res.get("candidate"), dict):
            rid = res["candidate"].get("id")
    if ent == "settings":
        after = public_settings(settings(conn, fresh=True))
        changes = {}
        for sec in after:
            d = diff(before["row"].get(sec) if isinstance(before["row"].get(sec), dict) else {},
                     after[sec] if isinstance(after[sec], dict) else {})
            for k, v in d.items():
                changes[f"{sec}.{k}"] = v
        audit(conn, session, "update", "settings", None, "Platform settings", changes or None, ip=ip)
        return
    if method != "DELETE":
        after = _row(conn, table, rid)
    changes = None if method == "DELETE" else (diff(before["row"], after) or None)
    label = _label(after) or _label(before["row"])
    detail = None if (changes and action in ("update", "create")) else (safe_body(body) or None)
    audit(conn, session, action or method.lower(), ent, rid, label, changes or None, detail, ip)


# ════════════════════════════════════════════════════════════════════════════
# Data privacy
# ════════════════════════════════════════════════════════════════════════════
def retention_due(conn):
    months = int(settings(conn)["privacy"].get("retention_months") or 24)
    cutoff = (datetime.utcnow() - timedelta(days=months * 30.4)).strftime("%Y-%m-%d %H:%M:%S")
    return [dict(r) for r in conn.execute("""SELECT c.id, c.name, c.stage, c.source, c.updated_at, c.created_at, r.title AS req_title
        FROM candidates c LEFT JOIN requirements r ON r.id=c.requirement_id
        WHERE c.anonymised_at IS NULL AND COALESCE(c.stage,'') != 'hired'
        AND NOT EXISTS (SELECT 1 FROM employees e WHERE e.candidate_id=c.id)
        AND NOT EXISTS (SELECT 1 FROM offers o WHERE o.candidate_id=c.id AND o.status IN ('pending_approval','approved','sent'))
        AND COALESCE(c.updated_at, c.created_at) < ? ORDER BY c.updated_at""", (cutoff,)).fetchall()]


def anonymise_candidate(conn, cid, session, reason, ip=None):
    c = conn.execute("SELECT * FROM candidates WHERE id=?", (cid,)).fetchone()
    if not c:
        raise X.ApiError("Candidate not found", 404)
    if c["anonymised_at"]:
        raise X.ApiError("This candidate is already anonymised")
    if conn.execute("SELECT 1 FROM employees WHERE candidate_id=? AND status!='exited'", (cid,)).fetchone():
        raise X.ApiError("This candidate is a current employee. Employee records follow the HR retention rules, not candidate rules.")
    if c["cv_file"]:
        try:
            X.remove_cv_file(c["cv_file"])
        except Exception:
            pass
    conn.execute("""UPDATE candidates SET name=?, email=NULL, phone=NULL, location=NULL, salary=NULL, notes=NULL, cv_file=NULL,
                    cv_filename=NULL, cv_text=NULL, ai_assessment=NULL, consent_ip=NULL, anonymised_at=CURRENT_TIMESTAMP,
                    updated_at=CURRENT_TIMESTAMP WHERE id=?""", (f"Anonymised candidate #{cid}", cid))
    conn.execute("DELETE FROM candidate_notes WHERE candidate_id=?", (cid,))
    conn.execute("UPDATE stage_history SET note=NULL WHERE candidate_id=?", (cid,))
    conn.execute("UPDATE scorecards SET comments=NULL WHERE candidate_id=?", (cid,))
    conn.execute("UPDATE interviews SET notes=NULL, feedback=NULL WHERE candidate_id=?", (cid,))
    conn.execute("UPDATE offers SET notes=NULL, letter_html=NULL, signed_name=NULL, signed_ip=NULL, signed_ua=NULL WHERE candidate_id=?", (cid,))
    conn.execute("""UPDATE email_outbox SET to_email='redacted@anonymised.invalid', to_name=NULL, body_text='[redacted]',
                    body_html='[redacted]', attachments='[]' WHERE candidate_id=?""", (cid,))
    conn.execute("UPDATE privacy_requests SET candidate_id=? WHERE candidate_id=?", (cid, cid))
    audit(conn, session, "anonymise", "candidates", cid, f"Candidate #{cid}", detail={"reason": reason}, ip=ip)
    X.log_activity(conn, "updated", "candidate", cid, f"Candidate #{cid} anonymised ({reason})", (session or {}).get("user_id"))


def candidate_export(conn, cid):
    c = conn.execute("SELECT * FROM candidates WHERE id=?", (cid,)).fetchone()
    if not c:
        raise X.ApiError("Candidate not found", 404)
    q = lambda sql: [dict(r) for r in conn.execute(sql, (cid,)).fetchall()]
    cand = dict(c)
    cand.pop("cv_file", None)
    for k in ("ai_assessment",):
        try:
            cand[k] = json.loads(cand[k]) if cand.get(k) else None
        except ValueError:
            pass
    return {"exported_at": datetime.now().isoformat(timespec="seconds"),
            "controller": settings(conn)["company"].get("name"),
            "candidate": cand,
            "stage_history": q("SELECT from_stage, to_stage, note, user_name, created_at FROM stage_history WHERE candidate_id=? ORDER BY id"),
            "notes": q("SELECT body, user_name, created_at FROM candidate_notes WHERE candidate_id=? ORDER BY id"),
            "interviews": q("SELECT interview_type, interview_date, interview_time, mode, status, feedback FROM interviews WHERE candidate_id=?"),
            "scorecards": q("SELECT technical, communication, problem_solving, culture_fit, recommendation, comments, created_at FROM scorecards WHERE candidate_id=?"),
            "offers": q("SELECT offer_type, compensation, compensation_unit, currency, joining_date, status, signed_name, signed_at FROM offers WHERE candidate_id=?"),
            "communications": q("SELECT to_email, subject, body_text, status, created_at FROM email_outbox WHERE candidate_id=? ORDER BY id"),
            "privacy_requests": q("SELECT request_type, status, created_at, resolution_note FROM privacy_requests WHERE candidate_id=?")}


def daily_checks(conn):
    """Runs at most once a day (triggered when notifications are read): reminders and retention."""
    today = date.today().isoformat()
    row = conn.execute("SELECT value FROM app_meta WHERE key='daily_checks'").fetchone()
    if row and row["value"] == today:
        return
    conn.execute("INSERT OR REPLACE INTO app_meta (key, value) VALUES ('daily_checks', ?)", (today,))
    hr_users = users_with(conn, "hr.write")
    # Contracts ending within 30 days
    for p in conn.execute("""SELECT p.id, p.client, p.end_date, e.name FROM placements p LEFT JOIN employees e ON e.id=p.employee_id
                             WHERE p.status='active' AND p.end_date BETWEEN date('now') AND date('now','+30 day')""").fetchall():
        notify(conn, hr_users, "placement", f"Contract ending: {p['name'] or 'Consultant'} at {p['client']}",
               f"The contract ends on {fmt_date(p['end_date'])}. Plan an extension or replacement.", "placements", p["id"],
               dedupe_key=f"contract_end:{p['id']}:{p['end_date']}")
    # Interviews tomorrow: remind the panel member and the hiring manager
    for i in conn.execute("""SELECT i.id, i.interview_time, i.interview_type, i.interviewer_user_id, c.name AS cand, r.hiring_manager_id
                             FROM interviews i LEFT JOIN candidates c ON c.id=i.candidate_id LEFT JOIN requirements r ON r.id=i.requirement_id
                             WHERE i.status IN ('scheduled','pending') AND i.interview_date=date('now','+1 day')""").fetchall():
        notify(conn, [i["interviewer_user_id"], i["hiring_manager_id"]], "interview", f"Interview tomorrow: {i['cand'] or 'candidate'}",
               f"{i['interview_type']} interview at {i['interview_time'] or 'TBD'}.", "interviews", i["id"], dedupe_key=f"iv_tomorrow:{i['id']}")
    # Overdue onboarding tasks that the new joiner must complete
    try:
        for t in conn.execute("""SELECT t.id, t.title, t.employee_id FROM onboarding_tasks t JOIN employees e ON e.id=t.employee_id
                                 WHERE t.owner='employee' AND t.done=0 AND t.due_date < date('now') AND e.status='onboarding'""").fetchall():
            eu = user_for_employee(conn, t["employee_id"])
            if eu:
                notify(conn, [eu], "profile", f"Onboarding task overdue: {t['title']}", "Please complete it on your profile.", "myprofile",
                       t["employee_id"], dedupe_key=f"ob_overdue:{t['id']}")
    except Exception:
        pass
    # Documents expiring within 30 days
    try:
        for d in conn.execute("""SELECT d.id, d.doc_type, d.expiry_date, d.employee_id, e.name FROM employee_documents d
                                 JOIN employees e ON e.id=d.employee_id WHERE d.expiry_date BETWEEN date('now') AND date('now','+30 day')
                                 AND d.status!='rejected'""").fetchall():
            emp_user = user_for_employee(conn, d["employee_id"])
            notify(conn, hr_users + ([emp_user] if emp_user else []), "document", f"Document expiring: {d['doc_type']} ({d['name']})",
                   f"Expires on {fmt_date(d['expiry_date'])}. Please upload a renewed copy.", "employees", d["employee_id"],
                   dedupe_key=f"doc_expiry:{d['id']}:{d['expiry_date']}")
    except Exception:
        pass
    # Overdue invoices
    try:
        inv_users = users_with(conn, "invoices.write")
        for i in conn.execute("SELECT id, number, client_name, due_date, total, currency FROM invoices WHERE status='issued' AND due_date < date('now')").fetchall():
            notify(conn, inv_users, "invoice", f"Invoice overdue: {i['number']} ({i['client_name']})",
                   f"{i['currency']} {i['total']:,.2f} was due on {fmt_date(i['due_date'])}.", "invoices", i["id"],
                   dedupe_key=f"inv_overdue:{i['id']}")
    except Exception:
        pass
    # Privacy: retention
    due = retention_due(conn)
    st = settings(conn)
    if due and st["privacy"].get("auto_anonymise"):
        sys_session = {"user_id": None, "name": "Retention policy", "role": "admin"}
        for c in due:
            try:
                anonymise_candidate(conn, c["id"], sys_session, "Retention period ended (automatic)")
            except Exception:
                pass
    elif due:
        notify(conn, users_with(conn, "privacy.manage"), "privacy", f"{len(due)} candidate record(s) past the retention period",
               "Review them on the Data Privacy page and anonymise or keep them.", "privacy", None,
               dedupe_key=f"retention:{today[:7]}:{len(due)}")
    # Privacy requests close to the deadline
    for r in conn.execute("SELECT id, request_type, email, due_date FROM privacy_requests WHERE status IN ('open','in_progress') AND due_date <= date('now','+5 day')").fetchall():
        notify(conn, users_with(conn, "privacy.manage"), "privacy", f"Privacy request due: {r['request_type']} from {r['email']}",
               f"Respond by {fmt_date(r['due_date'])}.", "privacy", r["id"], dedupe_key=f"preq_due:{r['id']}")
    conn.commit()


# ════════════════════════════════════════════════════════════════════════════
# Password and login safety
# ════════════════════════════════════════════════════════════════════════════
# Sign-in throttling. Nothing is locked for good: a wait ends on its own, and a correct password is accepted
# as soon as the wait has passed. Failed attempts are counted over LOCK_WINDOW seconds.
LOCK_WINDOW = 15 * 60
ACCOUNT_FREE_FAILURES = 5      # failed sign-ins for one account before waits start
ACCOUNT_MAX_WAIT = 300         # longest wait for one account, in seconds (it doubles with each failure)
NETWORK_FAILURE_LIMIT = 30     # failed sign-ins from one address before it is paused for the window


def login_wait(conn, email, ip):
    """Seconds the sign-in must wait before its password is checked (0 = no wait)."""
    now = time.time()
    since = now - LOCK_WINDOW
    row = conn.execute("SELECT COUNT(*) AS n, MAX(at) AS last FROM login_attempts WHERE email=? AND success=0 AND at>?",
                       (email, since)).fetchone()
    wait = 0.0
    if row["n"] >= ACCOUNT_FREE_FAILURES:
        delay = min(ACCOUNT_MAX_WAIT, 5 * 2 ** (row["n"] - ACCOUNT_FREE_FAILURES))
        wait = max(wait, row["last"] + delay - now)
    if ip:
        times = [r["at"] for r in conn.execute(
            "SELECT at FROM login_attempts WHERE ip=? AND success=0 AND at>? ORDER BY at DESC LIMIT ?",
            (ip, since, NETWORK_FAILURE_LIMIT)).fetchall()]
        if len(times) >= NETWORK_FAILURE_LIMIT:
            wait = max(wait, times[NETWORK_FAILURE_LIMIT - 1] + LOCK_WINDOW - now)
    return int(wait) + 1 if wait > 0 else 0


def unlock_account(conn, email):
    conn.execute("DELETE FROM login_attempts WHERE email=? AND success=0", (str(email).lower(),))


def record_login(conn, email, ip, success, user=None):
    conn.execute("INSERT INTO login_attempts (email, ip, success, at) VALUES (?,?,?,?)", (email, ip, 1 if success else 0, time.time()))
    if success:
        conn.execute("DELETE FROM login_attempts WHERE email=? AND success=0", (email,))
    conn.execute("DELETE FROM login_attempts WHERE at < ?", (time.time() - 86400 * 30,))
    sess = {"user_id": user["id"], "name": user["name"], "role": user["role"]} if user else {"name": email}
    audit(conn, sess, "login" if success else "login_failed", "users", user["id"] if user else None, email, ip=ip)
    conn.commit()


def make_temp_password():
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"
    return "".join(secrets.choice(alphabet) for _ in range(10))


# ════════════════════════════════════════════════════════════════════════════
# Hooks used by the dispatcher
# ════════════════════════════════════════════════════════════════════════════
def before_request(conn, session, method, path, body):
    """Checks that must run before the main handler."""
    role = session["role"]
    # Vendor partners must confirm the candidate's consent before sharing personal data
    if role == "vendor" and method == "POST" and path in ("/api/candidates", "/api/candidates/upload-cv"):
        if not body.get("consent_confirmed"):
            raise X.ApiError("Please confirm that the candidate agreed to share their details with us (data privacy consent)")
    # Forced password change: block everything except the profile/password endpoints
    if session.get("must_change_password") and not (path in ("/api/me", "/api/me/preferences", "/api/auth/logout",
                                                              "/api/notifications", "/api/meta") ):
        raise X.ApiError("Please change your temporary password before continuing", 403)


def after_request(conn, session, method, path, qs, body, before, result, ip):
    """Audit, notifications and side effects. Never raises."""
    try:
        record_request(conn, session, method, path, body, before, result, ip)
        res = result[0] if isinstance(result, tuple) else result
        _side_effects(conn, session, method, path, body, before, res)
        for hook in HOOKS:
            hook(conn, session, method, path, body, before, res)
        conn.commit()
    except Exception as e:  # pragma: no cover - auditing must never break a request
        print(f"after_request {method} {path}: {e!r}", flush=True)
        try:
            conn.rollback()
        except Exception:
            pass


def _side_effects(conn, s, method, path, body, before, res):
    uid = s["user_id"]
    parts = path.split("/")
    # Password changed on the profile: clear the forced-change flag
    if method == "PATCH" and path == "/api/me" and body.get("password"):
        conn.execute("UPDATE users SET must_change_password=0 WHERE id=?", (uid,))
    # Consent recorded for candidates added by staff or vendors
    if method == "POST" and path in ("/api/candidates", "/api/candidates/upload-cv") and isinstance(res, dict):
        cid = res.get("id") if path == "/api/candidates" else (res.get("candidate") or {}).get("id")
        if cid:
            if s["role"] == "vendor":
                conn.execute("UPDATE candidates SET consent_source='vendor', consent_at=CURRENT_TIMESTAMP, consent_text=? WHERE id=?",
                             ("Consent confirmed by vendor partner " + s["name"], cid))
            elif body.get("consent_confirmed"):
                conn.execute("""UPDATE candidates SET consent_source='recruiter', consent_at=CURRENT_TIMESTAMP, consent_text=?
                                WHERE id=? AND COALESCE(consent_source,'recruiter')='recruiter'""", ("Consent confirmed by " + s["name"], cid))
            else:
                conn.execute("""UPDATE candidates SET consent_source=COALESCE(consent_source,'recruiter'),
                                consent_at=COALESCE(consent_at, CURRENT_TIMESTAMP) WHERE id=?""", (cid,))
            if s["role"] == "vendor" and (res.get("created") if path.endswith("upload-cv") else True):
                notify_new_candidate(conn, cid, "vendor", uid)
    # Offers
    if parts[2:3] == ["offers"] and isinstance(res, dict) and res.get("candidate_id"):
        oid = res.get("id")
        name = res.get("candidate_name") or "candidate"
        prev = (before or {}).get("row") or {}
        new_status = res.get("status")
        if new_status == "pending_approval" and prev.get("status") != "pending_approval":
            notify(conn, [u for u in users_with(conn, "offers.approve") if u != res.get("created_by")], "offer",
                   f"Offer for {name} needs approval", f"{res.get('offer_type')} offer, {res.get('currency') or ''} "
                   f"{res.get('compensation')} {res.get('compensation_unit') or ''}. Raised by {res.get('created_by_name') or s['name']}.",
                   "offers", oid)
        elif new_status in ("approved", "rejected") and prev.get("status") == "pending_approval":
            notify(conn, [res.get("created_by")], "offer", f"Offer for {name} {new_status} by {s['name']}",
                   res.get("decision_note") or "", "offers", oid)
        elif new_status in ("accepted", "declined") and prev.get("status") != new_status:
            notify(conn, [res.get("created_by")] + users_with(conn, "hr.write", exclude=uid), "offer",
                   f"Offer {new_status}: {name}", "Onboarding has started." if new_status == "accepted" else "", "offers", oid)
    # Leave
    if parts[2:3] == ["leaves"] and isinstance(res, dict) and res.get("employee_id"):
        lid, emp = res.get("id"), res.get("employee_name") or "Employee"
        applicant_user = user_for_employee(conn, res["employee_id"])
        if method == "POST" and len(parts) == 3 and res.get("status") == "pending":
            notify(conn, [u for u in users_with(conn, "leave.approve") if u not in (applicant_user,)], "leave",
                   f"Leave request from {emp}", f"{res.get('days')} day(s), {res.get('start_date')} to {res.get('end_date')}. {res.get('reason') or ''}",
                   "leave", lid)
        elif len(parts) == 5 and parts[4] in ("approve", "reject") and applicant_user and applicant_user != uid:
            notify(conn, [applicant_user], "leave", f"Your leave request was {res.get('status')}",
                   f"{res.get('start_date')} to {res.get('end_date')}. {res.get('decision_note') or ''}", "leave", lid)
    # Timesheets
    if parts[2:3] in (["timesheets"], ["my"]) and "timesheets" in path:
        tid = None
        if method == "POST" and isinstance(res, dict) and res.get("status") == "submitted":
            tid = res.get("id")
        if len(parts) == 5 and parts[4] == "submit":
            tid = int(parts[3])
        if tid:
            t = conn.execute("""SELECT t.*, e.name AS emp, p.client FROM timesheets t JOIN placements p ON p.id=t.placement_id
                                LEFT JOIN employees e ON e.id=p.employee_id WHERE t.id=?""", (tid,)).fetchone()
            if t:
                notify(conn, users_with(conn, "timesheets.approve", exclude=uid), "timesheet",
                       f"Timesheet submitted: {t['emp'] or 'Consultant'} ({t['client']})",
                       f"Week of {fmt_date(t['week_start'])}, {t['total']:g} hours.", "timesheets", tid)
        if len(parts) == 5 and parts[2] == "timesheets" and parts[4] in ("approve", "reject"):
            t = conn.execute("SELECT * FROM timesheets WHERE id=?", (int(parts[3]),)).fetchone()
            if t and t["submitted_by"] and t["submitted_by"] != uid:
                notify(conn, [t["submitted_by"]], "timesheet", f"Timesheet for week of {fmt_date(t['week_start'])} {t['status']}",
                       t["note"] or "", "mytimesheets" if conn.execute("SELECT role FROM users WHERE id=?", (t["submitted_by"],)).fetchone()["role"] == "employee" else "timesheets", t["id"])
    # Interviews
    if parts[2:3] == ["interviews"] and isinstance(res, dict) and res.get("candidate_id") and len(parts) in (3, 4):
        prev = (before or {}).get("row") or {}
        iid = res.get("id")
        if method == "POST" and len(parts) == 3:
            targets = [res.get("interviewer_user_id"), hm_of_requirement(conn, res.get("requirement_id"))]
            notify(conn, [t for t in targets if t and t != uid], "interview",
                   f"Interview scheduled: {res.get('candidate_name') or 'candidate'}",
                   f"{res.get('interview_type')} interview on {fmt_date(res.get('interview_date'))} at {res.get('interview_time') or 'TBD'}.",
                   "interviews", iid)
        elif method == "PATCH":
            if res.get("status") == "completed" and prev.get("status") != "completed" and res.get("interviewer_user_id"):
                if not conn.execute("SELECT 1 FROM scorecards WHERE interview_id=? AND user_id=?", (iid, res["interviewer_user_id"])).fetchone():
                    notify(conn, [res["interviewer_user_id"]], "interview", f"Scorecard due: {res.get('candidate_name') or 'candidate'}",
                           "Please submit your scorecard for this interview.", "interviews", iid, dedupe_key=f"scorecard_due:{iid}")
            if prev.get("interviewer_user_id") != res.get("interviewer_user_id") and res.get("interviewer_user_id") and res["interviewer_user_id"] != uid:
                notify(conn, [res["interviewer_user_id"]], "interview", f"You were added to an interview: {res.get('candidate_name') or ''}",
                       f"{fmt_date(res.get('interview_date'))} at {res.get('interview_time') or 'TBD'}.", "interviews", iid)
    # Shortlisted: tell the hiring manager
    if method == "POST" and len(parts) == 5 and parts[2] == "candidates" and parts[4] == "stage" and isinstance(res, dict):
        c = res.get("candidate") or {}
        if res.get("changed") and c.get("stage") == "shortlisted":
            hm = hm_of_requirement(conn, c.get("requirement_id"))
            if hm and hm != uid:
                notify(conn, [hm], "candidate", f"Shortlisted for your review: {c.get('name')}",
                       f"{c.get('req_title') or ''}", "candidates", c.get("id"))


def filter_response(session, path, data):
    """Data minimisation: pay details only for HR and Admin; internal user list hidden from employees."""
    if path.startswith("/api/employees") and not rbac.has(session, "hr.write"):
        def strip(d):
            if isinstance(d, dict):
                d = {k: v for k, v in d.items() if k != "compensation"}
                if isinstance(d.get("placements"), list):
                    d["placements"] = [{k: v for k, v in p.items() if k not in ("pay_rate", "margin", "margin_pct")} for p in d["placements"]]
            return d
        data = [strip(x) for x in data] if isinstance(data, list) else strip(data)
    if path == "/api/meta" and session.get("role") in rbac.SELF_ONLY_ROLES and isinstance(data, dict):
        data = {k: v for k, v in data.items() if k != "users"}
    return data


# ════════════════════════════════════════════════════════════════════════════
# Public routes (no sign-in)
# ════════════════════════════════════════════════════════════════════════════
_reset_log = {}


def public_route(handler, method, path, body):
    conn = X.get_db()
    ip = handler.client_ip()
    try:
        if method == "POST" and path == "/api/auth/forgot":
            email = str(body.get("email") or "").strip().lower()
            now = time.time()
            recent = [t for t in _reset_log.get(ip, []) if now - t < 3600]
            if len(recent) >= 5:
                raise X.ApiError("Too many requests. Please try again later.", 429)
            _reset_log[ip] = recent + [now]
            u = conn.execute("SELECT * FROM users WHERE LOWER(email)=? AND active=1", (email,)).fetchone() if email else None
            if u:
                token = secrets.token_urlsafe(32)
                conn.execute("INSERT INTO password_resets (user_id, token_hash, expires) VALUES (?,?,?)",
                             (u["id"], hashlib.sha256(token.encode()).hexdigest(), time.time() + 3600))
                link = f"{base_url()}/#reset={token}"
                enqueue_email(conn, u["email"], "Reset your Vendora AI password",
                              f"Hello {u['name']},\n\nWe received a request to reset your password. Use this link within one hour:\n\n{link}\n\n"
                              "If you did not ask for this, you can ignore this email; your password stays the same.",
                              to_name=u["name"], category="password_reset")
                audit(conn, {"user_id": u["id"], "name": u["name"], "role": u["role"]}, "password_reset_requested", "users", u["id"], u["email"], ip=ip)
                conn.commit()
            return {"success": True, "message": "If an active account exists for this email, a reset link has been sent."}
        if method == "POST" and path == "/api/auth/reset":
            token = str(body.get("token") or "")
            pw = str(body.get("password") or "")
            problem = security.password_problem(pw)
            if problem:
                raise X.ApiError(problem)
            r = conn.execute("SELECT * FROM password_resets WHERE token_hash=? AND used=0", (hashlib.sha256(token.encode()).hexdigest(),)).fetchone()
            if not r or r["expires"] < time.time():
                raise X.ApiError("This reset link is invalid or has expired. Please request a new one.")
            conn.execute("UPDATE users SET password_hash=?, must_change_password=0 WHERE id=?", (X.hash_password(pw), r["user_id"]))
            conn.execute("UPDATE password_resets SET used=1 WHERE user_id=?", (r["user_id"],))
            conn.execute("DELETE FROM sessions WHERE user_id=?", (r["user_id"],))
            # The lockout message tells people to reset their password, so a successful reset lifts the lockout
            conn.execute("DELETE FROM login_attempts WHERE email=(SELECT LOWER(email) FROM users WHERE id=?) AND success=0", (r["user_id"],))
            u = conn.execute("SELECT id, name, role, email FROM users WHERE id=?", (r["user_id"],)).fetchone()
            audit(conn, {"user_id": u["id"], "name": u["name"], "role": u["role"]}, "password_reset", "users", u["id"], u["email"], ip=ip)
            conn.commit()
            return {"success": True, "message": "Your password has been reset. You can now sign in."}
        if method == "GET" and path == "/api/public/privacy":
            st = settings(conn)
            return {"company": st["company"].get("name"), "privacy_notice": st["privacy"].get("privacy_notice"),
                    "consent_text": st["privacy"].get("careers_consent_text"), "contact_email": st["company"].get("email")}
        if method == "POST" and path == "/api/public/privacy-request":
            if body.get("website"):
                return {"success": True}
            rtype = X.check_enum(body.get("request_type") or "erasure", {"access", "erasure", "correction"}, "request type")
            email = str(body.get("email") or "").strip().lower()[:150]
            name = str(body.get("name") or "").strip()[:100]
            if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
                raise X.ApiError("Please enter a valid email address")
            now = time.time()
            recent = [t for t in _reset_log.get("p" + ip, []) if now - t < 3600]
            if len(recent) >= 5:
                raise X.ApiError("Too many requests. Please try again later.", 429)
            _reset_log["p" + ip] = recent + [now]
            cand = conn.execute("SELECT id FROM candidates WHERE LOWER(email)=? ORDER BY id DESC LIMIT 1", (email,)).fetchone()
            due = (date.today() + timedelta(days=int(settings(conn)["privacy"].get("request_due_days") or 30))).isoformat()
            cur = conn.execute("""INSERT INTO privacy_requests (request_type, name, email, details, source, candidate_id, due_date)
                                  VALUES (?,?,?,?,'careers',?,?)""", (rtype, name, email, str(body.get("details") or "")[:2000],
                                                                    cand["id"] if cand else None, due))
            notify(conn, users_with(conn, "privacy.manage"), "privacy", f"New privacy request ({rtype}) from {email}",
                   f"Respond by {fmt_date(due)}.", "privacy", cur.lastrowid)
            enqueue_email(conn, email, "We received your data privacy request",
                          f"Dear {name or 'applicant'},\n\nWe received your {rtype} request and will respond by {fmt_date(due)}.\n\n"
                          f"Reference: PR-{cur.lastrowid:05d}\n\n{settings(conn)['company'].get('name')}", category="privacy")
            conn.commit()
            return {"success": True, "reference": f"PR-{cur.lastrowid:05d}",
                    "message": f"Your request has been received. We will respond by {fmt_date(due)}."}
        return NOT_HANDLED
    finally:
        conn.close()


# ════════════════════════════════════════════════════════════════════════════
# Authenticated routes
# ════════════════════════════════════════════════════════════════════════════
SETTINGS_SECTIONS = set(DEFAULT_SETTINGS)


def route(handler, conn, method, path, qs, body, s):
    parts = path.split("/")
    q1 = lambda k, d="": qs.get(k, [d])[0]
    uid = s["user_id"]
    ip = handler.client_ip()

    # ── employee role: no access to global numbers or search ──
    if s["role"] in rbac.SELF_ONLY_ROLES:
        if path == "/api/stats":
            out = {k: 0 for k in ("total_vendors", "active_vendors", "open_requirements", "inprogress_requirements",
                                  "total_candidates", "total_interviews", "placed_candidates")}
            out.update(top_vendors=[], upcoming_interviews=[], recent_activity=[])
            return out
        if path == "/api/search":
            return {"vendors": [], "candidates": [], "requirements": [], "interviews": []}

    # ── notifications ──
    if path == "/api/notifications" and method == "GET":
        try:
            daily_checks(conn)
        except Exception as e:  # pragma: no cover
            print("daily checks:", repr(e), flush=True)
        rows = X.rows_dict(conn.execute("SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT ?",
                                        (uid, X.to_int(q1("limit", "40") or 40, "limit", 1, 100))).fetchall())
        unread = conn.execute("SELECT COUNT(*) FROM notifications WHERE user_id=? AND read_at IS NULL", (uid,)).fetchone()[0]
        return {"items": rows, "unread": unread}
    if path == "/api/notifications/read" and method == "POST":
        if body.get("all"):
            conn.execute("UPDATE notifications SET read_at=CURRENT_TIMESTAMP WHERE user_id=? AND read_at IS NULL", (uid,))
        else:
            ids = [int(i) for i in (body.get("ids") or []) if str(i).isdigit()]
            for i in ids:
                conn.execute("UPDATE notifications SET read_at=CURRENT_TIMESTAMP WHERE id=? AND user_id=?", (i, uid))
        conn.commit()
        return {"success": True}
    if path == "/api/me/preferences":
        if method == "PATCH" and "email_notifications" in body:
            conn.execute("UPDATE users SET email_notifications=? WHERE id=?", (1 if body["email_notifications"] else 0, uid))
            conn.commit()
        r = conn.execute("SELECT email_notifications, must_change_password FROM users WHERE id=?", (uid,)).fetchone()
        return {"email_notifications": bool(r["email_notifications"]), "must_change_password": bool(r["must_change_password"])}

    # ── settings ──
    if path == "/api/settings":
        if method == "PATCH":
            for sec, vals in body.items():
                if sec not in SETTINGS_SECTIONS or not isinstance(vals, dict):
                    raise X.ApiError(f"Unknown settings section: {sec}")
                vals = dict(vals)
                if sec == "smtp":
                    if not vals.get("password"):
                        vals.pop("password", None)  # keep the stored password
                    vals.pop("password_set", None)
                    if "port" in vals:
                        vals["port"] = X.to_int(vals["port"], "SMTP port", 1, 65535)
                    if vals.get("security") and vals["security"] not in ("starttls", "ssl", "none"):
                        raise X.ApiError("SMTP security must be starttls, ssl or none")
                if sec == "company" and "utc_offset" in vals and not re.match(r"^[+-]\d{1,2}:\d{2}$", str(vals["utc_offset"]).strip()):
                    raise X.ApiError("Time zone offset must look like +05:30")
                if sec == "privacy":
                    vals.pop("notice_version", None)  # set by the server only
                    current = settings(conn, fresh=True)["privacy"]
                    if any(k in vals and vals[k] != current.get(k) for k in ("careers_consent_text", "privacy_notice")):
                        record_notice_version(conn, current)  # the outgoing wording stays on record under its version
                        vals["notice_version"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                if sec == "privacy" and "retention_months" in vals:
                    vals["retention_months"] = X.to_int(vals["retention_months"], "Retention months", 1, 120)
                if sec == "invoice" and "tax_pct" in vals:
                    vals["tax_pct"] = X.to_float(vals["tax_pct"], "Tax %", 0, 100)
                if sec == "leave_policy" and vals.get("carry_from_year") not in (None, ""):
                    vals["carry_from_year"] = X.to_int(vals["carry_from_year"], "Carry forward start year", 2000, 2100)
                if sec == "leave_policy" and "types" in vals:
                    for k, v in vals["types"].items():
                        if k not in DEFAULT_SETTINGS["leave_policy"]["types"]:
                            raise X.ApiError(f"Unknown leave type: {k}")
                        if v.get("allocation") not in (None, ""):
                            v["allocation"] = X.to_float(v["allocation"], "Allocation", 0, 365)
                        else:
                            v["allocation"] = None if k == "unpaid" else 0
                        v["carry_forward"] = X.to_float(v.get("carry_forward") or 0, "Carry forward", 0, 365)
                save_settings(conn, sec, vals)
            conn.commit()
        return public_settings(settings(conn, fresh=True))
    if path == "/api/settings/test-email" and method == "POST":
        st = settings(conn, fresh=True)
        to = str(body.get("to") or s["email"]).strip()
        if not st["smtp"].get("host"):
            raise X.ApiError("Enter the SMTP server details and save them first")
        row = {"to_email": to, "to_name": s["name"], "cc": None, "subject": "Vendora AI test email",
               "body_text": "This is a test email from Vendora AI. Your SMTP settings work.", "body_html": None, "attachments": "[]"}
        try:
            smtp_send(st, row)
        except Exception as e:
            raise X.ApiError(f"Sending failed: {e}")
        return {"success": True, "message": f"Test email sent to {to}"}

    # ── outbox ──
    if path == "/api/outbox" and method == "GET":
        sql, params = "SELECT id, to_email, to_name, subject, status, attempts, error, category, candidate_id, created_by_name, created_at, sent_at, body_text FROM email_outbox WHERE 1=1", []
        if q1("status"):
            sql += " AND status=?"
            params.append(q1("status"))
        if q1("q"):
            sql += " AND (LOWER(to_email) LIKE ? OR LOWER(subject) LIKE ?)"
            params += [f"%{q1('q').lower()}%"] * 2
        rows = X.rows_dict(conn.execute(sql + " ORDER BY id DESC LIMIT 300", params).fetchall())
        st = settings(conn)
        counts = {r["status"]: r["n"] for r in conn.execute("SELECT status, COUNT(*) AS n FROM email_outbox GROUP BY status").fetchall()}
        return {"emails": rows, "counts": counts, "smtp_enabled": bool(st["smtp"].get("enabled") and st["smtp"].get("host"))}
    m = re.match(r"^/api/outbox/(\d+)/retry$", path)
    if m and method == "POST":
        st = settings(conn, fresh=True)
        if not (st["smtp"].get("enabled") and st["smtp"].get("host")):
            raise X.ApiError("Switch on SMTP delivery in Admin Settings first")
        conn.execute("UPDATE email_outbox SET status='queued', attempts=0, error=NULL WHERE id=?", (int(m.group(1)),))
        conn.commit()
        _wake.set()
        return {"success": True}

    # ── audit ──
    if path == "/api/audit" and method == "GET":
        sql, params = "SELECT * FROM audit_log WHERE 1=1", []
        for key, col in (("entity", "entity"), ("action", "action"), ("user_id", "user_id")):
            if q1(key):
                sql += f" AND {col}=?"
                params.append(q1(key))
        if q1("entity_id"):
            sql += " AND entity_id=?"
            params.append(X.parse_id(q1("entity_id")))
        if q1("from"):
            sql += " AND at >= ?"
            params.append(q1("from"))
        if q1("to"):
            sql += " AND at < date(?, '+1 day')"
            params.append(q1("to"))
        if q1("q"):
            sql += " AND (LOWER(entity_label) LIKE ? OR LOWER(user_name) LIKE ? OR LOWER(changes) LIKE ? OR LOWER(detail) LIKE ?)"
            params += [f"%{q1('q').lower()}%"] * 4
        total = conn.execute(sql.replace("SELECT *", "SELECT COUNT(*)"), params).fetchone()[0]
        limit = X.to_int(q1("limit", "100") or 100, "limit", 1, 500)
        offset = X.to_int(q1("offset", "0") or 0, "offset", 0)
        rows = X.rows_dict(conn.execute(sql + " ORDER BY id DESC LIMIT ? OFFSET ?", params + [limit, offset]).fetchall())
        for r in rows:
            try:
                r["changes"] = json.loads(r["changes"]) if r["changes"] else None
            except ValueError:
                pass
        users = X.rows_dict(conn.execute("SELECT DISTINCT user_id, user_name FROM audit_log WHERE user_id IS NOT NULL ORDER BY user_name").fetchall())
        return {"entries": rows, "total": total, "users": users}

    # ── privacy ──
    if path == "/api/privacy/overview" and method == "GET":
        st = settings(conn)
        due = retention_due(conn)
        consent = {r["k"] or "unknown": r["n"] for r in conn.execute(
            "SELECT consent_source AS k, COUNT(*) AS n FROM candidates WHERE anonymised_at IS NULL GROUP BY consent_source").fetchall()}
        return {"retention_months": st["privacy"].get("retention_months"), "auto_anonymise": st["privacy"].get("auto_anonymise"),
                "retention_due": due, "consent": consent,
                "anonymised": conn.execute("SELECT COUNT(*) FROM candidates WHERE anonymised_at IS NOT NULL").fetchone()[0],
                "open_requests": conn.execute("SELECT COUNT(*) FROM privacy_requests WHERE status IN ('open','in_progress')").fetchone()[0]}
    if path == "/api/privacy/requests":
        if method == "POST":
            rtype = X.check_enum(body.get("request_type") or "access", {"access", "erasure", "correction"}, "request type")
            email = str(body.get("email") or "").strip().lower()
            cid = X.to_int(body.get("candidate_id"), "Candidate") if body.get("candidate_id") else None
            if not email and cid:
                r = conn.execute("SELECT email, name FROM candidates WHERE id=?", (cid,)).fetchone()
                email = (r["email"] if r else "") or ""
            due = (date.today() + timedelta(days=int(settings(conn)["privacy"].get("request_due_days") or 30))).isoformat()
            cur = conn.execute("""INSERT INTO privacy_requests (request_type, name, email, details, source, candidate_id, due_date)
                                  VALUES (?,?,?,?,'staff',?,?)""", (rtype, str(body.get("name") or "")[:100], email,
                                                                   str(body.get("details") or "")[:2000], cid, due))
            conn.commit()
            return X.row_dict(conn.execute("SELECT * FROM privacy_requests WHERE id=?", (cur.lastrowid,)).fetchone()), 201
        rows = X.rows_dict(conn.execute("""SELECT p.*, c.name AS candidate_name, c.anonymised_at FROM privacy_requests p
                                         LEFT JOIN candidates c ON c.id=p.candidate_id ORDER BY p.status IN ('completed','rejected'), p.id DESC""").fetchall())
        return rows
    m = re.match(r"^/api/privacy/requests/(\d+)$", path)
    if m and method == "PATCH":
        rid = int(m.group(1))
        if not conn.execute("SELECT 1 FROM privacy_requests WHERE id=?", (rid,)).fetchone():
            raise X.ApiError("Request not found", 404)
        f = {}
        if "status" in body:
            f["status"] = X.check_enum(body["status"], {"open", "in_progress", "completed", "rejected"}, "status")
            if f["status"] in ("completed", "rejected"):
                f["handled_by"], f["handled_by_name"], f["handled_at"] = uid, s["name"], datetime.now().isoformat(timespec="seconds")
        if "resolution_note" in body:
            f["resolution_note"] = str(body["resolution_note"] or "")[:2000]
        if "candidate_id" in body:
            f["candidate_id"] = X.to_int(body["candidate_id"], "Candidate") if body["candidate_id"] else None
        if f:
            conn.execute(f"UPDATE privacy_requests SET {', '.join(k + '=?' for k in f)} WHERE id=?", list(f.values()) + [rid])
            req = conn.execute("SELECT * FROM privacy_requests WHERE id=?", (rid,)).fetchone()
            if f.get("status") in ("completed", "rejected") and req["email"] and body.get("notify_requester", True):
                enqueue_email(conn, req["email"], f"Your data privacy request PR-{rid:05d}",
                              f"Dear {req['name'] or 'applicant'},\n\nYour {req['request_type']} request has been {f['status']}.\n\n"
                              f"{req['resolution_note'] or ''}\n\n{settings(conn)['company'].get('name')}", category="privacy", session=s)
            conn.commit()
        return X.row_dict(conn.execute("SELECT * FROM privacy_requests WHERE id=?", (rid,)).fetchone())
    m = re.match(r"^/api/privacy/candidates/(\d+)/export$", path)
    if m and method == "GET":
        return candidate_export(conn, int(m.group(1)))
    m = re.match(r"^/api/privacy/candidates/(\d+)/anonymise$", path)
    if m and method == "POST":
        reason = str(body.get("reason") or "").strip()
        if not reason:
            raise X.ApiError("Please give a reason (for example: erasure request PR-00012)")
        anonymise_candidate(conn, int(m.group(1)), s, reason, ip)
        if body.get("request_id"):
            conn.execute("""UPDATE privacy_requests SET status='completed', handled_by=?, handled_by_name=?, handled_at=CURRENT_TIMESTAMP,
                            resolution_note=COALESCE(resolution_note, 'Candidate data anonymised') WHERE id=?""", (uid, s["name"], X.to_int(body["request_id"], "Request")))
        conn.commit()
        return {"success": True}
    if path == "/api/privacy/retention/run" and method == "POST":
        due = retention_due(conn)
        ids = body.get("ids")
        n = 0
        for c in due:
            if ids and c["id"] not in ids:
                continue
            anonymise_candidate(conn, c["id"], s, "Retention period ended", ip)
            n += 1
        conn.commit()
        return {"success": True, "anonymised": n}

    return NOT_HANDLED
