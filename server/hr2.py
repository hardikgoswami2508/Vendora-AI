"""
Vendora AI 1.6.0 - HR additions.

Holiday calendar, leave policy (pro-rata and carry forward), employee self-service (profile, leave,
timesheets, documents, tasks), employee documents with verification and expiry, portal invitations,
offboarding checklists, and client invoicing from approved timesheets.
"""
import base64
import json
import os
import re
import secrets
import time
from datetime import date, datetime, timedelta

import rbac
import ops
import hrats
import config

X = None
NOT_HANDLED = ops.NOT_HANDLED


SCHEMA = """
CREATE TABLE IF NOT EXISTS holidays (
    id INTEGER PRIMARY KEY AUTOINCREMENT, holiday_date TEXT UNIQUE NOT NULL, name TEXT NOT NULL, optional INTEGER DEFAULT 0,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS employee_documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT, employee_id INTEGER NOT NULL, doc_type TEXT NOT NULL, filename TEXT, stored TEXT,
    size INTEGER, mime TEXT, status TEXT DEFAULT 'pending', uploaded_by INTEGER, uploaded_by_name TEXT, verified_by_name TEXT,
    verified_at DATETIME, review_note TEXT, expiry_date TEXT, task_id INTEGER, created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS offboarding (
    id INTEGER PRIMARY KEY AUTOINCREMENT, employee_id INTEGER NOT NULL, reason TEXT, resignation_date TEXT, last_working_day TEXT,
    notes TEXT, exit_interview TEXT, rehire_eligible INTEGER, status TEXT DEFAULT 'in_progress', initiated_by INTEGER,
    initiated_by_name TEXT, completed_at DATETIME, created_at DATETIME DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS offboarding_tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT, offboarding_id INTEGER NOT NULL, employee_id INTEGER, title TEXT NOT NULL, category TEXT,
    owner TEXT DEFAULT 'hr', due_date TEXT, done INTEGER DEFAULT 0, done_at DATETIME, done_by TEXT, sort INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS leave_adjustments (
    id INTEGER PRIMARY KEY AUTOINCREMENT, employee_id INTEGER NOT NULL, leave_type TEXT NOT NULL, year INTEGER NOT NULL,
    days REAL NOT NULL, reason TEXT, created_by INTEGER, created_by_name TEXT, created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS clients (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL, billing_address TEXT, email TEXT, tax_id TEXT,
    payment_terms_days INTEGER, created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS invoices (
    id INTEGER PRIMARY KEY AUTOINCREMENT, number TEXT UNIQUE NOT NULL, client_name TEXT NOT NULL, bill_to TEXT, client_email TEXT,
    client_tax_id TEXT, period_start TEXT, period_end TEXT, issue_date TEXT, due_date TEXT, currency TEXT, subtotal REAL DEFAULT 0,
    tax_label TEXT, tax_pct REAL DEFAULT 0, tax_amount REAL DEFAULT 0, total REAL DEFAULT 0, status TEXT DEFAULT 'draft', notes TEXT,
    created_by INTEGER, created_by_name TEXT, issued_at DATETIME, paid_at DATETIME, paid_note TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS invoice_lines (
    id INTEGER PRIMARY KEY AUTOINCREMENT, invoice_id INTEGER NOT NULL, placement_id INTEGER, timesheet_id INTEGER, employee_name TEXT,
    role TEXT, week_start TEXT, description TEXT, quantity REAL, unit TEXT, rate REAL, amount REAL
);
"""

EMPLOYEE_TASK_TITLES = {  # onboarding tasks the new joiner completes (by uploading a document where needed)
    "Offer letter signed and returned": "Signed offer letter",
    "ID and address proof collected": "ID and address proof",
    "Educational certificates verified": "Educational certificates",
    "Bank and payroll details collected": "Bank details (cancelled cheque or statement)",
}
DOC_TYPES = ["Signed offer letter", "ID and address proof", "Educational certificates", "Bank details (cancelled cheque or statement)",
             "PAN card", "Passport", "Visa or work permit", "Experience or relieving letter", "Contract or NDA", "Other"]
DOC_EXT = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
           ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", ".doc": "application/msword"}
OFFBOARDING_TEMPLATE = [
    ("Resignation or exit letter acknowledged", "HR", "hr", -30),
    ("Handover and knowledge transfer completed", "Work", "employee", -2),
    ("Company laptop and ID card returned", "Assets", "employee", 0),
    ("Email and tool access revoked", "IT", "hr", 0),
    ("Exit interview conducted", "HR", "hr", -1),
    ("Full and final settlement processed", "Payroll", "hr", 30),
    ("Relieving and experience letters issued", "HR", "hr", 30),
]
OFFBOARDING_CONSULTANT = [("Client offboarding completed", "Client", "hr", 0),
                          ("Final timesheet submitted and approved", "Client", "employee", 0)]
EXIT_REASONS = ["resignation", "termination", "contract_end", "retirement", "other"]
INVOICE_STATUSES = ["draft", "issued", "paid", "cancelled"]


def bind(module):
    global X
    X = module
    # Replace the base leave and onboarding rules with the policy-driven versions below
    hrats.working_days = working_days
    hrats.leave_balance = leave_balance
    if not getattr(hrats, "_orig_create_onboarding", None):
        hrats._orig_create_onboarding = hrats._create_onboarding
    hrats._create_onboarding = create_onboarding


def migrate(conn):
    c = conn.cursor()
    c.executescript(SCHEMA)
    ops._add_cols(c, "onboarding_tasks", [("owner", "TEXT DEFAULT 'hr'"), ("doc_required", "INTEGER DEFAULT 0"), ("document_id", "INTEGER")])
    ops._add_cols(c, "employees", [("address", "TEXT"), ("emergency_contact", "TEXT")])
    ops._add_cols(c, "timesheets", [("invoice_id", "INTEGER")])
    for title in EMPLOYEE_TASK_TITLES:
        c.execute("UPDATE onboarding_tasks SET owner='employee', doc_required=1 WHERE title=? AND (owner IS NULL OR owner='hr') AND doc_required=0", (title,))
    if not c.execute("SELECT value FROM app_meta WHERE key='leave_tracking_start'").fetchone():
        # Leave records before this year are not in the platform, so carry forward starts from here (HR can add opening balances)
        c.execute("INSERT INTO app_meta (key, value) VALUES ('leave_tracking_start', ?)", (str(date.today().year),))
    if not c.execute("SELECT value FROM app_meta WHERE key='seed_hr2_v1'").fetchone():
        y = date.today().year
        for yr in (y, y + 1):
            for md, name in (("01-26", "Republic Day"), ("08-15", "Independence Day"), ("10-02", "Gandhi Jayanti"), ("12-25", "Christmas")):
                c.execute("INSERT OR IGNORE INTO holidays (holiday_date, name) VALUES (?,?)", (f"{yr}-{md}", name))
        c.execute("INSERT OR REPLACE INTO app_meta (key, value) VALUES ('seed_hr2_v1', ?)", (datetime.now().isoformat(),))
    # Demo self-service login for the consultant Rahul Dev (VENDORA_DEMO only). Checked on every start.
    if config.DEMO and not c.execute("SELECT 1 FROM users WHERE LOWER(email)='consultant@vendora.ai'").fetchone():
        emp = c.execute("SELECT id, name FROM employees WHERE candidate_id=5").fetchone() or \
            c.execute("SELECT id, name FROM employees WHERE employment_type='Consultant' ORDER BY id LIMIT 1").fetchone()
        if emp:
            c.execute("""INSERT INTO users (name, email, password_hash, role, title, employee_id, active)
                         VALUES (?, 'consultant@vendora.ai', ?, 'employee', 'Consultant', ?, 1)""",
                      (emp["name"], X.hash_password("demo123"), emp["id"]))
    _hol["at"] = 0


# ════════════════════════════════════════════════════════════════════════════
# Holidays and leave policy
# ════════════════════════════════════════════════════════════════════════════
_hol = {"at": 0, "dates": set()}


def holiday_dates():
    if time.time() - _hol["at"] > 30:
        try:
            conn = X.get_db()
            try:
                _hol["dates"] = {r[0] for r in conn.execute("SELECT holiday_date FROM holidays WHERE COALESCE(optional,0)=0").fetchall()}
            finally:
                conn.close()
        except Exception:
            _hol["dates"] = set()
        _hol["at"] = time.time()
    return _hol["dates"]


def working_days(start, end):
    s, e = date.fromisoformat(start), date.fromisoformat(end)
    hol = holiday_dates()
    n, cur = 0, s
    while cur <= e:
        if cur.weekday() < 5 and cur.isoformat() not in hol:
            n += 1
        cur += timedelta(days=1)
    return float(n)


def leave_balance(conn, employee_id, year=None, _depth=0):
    year = year or date.today().year
    pol = ops.settings(conn)["leave_policy"]
    emp = conn.execute("SELECT join_date FROM employees WHERE id=?", (employee_id,)).fetchone()
    try:
        joined = date.fromisoformat(emp["join_date"]) if emp and emp["join_date"] else None
    except ValueError:
        joined = None
    start = pol.get("carry_from_year")
    if not start:
        r = conn.execute("SELECT value FROM app_meta WHERE key='leave_tracking_start'").fetchone()
        start = int(r["value"]) if r and str(r["value"]).isdigit() else date.today().year
    adj = {r["leave_type"]: r["d"] for r in conn.execute(
        "SELECT leave_type, SUM(days) AS d FROM leave_adjustments WHERE employee_id=? AND year=? GROUP BY leave_type", (employee_id, year)).fetchall()}
    out = {}
    for key, (label, _default) in hrats.LEAVE_TYPES.items():
        t = pol["types"].get(key, {})
        alloc = t.get("allocation")
        used = conn.execute("""SELECT COALESCE(SUM(days),0) FROM leaves WHERE employee_id=? AND leave_type=? AND status='approved'
                               AND substr(start_date,1,4)=?""", (employee_id, key, str(year))).fetchone()[0]
        pending = conn.execute("""SELECT COALESCE(SUM(days),0) FROM leaves WHERE employee_id=? AND leave_type=? AND status='pending'
                                  AND substr(start_date,1,4)=?""", (employee_id, key, str(year))).fetchone()[0]
        if alloc is None:
            out[key] = {"label": label, "allocated": None, "base_allocation": None, "carried_forward": 0, "adjustment": 0, "prorated": False,
                        "used": used, "pending": pending, "available": None}
            continue
        base, prorated = float(alloc), False
        if joined and joined.year > year:
            base = 0.0
        elif joined and joined.year == year and pol.get("prorate_joiners", True):
            months = 12 - joined.month + (1 if joined.day <= 15 else 0)
            base, prorated = round(alloc * months / 12 * 2) / 2, True
        carry = 0.0
        cf = float(t.get("carry_forward") or 0)
        if cf and _depth < 10 and joined and joined.year < year and year - 1 >= int(start):
            prev = leave_balance(conn, employee_id, year - 1, _depth + 1)[key]
            carry = max(0.0, min(cf, (prev["allocated"] or 0) - prev["used"]))
        adjustment = float(adj.get(key) or 0)
        allocated = max(0.0, base + carry + adjustment)
        out[key] = {"label": label, "allocated": allocated, "base_allocation": base, "carried_forward": carry, "adjustment": adjustment, "prorated": prorated,
                    "used": used, "pending": pending, "available": max(allocated - used - pending, 0)}
    return out


def create_onboarding(c, employee_id, emp_type, join_date, done_upto=0):
    hrats._orig_create_onboarding(c, employee_id, emp_type, join_date, done_upto)
    if "owner" not in {r[1] for r in c.execute("PRAGMA table_info(onboarding_tasks)").fetchall()}:
        return  # first start: migrate() marks these tasks once the columns exist
    for title in EMPLOYEE_TASK_TITLES:
        c.execute("UPDATE onboarding_tasks SET owner='employee', doc_required=1 WHERE employee_id=? AND title=?", (employee_id, title))


# ════════════════════════════════════════════════════════════════════════════
# Documents
# ════════════════════════════════════════════════════════════════════════════
def doc_dir(eid):
    d = os.path.join(X.UPLOAD_DIR, "documents", str(int(eid)))
    os.makedirs(d, exist_ok=True)
    return d


def save_document(conn, eid, body, s, status="pending", task_id=None):
    filename = os.path.basename(str(body.get("filename") or "")).strip()
    ext = os.path.splitext(filename.lower())[1]
    if ext not in DOC_EXT:
        raise X.ApiError("Please upload a PDF, JPG, PNG or Word file")
    try:
        data = base64.b64decode(str(body.get("content") or ""), validate=False)
    except (ValueError, TypeError):
        raise X.ApiError("The file could not be read")
    if not data:
        raise X.ApiError("The file is empty")
    if len(data) > 10 * 1024 * 1024:
        raise X.ApiError("The file is larger than 10 MB")
    doc_type = str(body.get("doc_type") or "Other").strip()[:80] or "Other"
    expiry = str(body.get("expiry_date") or "")
    if expiry and not X.is_iso_date(expiry):
        raise X.ApiError("Expiry date must be YYYY-MM-DD")
    safe = re.sub(r"[^A-Za-z0-9._ ()-]", "_", filename)[:120]
    stored = f"{secrets.token_hex(8)}_{safe}"
    with open(os.path.join(doc_dir(eid), stored), "wb") as f:
        f.write(data)
    cur = conn.execute("""INSERT INTO employee_documents (employee_id, doc_type, filename, stored, size, mime, status, uploaded_by,
                          uploaded_by_name, verified_by_name, verified_at, expiry_date, task_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                       (eid, doc_type, safe, stored, len(data), DOC_EXT[ext], status, s["user_id"], s["name"],
                        s["name"] if status == "verified" else None, datetime.now().isoformat(timespec="seconds") if status == "verified" else None,
                        expiry or None, task_id))
    return cur.lastrowid


DOC_SELECT = "SELECT id, employee_id, doc_type, filename, size, mime, status, uploaded_by_name, verified_by_name, verified_at, review_note, expiry_date, task_id, created_at FROM employee_documents"


# ════════════════════════════════════════════════════════════════════════════
# Offboarding
# ════════════════════════════════════════════════════════════════════════════
def offboarding_detail(conn, oid):
    o = conn.execute("""SELECT o.*, e.name AS employee_name, e.designation, e.employment_type, e.employee_code, e.status AS employee_status
                        FROM offboarding o JOIN employees e ON e.id=o.employee_id WHERE o.id=?""", (oid,)).fetchone()
    if not o:
        raise X.ApiError("Offboarding record not found", 404)
    out = X.row_dict(o)
    out["tasks"] = X.rows_dict(conn.execute("SELECT * FROM offboarding_tasks WHERE offboarding_id=? ORDER BY done, sort, id", (oid,)).fetchall())
    return out


def complete_offboarding(conn, oid, s):
    o = conn.execute("SELECT * FROM offboarding WHERE id=?", (oid,)).fetchone()
    if not o or o["status"] != "in_progress":
        return False
    lwd = o["last_working_day"] or date.today().isoformat()
    conn.execute("UPDATE offboarding SET status='completed', completed_at=CURRENT_TIMESTAMP, updated_at=CURRENT_TIMESTAMP WHERE id=?", (oid,))
    conn.execute("UPDATE employees SET status='exited', exit_date=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (lwd, o["employee_id"]))
    conn.execute("""UPDATE placements SET status='ended', end_date=CASE WHEN end_date IS NULL OR end_date > ? THEN ? ELSE end_date END,
                    updated_at=CURRENT_TIMESTAMP WHERE employee_id=? AND status='active'""", (lwd, lwd, o["employee_id"]))
    for u in conn.execute("SELECT id, role FROM users WHERE employee_id=? AND active=1", (o["employee_id"],)).fetchall():
        if u["role"] == "admin" and conn.execute("SELECT COUNT(*) FROM users WHERE role='admin' AND active=1").fetchone()[0] <= 1:
            continue
        conn.execute("UPDATE users SET active=0 WHERE id=?", (u["id"],))
        conn.execute("DELETE FROM sessions WHERE user_id=?", (u["id"],))
    emp = conn.execute("SELECT name FROM employees WHERE id=?", (o["employee_id"],)).fetchone()
    X.log_activity(conn, "completed", "employee", o["employee_id"], f"Offboarding completed for {emp['name']}; status set to Exited", s.get("user_id"))
    ops.notify(conn, ops.users_with(conn, "hr.write", exclude=s.get("user_id")), "offboarding",
               f"Offboarding completed: {emp['name']}", f"Exit date {ops.fmt_date(lwd)}. Login deactivated and placements ended.", "offboarding", oid)
    return True


def check_offboarding_done(conn, oid, s):
    left = conn.execute("SELECT COUNT(*) FROM offboarding_tasks WHERE offboarding_id=? AND done=0", (oid,)).fetchone()[0]
    if left == 0:
        return complete_offboarding(conn, oid, s)
    return False


# ════════════════════════════════════════════════════════════════════════════
# Invoices
# ════════════════════════════════════════════════════════════════════════════
def invoice_lines_for(conn, client, start, end, exclude_invoice=None):
    rows = conn.execute("""SELECT t.*, p.client, p.role, p.bill_rate, p.rate_unit, p.currency, e.name AS employee_name
        FROM timesheets t JOIN placements p ON p.id=t.placement_id LEFT JOIN employees e ON e.id=p.employee_id
        WHERE LOWER(p.client)=LOWER(?) AND t.status='approved' AND t.week_start BETWEEN ? AND ?
        AND (t.invoice_id IS NULL OR t.invoice_id IN (SELECT id FROM invoices WHERE status='cancelled'))
        ORDER BY e.name, t.week_start""", (client, start, end)).fetchall()
    lines, currencies, missing_rate = [], set(), []
    for r in rows:
        if r["bill_rate"] is None:
            missing_rate.append(r["employee_name"] or "consultant")
            continue
        unit = r["rate_unit"] or "hour"
        if unit == "hour":
            qty = r["total"]
        elif unit == "day":
            qty = round(r["total"] / 8, 2)
        else:
            ws = date.fromisoformat(r["week_start"])
            first = ws.replace(day=1)
            nxt = (first + timedelta(days=32)).replace(day=1)
            wd = working_days(first.isoformat(), (nxt - timedelta(days=1)).isoformat()) or 21
            qty = round(r["total"] / (8 * wd), 4)
        lines.append({"placement_id": r["placement_id"], "timesheet_id": r["id"], "employee_name": r["employee_name"], "role": r["role"],
                      "week_start": r["week_start"], "description": f"{r['employee_name'] or 'Consultant'}, {r['role'] or ''}: week of {ops.fmt_date(r['week_start'])} ({r['total']:g} h)",
                      "quantity": qty, "unit": unit, "rate": r["bill_rate"], "amount": round(qty * r["bill_rate"], 2), "currency": r["currency"] or "USD"})
        currencies.add(r["currency"] or "USD")
    pending = conn.execute("""SELECT COUNT(*) FROM timesheets t JOIN placements p ON p.id=t.placement_id WHERE LOWER(p.client)=LOWER(?)
                              AND t.status IN ('draft','submitted','rejected') AND t.total>0 AND t.week_start BETWEEN ? AND ?""", (client, start, end)).fetchone()[0]
    return lines, currencies, missing_rate, pending


def invoice_totals(conn, lines, tax_pct):
    sub = round(sum(l["amount"] for l in lines), 2)
    tax = round(sub * float(tax_pct or 0) / 100, 2)
    return sub, tax, round(sub + tax, 2)


def next_invoice_number(conn):
    st = ops.settings(conn)
    prefix = re.sub(r"[^A-Za-z0-9-]", "", st["invoice"].get("prefix") or "INV") or "INV"
    y = date.today().year
    n = conn.execute("SELECT COUNT(*) FROM invoices WHERE number LIKE ?", (f"{prefix}-{y}-%",)).fetchone()[0] + 1
    while conn.execute("SELECT 1 FROM invoices WHERE number=?", (f"{prefix}-{y}-{n:04d}",)).fetchone():
        n += 1
    return f"{prefix}-{y}-{n:04d}"


def invoice_detail(conn, iid):
    inv = conn.execute("SELECT * FROM invoices WHERE id=?", (iid,)).fetchone()
    if not inv:
        raise X.ApiError("Invoice not found", 404)
    out = X.row_dict(inv)
    out["lines"] = X.rows_dict(conn.execute("SELECT * FROM invoice_lines WHERE invoice_id=? ORDER BY employee_name, week_start", (iid,)).fetchall())
    out["overdue"] = inv["status"] == "issued" and bool(inv["due_date"]) and inv["due_date"] < date.today().isoformat()
    return out


def invoice_html(conn, inv):
    st = ops.settings(conn)
    co = st["company"]
    h = lambda v: str(v if v is not None else "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    money = lambda v: f"{inv['currency']} {v:,.2f}"
    rows = "".join(f"<tr><td>{h(l['description'])}</td><td class='n'>{l['quantity']:g} {h(l['unit'])}{'s' if l['quantity'] != 1 else ''}</td>"
                   f"<td class='n'>{money(l['rate'])}</td><td class='n'>{money(l['amount'])}</td></tr>" for l in inv["lines"])
    status = {"draft": "DRAFT", "cancelled": "CANCELLED", "paid": "PAID"}.get(inv["status"], "")
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>{h(inv['number'])}</title><style>
body{{font-family:Arial,Helvetica,sans-serif;color:#1e2a4a;background:#f4f6f9;margin:0;padding:24px;font-size:13px}}
.page{{max-width:820px;margin:0 auto;background:#fff;padding:48px 52px;box-shadow:0 2px 14px rgba(30,40,80,.08);position:relative}}
.top{{display:flex;justify-content:space-between;gap:20px;border-bottom:2px solid #2d5be3;padding-bottom:16px}}
.co{{font-size:20px;font-weight:800;color:#2d5be3}} .muted{{color:#718096;white-space:pre-line}} h1{{margin:0;font-size:26px;letter-spacing:.04em}}
.grid{{display:flex;justify-content:space-between;gap:20px;margin:24px 0}} .lbl{{font-size:10px;font-weight:700;letter-spacing:.08em;color:#718096;text-transform:uppercase;margin-bottom:4px}}
table{{width:100%;border-collapse:collapse;margin-top:10px}} th{{text-align:left;font-size:10px;text-transform:uppercase;letter-spacing:.06em;color:#718096;border-bottom:1px solid #e2e8f0;padding:8px}}
td{{padding:8px;border-bottom:1px solid #edf2f7;vertical-align:top}} .n{{text-align:right;white-space:nowrap}}
.tot{{margin-left:auto;width:300px;margin-top:16px}} .tot div{{display:flex;justify-content:space-between;padding:5px 8px}} .tot .g{{font-weight:800;font-size:16px;border-top:2px solid #1e2a4a;margin-top:4px}}
.stamp{{position:absolute;top:40px;right:50%;transform:translateX(50%) rotate(-12deg);font-size:46px;font-weight:900;color:rgba(225,29,72,.18);border:5px solid rgba(225,29,72,.18);padding:4px 18px;border-radius:10px}}
.stamp.paid{{color:rgba(5,150,105,.2);border-color:rgba(5,150,105,.2)}} .foot{{margin-top:30px;color:#718096;font-size:12px;white-space:pre-line}}
@media print{{body{{background:#fff;padding:0}}.page{{box-shadow:none;padding:16px}}}}</style></head><body><div class="page">
{f'<div class="stamp {inv["status"]}">{status}</div>' if status else ''}
<div class="top"><div><div class="co">{h(co.get('name'))}</div><div class="muted">{h(co.get('address'))}</div></div>
<div style="text-align:right"><h1>INVOICE</h1><div style="font-weight:700;margin-top:4px">{h(inv['number'])}</div></div></div>
<div class="grid"><div><div class="lbl">Bill to</div><b>{h(inv['client_name'])}</b><div class="muted">{h(inv['bill_to'])}</div>
{f'<div class="muted">Tax ID: {h(inv["client_tax_id"])}</div>' if inv['client_tax_id'] else ''}</div>
<div style="text-align:right"><div class="lbl">Issue date</div>{h(ops.fmt_date(inv['issue_date']) if inv['issue_date'] else 'Not issued')}
<div class="lbl" style="margin-top:8px">Due date</div>{h(ops.fmt_date(inv['due_date']) if inv['due_date'] else '-')}
<div class="lbl" style="margin-top:8px">Service period</div>{h(ops.fmt_date(inv['period_start']))} to {h(ops.fmt_date(inv['period_end']))}</div></div>
<table><thead><tr><th>Description</th><th class="n">Quantity</th><th class="n">Rate</th><th class="n">Amount</th></tr></thead><tbody>{rows}</tbody></table>
<div class="tot"><div><span>Subtotal</span><span>{money(inv['subtotal'])}</span></div>
<div><span>{h(inv['tax_label'] or 'Tax')} ({inv['tax_pct']:g}%)</span><span>{money(inv['tax_amount'])}</span></div>
<div class="g"><span>Total</span><span>{money(inv['total'])}</span></div></div>
{f'<div class="foot"><b>Notes</b>{chr(10)}{h(inv["notes"])}</div>' if inv['notes'] else ''}
{f'<div class="foot"><b>Payment details</b>{chr(10)}{h(st["invoice"].get("bank_details"))}</div>' if st['invoice'].get('bank_details') else ''}
<div class="foot">{h(st['invoice'].get('footer'))}</div></div></body></html>"""


# ════════════════════════════════════════════════════════════════════════════
# Routes
# ════════════════════════════════════════════════════════════════════════════
def _my_emp(conn, s):
    eid = s.get("employee_id")
    if not eid:
        raise X.ApiError("Your login is not linked to an employee record. Ask HR or an Admin to link it.", 400)
    e = conn.execute("SELECT * FROM employees WHERE id=?", (eid,)).fetchone()
    if not e:
        raise X.ApiError("Your employee record was not found", 404)
    return e


def _my_week(conn, s, qs):
    e = _my_emp(conn, s)
    data = hrats.timesheet_week(conn, qs)
    rows = []
    for r in data["rows"]:
        if r["placement"]["employee_id"] != e["id"]:
            continue
        p = {k: r["placement"].get(k) for k in ("id", "client", "role", "start_date", "end_date", "rate_unit", "employee_name", "status")}
        rows.append({"placement": p, "timesheet": r["timesheet"]})
    return {"week_start": data["week_start"], "days": data["days"], "rows": rows,
            "holidays": {d: n for d, n in conn.execute("SELECT holiday_date, name FROM holidays WHERE holiday_date BETWEEN ? AND ?",
                                                       (data["days"][0], data["days"][6])).fetchall()}}


def _save_timesheet(conn, s, body, allowed_placements=None):
    plid = X.to_int(body.get("placement_id"), "Placement")
    p = conn.execute("SELECT * FROM placements WHERE id=?", (plid,)).fetchone()
    if not p or (allowed_placements is not None and plid not in allowed_placements):
        raise X.ApiError("Placement not found", 404)
    week = hrats.monday_of(body.get("week_start")).isoformat()
    hrs = body.get("hours") or []
    if not isinstance(hrs, list) or len(hrs) != 7:
        raise X.ApiError("Hours must be a list of 7 days")
    hours = [X.to_float(h if h not in (None, "") else 0, "Hours", 0, 24) for h in hrs]
    if body.get("submit") and not any(hours):
        raise X.ApiError("Enter your hours before submitting")
    ex = conn.execute("SELECT * FROM timesheets WHERE placement_id=? AND week_start=?", (plid, week)).fetchone()
    if ex and ex["status"] in ("submitted", "approved"):
        raise X.ApiError(f"This timesheet is already {ex['status']}")
    status = "submitted" if body.get("submit") else "draft"
    note = str(body.get("note") or "")[:500]
    if ex:
        conn.execute("""UPDATE timesheets SET hours=?, total=?, status=?, note=?, submitted_by=?, updated_at=CURRENT_TIMESTAMP WHERE id=?""",
                     (json.dumps(hours), sum(hours), status, note, s["user_id"] if status == "submitted" else ex["submitted_by"], ex["id"]))
        tid = ex["id"]
    else:
        tid = conn.execute("""INSERT INTO timesheets (placement_id, week_start, hours, total, status, note, submitted_by)
                              VALUES (?,?,?,?,?,?,?)""", (plid, week, json.dumps(hours), sum(hours), status, note,
                                                          s["user_id"] if status == "submitted" else None)).lastrowid
    conn.commit()
    return {"success": True, "id": tid, "status": status}


def route(handler, conn, method, path, qs, body, s):
    parts = path.split("/")
    pid = lambda i: X.parse_id(parts[i])
    q1 = lambda k, d="": qs.get(k, [d])[0]
    uid = s["user_id"]

    # ── holidays ──
    if parts[2:3] == ["holidays"]:
        if method == "GET":
            y = q1("year")
            sql, params = "SELECT * FROM holidays", []
            if re.match(r"^\d{4}$", y or ""):
                sql += " WHERE substr(holiday_date,1,4)=?"
                params.append(y)
            return X.rows_dict(conn.execute(sql + " ORDER BY holiday_date", params).fetchall())
        if method in ("POST", "PATCH"):
            f = {}
            if "holiday_date" in body:
                v = str(body["holiday_date"] or "")
                if not X.is_iso_date(v):
                    raise X.ApiError("Choose a valid date")
                f["holiday_date"] = v
            if "name" in body:
                f["name"] = str(body["name"] or "").strip()[:100]
                if not f["name"]:
                    raise X.ApiError("Holiday name is required")
            if "optional" in body:
                f["optional"] = 1 if body["optional"] else 0
            if method == "POST":
                if not f.get("holiday_date") or not f.get("name"):
                    raise X.ApiError("Date and name are required")
                if conn.execute("SELECT 1 FROM holidays WHERE holiday_date=?", (f["holiday_date"],)).fetchone():
                    raise X.ApiError("There is already a holiday on this date", 409)
                cur = conn.execute(f"INSERT INTO holidays ({','.join(f)}) VALUES ({','.join('?' * len(f))})", list(f.values()))
                hid = cur.lastrowid
            else:
                hid = pid(3)
                if not conn.execute("SELECT 1 FROM holidays WHERE id=?", (hid,)).fetchone():
                    raise X.ApiError("Holiday not found", 404)
                if f:
                    conn.execute(f"UPDATE holidays SET {', '.join(k + '=?' for k in f)} WHERE id=?", list(f.values()) + [hid])
            conn.commit()
            _hol["at"] = 0
            return X.row_dict(conn.execute("SELECT * FROM holidays WHERE id=?", (hid,)).fetchone())
        if method == "DELETE":
            if not conn.execute("SELECT 1 FROM holidays WHERE id=?", (pid(3),)).fetchone():
                raise X.ApiError("Holiday not found", 404)
            conn.execute("DELETE FROM holidays WHERE id=?", (pid(3),))
            conn.commit()
            _hol["at"] = 0
            return {"success": True}

    # ── self-service ──
    if parts[2:3] == ["my"]:
        e = _my_emp(conn, s)
        eid = e["id"]
        if path == "/api/my/dashboard":
            bal = leave_balance(conn, eid)
            week = _my_week(conn, s, {})
            tasks = X.rows_dict(conn.execute("""SELECT id, title, category, due_date, doc_required, 'onboarding' AS kind FROM onboarding_tasks
                WHERE employee_id=? AND owner='employee' AND done=0 ORDER BY due_date""", (eid,)).fetchall())
            tasks += X.rows_dict(conn.execute("""SELECT t.id, t.title, t.category, t.due_date, 0 AS doc_required, 'offboarding' AS kind
                FROM offboarding_tasks t JOIN offboarding o ON o.id=t.offboarding_id WHERE t.employee_id=? AND t.owner='employee'
                AND t.done=0 AND o.status='in_progress' ORDER BY t.due_date""", (eid,)).fetchall())
            return {"employee": {k: e[k] for k in ("id", "name", "designation", "employment_type", "status", "join_date", "employee_code")},
                    "leave_balance": bal, "timesheets": week,
                    "pending_leaves": conn.execute("SELECT COUNT(*) FROM leaves WHERE employee_id=? AND status='pending'", (eid,)).fetchone()[0],
                    "tasks": tasks,
                    "documents": {r["status"]: r["n"] for r in conn.execute("SELECT status, COUNT(*) AS n FROM employee_documents WHERE employee_id=? GROUP BY status", (eid,)).fetchall()},
                    "upcoming_holidays": X.rows_dict(conn.execute("SELECT * FROM holidays WHERE holiday_date >= date('now') ORDER BY holiday_date LIMIT 5").fetchall())}
        if path == "/api/my/profile":
            if method == "PATCH":
                f = {k: str(body[k]).strip()[:300] for k in ("phone", "location", "address", "emergency_contact") if k in body}
                if f:
                    conn.execute(f"UPDATE employees SET {', '.join(k + '=?' for k in f)}, updated_at=CURRENT_TIMESTAMP WHERE id=?", list(f.values()) + [eid])
                    conn.commit()
                e = conn.execute("SELECT * FROM employees WHERE id=?", (eid,)).fetchone()
            out = X.row_dict(e)
            out["onboarding"] = X.rows_dict(conn.execute("SELECT * FROM onboarding_tasks WHERE employee_id=? ORDER BY done, sort, id", (eid,)).fetchall())
            out["documents"] = X.rows_dict(conn.execute(DOC_SELECT + " WHERE employee_id=? ORDER BY id DESC", (eid,)).fetchall())
            ob = conn.execute("SELECT id FROM offboarding WHERE employee_id=? AND status='in_progress' ORDER BY id DESC LIMIT 1", (eid,)).fetchone()
            out["offboarding"] = offboarding_detail(conn, ob["id"]) if ob else None
            out["placements"] = [{k: p[k] for k in ("id", "client", "role", "start_date", "end_date", "status", "rate_unit", "pay_rate", "currency")}
                                 for p in conn.execute("SELECT * FROM placements WHERE employee_id=? ORDER BY id DESC", (eid,)).fetchall()]
            out["leave_balance"] = leave_balance(conn, eid)
            out["doc_types"] = DOC_TYPES
            return out
        if path == "/api/my/timesheets":
            if method == "GET":
                return _my_week(conn, s, qs)
            mine = {r[0] for r in conn.execute("SELECT id FROM placements WHERE employee_id=?", (eid,)).fetchall()}
            return _save_timesheet(conn, s, body, mine)
        m = re.match(r"^/api/my/(tasks|offboarding-tasks)/(\d+)/(done|undo)$", path)
        if m:
            table = "onboarding_tasks" if m.group(1) == "tasks" else "offboarding_tasks"
            t = conn.execute(f"SELECT * FROM {table} WHERE id=? AND employee_id=?", (int(m.group(2)), eid)).fetchone()
            if not t or t["owner"] != "employee":
                raise X.ApiError("Task not found", 404)
            done = m.group(3) == "done"
            if table == "onboarding_tasks" and done and t["doc_required"] and not t["document_id"]:
                raise X.ApiError("Please upload the document for this task; it is marked as done automatically")
            conn.execute(f"UPDATE {table} SET done=?, done_at=?, done_by=? WHERE id=?",
                         (1 if done else 0, datetime.now().isoformat(timespec="seconds") if done else None, s["name"] if done else None, t["id"]))
            completed = False
            if table == "onboarding_tasks":
                left = conn.execute("SELECT COUNT(*) FROM onboarding_tasks WHERE employee_id=? AND done=0", (eid,)).fetchone()[0]
                if left == 0 and e["status"] == "onboarding":
                    conn.execute("UPDATE employees SET status='active' WHERE id=?", (eid,))
                    completed = True
            else:
                completed = check_offboarding_done(conn, t["offboarding_id"], s)
            conn.commit()
            return {"success": True, "completed": completed}
        if path == "/api/my/documents" and method == "POST":
            task_id = None
            if body.get("task_id"):
                t = conn.execute("SELECT * FROM onboarding_tasks WHERE id=? AND employee_id=?", (X.to_int(body["task_id"], "Task"), eid)).fetchone()
                if not t:
                    raise X.ApiError("Task not found", 404)
                task_id = t["id"]
                if not body.get("doc_type"):
                    body["doc_type"] = EMPLOYEE_TASK_TITLES.get(t["title"], t["title"])
            did = save_document(conn, eid, body, s, "pending", task_id)
            if task_id:
                conn.execute("UPDATE onboarding_tasks SET done=1, done_at=?, done_by=?, document_id=? WHERE id=?",
                             (datetime.now().isoformat(timespec="seconds"), s["name"], did, task_id))
                left = conn.execute("SELECT COUNT(*) FROM onboarding_tasks WHERE employee_id=? AND done=0", (eid,)).fetchone()[0]
                if left == 0 and e["status"] == "onboarding":
                    conn.execute("UPDATE employees SET status='active' WHERE id=?", (eid,))
            ops.notify(conn, ops.users_with(conn, "hr.write", exclude=uid), "document",
                       f"Document uploaded by {e['name']}: {body.get('doc_type') or 'Other'}", "Please verify it.", "employees", eid)
            conn.commit()
            return X.row_dict(conn.execute(DOC_SELECT + " WHERE id=?", (did,)).fetchone()), 201

    # ── documents ──
    m = re.match(r"^/api/documents/(\d+)(/file)?$", path)
    if m:
        did = int(m.group(1))
        d = conn.execute("SELECT * FROM employee_documents WHERE id=?", (did,)).fetchone()
        if not d:
            raise X.ApiError("Document not found", 404)
        if m.group(2):
            if not (rbac.has(s, "hr.read") or (s.get("employee_id") and s["employee_id"] == d["employee_id"])):
                raise X.ApiError("Document not found", 404)
            full = os.path.join(doc_dir(d["employee_id"]), d["stored"] or "")
            if not d["stored"] or not os.path.isfile(full):
                raise X.ApiError("The file is missing from storage", 404)
            with open(full, "rb") as f:
                return X.FileResponse(f.read(), d["mime"] or "application/octet-stream", d["filename"] or "document")
        if method == "PATCH":
            f = {}
            if "status" in body:
                f["status"] = X.check_enum(body["status"], {"pending", "verified", "rejected"}, "status")
                f["verified_by_name"], f["verified_at"] = s["name"], datetime.now().isoformat(timespec="seconds")
            for k in ("review_note", "doc_type"):
                if k in body:
                    f[k] = str(body[k] or "").strip()[:500]
            if "expiry_date" in body:
                v = str(body["expiry_date"] or "")
                if v and not X.is_iso_date(v):
                    raise X.ApiError("Expiry date must be YYYY-MM-DD")
                f["expiry_date"] = v or None
            if f.get("status") == "rejected" and not f.get("review_note"):
                raise X.ApiError("Please say why the document is rejected so the employee can fix it")
            if f:
                conn.execute(f"UPDATE employee_documents SET {', '.join(k + '=?' for k in f)} WHERE id=?", list(f.values()) + [did])
            if f.get("status") == "rejected" and d["task_id"]:
                conn.execute("UPDATE onboarding_tasks SET done=0, done_at=NULL, done_by=NULL, document_id=NULL WHERE id=?", (d["task_id"],))
                conn.execute("UPDATE employees SET status='onboarding' WHERE id=? AND status='active' AND id IN (SELECT employee_id FROM onboarding_tasks WHERE id=?)", (d["employee_id"], d["task_id"]))
            if f.get("status") in ("verified", "rejected"):
                eu = ops.user_for_employee(conn, d["employee_id"])
                if eu and eu != uid:
                    ops.notify(conn, [eu], "profile", f"Your document was {f['status']}: {d['doc_type']}", f.get("review_note") or "", "myprofile", d["employee_id"])
            conn.commit()
            return X.row_dict(conn.execute(DOC_SELECT + " WHERE id=?", (did,)).fetchone())
        if method == "DELETE":
            try:
                os.remove(os.path.join(doc_dir(d["employee_id"]), d["stored"] or "x"))
            except OSError:
                pass
            if d["task_id"]:
                conn.execute("UPDATE onboarding_tasks SET done=0, done_at=NULL, done_by=NULL, document_id=NULL WHERE id=? AND document_id=?", (d["task_id"], did))
            conn.execute("DELETE FROM employee_documents WHERE id=?", (did,))
            conn.commit()
            return {"success": True}
    m = re.match(r"^/api/employees/(\d+)/leave-adjustments$", path)
    if m:
        eid = int(m.group(1))
        if not conn.execute("SELECT 1 FROM employees WHERE id=?", (eid,)).fetchone():
            raise X.ApiError("Employee not found", 404)
        if method == "POST":
            lt = X.check_enum(body.get("leave_type"), set(k for k, v in hrats.LEAVE_TYPES.items() if v[1] is not None), "leave type")
            year = X.to_int(body.get("year") or date.today().year, "Year", 2000, 2100)
            days = X.to_float(body.get("days"), "Days", -365, 365)
            reason = str(body.get("reason") or "").strip()[:300]
            if not days:
                raise X.ApiError("Enter the number of days (use a minus sign to deduct)")
            if not reason:
                raise X.ApiError("Please give a reason, for example: opening balance carried from the previous system")
            conn.execute("""INSERT INTO leave_adjustments (employee_id, leave_type, year, days, reason, created_by, created_by_name)
                            VALUES (?,?,?,?,?,?,?)""", (eid, lt, year, days, reason, uid, s["name"]))
            conn.commit()
        return X.rows_dict(conn.execute("SELECT * FROM leave_adjustments WHERE employee_id=? ORDER BY year DESC, id DESC", (eid,)).fetchall())
    m = re.match(r"^/api/leave-adjustments/(\d+)$", path)
    if m and method == "DELETE":
        if not conn.execute("SELECT 1 FROM leave_adjustments WHERE id=?", (int(m.group(1)),)).fetchone():
            raise X.ApiError("Adjustment not found", 404)
        conn.execute("DELETE FROM leave_adjustments WHERE id=?", (int(m.group(1)),))
        conn.commit()
        return {"success": True}
    m = re.match(r"^/api/employees/(\d+)/(documents|invite|offboarding)$", path)
    if m:
        eid = int(m.group(1))
        e = conn.execute("SELECT * FROM employees WHERE id=?", (eid,)).fetchone()
        if not e:
            raise X.ApiError("Employee not found", 404)
        sub = m.group(2)
        if sub == "documents":
            if method == "GET":
                return X.rows_dict(conn.execute(DOC_SELECT + " WHERE employee_id=? ORDER BY id DESC", (eid,)).fetchall())
            did = save_document(conn, eid, body, s, "verified")
            conn.commit()
            return X.row_dict(conn.execute(DOC_SELECT + " WHERE id=?", (did,)).fetchone()), 201
        if sub == "invite":
            email = str(body.get("email") or e["email"] or "").strip().lower()
            if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
                raise X.ApiError("Enter a valid email address for the employee's login")
            if conn.execute("SELECT 1 FROM users WHERE employee_id=?", (eid,)).fetchone():
                raise X.ApiError("This employee already has a login")
            if conn.execute("SELECT 1 FROM users WHERE LOWER(email)=?", (email,)).fetchone():
                raise X.ApiError("A user with this email already exists", 409)
            if e["status"] == "exited":
                raise X.ApiError("This employee has exited")
            temp = ops.make_temp_password()
            cur = conn.execute("""INSERT INTO users (name, email, password_hash, role, title, employee_id, active, must_change_password)
                                  VALUES (?,?,?, 'employee', ?, ?, 1, 1)""", (e["name"], email, X.hash_password(temp), e["designation"], eid))
            if not e["email"]:
                conn.execute("UPDATE employees SET email=? WHERE id=?", (email, eid))
            st = ops.settings(conn)
            ops.enqueue_email(conn, email, f"Your {st['company'].get('name')} employee portal login",
                              f"Hello {e['name']},\n\nAn employee portal login has been created for you. Use it to complete your onboarding "
                              f"tasks, upload documents, apply for leave and submit timesheets.\n\nSign in: {ops.base_url()}\nEmail: {email}\n"
                              f"Temporary password: {temp}\n\nYou will be asked to choose a new password when you first sign in.",
                              to_name=e["name"], category="invite", employee_id=eid, session=s)
            X.log_activity(conn, "created", "user", cur.lastrowid, f"Portal login created for {e['name']}", uid)
            conn.commit()
            return {"success": True, "user_id": cur.lastrowid, "email": email, "temp_password": temp}, 201
        if sub == "offboarding" and method == "POST":
            if e["status"] == "exited":
                raise X.ApiError("This employee has already exited")
            if conn.execute("SELECT 1 FROM offboarding WHERE employee_id=? AND status='in_progress'", (eid,)).fetchone():
                raise X.ApiError("Offboarding is already in progress for this employee")
            lwd = str(body.get("last_working_day") or "")
            if not X.is_iso_date(lwd):
                raise X.ApiError("Choose the last working day")
            reason = X.check_enum(body.get("reason") or "resignation", set(EXIT_REASONS), "reason")
            rd = X.to_date(body.get("resignation_date"), "Resignation date") or date.today().isoformat()
            cur = conn.execute("""INSERT INTO offboarding (employee_id, reason, resignation_date, last_working_day, notes, initiated_by, initiated_by_name)
                                  VALUES (?,?,?,?,?,?,?)""", (eid, reason, rd, lwd, str(body.get("notes") or "")[:2000], uid, s["name"]))
            oid = cur.lastrowid
            tasks = list(OFFBOARDING_TEMPLATE) + (OFFBOARDING_CONSULTANT if e["employment_type"] in ("Consultant", "Contract") else [])
            base = date.fromisoformat(lwd)
            for i, (title, cat, owner, off) in enumerate(tasks):
                conn.execute("""INSERT INTO offboarding_tasks (offboarding_id, employee_id, title, category, owner, due_date, sort)
                                VALUES (?,?,?,?,?,?,?)""", (oid, eid, title, cat, owner, (base + timedelta(days=off)).isoformat(), i))
            conn.execute("UPDATE employees SET status='on_notice', exit_date=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (lwd, eid))
            eu = ops.user_for_employee(conn, eid)
            if eu:
                ops.notify(conn, [eu], "profile", "Your offboarding checklist is ready",
                           f"Last working day: {ops.fmt_date(lwd)}. Please complete the tasks assigned to you.", "myprofile", eid)
            X.log_activity(conn, "updated", "employee", eid, f"Offboarding started for {e['name']} (last day {lwd})", uid)
            conn.commit()
            return offboarding_detail(conn, oid), 201

    # ── offboarding ──
    if parts[2:3] == ["offboarding"]:
        if method == "GET" and len(parts) == 3:
            rows = X.rows_dict(conn.execute("""SELECT o.*, e.name AS employee_name, e.designation, e.employment_type,
                (SELECT COUNT(*) FROM offboarding_tasks t WHERE t.offboarding_id=o.id) AS tasks_total,
                (SELECT COUNT(*) FROM offboarding_tasks t WHERE t.offboarding_id=o.id AND t.done=1) AS tasks_done,
                (SELECT COUNT(*) FROM offboarding_tasks t WHERE t.offboarding_id=o.id AND t.done=0 AND t.due_date < date('now')) AS overdue
                FROM offboarding o JOIN employees e ON e.id=o.employee_id
                WHERE o.status='in_progress' OR o.updated_at >= date('now','-90 day') ORDER BY o.status='in_progress' DESC, o.last_working_day""").fetchall())
            return rows
        oid = pid(3)
        o = conn.execute("SELECT * FROM offboarding WHERE id=?", (oid,)).fetchone()
        if not o:
            raise X.ApiError("Offboarding record not found", 404)
        if method == "GET":
            return offboarding_detail(conn, oid)
        if method == "PATCH":
            f = {}
            for k in ("notes", "exit_interview"):
                if k in body:
                    f[k] = str(body[k] or "")[:4000]
            if "reason" in body:
                f["reason"] = X.check_enum(body["reason"], set(EXIT_REASONS), "reason")
            if "rehire_eligible" in body:
                f["rehire_eligible"] = None if body["rehire_eligible"] in (None, "") else (1 if body["rehire_eligible"] else 0)
            if "last_working_day" in body:
                v = str(body["last_working_day"] or "")
                if not X.is_iso_date(v):
                    raise X.ApiError("Choose a valid last working day")
                f["last_working_day"] = v
                conn.execute("UPDATE employees SET exit_date=? WHERE id=?", (v, o["employee_id"]))
            if f:
                conn.execute(f"UPDATE offboarding SET {', '.join(k + '=?' for k in f)}, updated_at=CURRENT_TIMESTAMP WHERE id=?", list(f.values()) + [oid])
                conn.commit()
            return offboarding_detail(conn, oid)
        if method == "POST" and len(parts) == 5:
            act = parts[4]
            if act == "tasks":
                title = str(body.get("title") or "").strip()
                if not title:
                    raise X.ApiError("Task title is required")
                conn.execute("""INSERT INTO offboarding_tasks (offboarding_id, employee_id, title, category, owner, due_date, sort)
                                VALUES (?,?,?,?,?,?,99)""", (oid, o["employee_id"], title[:200], str(body.get("category") or "Other")[:40],
                                                             "employee" if body.get("owner") == "employee" else "hr", X.to_date(body.get("due_date"), "Due date")))
                conn.commit()
                return offboarding_detail(conn, oid)
            if o["status"] != "in_progress":
                raise X.ApiError(f"This offboarding is already {o['status']}")
            if act == "cancel":
                conn.execute("UPDATE offboarding SET status='cancelled', updated_at=CURRENT_TIMESTAMP WHERE id=?", (oid,))
                conn.execute("UPDATE employees SET status='active', exit_date=NULL WHERE id=?", (o["employee_id"],))
                conn.commit()
                return offboarding_detail(conn, oid)
            left = conn.execute("SELECT COUNT(*) FROM offboarding_tasks WHERE offboarding_id=? AND done=0", (oid,)).fetchone()[0]
            if left and not body.get("force"):
                raise X.ApiError(f"{left} task(s) are still open. Complete them, or confirm to close the offboarding anyway.")
            complete_offboarding(conn, oid, s)
            conn.commit()
            return offboarding_detail(conn, oid)
    m = re.match(r"^/api/offboarding-tasks/(\d+)$", path)
    if m:
        t = conn.execute("SELECT * FROM offboarding_tasks WHERE id=?", (int(m.group(1)),)).fetchone()
        if not t:
            raise X.ApiError("Task not found", 404)
        if method == "DELETE":
            conn.execute("DELETE FROM offboarding_tasks WHERE id=?", (t["id"],))
            conn.commit()
            return {"success": True}
        if "done" in body:
            done = 1 if body["done"] else 0
            conn.execute("UPDATE offboarding_tasks SET done=?, done_at=?, done_by=? WHERE id=?",
                         (done, datetime.now().isoformat(timespec="seconds") if done else None, s["name"] if done else None, t["id"]))
        if body.get("title"):
            conn.execute("UPDATE offboarding_tasks SET title=? WHERE id=?", (str(body["title"]).strip()[:200], t["id"]))
        if "due_date" in body:
            conn.execute("UPDATE offboarding_tasks SET due_date=? WHERE id=?", (X.to_date(body["due_date"], "Due date"), t["id"]))
        completed = check_offboarding_done(conn, t["offboarding_id"], s) if body.get("done") else False
        conn.commit()
        return {"success": True, "offboarding_completed": completed}

    # ── protect invoiced timesheets ──
    m = re.match(r"^/api/(placements|employees)/(\d+)$", path)
    if m and method == "DELETE":
        col = "t.placement_id=?" if m.group(1) == "placements" else "t.placement_id IN (SELECT id FROM placements WHERE employee_id=?)"
        if conn.execute(f"""SELECT 1 FROM timesheets t JOIN invoices i ON i.id=t.invoice_id WHERE {col} AND i.status!='cancelled'""",
                        (int(m.group(2)),)).fetchone():
            raise X.ApiError("This record has invoiced timesheets and cannot be deleted. End or archive it instead.")
        if m.group(1) == "employees":
            for d in conn.execute("SELECT stored FROM employee_documents WHERE employee_id=?", (int(m.group(2)),)).fetchall():
                try:
                    os.remove(os.path.join(doc_dir(int(m.group(2))), d["stored"] or "x"))
                except OSError:
                    pass
            for t in ("employee_documents", "offboarding_tasks", "offboarding", "leave_adjustments"):
                conn.execute(f"DELETE FROM {t} WHERE employee_id=?", (int(m.group(2)),))
        return NOT_HANDLED
    m = re.match(r"^/api/timesheets/(\d+)/(approve|reject|submit)$", path)
    if m:
        t = conn.execute("SELECT invoice_id FROM timesheets WHERE id=?", (int(m.group(1)),)).fetchone()
        if t and t["invoice_id"] and conn.execute("SELECT 1 FROM invoices WHERE id=? AND status!='cancelled'", (t["invoice_id"],)).fetchone():
            raise X.ApiError("This timesheet is already invoiced")
        return NOT_HANDLED

    # ── clients ──
    if parts[2:3] == ["clients"]:
        if method == "GET":
            rows = {r["name"].lower(): X.row_dict(r) for r in conn.execute("SELECT * FROM clients").fetchall()}
            for r in conn.execute("SELECT DISTINCT client FROM placements WHERE client IS NOT NULL AND client!=''").fetchall():
                if r["client"].lower() not in rows:
                    rows[r["client"].lower()] = {"id": None, "name": r["client"], "billing_address": None, "email": None, "tax_id": None, "payment_terms_days": None}
            out = sorted(rows.values(), key=lambda x: x["name"].lower())
            for c in out:
                c["unbilled_hours"] = conn.execute("""SELECT COALESCE(SUM(t.total),0) FROM timesheets t JOIN placements p ON p.id=t.placement_id
                    WHERE LOWER(p.client)=LOWER(?) AND t.status='approved' AND (t.invoice_id IS NULL OR t.invoice_id IN
                    (SELECT id FROM invoices WHERE status='cancelled'))""", (c["name"],)).fetchone()[0]
            return out
        f = {}
        for k in ("name", "billing_address", "email", "tax_id"):
            if k in body:
                f[k] = str(body[k] or "").strip()[:500]
        if "payment_terms_days" in body:
            f["payment_terms_days"] = X.to_int(body["payment_terms_days"], "Payment terms", 0, 365) if body["payment_terms_days"] not in (None, "") else None
        if method == "POST":
            if not f.get("name"):
                raise X.ApiError("Client name is required")
            ex = conn.execute("SELECT id FROM clients WHERE LOWER(name)=LOWER(?)", (f["name"],)).fetchone()
            if ex:
                conn.execute(f"UPDATE clients SET {', '.join(k + '=?' for k in f)} WHERE id=?", list(f.values()) + [ex["id"]])
                cid = ex["id"]
            else:
                cid = conn.execute(f"INSERT INTO clients ({','.join(f)}) VALUES ({','.join('?' * len(f))})", list(f.values())).lastrowid
        else:
            cid = pid(3)
            if not conn.execute("SELECT 1 FROM clients WHERE id=?", (cid,)).fetchone():
                raise X.ApiError("Client not found", 404)
            if "name" in f and not f["name"]:
                raise X.ApiError("Client name cannot be empty")
            if f:
                conn.execute(f"UPDATE clients SET {', '.join(k + '=?' for k in f)} WHERE id=?", list(f.values()) + [cid])
        conn.commit()
        return X.row_dict(conn.execute("SELECT * FROM clients WHERE id=?", (cid,)).fetchone())

    # ── invoices ──
    if parts[2:3] == ["invoices"]:
        st = ops.settings(conn)
        if method == "GET" and len(parts) == 3:
            rows = X.rows_dict(conn.execute("""SELECT i.*, (SELECT COUNT(*) FROM invoice_lines l WHERE l.invoice_id=i.id) AS line_count
                FROM invoices i ORDER BY i.id DESC""").fetchall())
            today = date.today().isoformat()
            for r in rows:
                r["overdue"] = r["status"] == "issued" and bool(r["due_date"]) and r["due_date"] < today
            out_by_cur = {}
            for r in rows:
                if r["status"] == "issued":
                    out_by_cur[r["currency"]] = round(out_by_cur.get(r["currency"], 0) + r["total"], 2)
            return {"invoices": rows, "summary": {"outstanding": out_by_cur, "overdue": sum(1 for r in rows if r["overdue"]),
                                                  "drafts": sum(1 for r in rows if r["status"] == "draft"),
                                                  "paid_this_month": sum(1 for r in rows if r["status"] == "paid" and str(r["paid_at"] or "")[:7] == today[:7])}}
        if method == "POST" and path == "/api/invoices/preview":
            client = str(body.get("client") or "").strip()
            ps, pe = str(body.get("period_start") or ""), str(body.get("period_end") or "")
            if not client or not X.is_iso_date(ps) or not X.is_iso_date(pe) or pe < ps:
                raise X.ApiError("Choose the client and a valid billing period")
            lines, curs, missing, pending = invoice_lines_for(conn, client, ps, pe)
            tax_pct = st["invoice"].get("tax_pct") or 0
            sub, tax, total = invoice_totals(conn, lines, tax_pct)
            cl = conn.execute("SELECT * FROM clients WHERE LOWER(name)=LOWER(?)", (client,)).fetchone()
            return {"lines": lines, "currencies": sorted(curs), "missing_rate": missing, "pending_timesheets": pending,
                    "subtotal": sub, "tax_pct": tax_pct, "tax_label": st["invoice"].get("tax_label"), "tax_amount": tax, "total": total,
                    "client": X.row_dict(cl) if cl else None}
        if method == "POST" and len(parts) == 3:
            client = str(body.get("client") or "").strip()
            ps, pe = str(body.get("period_start") or ""), str(body.get("period_end") or "")
            if not client or not X.is_iso_date(ps) or not X.is_iso_date(pe) or pe < ps:
                raise X.ApiError("Choose the client and a valid billing period")
            lines, curs, missing, pending = invoice_lines_for(conn, client, ps, pe)
            if not lines:
                raise X.ApiError("There are no approved, uninvoiced timesheets for this client in the selected period")
            if len(curs) > 1:
                raise X.ApiError("The timesheets use different currencies. Invoice each currency separately.")
            tax_pct = X.to_float(body.get("tax_pct") if body.get("tax_pct") not in (None, "") else st["invoice"].get("tax_pct") or 0, "Tax %", 0, 100)
            sub, tax, total = invoice_totals(conn, lines, tax_pct)
            cl = conn.execute("SELECT * FROM clients WHERE LOWER(name)=LOWER(?)", (client,)).fetchone()
            bill_to = str(body.get("bill_to") if body.get("bill_to") is not None else (cl["billing_address"] if cl else "") or "")[:1000]
            email = str(body.get("client_email") if body.get("client_email") is not None else (cl["email"] if cl else "") or "")[:200]
            tax_id = str(body.get("client_tax_id") if body.get("client_tax_id") is not None else (cl["tax_id"] if cl else "") or "")[:100]
            number = next_invoice_number(conn)
            cur = conn.execute("""INSERT INTO invoices (number, client_name, bill_to, client_email, client_tax_id, period_start, period_end, currency,
                subtotal, tax_label, tax_pct, tax_amount, total, status, notes, created_by, created_by_name)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?, 'draft', ?,?,?)""",
                               (number, client, bill_to, email, tax_id, ps, pe, next(iter(curs)), sub, st["invoice"].get("tax_label"), tax_pct, tax, total,
                                str(body.get("notes") or "")[:2000], uid, s["name"]))
            iid = cur.lastrowid
            for l in lines:
                conn.execute("""INSERT INTO invoice_lines (invoice_id, placement_id, timesheet_id, employee_name, role, week_start, description,
                                quantity, unit, rate, amount) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                             (iid, l["placement_id"], l["timesheet_id"], l["employee_name"], l["role"], l["week_start"], l["description"],
                              l["quantity"], l["unit"], l["rate"], l["amount"]))
                conn.execute("UPDATE timesheets SET invoice_id=? WHERE id=?", (iid, l["timesheet_id"]))
            if body.get("save_client", True) and (bill_to or email or tax_id):
                if cl:
                    conn.execute("UPDATE clients SET billing_address=?, email=?, tax_id=? WHERE id=?", (bill_to, email, tax_id, cl["id"]))
                else:
                    conn.execute("INSERT INTO clients (name, billing_address, email, tax_id) VALUES (?,?,?,?)", (client, bill_to, email, tax_id))
            X.log_activity(conn, "created", "invoice", iid, f"Invoice {number} drafted for {client}", uid)
            conn.commit()
            return invoice_detail(conn, iid), 201
        iid = pid(3)
        inv = invoice_detail(conn, iid)
        if method == "GET" and len(parts) == 4:
            return inv
        if method == "GET" and len(parts) == 5 and parts[4] == "html":
            return {"html": invoice_html(conn, inv), "number": inv["number"]}
        if method == "PATCH":
            if inv["status"] != "draft":
                raise X.ApiError("Only draft invoices can be edited")
            f = {}
            for k in ("bill_to", "client_email", "client_tax_id", "notes"):
                if k in body:
                    f[k] = str(body[k] or "")[:2000]
            if "due_date" in body:
                v = str(body["due_date"] or "")
                if v and not X.is_iso_date(v):
                    raise X.ApiError("Due date must be YYYY-MM-DD")
                f["due_date"] = v or None
            if "tax_pct" in body:
                f["tax_pct"] = X.to_float(body["tax_pct"], "Tax %", 0, 100)
                f["tax_amount"] = round(inv["subtotal"] * f["tax_pct"] / 100, 2)
                f["total"] = round(inv["subtotal"] + f["tax_amount"], 2)
            if f:
                conn.execute(f"UPDATE invoices SET {', '.join(k + '=?' for k in f)}, updated_at=CURRENT_TIMESTAMP WHERE id=?", list(f.values()) + [iid])
                conn.commit()
            return invoice_detail(conn, iid)
        if method == "DELETE":
            if inv["status"] != "draft":
                raise X.ApiError("Only draft invoices can be deleted. Cancel an issued invoice instead.")
            conn.execute("UPDATE timesheets SET invoice_id=NULL WHERE invoice_id=?", (iid,))
            conn.execute("DELETE FROM invoice_lines WHERE invoice_id=?", (iid,))
            conn.execute("DELETE FROM invoices WHERE id=?", (iid,))
            conn.commit()
            return {"success": True}
        if method == "POST" and len(parts) == 5:
            act = parts[4]
            if act == "issue":
                if inv["status"] != "draft":
                    raise X.ApiError("Only draft invoices can be issued")
                issue = date.today()
                cl = conn.execute("SELECT payment_terms_days FROM clients WHERE LOWER(name)=LOWER(?)", (inv["client_name"],)).fetchone()
                terms = (cl["payment_terms_days"] if cl and cl["payment_terms_days"] is not None else st["invoice"].get("payment_terms_days")) or 30
                due = inv["due_date"] or (issue + timedelta(days=int(terms))).isoformat()
                conn.execute("UPDATE invoices SET status='issued', issue_date=?, due_date=?, issued_at=CURRENT_TIMESTAMP, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                             (issue.isoformat(), due, iid))
            elif act == "paid":
                if inv["status"] != "issued":
                    raise X.ApiError("Only issued invoices can be marked as paid")
                conn.execute("UPDATE invoices SET status='paid', paid_at=CURRENT_TIMESTAMP, paid_note=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                             (str(body.get("note") or "")[:500], iid))
            elif act == "cancel":
                if inv["status"] not in ("draft", "issued"):
                    raise X.ApiError(f"This invoice is already {inv['status']}")
                conn.execute("UPDATE invoices SET status='cancelled', paid_note=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (str(body.get("note") or "")[:500], iid))
                conn.execute("UPDATE timesheets SET invoice_id=NULL WHERE invoice_id=?", (iid,))
            elif act == "email":
                if inv["status"] == "draft":
                    raise X.ApiError("Issue the invoice before emailing it")
                to = str(body.get("to") or inv["client_email"] or "").strip()
                if "@" not in to:
                    raise X.ApiError("Add the client's billing email")
                html = invoice_html(conn, invoice_detail(conn, iid))
                ops.enqueue_email(conn, to, f"Invoice {inv['number']} from {st['company'].get('name')}",
                                  f"Dear {inv['client_name']} team,\n\nPlease find attached invoice {inv['number']} for {inv['currency']} {inv['total']:,.2f}, "
                                  f"due on {ops.fmt_date(inv['due_date'])}.\n\n{st['invoice'].get('footer') or ''}\n\n{st['company'].get('name')}",
                                  attachments=[{"filename": f"{inv['number']}.html", "mime": "text/html", "content_b64": base64.b64encode(html.encode()).decode()}],
                                  category="invoice", related=f"invoice:{iid}", session=s)
            conn.commit()
            return invoice_detail(conn, iid)

    return NOT_HANDLED
