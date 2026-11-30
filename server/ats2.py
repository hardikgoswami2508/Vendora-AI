"""
Vendora AI 1.6.0 - ATS additions.

Job requisitions with approval, offer letters with online e-signature, interview calendar invites
(.ics) with clash checks, candidate email communication, talent pool search and recruitment reports.
"""
import base64
import json
import re
import secrets
import statistics
from datetime import date, datetime, timedelta

import rbac
import ops
import hrats
import config

X = None
NOT_HANDLED = ops.NOT_HANDLED


def bind(module):
    global X
    X = module


SCHEMA = """
CREATE TABLE IF NOT EXISTS requisitions (
    id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, department TEXT, client TEXT,
    employment_type TEXT DEFAULT 'Full-time', headcount INTEGER DEFAULT 1, location TEXT, budget TEXT, stack TEXT DEFAULT '[]',
    description TEXT, justification TEXT, target_date TEXT, hiring_manager_id INTEGER, priority TEXT DEFAULT 'medium',
    is_public INTEGER DEFAULT 1, status TEXT DEFAULT 'pending_approval', requested_by INTEGER, approved_by INTEGER,
    approved_at DATETIME, decision_note TEXT, requirement_id INTEGER,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
"""
REQ_STATUSES = ["draft", "pending_approval", "approved", "rejected", "cancelled"]


def migrate(conn):
    c = conn.cursor()
    c.executescript(SCHEMA)
    ops._add_cols(c, "requirements", [("headcount", "INTEGER DEFAULT 1"), ("requisition_id", "INTEGER")])
    ops._add_cols(c, "offers", [("letter_html", "TEXT"), ("sign_token", "TEXT"), ("sign_expires", "TEXT"),
                                ("signed_name", "TEXT"), ("signed_at", "DATETIME"), ("signed_ip", "TEXT"), ("signed_ua", "TEXT"),
                                ("response_note", "TEXT"), ("sent_at", "DATETIME")])
    ops._add_cols(c, "interviews", [("meeting_link", "TEXT"), ("ics_sequence", "INTEGER DEFAULT 0"),
                                    ("invite_candidate", "INTEGER DEFAULT 0"), ("extra_attendees", "TEXT"),
                                    ("invites_sent_at", "DATETIME")])
    if config.DEMO and not c.execute("SELECT value FROM app_meta WHERE key='seed_ats2_v1'").fetchone():
        hm = c.execute("SELECT id FROM users WHERE email='manager@vendora.ai'").fetchone()
        if hm:
            c.execute("""INSERT INTO requisitions (title, department, client, employment_type, headcount, location, budget, stack,
                         description, justification, target_date, hiring_manager_id, priority, status, requested_by)
                         VALUES ('Senior Node.js Developer', 'Engineering', 'TechCorp Inc.', 'Contract', 2, 'Remote', '$90-110/hr',
                         '["Node.js","TypeScript","AWS"]', 'Backend services for the TechCorp payments platform.',
                         'TechCorp extended the payments programme by six months and asked for two additional backend engineers.',
                         ?, ?, 'high', 'pending_approval', ?)""",
                      ((date.today() + timedelta(days=30)).isoformat(), hm["id"], hm["id"]))
        c.execute("INSERT OR REPLACE INTO app_meta (key, value) VALUES ('seed_ats2_v1', ?)", (datetime.now().isoformat(),))


# ════════════════════════════════════════════════════════════════════════════
# Time and calendar helpers
# ════════════════════════════════════════════════════════════════════════════
def parse_time(t):
    """'10:00 AM' / '2:30 pm' / '14:00' -> minutes after midnight, or None for TBD."""
    s = str(t or "").strip().upper()
    m = re.match(r"^(\d{1,2})(?::(\d{2}))?\s*(AM|PM)?$", s)
    if not m:
        return None
    h, mi, ap = int(m.group(1)), int(m.group(2) or 0), m.group(3)
    if ap == "PM" and h < 12:
        h += 12
    if ap == "AM" and h == 12:
        h = 0
    if h > 23 or mi > 59:
        return None
    return h * 60 + mi


def fmt_minutes(m):
    h, mi = divmod(m, 60)
    return f"{(h % 12) or 12}:{mi:02d} {'AM' if h < 12 else 'PM'}"


def _ics_text(v):
    return str(v or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r", "").replace("\n", "\\n")


def _fold(line):
    out, b = [], line.encode("utf-8")
    while len(b) > 74:
        cut = 74
        while cut > 0 and (b[cut] & 0xC0) == 0x80:
            cut -= 1
        out.append(b[:cut].decode("utf-8"))
        b = b" " + b[cut:]
    out.append(b.decode("utf-8"))
    return "\r\n".join(out)


def interview_attendees(conn, iv):
    people = []
    if iv["interviewer_user_id"]:
        u = conn.execute("SELECT name, email FROM users WHERE id=?", (iv["interviewer_user_id"],)).fetchone()
        if u:
            people.append(("panel", u["name"], u["email"]))
    for e in re.split(r"[,;\s]+", iv["extra_attendees"] or ""):
        if "@" in e:
            people.append(("panel", e, e))
    if iv["invite_candidate"]:
        c = conn.execute("SELECT name, email FROM candidates WHERE id=?", (iv["candidate_id"],)).fetchone()
        if c and c["email"]:
            people.append(("candidate", c["name"], c["email"]))
    seen, out = set(), []
    for p in people:
        if p[2].lower() not in seen:
            seen.add(p[2].lower())
            out.append(p)
    return out


def build_ics(conn, iv, method="REQUEST"):
    st = ops.settings(conn)
    cand = conn.execute("SELECT c.name, r.title FROM candidates c LEFT JOIN requirements r ON r.id=c.requirement_id WHERE c.id=?",
                        (iv["candidate_id"],)).fetchone()
    title = f"{iv['interview_type']} interview: {cand['name'] if cand else 'Candidate'}" + (f" ({cand['title']})" if cand and cand["title"] else "")
    start_m = parse_time(iv["interview_time"])
    stamp = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "PRODID:-//Vendora AI//Interviews//EN", "VERSION:2.0", "CALSCALE:GREGORIAN", f"METHOD:{method}",
             "BEGIN:VEVENT", f"UID:interview-{iv['id']}@vendora-ai", f"SEQUENCE:{iv['ics_sequence'] or 0}", f"DTSTAMP:{stamp}"]
    if not X.is_iso_date(iv["interview_date"]):
        raise X.ApiError("This interview has no valid date. Edit the interview and choose a date first.")
    d = date.fromisoformat(iv["interview_date"])
    if start_m is None:
        lines += [f"DTSTART;VALUE=DATE:{d.strftime('%Y%m%d')}", f"DTEND;VALUE=DATE:{(d + timedelta(days=1)).strftime('%Y%m%d')}"]
    else:
        local = datetime(d.year, d.month, d.day) + timedelta(minutes=start_m)
        utc = local - timedelta(minutes=ops.utc_offset_minutes())
        end = utc + timedelta(minutes=int(iv["duration"] or 60))
        lines += [f"DTSTART:{utc.strftime('%Y%m%dT%H%M%SZ')}", f"DTEND:{end.strftime('%Y%m%dT%H%M%SZ')}"]
    desc = f"{iv['interview_type']} interview ({iv['mode']}).\n"
    if iv["meeting_link"]:
        desc += f"Join: {iv['meeting_link']}\n"
    if iv["notes"] and method != "CANCEL":
        desc += f"Notes: {iv['notes']}\n"
    lines += [f"SUMMARY:{_ics_text(title)}", f"DESCRIPTION:{_ics_text(desc)}",
              f"LOCATION:{_ics_text(iv['meeting_link'] or iv['mode'] or '')}",
              f"STATUS:{'CANCELLED' if method == 'CANCEL' else 'CONFIRMED'}"]
    org = st["smtp"].get("from_email") or st["company"].get("email") or "no-reply@vendora.local"
    lines.append(f"ORGANIZER;CN={_ics_text(st['company'].get('name'))}:mailto:{org}")
    for kind, name, email in interview_attendees(conn, iv):
        lines.append(f"ATTENDEE;CN={_ics_text(name)};ROLE=REQ-PARTICIPANT;PARTSTAT=NEEDS-ACTION;RSVP=TRUE:mailto:{email}")
    lines += ["END:VEVENT", "END:VCALENDAR"]
    return "\r\n".join(_fold(l) for l in lines) + "\r\n"


def send_invites(conn, iid, session, method="REQUEST", reason=""):
    iv = conn.execute("SELECT * FROM interviews WHERE id=?", (iid,)).fetchone()
    if not iv:
        return 0
    people = interview_attendees(conn, iv)
    if not people:
        return 0
    ics = build_ics(conn, iv, method)
    att = [{"filename": "invite.ics" if method != "CANCEL" else "cancel.ics", "mime": f"text/calendar; method={method}",
            "content_b64": base64.b64encode(ics.encode()).decode()}]
    cand = conn.execute("SELECT c.*, r.title AS req_title FROM candidates c LEFT JOIN requirements r ON r.id=c.requirement_id WHERE c.id=?",
                        (iv["candidate_id"],)).fetchone()
    when = f"{ops.fmt_date(iv['interview_date'])} at {iv['interview_time'] or 'TBD'}"
    verb = {"REQUEST": "Interview" if not reason else "Updated interview", "CANCEL": "Cancelled interview"}[method]
    n = 0
    for kind, name, email in people:
        if kind == "candidate" and method == "REQUEST" and not reason:
            tpl = conn.execute("SELECT * FROM email_templates WHERE key='interview_invite'").fetchone()
            ctx = ops.candidate_context(conn, iv["candidate_id"], session, {
                "interview_date": ops.fmt_date(iv["interview_date"]), "interview_time": iv["interview_time"] or "TBD",
                "interview_type": iv["interview_type"], "interview_mode": iv["mode"], "meeting_link": iv["meeting_link"] or "Shared separately"})
            subject, text = ops.render(tpl["subject"], ctx), ops.render(tpl["body"], ctx)
        else:
            subject = f"{verb}: {cand['name'] if cand else 'Candidate'} ({iv['interview_type']}), {when}"
            text = (f"Hello {name},\n\n{verb} with {cand['name'] if cand else 'the candidate'}"
                    f"{' for ' + cand['req_title'] if cand and cand['req_title'] else ''}.\n\nWhen: {when} ({iv['duration']} minutes)\n"
                    f"Mode: {iv['mode']}\n" + (f"Meeting link: {iv['meeting_link']}\n" if iv["meeting_link"] else "") +
                    (f"\n{reason}\n" if reason else "") +
                    ("\nThe calendar invite is attached." if method != "CANCEL" else "\nThe calendar entry has been cancelled."))
        ops.enqueue_email(conn, email, subject, text, to_name=name, attachments=att, category="interview_invite",
                          candidate_id=iv["candidate_id"] if kind == "candidate" else None, related=f"interview:{iid}", session=session)
        n += 1
    conn.execute("UPDATE interviews SET invites_sent_at=CURRENT_TIMESTAMP WHERE id=?", (iid,))
    return n


def clash_check(conn, body):
    d = str(body.get("date") or "")
    if not X.is_iso_date(d):
        return {"clashes": [], "panel_day": [], "candidate_day": [], "warnings": []}
    start = parse_time(body.get("time"))
    try:
        dur = max(5, min(600, int(float(body.get("duration") or 60))))
    except (TypeError, ValueError):
        dur = 60
    exclude = body.get("exclude_id")
    uid = body.get("interviewer_user_id")
    cid = body.get("candidate_id")
    warnings, clashes = [], []

    def day_list(where, params):
        rows = conn.execute(f"""SELECT i.id, i.interview_time, i.duration, i.interview_type, c.name AS candidate_name
            FROM interviews i LEFT JOIN candidates c ON c.id=i.candidate_id WHERE i.interview_date=? AND i.status IN ('scheduled','pending')
            AND {where}{' AND i.id!=?' if exclude else ''} ORDER BY i.interview_time""",
                            [d] + params + ([exclude] if exclude else [])).fetchall()
        return [dict(r) for r in rows]

    def overlaps(r):
        s2 = parse_time(r["interview_time"])
        if start is None or s2 is None:
            return False
        return start < s2 + int(r["duration"] or 60) and s2 < start + dur

    panel_day = day_list("i.interviewer_user_id=?", [uid]) if uid else []
    cand_day = day_list("i.candidate_id=?", [cid]) if cid else []
    for r in panel_day:
        if overlaps(r):
            clashes.append(f"The panel member already has an interview at {r['interview_time']} ({r['candidate_name']}).")
    for r in cand_day:
        if overlaps(r):
            clashes.append(f"The candidate already has an interview at {r['interview_time']}.")
    if uid:
        u = conn.execute("SELECT employee_id, name FROM users WHERE id=?", (uid,)).fetchone()
        if u and u["employee_id"] and conn.execute("""SELECT 1 FROM leaves WHERE employee_id=? AND status IN ('approved','pending')
                                                      AND ? BETWEEN start_date AND end_date""", (u["employee_id"], d)).fetchone():
            warnings.append(f"{u['name']} is on leave (approved or requested) on this date.")
    try:
        h = conn.execute("SELECT name FROM holidays WHERE holiday_date=?", (d,)).fetchone()
        if h:
            warnings.append(f"This date is a company holiday ({h['name']}).")
    except Exception:
        pass
    if date.fromisoformat(d).weekday() >= 5:
        warnings.append("This date is a weekend.")
    if date.fromisoformat(d) < date.today():
        warnings.append("This date is in the past.")
    return {"clashes": clashes, "warnings": warnings, "panel_day": panel_day, "candidate_day": cand_day}


# ════════════════════════════════════════════════════════════════════════════
# Offer letters and e-signature
# ════════════════════════════════════════════════════════════════════════════
def _h(s):
    return str(s if s is not None else "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def offer_context(conn, o):
    st = ops.settings(conn)
    cand = conn.execute("SELECT * FROM candidates WHERE id=?", (o["candidate_id"],)).fetchone()
    req = conn.execute("SELECT * FROM requirements WHERE id=?", (o["requirement_id"],)).fetchone() if o["requirement_id"] else None
    comp = f"{o['currency'] or ''} {o['compensation']:,.2f}".replace(".00", "") + f" {o['compensation_unit'] or ''}" if o["compensation"] is not None else "As discussed"
    deadline = o["sign_expires"] or (date.today() + timedelta(days=int(st["ats"].get("offer_link_days") or 14))).isoformat()
    client = req["client"] if req and o["offer_type"] == "Contract" else ""
    return {"candidate_name": cand["name"] if cand else "", "candidate_first_name": (cand["name"] if cand else "").split(" ")[0],
            "job_title": (req["title"] if req else None) or (cand["role"] if cand else "") or "the role",
            "client": client, "client_clause": f", deployed to our client {client}" if client else "",
            "offer_type": o["offer_type"], "compensation": comp.strip(), "joining_date": ops.fmt_date(o["joining_date"]) if o["joining_date"] else "To be confirmed",
            "offer_notes": o["notes"] or "", "company_name": st["company"].get("name"),
            "signatory_name": st["company"].get("signatory_name"), "signatory_title": st["company"].get("signatory_title"),
            "response_deadline": ops.fmt_date(deadline)}


def render_letter(conn, o, with_signature=True):
    st = ops.settings(conn)
    ctx = offer_context(conn, o)
    if o["letter_html"]:
        body_html = o["letter_html"]
    else:
        text = _tidy(ops.render(st["offer_letter"]["template"], ctx))
        paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
        body_html = "".join(f"<p>{_h(p).replace(chr(10), '<br>')}</p>" for p in paras)
    co = st["company"]
    sig = ""
    if with_signature and o["signed_at"]:
        sig = (f'<div class="sig accepted"><div class="sig-title">Accepted by the candidate (electronic signature)</div>'
               f'<div class="sig-name">{_h(o["signed_name"])}</div>'
               f'<div class="sig-meta">Signed on {_h(str(o["signed_at"])[:19])} UTC from IP {_h(o["signed_ip"] or "unknown")}</div></div>')
    elif with_signature and o["status"] == "declined":
        sig = f'<div class="sig declined"><div class="sig-title">Declined by the candidate</div><div class="sig-meta">{_h(o["response_note"] or "")}</div></div>'
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Offer letter - {_h(ctx['candidate_name'])}</title>
<style>body{{font-family:Georgia,'Times New Roman',serif;color:#1e2a4a;background:#f4f6f9;margin:0;padding:24px}}
.page{{max-width:760px;margin:0 auto;background:#fff;padding:56px 64px;box-shadow:0 2px 14px rgba(30,40,80,.08);line-height:1.65;font-size:15px}}
.head{{display:flex;justify-content:space-between;align-items:flex-start;border-bottom:2px solid #2d5be3;padding-bottom:14px;margin-bottom:28px}}
.co{{font-family:Arial,sans-serif;font-weight:800;font-size:20px;color:#2d5be3}}.addr{{font-family:Arial,sans-serif;font-size:12px;color:#718096;text-align:right;white-space:pre-line}}
.meta{{font-family:Arial,sans-serif;font-size:13px;color:#4a5568;margin-bottom:22px}} h1{{font-size:19px;margin:0 0 18px}}
.signatory{{margin-top:30px}} .signatory b{{display:block}} .sig{{margin-top:34px;padding:16px 18px;border-radius:8px;font-family:Arial,sans-serif}}
.sig.accepted{{border:1px solid #059669;background:rgba(5,150,105,.05)}} .sig.declined{{border:1px solid #e11d48;background:rgba(225,29,72,.05)}}
.sig-title{{font-size:11px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:#4a5568}}
.sig-name{{font-family:'Brush Script MT','Segoe Script',cursive;font-size:30px;margin:6px 0;color:#1e2a4a}} .sig-meta{{font-size:12px;color:#718096}}
@media print{{body{{background:#fff;padding:0}}.page{{box-shadow:none;padding:24px 8px}}}}</style></head><body><div class="page">
<div class="head"><div class="co">{_h(co.get('name'))}</div><div class="addr">{_h(co.get('address'))}{chr(10) + _h(co.get('website')) if co.get('website') else ''}</div></div>
<div class="meta">Date: {_h(ops.fmt_date(o['sent_at'] or date.today().isoformat()))}<br>Reference: OFFER-{o['id']:05d}<br>To: {_h(ctx['candidate_name'])}</div>
<h1>Offer of Employment: {_h(ctx['job_title'])}</h1>{body_html}
<div class="signatory"><b>{_h(co.get('signatory_name'))}</b>{_h(co.get('signatory_title'))}<br>{_h(co.get('name'))}</div>{sig}
</div></body></html>"""


def _tidy(text):
    return re.sub(r"(?<!\.)\.\.(?!\.)", ".", text)  # "Pvt. Ltd.." -> "Pvt. Ltd."


def letter_body_snapshot(conn, o):
    st = ops.settings(conn)
    text = _tidy(ops.render(st["offer_letter"]["template"], offer_context(conn, o)))
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    return "".join(f"<p>{_h(p).replace(chr(10), '<br>')}</p>" for p in paras)


def issue_link(conn, oid, session, resend=False):
    st = ops.settings(conn)
    token = secrets.token_urlsafe(24)
    expires = (date.today() + timedelta(days=int(st["ats"].get("offer_link_days") or 14))).isoformat()
    conn.execute("UPDATE offers SET sign_token=?, sign_expires=? WHERE id=?", (token, expires, oid))
    o = conn.execute("SELECT * FROM offers WHERE id=?", (oid,)).fetchone()
    if not o["letter_html"]:
        conn.execute("UPDATE offers SET letter_html=?, sent_at=CURRENT_TIMESTAMP WHERE id=?", (letter_body_snapshot(conn, o), oid))
        o = conn.execute("SELECT * FROM offers WHERE id=?", (oid,)).fetchone()
    cand = conn.execute("SELECT * FROM candidates WHERE id=?", (o["candidate_id"],)).fetchone()
    link = f"{ops.base_url()}/offer.html?t={token}"
    tpl = conn.execute("SELECT * FROM email_templates WHERE key='offer_letter'").fetchone()
    ctx = ops.candidate_context(conn, o["candidate_id"], session, {"offer_link": link, "response_deadline": ops.fmt_date(expires)})
    ctx.update({k: v for k, v in offer_context(conn, o).items() if k in ("job_title",)})
    att = [{"filename": f"Offer_Letter_OFFER-{oid:05d}.html", "mime": "text/html",
            "content_b64": base64.b64encode(render_letter(conn, o, with_signature=False).encode()).decode()}]
    ops.enqueue_email(conn, cand["email"], ops.render(tpl["subject"], ctx), ops.render(tpl["body"], ctx), to_name=cand["name"],
                      attachments=att, category="offer_letter", candidate_id=cand["id"], related=f"offer:{oid}", session=session)
    return link


# ════════════════════════════════════════════════════════════════════════════
# Talent pool and reports
# ════════════════════════════════════════════════════════════════════════════
def _years(exp):
    m = re.search(r"(\d+(?:\.\d+)?)", str(exp or ""))
    return float(m.group(1)) if m else None


def talent(conn, qs):
    q1 = lambda k, d="": qs.get(k, [d])[0]
    rows = conn.execute("""SELECT c.id, c.name, c.role, c.skills, c.experience, c.location, c.stage, c.score, c.source, c.email,
        c.updated_at, c.created_at, c.requirement_id, c.cv_filename, c.cv_text, v.name AS vendor_name, r.title AS req_title
        FROM candidates c LEFT JOIN vendors v ON v.id=c.vendor_id LEFT JOIN requirements r ON r.id=c.requirement_id
        WHERE c.anonymised_at IS NULL""").fetchall()
    q = q1("q").strip().lower()
    skills = [s.strip().lower() for s in q1("skills").split(",") if s.strip()]
    loc = q1("location").strip().lower()
    min_exp = float(q1("min_exp") or 0) if re.match(r"^\d+(\.\d+)?$", q1("min_exp") or "") else 0
    stage = q1("stage")
    rid = X.parse_id(q1("requirement")) if q1("requirement") else None
    req = conn.execute("SELECT * FROM requirements WHERE id=?", (rid,)).fetchone() if rid else None
    req_stack = [s.lower() for s in json.loads(req["stack"] or "[]")] if req else []
    title_words = set(re.findall(r"[a-z]+", (req["title"] or "").lower())) - {"senior", "junior", "lead", "the", "and", "of"} if req else set()
    out = []
    for r in rows:
        cs = [s for s in json.loads(r["skills"] or "[]")]
        csl = [s.lower() for s in cs]
        if stage == "available" and r["stage"] in ("hired",):
            continue
        if stage and stage != "available" and r["stage"] != stage:
            continue
        if q and q not in " ".join([r["name"] or "", r["role"] or "", " ".join(cs), (r["cv_text"] or "")[:20000]]).lower():
            continue
        if skills and not all(any(sk == x or sk in x for x in csl) for sk in skills):
            continue
        if loc and loc not in (r["location"] or "").lower():
            continue
        yrs = _years(r["experience"])
        if min_exp and (yrs or 0) < min_exp:
            continue
        if req and r["requirement_id"] == rid:
            continue
        item = {k: r[k] for k in ("id", "name", "role", "experience", "location", "stage", "score", "source", "updated_at",
                                  "requirement_id", "vendor_name", "req_title", "cv_filename")}
        item["skills"] = cs
        if req:
            matched = [s for s in req_stack if any(s == x or s in x or x in s for x in csl)]
            role_hit = len(title_words & set(re.findall(r"[a-z]+", (r["role"] or "").lower())))
            item["matched_skills"] = matched
            item["fit"] = round(min(100, (len(matched) / max(1, len(req_stack))) * 80 + min(20, role_hit * 10)))
        out.append(item)
    if req:
        out.sort(key=lambda x: (-x["fit"], -(x["score"] or 0)))
    else:
        out.sort(key=lambda x: str(x["updated_at"] or ""), reverse=True)
    return {"candidates": out[:200], "total": len(out), "requirement": X.row_dict(req) if req else None}


def recruitment_report(conn, qs):
    q1 = lambda k, d="": qs.get(k, [d])[0]
    frm = q1("from") or (date.today() - timedelta(days=365)).isoformat()
    to = q1("to") or date.today().isoformat()
    cands = [dict(r) for r in conn.execute("""SELECT c.id, c.name, c.source, c.stage, c.vendor_id, c.created_at, v.name AS vendor_name
        FROM candidates c LEFT JOIN vendors v ON v.id=c.vendor_id WHERE date(c.created_at) BETWEEN ? AND ?""", (frm, to)).fetchall()]
    hist = {}
    for h in conn.execute("SELECT candidate_id, from_stage, to_stage, created_at FROM stage_history ORDER BY id").fetchall():
        hist.setdefault(h["candidate_id"], []).append(dict(h))
    with_iv = {r[0] for r in conn.execute("SELECT DISTINCT candidate_id FROM interviews").fetchall()}
    with_offer = {r[0] for r in conn.execute("SELECT DISTINCT candidate_id FROM offers").fetchall()}
    order = {s: i for i, s in enumerate(hrats.STAGES)}

    def reached(c, stage):
        stages = {h["to_stage"] for h in hist.get(c["id"], [])} | {c["stage"]}
        if stage == "interview" and c["id"] in with_iv:
            return True
        if stage == "offer" and c["id"] in with_offer:
            return True
        return any(s in stages for s in hrats.STAGES[order[stage]:order["hired"] + 1] if s != "rejected")

    def funnel(group):
        n = len(group)
        f = {"candidates": n, "shortlisted": sum(1 for c in group if reached(c, "shortlisted")),
             "interviewed": sum(1 for c in group if reached(c, "interview")), "offered": sum(1 for c in group if reached(c, "offer")),
             "hired": sum(1 for c in group if c["stage"] == "hired"), "rejected": sum(1 for c in group if c["stage"] == "rejected")}
        f["conversion_pct"] = round(f["hired"] / n * 100, 1) if n else 0
        f["interview_rate_pct"] = round(f["interviewed"] / n * 100, 1) if n else 0
        return f

    src_label = {"careers": "Careers page", "vendor": "Vendor portal", "cv_upload": "CV upload (team)", "manual": "Added manually"}
    by_source = {}
    for c in cands:
        by_source.setdefault(c["source"] or "manual", []).append(c)
    sources = [dict(source=k, label=src_label.get(k, k), **funnel(v)) for k, v in sorted(by_source.items())]
    by_vendor = {}
    for c in cands:
        by_vendor.setdefault(c["vendor_name"] or "Direct (no vendor)", []).append(c)
    vendors = sorted([dict(vendor=k, **funnel(v)) for k, v in by_vendor.items()], key=lambda x: (-x["hired"], -x["candidates"]))

    # Time to hire and time in stage
    tth, stage_days = [], {s: [] for s in hrats.STAGES}
    for c in cands:
        hs = hist.get(c["id"], [])
        for i, h in enumerate(hs):
            t0 = datetime.fromisoformat(str(h["created_at"])[:19])
            t1 = datetime.fromisoformat(str(hs[i + 1]["created_at"])[:19]) if i + 1 < len(hs) else (datetime.utcnow() if h["to_stage"] not in ("hired", "rejected") else None)
            if t1 and h["to_stage"] in stage_days:
                stage_days[h["to_stage"]].append(max(0, (t1 - t0).total_seconds() / 86400))
            if h["to_stage"] == "hired":
                tth.append(max(0, (t0 - datetime.fromisoformat(str(c["created_at"])[:19])).total_seconds() / 86400))
    avg = lambda xs: round(sum(xs) / len(xs), 1) if xs else None
    offers = conn.execute("""SELECT status, COUNT(*) AS n FROM offers WHERE date(created_at) BETWEEN ? AND ? GROUP BY status""", (frm, to)).fetchall()
    oc = {r["status"]: r["n"] for r in offers}
    decided = oc.get("accepted", 0) + oc.get("declined", 0)
    reqs = [dict(r) for r in conn.execute("""SELECT r.id, r.title, r.client, r.status, r.created_at, COALESCE(r.headcount,1) AS headcount,
        (SELECT COUNT(*) FROM candidates c WHERE c.requirement_id=r.id) AS candidates,
        (SELECT COUNT(*) FROM candidates c WHERE c.requirement_id=r.id AND c.stage='hired') AS hired
        FROM requirements r WHERE r.status!='closed' ORDER BY r.created_at""").fetchall()]
    for r in reqs:
        try:
            r["days_open"] = (datetime.utcnow() - datetime.fromisoformat(str(r["created_at"])[:19])).days
        except ValueError:
            r["days_open"] = None
    reasons = [dict(r) for r in conn.execute("""SELECT h.note, h.created_at, c.name FROM stage_history h JOIN candidates c ON c.id=h.candidate_id
        WHERE h.to_stage='rejected' AND h.note IS NOT NULL AND h.note NOT IN ('', 'Imported', 'Status changed') ORDER BY h.id DESC LIMIT 15""").fetchall()]
    current = {s: 0 for s in hrats.STAGES}
    for c in cands:
        current[c["stage"] or "sourced"] = current.get(c["stage"] or "sourced", 0) + 1
    return {"from": frm, "to": to, "overall": funnel(cands), "sources": sources, "vendors": vendors,
            "time_to_hire": {"average_days": avg(tth), "median_days": round(statistics.median(tth), 1) if tth else None, "hires": len(tth)},
            "stage_days": {s: avg(v) for s, v in stage_days.items() if s not in ("hired", "rejected")},
            "offers": {"by_status": oc, "acceptance_rate_pct": round(oc.get("accepted", 0) / decided * 100, 1) if decided else None},
            "requirements": reqs, "rejection_reasons": reasons, "current_stages": current}


# ════════════════════════════════════════════════════════════════════════════
# Requisitions
# ════════════════════════════════════════════════════════════════════════════
REQN_SELECT = """SELECT q.*, (SELECT name FROM users WHERE id=q.requested_by) AS requested_by_name,
    (SELECT name FROM users WHERE id=q.hiring_manager_id) AS hiring_manager_name,
    (SELECT name FROM users WHERE id=q.approved_by) AS approved_by_name FROM requisitions q"""


def reqn_scope(s):
    if s["role"] == "hiring_manager":
        return " AND (q.requested_by=? OR q.hiring_manager_id=?)", [s["user_id"], s["user_id"]]
    return "", []


def reqn_fields(conn, body, partial=False):
    f = {}
    for k in ("title", "department", "client", "location", "budget", "description", "justification"):
        if k in body:
            f[k] = str(body[k] or "").strip()[:4000 if k in ("description", "justification") else 200]
    if not partial and not f.get("title"):
        raise X.ApiError("Job title is required")
    if "title" in f and not f["title"]:
        raise X.ApiError("Job title cannot be empty")
    if not partial and not f.get("justification"):
        raise X.ApiError("Please add a business justification for the approvers")
    if "employment_type" in body:
        f["employment_type"] = X.check_enum(body["employment_type"], {"Contract", "Full-time", "Contract-to-hire"}, "employment type")
    if "priority" in body:
        f["priority"] = X.check_enum(body["priority"], X.PRIORITIES, "priority")
    if "headcount" in body:
        f["headcount"] = X.to_int(body["headcount"], "Headcount", 1, 500)
    if "stack" in body:
        f["stack"] = json.dumps(X.clean_list(body["stack"]))
    if "target_date" in body:
        v = str(body["target_date"] or "")
        if v and not X.is_iso_date(v):
            raise X.ApiError("Target date must be YYYY-MM-DD")
        f["target_date"] = v or None
    if "hiring_manager_id" in body:
        f["hiring_manager_id"] = X.VendoraHandler.hiring_manager(conn, body["hiring_manager_id"])
    if "is_public" in body:
        f["is_public"] = 1 if body["is_public"] else 0
    return f


def approve_requisition(conn, s, rq, note):
    stack = rq["stack"] or "[]"
    cur = conn.execute("""INSERT INTO requirements (title, client, budget, location, stack, status, priority, deadline, submissions,
        description, posted_date, hiring_manager_id, is_public, employment_type, headcount, requisition_id)
        VALUES (?,?,?,?,?, 'open', ?,?,0,?,?,?,?,?,?,?)""",
                       (rq["title"], rq["client"] or rq["department"] or "Internal", rq["budget"], rq["location"] or "Remote", stack,
                        rq["priority"] or "medium", rq["target_date"], rq["description"], datetime.now().strftime("%b %d, %Y"),
                        rq["hiring_manager_id"], rq["is_public"] or 0, rq["employment_type"] or "Full-time", rq["headcount"] or 1, rq["id"]))
    rid = cur.lastrowid
    conn.execute("""UPDATE requisitions SET status='approved', approved_by=?, approved_at=CURRENT_TIMESTAMP, decision_note=?,
                    requirement_id=?, updated_at=CURRENT_TIMESTAMP WHERE id=?""", (s["user_id"], note, rid, rq["id"]))
    X.log_activity(conn, "created", "requirement", rid, f"Requisition approved: '{rq['title']}' is now an open requirement", s["user_id"])
    return rid


# ════════════════════════════════════════════════════════════════════════════
# Public routes
# ════════════════════════════════════════════════════════════════════════════
def public_route(handler, method, path, body):
    ip = handler.client_ip()
    if method == "POST" and path == "/api/public/apply":
        if body.get("website"):
            return {"success": True, "message": "Thank you for applying."}
        if not body.get("consent"):
            raise X.ApiError("Please read the privacy notice and tick the consent box to apply")
        res = hrats.public_route(handler, method, path, body)
        m = re.match(r"APP-(\d+)", str(res.get("reference") or ""))
        if m:
            cid = int(m.group(1))
            conn = X.get_db()
            try:
                st = ops.settings(conn)
                ops.record_notice_version(conn, st["privacy"])
                conn.execute("UPDATE candidates SET consent_source='careers', consent_at=CURRENT_TIMESTAMP, consent_text=?, consent_ip=?, "
                             "consent_notice_version=? WHERE id=?",
                             (st["privacy"].get("careers_consent_text"), ip, st["privacy"].get("notice_version"), cid))
                c = conn.execute("SELECT * FROM candidates WHERE id=?", (cid,)).fetchone()
                if st["ats"].get("ack_email_on_apply") and c and c["email"]:
                    tpl = conn.execute("SELECT * FROM email_templates WHERE key='application_ack'").fetchone()
                    ctx = ops.candidate_context(conn, cid, None)
                    ops.enqueue_email(conn, c["email"], ops.render(tpl["subject"], ctx), ops.render(tpl["body"], ctx), to_name=c["name"],
                                      category="application_ack", candidate_id=cid)
                ops.notify_new_candidate(conn, cid, "careers")
                ops.audit(conn, {"name": "Careers page"}, "apply", "candidates", cid, c["name"] if c else None,
                          detail={"consent": True}, ip=ip)
                conn.commit()
            finally:
                conn.close()
        return res
    m = re.match(r"^/api/public/offer/([A-Za-z0-9_-]+)(?:/(accept|decline))?$", path)
    if not m:
        return NOT_HANDLED
    token, act = m.group(1), m.group(2)
    conn = X.get_db()
    try:
        o = conn.execute("SELECT * FROM offers WHERE sign_token=?", (token,)).fetchone()
        if not o:
            raise X.ApiError("This offer link is not valid. Please contact the recruiter for a new link.", 404)
        expired = bool(o["sign_expires"] and o["sign_expires"] < date.today().isoformat())
        can_respond = o["status"] == "sent" and not expired
        if method == "GET":
            ctx = offer_context(conn, o)
            return {"status": o["status"], "expired": expired, "can_respond": can_respond, "candidate_name": ctx["candidate_name"],
                    "job_title": ctx["job_title"], "company": ctx["company_name"], "expires": o["sign_expires"],
                    "signed_name": o["signed_name"], "signed_at": o["signed_at"], "letter_html": render_letter(conn, o)}
        if not can_respond:
            raise X.ApiError("This offer can no longer be answered online" + (" because the link has expired" if expired else "") +
                             ". Please contact the recruiter.")
        sys_session = {"user_id": None, "name": "Candidate (online)", "role": "admin", "email": None}
        cand = conn.execute("SELECT * FROM candidates WHERE id=?", (o["candidate_id"],)).fetchone()
        ua = (handler.headers.get("User-Agent") or "")[:300]
        if act == "accept":
            typed = re.sub(r"\s+", " ", str(body.get("full_name") or "")).strip()
            if not body.get("agree"):
                raise X.ApiError("Please tick the box to confirm that you accept the terms of this offer")
            norm = lambda v: re.sub(r"[^a-z]", "", (v or "").lower())
            if not typed or norm(typed) != norm(cand["name"]):
                raise X.ApiError(f"Please type your full name exactly as it appears on the letter ({cand['name']}) to sign")
            conn.execute("UPDATE offers SET signed_name=?, signed_at=CURRENT_TIMESTAMP, signed_ip=?, signed_ua=? WHERE id=?",
                         (typed, ip, ua, o["id"]))
            hrats.offer_action(conn, sys_session, o["id"], "accept", {})
        else:
            reason = str(body.get("reason") or "").strip()[:1000]
            conn.execute("UPDATE offers SET response_note=? WHERE id=?", (reason, o["id"]))
            hrats.offer_action(conn, sys_session, o["id"], "decline", {"note": reason})
        o = conn.execute("SELECT * FROM offers WHERE id=?", (o["id"],)).fetchone()
        status = o["status"]
        ops.audit(conn, {"name": f"{cand['name']} (candidate)"}, "offer_" + status, "offers", o["id"], cand["name"],
                  detail={"ip": ip, "user_agent": ua}, ip=ip)
        ops.notify(conn, [o["created_by"]] + ops.users_with(conn, "hr.write"), "offer",
                   f"Offer {status} online: {cand['name']}",
                   "Signed electronically. Onboarding has started." if status == "accepted" else (o["response_note"] or "No reason given."),
                   "offers", o["id"])
        if cand["email"]:
            att = [{"filename": f"Signed_Offer_OFFER-{o['id']:05d}.html", "mime": "text/html",
                    "content_b64": base64.b64encode(render_letter(conn, o).encode()).decode()}] if status == "accepted" else []
            ops.enqueue_email(conn, cand["email"], f"Your response to the offer from {ops.settings(conn)['company'].get('name')}",
                              (f"Dear {cand['name'].split(' ')[0]},\n\nThank you for accepting the offer. A signed copy is attached. "
                               "Our HR team will contact you about the onboarding steps." if status == "accepted" else
                               f"Dear {cand['name'].split(' ')[0]},\n\nWe have recorded that you declined the offer. Thank you for your time."),
                              to_name=cand["name"], attachments=att, category="offer_response", candidate_id=cand["id"])
        conn.commit()
        return {"success": True, "status": status, "letter_html": render_letter(conn, o)}
    finally:
        conn.close()


# ════════════════════════════════════════════════════════════════════════════
# Authenticated routes
# ════════════════════════════════════════════════════════════════════════════
def route(handler, conn, method, path, qs, body, s):
    parts = path.split("/")
    pid = lambda i: X.parse_id(parts[i])
    q1 = lambda k, d="": qs.get(k, [d])[0]
    uid = s["user_id"]

    # Requirement creation can be limited to approved requisitions
    if method == "POST" and path == "/api/requirements":
        if ops.settings(conn)["ats"].get("requisition_required") and s["role"] != "admin":
            raise X.ApiError("New requirements must be raised as a requisition and approved first (Requisitions page)", 403)
        return NOT_HANDLED

    # ── requisitions ──
    if parts[2:3] == ["requisitions"]:
        sql, params = reqn_scope(s)
        if method == "GET" and len(parts) == 3:
            q = REQN_SELECT + " WHERE 1=1" + sql
            if q1("status"):
                q += " AND q.status=?"
                params = params + [q1("status")]
            return X.rows_dict(conn.execute(q + " ORDER BY q.status='pending_approval' DESC, q.id DESC", params).fetchall())
        if method == "POST" and len(parts) == 3:
            f = reqn_fields(conn, body)
            if s["role"] == "hiring_manager" and not f.get("hiring_manager_id"):
                f["hiring_manager_id"] = uid
            f["status"] = "draft" if body.get("draft") else "pending_approval"
            f["requested_by"] = uid
            cur = conn.execute(f"INSERT INTO requisitions ({','.join(f)}) VALUES ({','.join('?' * len(f))})", list(f.values()))
            rqid = cur.lastrowid
            if f["status"] == "pending_approval":
                ops.notify(conn, ops.users_with(conn, "requisitions.approve", exclude=uid), "requisition",
                           f"Requisition for approval: {f['title']}", f"Headcount {f.get('headcount', 1)}. Raised by {s['name']}.", "requisitions", rqid)
            X.log_activity(conn, "created", "requisition", rqid, f"Requisition '{f['title']}' raised by {s['name']}", uid)
            conn.commit()
            return X.row_dict(conn.execute(REQN_SELECT + " WHERE q.id=?", (rqid,)).fetchone()), 201
        rqid = pid(3)
        rq = conn.execute(REQN_SELECT + " WHERE q.id=?" + sql, [rqid] + params).fetchone()
        if not rq:
            raise X.ApiError("Requisition not found", 404)
        if method == "GET" and len(parts) == 4:
            return X.row_dict(rq)
        if method == "PATCH" and len(parts) == 4:
            if rq["status"] not in ("draft", "pending_approval", "rejected"):
                raise X.ApiError("Only draft, pending or rejected requisitions can be edited")
            if rq["requested_by"] != uid and not rbac.has(s, "requisitions.approve"):
                raise X.ApiError("Only the requester or an approver can edit this requisition", 403)
            f = reqn_fields(conn, body, partial=True)
            if f:
                conn.execute(f"UPDATE requisitions SET {', '.join(k + '=?' for k in f)}, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                             list(f.values()) + [rqid])
                conn.commit()
            return X.row_dict(conn.execute(REQN_SELECT + " WHERE q.id=?", (rqid,)).fetchone())
        if method == "POST" and len(parts) == 5:
            act = parts[4]
            note = str(body.get("note") or "").strip()[:1000]
            if act == "submit":
                if rq["status"] not in ("draft", "rejected"):
                    raise X.ApiError("Only draft or rejected requisitions can be submitted")
                conn.execute("UPDATE requisitions SET status='pending_approval', updated_at=CURRENT_TIMESTAMP WHERE id=?", (rqid,))
                ops.notify(conn, ops.users_with(conn, "requisitions.approve", exclude=uid), "requisition",
                           f"Requisition for approval: {rq['title']}", f"Raised by {s['name']}.", "requisitions", rqid)
            elif act == "cancel":
                if rq["status"] in ("approved", "cancelled"):
                    raise X.ApiError(f"This requisition is already {rq['status']}")
                if rq["requested_by"] != uid and not rbac.has(s, "requisitions.approve"):
                    raise X.ApiError("Only the requester or an approver can cancel this requisition", 403)
                conn.execute("UPDATE requisitions SET status='cancelled', updated_at=CURRENT_TIMESTAMP WHERE id=?", (rqid,))
            else:
                if rq["status"] != "pending_approval":
                    raise X.ApiError("Only pending requisitions can be approved or rejected")
                if rq["requested_by"] == uid and s["role"] != "admin":
                    raise X.ApiError("You cannot approve or reject a requisition you raised", 403)
                if act == "reject":
                    if not note:
                        raise X.ApiError("Please give a reason for rejecting")
                    conn.execute("""UPDATE requisitions SET status='rejected', approved_by=?, approved_at=CURRENT_TIMESTAMP, decision_note=?,
                                    updated_at=CURRENT_TIMESTAMP WHERE id=?""", (uid, note, rqid))
                else:
                    rid = approve_requisition(conn, s, rq, note)
                    ops.notify(conn, ops.users_with_role(conn, "recruiter", exclude=uid), "requirement",
                               f"New approved requirement: {rq['title']}", "Assign vendors and start sourcing.", "requirements", rid)
                ops.notify(conn, [rq["requested_by"]] + ([rq["hiring_manager_id"]] if rq["hiring_manager_id"] != rq["requested_by"] else []),
                           "requisition", f"Requisition {('approved' if act == 'approve' else 'rejected')}: {rq['title']}",
                           note or ("It is now an open requirement." if act == "approve" else ""), "requisitions", rqid)
            conn.commit()
            return X.row_dict(conn.execute(REQN_SELECT + " WHERE q.id=?", (rqid,)).fetchone())

    # ── offers: letter, send with e-sign link ──
    m = re.match(r"^/api/offers/(\d+)/(letter|send|resend-link)$", path)
    if m:
        oid, act = int(m.group(1)), m.group(2)
        hrats.must_see(conn, s, "offer", oid)
        o = conn.execute("SELECT * FROM offers WHERE id=?", (oid,)).fetchone()
        if act == "letter" and method == "GET":
            link = None
            if o["sign_token"] and rbac.has(s, "offers.write"):
                link = f"{ops.base_url()}/offer.html?t={o['sign_token']}"
            return {"html": render_letter(conn, o), "status": o["status"], "sign_link": link, "sign_expires": o["sign_expires"],
                    "signed_name": o["signed_name"], "signed_at": o["signed_at"], "signed_ip": o["signed_ip"]}
        if method == "POST":
            cand = conn.execute("SELECT * FROM candidates WHERE id=?", (o["candidate_id"],)).fetchone()
            if not cand or not cand["email"]:
                raise X.ApiError("Add the candidate's email address before sending the offer")
            if act == "send":
                res = hrats.offer_action(conn, s, oid, "send", body)
                link = issue_link(conn, oid, s)
                conn.commit()
                res = X.row_dict(conn.execute(hrats.OFFER_SELECT + " WHERE o.id=?", (oid,)).fetchone())
                res["sign_link"] = link
                return res
            if o["status"] != "sent":
                raise X.ApiError("Only offers that have been sent can get a new link")
            link = issue_link(conn, oid, s, resend=True)
            conn.commit()
            return {"success": True, "sign_link": link}

    # ── interviews: ics, clash check, invites ──
    if path == "/api/interviews/check-clash" and method == "POST":
        return clash_check(conn, body)
    m = re.match(r"^/api/interviews/(\d+)/(ics|send-invite)$", path)
    if m:
        iid = int(m.group(1))
        hrats.must_see(conn, s, "interview", iid)
        iv = conn.execute("SELECT * FROM interviews WHERE id=?", (iid,)).fetchone()
        if m.group(2) == "ics":
            return X.FileResponse(build_ics(conn, iv).encode(), "text/calendar; charset=utf-8", f"interview-{iid}.ics")
        if body.get("invite_candidate") is not None:
            conn.execute("UPDATE interviews SET invite_candidate=? WHERE id=?", (1 if body["invite_candidate"] else 0, iid))
        n = send_invites(conn, iid, s, "REQUEST", "Invitation re-sent." if iv["invites_sent_at"] else "")
        conn.commit()
        if not n:
            raise X.ApiError("Nobody to invite: link a panel member with an email, add attendee emails, or include the candidate")
        return {"success": True, "sent": n}

    # ── candidate communications ──
    m = re.match(r"^/api/candidates/(\d+)/(communications|email)$", path)
    if m:
        cid = int(m.group(1))
        hrats.must_see(conn, s, "candidate", cid)
        if m.group(2) == "communications":
            if s["role"] == "vendor":
                return []
            return X.rows_dict(conn.execute("""SELECT id, to_email, subject, body_text, status, category, created_by_name, created_at, sent_at
                                               FROM email_outbox WHERE candidate_id=? ORDER BY id DESC""", (cid,)).fetchall())
        c = conn.execute("SELECT * FROM candidates WHERE id=?", (cid,)).fetchone()
        if c["anonymised_at"]:
            raise X.ApiError("This candidate's data has been anonymised")
        if not c["email"]:
            raise X.ApiError("This candidate has no email address")
        subject, text = str(body.get("subject") or "").strip(), str(body.get("body") or "").strip()
        if not subject or not text:
            raise X.ApiError("Subject and message are required")
        eid = ops.enqueue_email(conn, c["email"], subject[:300], text[:20000], to_name=c["name"], cc=str(body.get("cc") or "")[:300] or None,
                                category=str(body.get("category") or "message")[:40], candidate_id=cid, session=s)
        X.log_activity(conn, "updated", "candidate", cid, f"Email sent to {c['name']}: {subject[:80]}", uid)
        conn.commit()
        return {"success": True, "id": eid}

    # ── email templates ──
    if parts[2:3] == ["email-templates"]:
        if method == "GET" and len(parts) == 3:
            return X.rows_dict(conn.execute("SELECT * FROM email_templates ORDER BY is_system DESC, name").fetchall())
        if method == "POST" and len(parts) == 3:
            name, subject, text = (str(body.get(k) or "").strip() for k in ("name", "subject", "body"))
            if not name or not subject or not text:
                raise X.ApiError("Name, subject and message are required")
            cur = conn.execute("INSERT INTO email_templates (name, category, subject, body) VALUES (?,?,?,?)",
                               (name[:100], str(body.get("category") or "Candidate")[:40], subject[:300], text[:20000]))
            conn.commit()
            return X.row_dict(conn.execute("SELECT * FROM email_templates WHERE id=?", (cur.lastrowid,)).fetchone()), 201
        tid = pid(3)
        t = conn.execute("SELECT * FROM email_templates WHERE id=?", (tid,)).fetchone()
        if not t:
            raise X.ApiError("Template not found", 404)
        if method == "POST" and len(parts) == 5 and parts[4] == "render":
            cid = X.to_int(body.get("candidate_id"), "Candidate")
            hrats.must_see(conn, s, "candidate", cid)
            ctx = ops.candidate_context(conn, cid, s)
            return {"subject": ops.render(t["subject"], ctx), "body": ops.render(t["body"], ctx)}
        if method == "PATCH":
            f = {k: str(body[k]).strip() for k in ("name", "subject", "body", "category") if k in body}
            if any(not v for k, v in f.items() if k != "category"):
                raise X.ApiError("Name, subject and message cannot be empty")
            if f:
                conn.execute(f"UPDATE email_templates SET {', '.join(k + '=?' for k in f)}, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                             list(f.values()) + [tid])
                conn.commit()
            return X.row_dict(conn.execute("SELECT * FROM email_templates WHERE id=?", (tid,)).fetchone())
        if method == "DELETE":
            if t["is_system"]:
                raise X.ApiError("System templates can be edited but not deleted")
            conn.execute("DELETE FROM email_templates WHERE id=?", (tid,))
            conn.commit()
            return {"success": True}

    # ── talent pool ──
    if path == "/api/talent" and method == "GET":
        return talent(conn, qs)
    m = re.match(r"^/api/talent/(\d+)/reengage$", path)
    if m and method == "POST":
        cid = int(m.group(1))
        c = conn.execute("SELECT * FROM candidates WHERE id=?", (cid,)).fetchone()
        if not c or c["anonymised_at"]:
            raise X.ApiError("Candidate not found", 404)
        if c["stage"] == "hired" or conn.execute("SELECT 1 FROM employees WHERE candidate_id=? AND status!='exited'", (cid,)).fetchone():
            raise X.ApiError("This candidate is already hired")
        rid = X.to_int(body.get("requirement_id"), "Requirement")
        req = conn.execute("SELECT * FROM requirements WHERE id=?", (rid,)).fetchone()
        if not req or req["status"] == "closed":
            raise X.ApiError("Choose an open requirement")
        if c["requirement_id"] == rid:
            raise X.ApiError("The candidate is already linked to this requirement")
        X.apply_candidate_change(conn, c, "active", None, rid)
        conn.execute("""UPDATE candidates SET requirement_id=?, stage='sourced', status='active', stage_changed_at=CURRENT_TIMESTAMP,
                        updated_at=CURRENT_TIMESTAMP WHERE id=?""", (rid, cid))
        conn.execute("INSERT INTO stage_history (candidate_id, from_stage, to_stage, note, user_id, user_name) VALUES (?,?,?,?,?,?)",
                     (cid, c["stage"], "sourced", f"Re-engaged from the talent pool for {req['title']}. {body.get('note') or ''}".strip(), uid, s["name"]))
        if c["cv_text"]:
            X.rescore_candidate(conn, cid)
        X.log_activity(conn, "updated", "candidate", cid, f"{c['name']} re-engaged for {req['title']}", uid)
        conn.commit()
        return X.row_dict(conn.execute(X.CAND_JOIN_SELECT, (cid,)).fetchone())

    if path == "/api/reports/recruitment" and method == "GET":
        return recruitment_report(conn, qs)

    return NOT_HANDLED


# ════════════════════════════════════════════════════════════════════════════
# After-request hook: interview fields and calendar invites
# ════════════════════════════════════════════════════════════════════════════
def after_hook(conn, s, method, path, body, before, res):
    parts = path.split("/")
    if parts[2:3] == ["requirements"] and method in ("POST", "PATCH") and len(parts) in (3, 4) and "headcount" in body \
            and isinstance(res, dict) and res.get("id"):
        conn.execute("UPDATE requirements SET headcount=? WHERE id=?", (X.to_int(body["headcount"] or 1, "Headcount", 1, 500), res["id"]))
        return
    if parts[2:3] != ["interviews"] or len(parts) not in (3, 4):
        return
    if method == "DELETE" and len(parts) == 4:
        prev = (before or {}).get("row")
        if prev and prev.get("invites_sent_at") and prev.get("status") != "completed":
            # The interview row is gone: send the cancellation from the snapshot
            class Row(dict):
                def __getitem__(self, k):
                    return self.get(k)
            iv = Row(prev)
            iv["ics_sequence"] = (prev.get("ics_sequence") or 0) + 1
            people = interview_attendees(conn, iv)
            ics = build_ics(conn, iv, "CANCEL")
            att = [{"filename": "cancel.ics", "mime": "text/calendar; method=CANCEL", "content_b64": base64.b64encode(ics.encode()).decode()}]
            for kind, name, email in people:
                ops.enqueue_email(conn, email, f"Cancelled interview on {ops.fmt_date(prev['interview_date'])}",
                                  f"Hello {name},\n\nThe interview on {ops.fmt_date(prev['interview_date'])} at {prev.get('interview_time') or 'TBD'} has been cancelled.",
                                  to_name=name, attachments=att, category="interview_invite", session=s)
        return
    if not isinstance(res, dict) or not res.get("id"):
        return
    iid = res["id"]
    f = {}
    if "meeting_link" in body:
        f["meeting_link"] = str(body.get("meeting_link") or "").strip()[:500] or None
    if "invite_candidate" in body:
        f["invite_candidate"] = 1 if body.get("invite_candidate") else 0
    if "extra_attendees" in body:
        f["extra_attendees"] = str(body.get("extra_attendees") or "").strip()[:500] or None
    if method == "PATCH" and "interviewer_user_id" in body and rbac.has(s, "interviews.write"):
        f["interviewer_user_id"] = X.VendoraHandler.hiring_manager(conn, body.get("interviewer_user_id"))
    if f:
        conn.execute(f"UPDATE interviews SET {', '.join(k + '=?' for k in f)} WHERE id=?", list(f.values()) + [iid])
    if method == "POST" and len(parts) == 3:
        if body.get("send_invites", True):
            send_invites(conn, iid, s, "REQUEST")
        return
    if method == "PATCH":
        prev = (before or {}).get("row") or {}
        now = conn.execute("SELECT * FROM interviews WHERE id=?", (iid,)).fetchone()
        keys = ("interview_date", "interview_time", "duration", "meeting_link", "mode", "interviewer_user_id", "extra_attendees", "invite_candidate")
        changed = [k for k in keys if prev.get(k) != now[k]]
        if prev.get("invites_sent_at") and changed and now["status"] != "completed":
            conn.execute("UPDATE interviews SET ics_sequence=COALESCE(ics_sequence,0)+1 WHERE id=?", (iid,))
            send_invites(conn, iid, s, "REQUEST", "The interview details have changed. Please update your calendar.")


ops.HOOKS = getattr(ops, "HOOKS", [])
ops.HOOKS.append(after_hook)
