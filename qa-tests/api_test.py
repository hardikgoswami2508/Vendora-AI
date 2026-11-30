"""Vendora AI 1.6.0 - end-to-end API test suite (runs against a fresh database)."""
import base64
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(__file__))
from lib import *  # noqa

VENDORA_HOME = os.environ.get("VENDORA_HOME", os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")))

SAMPLES = os.environ.get("SAMPLES", os.path.join(VENDORA_HOME, "sample-cvs"))
TODAY = dt.date.today()
STATE = {}


def nxt_weekday(d, wd):
    """next date on/after d with weekday wd (0=Mon)"""
    while d.weekday() != wd:
        d += dt.timedelta(days=1)
    return d


# ════════════════════════════════════════════════════════════════════════════
@section("Platform and authentication")
def t_auth():
    st, j = api("GET", "/api/health")
    check("AUTH-01", "Platform", "Health check returns the running version", st == 200 and j.get("version") == os.environ.get("EXPECT_VERSION", "1.7.0"), j)
    for role in PW:
        st, j = login(role)
        check(f"AUTH-02-{role}", "Authentication", f"Demo login works ({PW[role][0]})", st == 200 and j.get("token"), (st, j))
    st, j = api("POST", "/api/auth/login", {"email": "admin@vendora.ai", "password": "wrong"})
    check("AUTH-03", "Authentication", "Wrong password rejected with 401", st == 401, (st, j))
    st, j = api("POST", "/api/auth/login", {"email": "", "password": ""})
    check("AUTH-04", "Authentication", "Empty login rejected with 400", st == 400, (st, j))
    st, j = api("GET", "/api/vendors")
    check("AUTH-05", "Authentication", "API rejects requests without a token (401)", st == 401, st)
    st, j = api("GET", "/api/vendors", token="not-a-token")
    check("AUTH-06", "Authentication", "API rejects invalid token (401)", st == 401, st)
    st, j = api("GET", "/api/does-not-exist", token="admin")
    check("AUTH-07", "Platform", "Unknown API route returns 404", st == 404, st)
    st, j = api("GET", "/api/me", token="admin")
    check("AUTH-08", "Profile", "GET /api/me returns profile with role and permissions",
          st == 200 and j.get("role") == "admin" and "users.manage" in j.get("permissions", []), j)
    # static files
    for base in (BASE, "http://localhost:3000"):
        for f in ("/", "/careers.html", "/offer.html", "/modules.js", "/modules2.js"):
            st, b, hd = api("GET", f, raw=True, base=base)
            ok = st == 200 and len(b) > 500
            ctype = {k.lower(): v for k, v in hd.items()}.get("content-type", "")
            if f.endswith(".js"):
                ok = ok and "javascript" in ctype
            check(f"AUTH-09{base[-4:]}{f}", "Platform", f"Static file {f} served on port {base[-4:]}", ok, (st, ctype))
    # Logout revokes the token
    st, j = api("POST", "/api/auth/login", {"email": "admin@vendora.ai", "password": "admin123"})
    tok = j["token"]
    st, _ = api("POST", "/api/auth/logout", token=tok)
    st2, _ = api("GET", "/api/me", token=tok)
    check("AUTH-10", "Authentication", "Logout revokes the session token", st == 200 and st2 == 401, (st, st2))


@section("Users and roles (Admin)")
def t_users():
    st, j = api("GET", "/api/users", token="admin")
    check("USR-01", "Users & Roles", "Admin lists users (7 demo users)", st == 200 and len(j) >= 7, (st, len(j) if isinstance(j, list) else j))
    st, j = api("GET", "/api/users", token="recruiter")
    check("USR-02", "Users & Roles", "Non-admin cannot list users (403)", st == 403, st)
    st, j = api("POST", "/api/users", {"name": "Test Lock", "email": "lock@test.io", "role": "recruiter", "password": "Secret-Pass-1"}, token="admin")
    check("USR-03", "Users & Roles", "Admin creates a user", st == 201 and j.get("id"), (st, j))
    STATE["lock_uid"] = j.get("id") if isinstance(j, dict) else None
    st, j = api("POST", "/api/users", {"name": "Dup", "email": "LOCK@test.io", "role": "recruiter", "password": "Secret-Pass-1"}, token="admin")
    check("USR-04", "Users & Roles", "Duplicate email rejected (409)", st == 409, (st, j))
    st, j = api("POST", "/api/users", {"name": "V", "email": "v2@test.io", "role": "vendor", "password": "Secret-Pass-1"}, token="admin")
    check("USR-05", "Users & Roles", "Vendor Partner user requires a vendor company", st == 400, (st, j))
    st, j = api("POST", "/api/users", {"name": "Short", "email": "short@test.io", "role": "hr", "password": "123"}, token="admin")
    check("USR-06", "Users & Roles", "Password shorter than 10 characters rejected", st == 400, (st, j))
    st, j = api("POST", "/api/users", {"name": "Bad", "email": "bad@test.io", "role": "superuser", "password": "Secret-Pass-1"}, token="admin")
    check("USR-07", "Users & Roles", "Invalid role rejected", st == 400, (st, j))
    # lockout
    codes = [api("POST", "/api/auth/login", {"email": "lock@test.io", "password": "bad"})[0] for _ in range(5)]
    st, j = api("POST", "/api/auth/login", {"email": "lock@test.io", "password": "Secret-Pass-1"})
    check("USR-08", "Account security", "Five failed sign-ins start a wait (429, even with the correct password)",
          codes == [401] * 5 and st == 429, (codes, st, j))
    st, j = api("POST", f"/api/users/{STATE['lock_uid']}/unlock", token="admin")
    st2, j2 = api("POST", "/api/auth/login", {"email": "lock@test.io", "password": "Secret-Pass-1"})
    check("USR-12", "Account security", "Admin unlock ends the wait; the correct password then works", st == 200 and st2 == 200, (st, st2))
    st, j = api("POST", "/api/users", {"name": "Common", "email": "common@test.io", "role": "recruiter", "password": "password123"}, token="admin")
    check("USR-13", "Account security", "Common password rejected (400)", st == 400, (st, j))
    st, j = api("POST", "/api/users", {"name": "Short Ten", "email": "short10@test.io", "role": "recruiter", "password": "Short-Ten1"}, token="admin")
    check("USR-14", "Account security", "Ten-character password accepted (201)", st == 201, (st, j))
    # role change revokes sessions; reset password
    st, j = api("POST", f"/api/users/{STATE['lock_uid']}/reset-password", {"password": "New-Pass-2026"}, token="admin")
    check("USR-09", "Users & Roles", "Admin resets a user's password", st == 200, (st, j))
    # self-protection
    st, j = api("PATCH", "/api/users/1", {"active": False}, token="admin")
    check("USR-10", "Users & Roles", "Admin cannot deactivate own account", st == 400, (st, j))
    st, j = api("PATCH", "/api/users/1", {"role": "hr"}, token="admin")
    check("USR-11", "Users & Roles", "Admin cannot change own role", st == 400, (st, j))
    # deactivate another user -> cannot sign in and session revoked
    st, j = api("POST", "/api/users", {"name": "Temp HR", "email": "temphr@test.io", "role": "hr", "password": "Secret-Pass-1"}, token="admin")
    tid = j["id"]
    st, j = api("POST", "/api/auth/login", {"email": "temphr@test.io", "password": "Secret-Pass-1"})
    ttok = j["token"]
    st, j = api("PATCH", f"/api/users/{tid}", {"active": False}, token="admin")
    st2, _ = api("GET", "/api/me", token=ttok)
    st3, j3 = api("POST", "/api/auth/login", {"email": "temphr@test.io", "password": "Secret-Pass-1"})
    check("USR-12", "Users & Roles", "Deactivating a user ends their session and blocks sign-in", st == 200 and st2 == 401 and st3 == 403, (st, st2, st3, j3))
    st, j = api("PATCH", f"/api/users/{tid}", {"active": True, "role": "management", "title": "Auditor"}, token="admin")
    check("USR-13", "Users & Roles", "Admin reactivates and changes role", st == 200 and j.get("role") == "management" and j.get("active") == 1, (st, j))
    # last admin protection: make a second admin, then try to demote original only admin scenario
    st, j = api("POST", "/api/users", {"name": "Admin Two", "email": "admin2@test.io", "role": "admin", "password": "Secret-Pass-1"}, token="admin")
    a2 = j["id"]
    st, j = api("POST", "/api/auth/login", {"email": "admin2@test.io", "password": "Secret-Pass-1"})
    TOKENS["admin2"] = j["token"]
    st, j = api("PATCH", f"/api/users/{a2}", {"role": "recruiter"}, token="admin")
    check("USR-14", "Users & Roles", "Admin can demote another admin when one remains", st == 200, (st, j))
    # link user to employee
    st, j = api("PATCH", f"/api/users/{tid}", {"employee_id": 99999}, token="admin")
    check("USR-15", "Users & Roles", "Linking to a non-existent employee is rejected", st == 400, (st, j))


@section("Password reset and profile")
def t_password():
    st, j = api("POST", "/api/auth/forgot", {"email": "lock@test.io"})
    check("PWD-01", "Account security", "Forgot password returns generic success", st == 200 and j.get("success"), (st, j))
    mails = [m for m in outbox("lock@test.io") if "Reset your" in m["subject"]]
    tok = None
    if mails:
        m = re.search(r"#reset=([A-Za-z0-9_-]+)", mails[0]["body_text"])
        tok = m.group(1) if m else None
    check("PWD-02", "Account security", "Reset email with link is placed in the outbox", bool(tok), mails[:1])
    st, j = api("POST", "/api/auth/forgot", {"email": "nobody@nowhere.io"})
    check("PWD-03", "Account security", "Unknown email gets the same response (no account enumeration)", st == 200, (st, j))
    st, j = api("POST", "/api/auth/reset", {"token": tok, "password": "Reset-Pass-1"})
    check("PWD-04", "Account security", "Reset link sets a new password (also clears the lockout)", st == 200, (st, j))
    st, j = api("POST", "/api/auth/login", {"email": "lock@test.io", "password": "Reset-Pass-1"})
    check("PWD-05", "Account security", "Sign in with the reset password works after lockout", st == 200, (st, j))
    st, j = api("POST", "/api/auth/reset", {"token": tok, "password": "Again-Pass-1"})
    check("PWD-06", "Account security", "A reset link cannot be used twice", st == 400, (st, j))
    # profile update
    st, j = api("POST", "/api/auth/login", {"email": "lock@test.io", "password": "Reset-Pass-1"})
    t = j.get("token")
    st, j = api("PATCH", "/api/me", {"name": "Lock Tester", "password": "Changed-Pass-1"}, token=t)
    st2, j2 = api("POST", "/api/auth/login", {"email": "lock@test.io", "password": "Changed-Pass-1"})
    check("PWD-07", "Profile", "User updates own name and password", st == 200 and j.get("name") == "Lock Tester" and st2 == 200, (st, j, st2))
    st, j = api("PATCH", "/api/me", {"email": "admin@vendora.ai"}, token=t)
    check("PWD-08", "Profile", "Email already in use is rejected (409)", st == 409, (st, j))
    st, j = api("GET", "/api/me/preferences", token=t)
    st2, j2 = api("PATCH", "/api/me/preferences", {"email_notifications": False}, token=t)
    check("PWD-09", "Notifications", "User switches email copies of notifications off", st == 200 and st2 == 200 and j2.get("email_notifications") is False, (j, j2))


@section("RBAC: permission matrix")
def t_rbac():
    sys.path.insert(0, os.path.join(VENDORA_HOME, "server"))
    import rbac  # read-only use of the rule table
    roles = {"admin": "admin", "recruiter": "recruiter", "hr": "hr", "hm": "hiring_manager", "vendor": "vendor",
             "mgmt": "management", "emp": "employee"}
    gets = ["/api/vendors", "/api/requirements", "/api/candidates", "/api/interviews", "/api/offers", "/api/employees",
            "/api/onboarding", "/api/placements", "/api/timesheets", "/api/users", "/api/analytics", "/api/activity",
            "/api/settings", "/api/outbox", "/api/audit", "/api/privacy/overview", "/api/privacy/requests", "/api/email-templates",
            "/api/requisitions", "/api/talent", "/api/reports/recruitment", "/api/invoices", "/api/clients", "/api/pipeline",
            "/api/offboarding", "/api/holidays", "/api/leaves", "/api/notifications", "/api/meta", "/api/stats", "/api/my-dashboard"]
    bad = []
    for key, role in roles.items():
        for p in gets:
            _, perm = rbac.rule_for("GET", p)
            expect_ok = perm is None or perm in rbac.ROLE_PERMS[role]
            st, j = api("GET", p, token=key)
            if expect_ok and st != 200:
                bad.append(f"{key} {p} -> {st} (expected 200) {str(j)[:80]}")
            if not expect_ok and st != 403:
                bad.append(f"{key} {p} -> {st} (expected 403)")
    check("RBAC-01", "Role based access", "Server enforces role permissions on 31 GET routes x 7 roles", not bad, bad)
    # write attempts by read-only management
    writes = [("POST", "/api/vendors", {"name": "X"}), ("POST", "/api/requirements", {"title": "X", "client": "Y"}),
              ("POST", "/api/candidates", {"name": "X"}), ("PATCH", "/api/candidates/1", {"notes": "x"}),
              ("POST", "/api/offers", {"candidate_id": 1}), ("POST", "/api/employees", {"name": "x"}),
              ("DELETE", "/api/vendors/1", None), ("PATCH", "/api/settings", {})]
    bad = [f"{m} {p} -> {api(m, p, b, token='mgmt')[0]}" for m, p, b in writes if api(m, p, b, token="mgmt")[0] != 403]
    check("RBAC-02", "Role based access", "Management role is read-only (writes return 403)", not bad, bad)
    bad = [f"{m} {p}" for m, p, b in writes if api(m, p, b, token="emp")[0] != 403]
    check("RBAC-03", "Role based access", "Employee role cannot use recruiting or HR write APIs", not bad, bad)


@section("Scoping: Vendor Partner and Hiring Manager")
def t_scope():
    st, j = api("GET", "/api/vendors", token="vendor")
    check("SCP-01", "Vendor portal", "Vendor sees only own company", st == 200 and [v["id"] for v in j] == [1], [v["id"] for v in j] if isinstance(j, list) else j)
    st, j = api("GET", "/api/candidates", token="vendor")
    ok = st == 200 and all(c["vendor_id"] == 1 for c in j) and len(j) > 0
    hidden = all(not any(k in c for k in ("score", "ai_assessment", "notes", "quality_score", "fit_score")) for c in j) if ok else False
    check("SCP-02", "Vendor portal", "Vendor sees only own candidates", ok, j if not ok else len(j))
    check("SCP-03", "Vendor portal", "AI scores and internal notes are hidden from vendors", hidden, j[:1] if isinstance(j, list) else j)
    st, j = api("GET", "/api/candidates/3", token="vendor")
    check("SCP-04", "Vendor portal", "Vendor cannot open another vendor's candidate (404)", st == 404, st)
    st, j = api("GET", "/api/requirements", token="vendor")
    check("SCP-05", "Vendor portal", "Vendor sees only requirements assigned to them", st == 200 and all(r["vendor_id"] == 1 for r in j), j)
    st, j = api("GET", "/api/requirements", token="hm")
    check("SCP-06", "Hiring manager", "Hiring manager sees only own requirements", st == 200 and sorted(r["id"] for r in j) == [1, 2], [r["id"] for r in j] if isinstance(j, list) else j)
    st, j = api("GET", "/api/candidates/5", token="hm")
    check("SCP-07", "Hiring manager", "Hiring manager cannot open candidates outside own requirements", st == 404, st)
    st, j = api("GET", "/api/my-dashboard", token="vendor")
    check("SCP-08", "Vendor portal", "Vendor dashboard shows own counts and requirements", st == 200 and j.get("vendor", {}).get("id") == 1 and "counts" in j, j)
    st, j = api("GET", "/api/my-dashboard", token="hm")
    check("SCP-09", "Hiring manager", "Hiring manager dashboard lists requirements, reviews and scorecards due",
          st == 200 and {"requirements", "to_review", "interviews", "pending_scorecards"} <= set(j), list(j) if isinstance(j, dict) else j)
    st, j = api("GET", "/api/offers", token="vendor")
    check("SCP-10", "Vendor portal", "Vendor cannot read offers", st == 403, st)
    st, j = api("GET", "/api/search?q=a", token="vendor")
    ok = st == 200 and all(c.get("vendor_name") in (None, "Nexus Tech Solutions") for c in j["candidates"]) and all("score" not in c for c in j["candidates"])
    check("SCP-11", "Global search", "Global search respects vendor scope", ok, j)
    st, j = api("GET", "/api/stats", token="vendor")
    check("SCP-12", "Dashboard", "Vendor KPI stats are scoped", st == 200 and j.get("total_candidates") == len(api("GET", "/api/candidates", token="vendor")[1]), j)
    st, j = api("GET", "/api/employees/1", token="mgmt")
    check("SCP-13", "Data privacy", "Pay details hidden from Management on employee records", st == 200 and "compensation" not in j, list(j) if isinstance(j, dict) else j)
    st, j = api("GET", "/api/meta", token="emp")
    check("SCP-14", "Data privacy", "Employee role does not receive the internal user list", st == 200 and "users" not in j, list(j))


@section("Vendors")
def t_vendors():
    st, j = api("GET", "/api/vendors", token="admin")
    check("VEN-01", "Vendors", "List vendors (10 seeded)", st == 200 and len(j) == 10, len(j) if isinstance(j, list) else j)
    st, j = api("GET", "/api/vendors?status=inactive", token="admin")
    check("VEN-02", "Vendors", "Filter by status", st == 200 and len(j) == 2 and all(v["status"] == "inactive" for v in j), j)
    st, j = api("GET", "/api/vendors?size=11-50", token="admin")
    check("VEN-03", "Vendors", "Filter by company size", st == 200 and len(j) == 3, [v["name"] for v in j])
    st, j = api("GET", "/api/vendors?q=python", token="admin")
    check("VEN-04", "Vendors", "Search by stack keyword", st == 200 and {v["name"] for v in j} >= {"Brightwave Labs", "DataPulse Analytics"}, [v["name"] for v in j])
    st, j = api("POST", "/api/vendors", {"name": "Test Vendor QA", "contact": "Q A", "email": "qa@tv.io", "stack": "React, Go", "rating": 4.2, "size": "11-50", "experience": 5}, token="admin")
    STATE["vid"] = j.get("id") if isinstance(j, dict) else None
    check("VEN-05", "Vendors", "Create vendor (stack from comma text)", st == 201 and j.get("stack") == ["React", "Go"], (st, j))
    st, j = api("POST", "/api/vendors", {"name": ""}, token="admin")
    check("VEN-06", "Vendors", "Vendor name is required", st == 400, (st, j))
    st, j = api("POST", "/api/vendors", {"name": "X", "rating": 9}, token="admin")
    check("VEN-07", "Vendors", "Rating above 5 rejected", st == 400, (st, j))
    st, j = api("PATCH", f"/api/vendors/{STATE['vid']}", {"status": "inactive"}, token="admin")
    check("VEN-08", "Vendors", "Toggle vendor active/inactive", st == 200 and j.get("status") == "inactive", j)
    st, j = api("PATCH", f"/api/vendors/{STATE['vid']}", {"rating": 4.9}, token="admin")
    check("VEN-09", "Vendors", "Update star rating", st == 200 and j.get("rating") == 4.9, j)
    st, j = api("GET", "/api/vendors/1", token="admin")
    check("VEN-10", "Vendors", "Vendor detail includes requirements and candidates", st == 200 and "requirements" in j and "candidates" in j, list(j))
    st, j = api("GET", "/api/vendors/1/stats", token="admin")
    check("VEN-11", "Vendors", "Vendor comparison metrics", st == 200 and {"total_candidates", "placed_candidates", "avg_score"} <= set(j), j)
    st, j = api("GET", "/api/vendors/9999", token="admin")
    check("VEN-12", "Vendors", "Unknown vendor returns 404", st == 404, st)
    st, j = api("PATCH", "/api/bulk", {"entity": "vendors", "ids": [STATE["vid"]], "updates": {"status": "active"}}, token="admin")
    check("VEN-13", "Vendors", "Bulk status update", st == 200 and j.get("updated") == 1, j)


@section("Requirements")
def t_requirements():
    st, j = api("GET", "/api/requirements", token="admin")
    check("REQ-01", "Requirements", "List requirements (6 seeded)", st == 200 and len(j) == 6, len(j) if isinstance(j, list) else j)
    st, j = api("GET", "/api/requirements?status=open", token="admin")
    check("REQ-02", "Requirements", "Filter by status", st == 200 and all(r["status"] == "open" for r in j) and len(j) == 3, [r["status"] for r in j])
    st, j = api("GET", "/api/requirements?q=python", token="admin")
    check("REQ-03", "Requirements", "Search requirements", st == 200 and any(r["id"] == 2 for r in j), [r["title"] for r in j])
    body = {"title": "QA Automation Engineer", "client": "TestCo", "vendor_id": STATE.get("vid"), "stack": ["Selenium", "Python", "Cypress"],
            "priority": "high", "status": "open", "location": "Remote", "description": "Automation testing with Selenium and Python",
            "hiring_manager_id": 4, "is_public": True, "employment_type": "Full-time", "headcount": 3, "deadline": (TODAY + dt.timedelta(days=30)).isoformat()}
    st, j = api("POST", "/api/requirements", body, token="recruiter")
    STATE["rid"] = j.get("id") if isinstance(j, dict) else None
    check("REQ-04", "Requirements", "Create requirement with hiring manager, careers flag and headcount", st == 201 and j.get("is_public") == 1, (st, j))
    st, j = api("GET", f"/api/requirements/{STATE['rid']}", token="admin")
    check("REQ-05", "Requirements", "Headcount saved on create", st == 200 and j.get("headcount") == 3 and j.get("hiring_manager_name") == "Rohit Mehta", j)
    st, j = api("POST", "/api/requirements", {"title": "x"}, token="admin")
    check("REQ-06", "Requirements", "Title and client required", st == 400, (st, j))
    st, j = api("POST", "/api/requirements", {"title": "x", "client": "y", "hiring_manager_id": 5}, token="admin")
    check("REQ-07", "Requirements", "Vendor user cannot be set as hiring manager", st == 400, (st, j))
    st, j = api("PATCH", f"/api/requirements/{STATE['rid']}", {"status": "inprogress", "headcount": 2}, token="recruiter")
    st2, j2 = api("GET", f"/api/requirements/{STATE['rid']}", token="admin")
    check("REQ-08", "Requirements", "Edit requirement status and headcount", st == 200 and j2.get("status") == "inprogress" and j2.get("headcount") == 2, (j2.get("status"), j2.get("headcount")))
    st, j = api("PATCH", "/api/requirements/1", {"title": ""}, token="admin")
    check("REQ-09", "Requirements", "Title cannot be cleared", st == 400, (st, j))
    st, j = api("PATCH", "/api/bulk", {"entity": "requirements", "ids": [STATE["rid"]], "updates": {"status": "open"}}, token="recruiter")
    check("REQ-10", "Requirements", "Bulk status update", st == 200, j)
    st, j = api("PATCH", "/api/bulk", {"entity": "requirements", "ids": [STATE["rid"]], "updates": {"title": "hack"}}, token="recruiter")
    check("REQ-11", "Requirements", "Bulk update only allows status", st == 400, j)


@section("Candidates (manual)")
def t_candidates():
    st, j = api("GET", "/api/candidates", token="admin")
    check("CAN-01", "Candidates", "List candidates (8 seeded)", st == 200 and len(j) == 8, len(j) if isinstance(j, list) else j)
    st, j = api("GET", "/api/candidates?status=review", token="admin")
    check("CAN-02", "Candidates", "Filter by status", st == 200 and all(c["status"] == "review" for c in j), [c["status"] for c in j])
    st, j = api("GET", "/api/candidates?requirement=1", token="admin")
    check("CAN-03", "Candidates", "Filter by requirement", st == 200 and all(c["requirement_id"] == 1 for c in j) and len(j) == 3, len(j))
    st, j = api("GET", "/api/candidates?q=liam", token="admin")
    check("CAN-04", "Candidates", "Search candidates", st == 200 and len(j) == 1, j)
    sub0 = api("GET", f"/api/requirements/{STATE['rid']}", token="admin")[1]["submissions"]
    st, j = api("POST", "/api/candidates", {"name": "Manual Mary", "email": "mary@test.io", "role": "QA Engineer", "vendor_id": STATE["vid"],
                                            "requirement_id": STATE["rid"], "skills": "Selenium, Python", "score": 81, "status": "active",
                                            "consent_confirmed": True}, token="recruiter")
    STATE["cid_manual"] = j.get("id") if isinstance(j, dict) else None
    check("CAN-05", "Candidates", "Create candidate manually", st == 201 and j.get("stage") == "sourced" and j.get("score") == 81, (st, j))
    sub1 = api("GET", f"/api/requirements/{STATE['rid']}", token="admin")[1]["submissions"]
    check("CAN-06", "Requirements", "Submission count increases when a candidate is added", sub1 == sub0 + 1, (sub0, sub1))
    st, j = api("POST", "/api/candidates", {"name": ""}, token="recruiter")
    check("CAN-07", "Candidates", "Candidate name required", st == 400, (st, j))
    v0 = api("GET", f"/api/vendors/{STATE['vid']}", token="admin")[1]["placements"]
    st, j = api("PATCH", f"/api/candidates/{STATE['cid_manual']}", {"status": "review"}, token="recruiter")
    check("CAN-08", "Candidates", "Status change to review moves stage to Shortlisted", st == 200 and j.get("stage") == "shortlisted", j.get("stage") if isinstance(j, dict) else j)
    st, j = api("PATCH", f"/api/candidates/{STATE['cid_manual']}", {"status": "placed"}, token="admin")
    v1 = api("GET", f"/api/vendors/{STATE['vid']}", token="admin")[1]["placements"]
    check("CAN-09", "Candidates", "Placing a candidate increments vendor placements", st == 200 and v1 == v0 + 1, (v0, v1))
    st, j = api("PATCH", f"/api/candidates/{STATE['cid_manual']}", {"status": "active"}, token="admin")
    v2 = api("GET", f"/api/vendors/{STATE['vid']}", token="admin")[1]["placements"]
    check("CAN-10", "Candidates", "Moving off placed decrements vendor placements", v2 == v0, (v0, v2))
    st, j = api("GET", f"/api/candidates/{STATE['cid_manual']}", token="admin")
    check("CAN-11", "Candidates", "Candidate detail includes interviews", st == 200 and "interviews" in j, list(j))
    st, j = api("PATCH", "/api/bulk", {"entity": "candidates", "ids": [STATE["cid_manual"]], "updates": {"status": "rejected"}}, token="recruiter")
    st2, j2 = api("GET", f"/api/candidates/{STATE['cid_manual']}", token="admin")
    check("CAN-12", "Candidates", "Bulk status update keeps pipeline stage in sync", st == 200 and j2.get("stage") == "rejected", (j, j2.get("stage")))
    st, j = api("PATCH", f"/api/candidates/{STATE['cid_manual']}", {"score": 150}, token="admin")
    check("CAN-13", "Candidates", "AI score above 100 rejected", st == 400, (st, j))


@section("CV upload and AI scoring")
def t_cv():
    files = sorted(os.listdir(SAMPLES))
    STATE["cv"] = {}
    for f in files:
        st, j = api("POST", "/api/candidates/upload-cv", {"filename": f, "content": b64file(os.path.join(SAMPLES, f)), "requirement_id": "auto",
                                                          "consent_confirmed": True}, token="recruiter")
        ok = st == 201 and isinstance(j, dict) and j.get("candidate", {}).get("id")
        c = j.get("candidate", {}) if isinstance(j, dict) else {}
        STATE["cv"][f] = c
        a = (j or {}).get("assessment", {}) if isinstance(j, dict) else {}
        check(f"CV-01-{f}", "CV upload", f"Upload and score {f}", ok and 0 <= (c.get("score") or -1) <= 100 and a.get("verdict"),
              (st, {k: c.get(k) for k in ("name", "email", "phone", "role", "experience", "location", "score")}, a.get("verdict"), a.get("requirement_title"), j if not ok else ""))
    # Field extraction sanity
    def chk_name(f, expect):
        c = STATE["cv"].get(f) or {}
        return check(f"CV-02-{f}", "CV upload", f"Candidate name read from {f}", (c.get("name") or "").lower() == expect.lower(), c.get("name"))
    chk_name("Arjun_Kumar_Resume.pdf", "Arjun Kumar")
    chk_name("Meera_Iyer_CV.pdf", "Meera Iyer")
    chk_name("Rahul_Verma_Resume.docx", "Rahul Verma")
    chk_name("Tom_Becker.docx", "Tom Becker")
    chk_name("priya_sharma.txt", "Priya Sharma")
    chk_name("carlos_mendes_resume.pdf", "Carlos Mendes")
    c = STATE["cv"].get("Arjun_Kumar_Resume.pdf") or {}
    check("CV-03", "CV upload", "Email, phone, skills and experience extracted", c.get("email") and c.get("phone") and len(c.get("skills") or []) >= 3 and c.get("experience"), c)
    a = c.get("ai_assessment") or {}
    check("CV-04", "CV upload", "Assessment has role fit, CV quality, strengths, gaps and breakdown",
          all(k in a for k in ("fit_score", "quality_score", "strengths", "gaps", "quality_breakdown", "fit_breakdown")), list(a))
    for f, rid, title in (("carlos_mendes_resume.pdf", 3, "DevOps Lead"), ("priya_sharma.txt", 6, "Data Engineer"), ("Meera_Iyer_CV.pdf", 1, "Senior React Developer")):
        c = STATE["cv"].get(f) or {}
        check(f"CV-26-{f}", "CV upload", f"Auto-match picks the right requirement for {f} ({title})", c.get("requirement_id") == rid, (c.get("requirement_id"), c.get("req_title"), c.get("score")))
    # Re-upload same CV updates instead of duplicating
    n0 = len(api("GET", "/api/candidates", token="admin")[1])
    f = "Arjun_Kumar_Resume.pdf"
    st, j = api("POST", "/api/candidates/upload-cv", {"filename": f, "content": b64file(os.path.join(SAMPLES, f)), "requirement_id": "none"}, token="recruiter")
    n1 = len(api("GET", "/api/candidates", token="admin")[1])
    check("CV-05", "CV upload", "Re-uploading a CV with the same email updates the candidate", st == 201 and j.get("created") is False and n1 == n0, (st, j.get("created") if isinstance(j, dict) else j, n0, n1))
    # explicit requirement
    f = "priya_sharma.txt"
    st, j = api("POST", "/api/candidates/upload-cv", {"filename": f, "content": b64file(os.path.join(SAMPLES, f)), "requirement_id": 1}, token="recruiter")
    check("CV-06", "CV upload", "Upload scored against a chosen requirement", st == 201 and j["candidate"]["requirement_id"] == 1, (st, j.get("candidate", {}).get("requirement_id") if isinstance(j, dict) else j))
    # errors
    st, j = api("POST", "/api/candidates/upload-cv", {"filename": "x.exe", "content": base64.b64encode(b"MZ hello").decode()}, token="recruiter")
    check("CV-07", "CV upload", "Unsupported file type rejected", st == 400, (st, j))
    st, j = api("POST", "/api/candidates/upload-cv", {"filename": "x.pdf", "content": ""}, token="recruiter")
    check("CV-08", "CV upload", "Empty upload rejected", st == 400, (st, j))
    st, j = api("POST", "/api/candidates/upload-cv", {"filename": "x.pdf", "content": base64.b64encode(b"not really a pdf").decode()}, token="recruiter")
    check("CV-09", "CV upload", "Corrupt PDF gives a clear error (not a crash)", st in (400, 422), (st, j))
    big = base64.b64encode(b"a" * (10 * 1024 * 1024 + 10)).decode()
    st, j = api("POST", "/api/candidates/upload-cv", {"filename": "big.txt", "content": big}, token="recruiter")
    check("CV-10", "CV upload", "File over 10 MB rejected (413)", st == 413, (st, j))
    # download and preview
    cid = STATE["cv"]["Arjun_Kumar_Resume.pdf"]["id"]
    st, b, hd = api("GET", f"/api/candidates/{cid}/cv", token="recruiter", raw=True)
    check("CV-11", "CV viewer", "Download original CV (PDF)", st == 200 and b[:4] == b"%PDF" and "attachment" in hd.get("Content-Disposition", ""), (st, b[:8]))
    st, j = api("GET", f"/api/candidates/{cid}/cv/preview", token="recruiter")
    check("CV-12", "CV viewer", "PDF preview returns pdf kind", st == 200 and j.get("kind") == "pdf", j)
    cid = STATE["cv"]["Rahul_Verma_Resume.docx"]["id"]
    st, j = api("GET", f"/api/candidates/{cid}/cv/preview", token="recruiter")
    check("CV-13", "CV viewer", "Word CV preview renders HTML", st == 200 and j.get("kind") == "html" and "<" in (j.get("html") or "") and not j.get("note"), (st, (j or {}).get("note")))
    for f in ("Word_Template_CV.docx", "Sample_CV_Riya_Same_Format.docx", "Sample_CV_Riya_Recommended.docx", "Tom_Becker.docx"):
        cid = (STATE["cv"].get(f) or {}).get("id")
        st, j = api("GET", f"/api/candidates/{cid}/cv/preview", token="recruiter")
        check(f"CV-14-{f}", "CV viewer", f"Word preview of {f} (no fallback)", st == 200 and j.get("kind") == "html" and not j.get("note") and len(j.get("html") or "") > 500, (st, (j or {}).get("note")))
    cid = STATE["cv"]["priya_sharma.txt"]["id"]
    st, j = api("GET", f"/api/candidates/{cid}/cv/preview", token="recruiter")
    check("CV-15", "CV viewer", "Text CV preview", st == 200 and j.get("kind") == "html", (st, j))
    st, j = api("GET", "/api/candidates/1/cv", token="recruiter")
    check("CV-16", "CV viewer", "Candidate without CV returns 404 for download", st == 404, st)
    # rescore and requirement change rescoring
    cid = STATE["cv"]["Arjun_Kumar_Resume.pdf"]["id"]
    st, j = api("POST", f"/api/candidates/{cid}/rescore", token="recruiter")
    check("CV-17", "CV upload", "Re-score button re-runs assessment", st == 200 and j.get("ai_assessment"), (st, j if st != 200 else ""))
    before = api("GET", f"/api/candidates/{cid}", token="admin")[1]
    other = 3 if before.get("requirement_id") != 3 else 6
    st, j = api("PATCH", f"/api/candidates/{cid}", {"requirement_id": other}, token="recruiter")
    after = api("GET", f"/api/candidates/{cid}", token="admin")[1]
    check("CV-18", "CV upload", "Changing the requirement re-scores the CV against it",
          st == 200 and (after.get("ai_assessment") or {}).get("requirement_id") == other, ((before.get("ai_assessment") or {}).get("requirement_id"), (after.get("ai_assessment") or {}).get("requirement_id")))
    st, j = api("PATCH", f"/api/requirements/{other}", {"stack": ["Kubernetes", "Docker", "Terraform", "Go", "Python"]}, token="recruiter")
    after2 = api("GET", f"/api/candidates/{cid}", token="admin")[1]
    check("CV-19", "CV upload", "Editing a requirement's skills re-scores linked candidates",
          (after2.get("ai_assessment") or {}).get("analyzed_at") is not None and after2.get("ai_assessment") != after.get("ai_assessment"), "")
    # vendor upload (consent + scope)
    f = "carlos_mendes_resume.pdf"
    st, j = api("POST", "/api/candidates/upload-cv", {"filename": "vendor_" + f, "content": b64file(os.path.join(SAMPLES, f)), "requirement_id": "auto"}, token="vendor")
    check("CV-20", "Vendor portal", "Vendor upload requires consent confirmation", st == 400 and "consent" in str(j).lower(), (st, j))
    tom = os.path.join(SAMPLES, "Tom_Becker.docx")
    st, j = api("POST", "/api/candidates/upload-cv", {"filename": "Tom_Becker.docx", "content": b64file(tom), "requirement_id": "auto", "consent_confirmed": True}, token="vendor")
    check("CV-21", "Vendor portal", "Vendor cannot re-submit a candidate already submitted by someone else (409)", st == 409, (st, j))
    txt = "Vikram Patel\nvikram.patel@example.com | +91 98765 43210 | Pune, India\nSenior React Developer\n\nSUMMARY\n8 years of experience building React and TypeScript apps on AWS.\n\nSKILLS\nReact, TypeScript, AWS, Node.js, GraphQL, Redux\n\nEXPERIENCE\nSenior React Developer, Acme Corp (2019 - Present)\n- Led a team of 5 engineers and improved page load by 40%\nReact Developer, Beta Ltd (2016 - 2019)\n\nEDUCATION\nB.E. Computer Engineering, Pune University, 2016\n"
    st, j = api("POST", "/api/candidates/upload-cv", {"filename": "vikram_patel.txt", "content": base64.b64encode(txt.encode()).decode(), "requirement_id": "auto", "consent_confirmed": True}, token="vendor")
    ok = st == 201 and j["candidate"]["vendor_id"] == 1 and "score" not in j["candidate"]
    check("CV-22", "Vendor portal", "Vendor submits a CV: locked to own company, scores hidden", ok, (st, j))
    STATE["vendor_cand"] = j["candidate"]["id"] if ok else None
    if ok:
        c = api("GET", f"/api/candidates/{STATE['vendor_cand']}", token="admin")[1]
        check("CV-23", "Data privacy", "Vendor consent recorded on the candidate", c.get("consent_source") == "vendor", c.get("consent_source"))
        check("CV-24", "CV upload", "Auto-match to the best open requirement in the vendor's scope", c.get("requirement_id") == 1, c.get("requirement_id"))
    st, j = api("POST", "/api/candidates", {"name": "Vendor Manual", "requirement_id": 2, "consent_confirmed": True}, token="vendor")
    check("CV-25", "Vendor portal", "Vendor cannot submit to another vendor's requirement", st == 400, (st, j))


@section("Pipeline, notes and timeline")
def t_pipeline():
    st, j = api("GET", "/api/pipeline", token="recruiter")
    check("PIP-01", "Hiring pipeline", "Pipeline returns 7 stage columns", st == 200 and [s["key"] for s in j["stages"]] == ["sourced", "screening", "shortlisted", "interview", "offer", "hired", "rejected"], (st, j if st != 200 else ""))
    st, j = api("GET", "/api/pipeline?requirement=1", token="recruiter")
    ok = st == 200 and all(c["requirement_id"] == 1 for s in j["stages"] for c in s["candidates"])
    check("PIP-02", "Hiring pipeline", "Pipeline filter by requirement", ok, "")
    cid = (STATE["cv"].get("Meera_Iyer_CV.pdf") or {}).get("id")
    STATE["pip_cid"] = cid
    st, j = api("POST", f"/api/candidates/{cid}/stage", {"stage": "screening"}, token="recruiter")
    check("PIP-03", "Hiring pipeline", "Move candidate to Screening", st == 200 and j["candidate"]["stage"] == "screening" and j["candidate"]["status"] == "active", (st, j))
    st, j = api("POST", f"/api/candidates/{cid}/stage", {"stage": "shortlisted"}, token="recruiter")
    check("PIP-04", "Hiring pipeline", "Move to Shortlisted sets status review", st == 200 and j["candidate"]["status"] == "review", j)
    st, j = api("POST", f"/api/candidates/{cid}/stage", {"stage": "hired"}, token="recruiter")
    check("PIP-05", "Hiring pipeline", "Recruiter cannot mark hired directly (HR only)", st == 403, (st, j))
    st, j = api("POST", f"/api/candidates/{cid}/stage", {"stage": "bogus"}, token="recruiter")
    check("PIP-06", "Hiring pipeline", "Invalid stage rejected", st == 400, (st, j))
    st, j = api("POST", f"/api/candidates/{cid}/notes", {"body": "Strong communicator, check notice period."}, token="recruiter")
    st2, j2 = api("GET", f"/api/candidates/{cid}/notes", token="recruiter")
    check("PIP-07", "Hiring pipeline", "Add and list team notes", st == 200 and any("notice period" in n["body"] for n in j2), j2)
    st, j = api("POST", f"/api/candidates/{cid}/notes", {"body": "  "}, token="recruiter")
    check("PIP-08", "Hiring pipeline", "Empty note rejected", st == 400, st)
    st, j = api("GET", f"/api/candidates/{cid}/timeline", token="recruiter")
    check("PIP-09", "Hiring pipeline", "Timeline shows stage moves and notes", st == 200 and {i["type"] for i in j} >= {"stage", "note"}, [i["type"] for i in j] if isinstance(j, list) else j)
    # hiring manager restrictions (candidate on req 1 or 2)
    hm_c = 1  # Aarav, req 1 (stage interview)
    st, j = api("POST", f"/api/candidates/{hm_c}/stage", {"stage": "offer"}, token="hm")
    check("PIP-10", "Hiring manager", "Hiring manager cannot move to Offer", st == 403, (st, j))
    st, j = api("POST", f"/api/candidates/{hm_c}/stage", {"stage": "shortlisted", "note": "Back to shortlist"}, token="hm")
    check("PIP-11", "Hiring manager", "Hiring manager moves own candidate between allowed stages", st == 200, (st, j))
    st, j = api("POST", f"/api/candidates/{hm_c}/notes", {"body": "HM note"}, token="hm")
    check("PIP-12", "Hiring manager", "Hiring manager adds notes", st == 200, (st, j))
    st, j = api("GET", f"/api/candidates/{hm_c}/notes", token="vendor")
    check("PIP-13", "Vendor portal", "Vendor gets no internal notes", st == 200 and j == [], (st, j))
    # rejection with reason shows in report later
    rc = (STATE["cv"].get("carlos_mendes_resume.pdf") or {}).get("id")
    st, j = api("POST", f"/api/candidates/{rc}/stage", {"stage": "rejected", "note": "Over budget"}, token="recruiter")
    check("PIP-14", "Hiring pipeline", "Reject with a reason", st == 200 and j["candidate"]["status"] == "rejected", (st, j))


@section("Interviews, invites and clash checks")
def t_interviews():
    d = nxt_weekday(TODAY + dt.timedelta(days=3), 1)  # a Tuesday
    STATE["iv_date"] = d.isoformat()
    st, j = api("POST", "/api/interviews", {"candidate_id": 4, "interview_type": "Technical", "interview_date": d.isoformat(), "interview_time": "10:00 AM",
                                             "duration": 60, "mode": "Video Call", "interviewer_user_id": 4, "meeting_link": "https://meet.example.com/abc",
                                             "invite_candidate": True, "extra_attendees": "panel2@example.com", "notes": "System design"}, token="recruiter")
    STATE["iid"] = j.get("id") if isinstance(j, dict) else None
    check("INT-01", "Interviews", "Schedule interview with panel member, meeting link and candidate invite", st == 201 and STATE["iid"], (st, j))
    iv = api("GET", f"/api/interviews/{STATE['iid']}", token="admin")[1]
    check("INT-02", "Interviews", "Meeting link and attendees saved", iv.get("meeting_link") == "https://meet.example.com/abc" and iv.get("invite_candidate") == 1 and iv.get("interviewer_user_name") == "Rohit Mehta", iv)
    c4 = api("GET", "/api/candidates/4", token="admin")[1]
    check("INT-03", "Hiring pipeline", "Scheduling moves the candidate to the Interview stage", c4.get("stage") == "interview", c4.get("stage"))
    mails = [m for m in outbox() if m["category"] == "interview_invite" and f"interview:{STATE['iid']}" in json.dumps(m) or (m["category"] == "interview_invite" and m["to_email"] in ("manager@vendora.ai", "sophie@email.com", "panel2@example.com"))]
    tos = {m["to_email"] for m in mails}
    check("INT-04", "Interviews", "Calendar invites emailed to panel, extra attendee and candidate", {"manager@vendora.ai", "sophie@email.com", "panel2@example.com"} <= tos, tos)
    cand_mail = [m for m in mails if m["to_email"] == "sophie@email.com"]
    check("INT-05", "Candidate communication", "Candidate invite uses the interview invitation template", cand_mail and "Interview invitation" in cand_mail[0]["subject"], cand_mail[:1])
    st, b, hd = api("GET", f"/api/interviews/{STATE['iid']}/ics", token="recruiter", raw=True)
    txt = b.decode(errors="replace")
    check("INT-06", "Interviews", "Download .ics calendar file", st == 200 and "BEGIN:VCALENDAR" in txt and "DTSTART:" in txt and "ATTENDEE" in txt, (st, txt[:200]))
    # time zone: 10:00 AM +05:30 = 04:30Z
    check("INT-07", "Interviews", "Calendar time converted with company time zone (+05:30)", f"DTSTART:{d.strftime('%Y%m%d')}T043000Z" in txt, re.findall(r"DTSTART[^\r\n]*", txt))
    st, j = api("POST", "/api/interviews/check-clash", {"date": d.isoformat(), "time": "10:30 AM", "duration": 60, "interviewer_user_id": 4, "candidate_id": 4}, token="recruiter")
    check("INT-08", "Interviews", "Clash check finds panel and candidate clashes", st == 200 and len(j.get("clashes", [])) == 2, j)
    sat = nxt_weekday(TODAY + dt.timedelta(days=1), 5)
    st, j = api("POST", "/api/interviews/check-clash", {"date": sat.isoformat(), "time": "10:00 AM"}, token="recruiter")
    check("INT-09", "Interviews", "Weekend warning", st == 200 and any("weekend" in w for w in j["warnings"]), j)
    st, j = api("POST", "/api/interviews/check-clash", {"date": f"{TODAY.year}-12-25", "time": "10:00 AM"}, token="recruiter")
    check("INT-10", "Interviews", "Holiday warning", st == 200 and any("holiday" in w for w in j["warnings"]), j)
    st, j = api("POST", "/api/interviews/check-clash", {"date": (TODAY - dt.timedelta(days=3)).isoformat()}, token="recruiter")
    check("INT-11", "Interviews", "Past date warning", st == 200 and any("past" in w for w in j["warnings"]), j)
    # reschedule -> updated invite
    n0 = len([m for m in outbox() if m["category"] == "interview_invite"])
    st, j = api("PATCH", f"/api/interviews/{STATE['iid']}", {"interview_time": "11:00 AM"}, token="recruiter")
    n1 = [m for m in outbox() if m["category"] == "interview_invite"]
    check("INT-12", "Interviews", "Rescheduling sends updated invites", st == 200 and len(n1) > n0 and any("Updated interview" in m["subject"] for m in n1), (n0, len(n1)))
    st, j = api("POST", f"/api/interviews/{STATE['iid']}/send-invite", {}, token="recruiter")
    check("INT-13", "Interviews", "Re-send invite", st == 200 and j.get("sent") == 3, (st, j))
    # HM feedback-only
    st, j = api("PATCH", f"/api/interviews/{STATE['iid']}", {"interview_time": "1:00 PM"}, token="hm")
    check("INT-14", "Hiring manager", "Hiring manager cannot reschedule (feedback/status only)", st == 403, (st, j))
    st, j = api("PATCH", f"/api/interviews/{STATE['iid']}", {"feedback": "Good systems thinking", "status": "completed"}, token="hm")
    check("INT-15", "Interviews", "Panel member adds feedback and completes the interview", st == 200 and j.get("status") == "completed", (st, j))
    st, j = api("GET", "/api/interviews", token="admin")
    check("INT-16", "Interviews", "List interviews", st == 200 and len(j) >= 7, len(j) if isinstance(j, list) else j)
    st, j = api("GET", "/api/interviews?status=completed", token="admin")
    check("INT-17", "Interviews", "Filter interviews by status", st == 200 and all(i["status"] == "completed" for i in j), "")
    st, j = api("GET", f"/api/interviews/{STATE['iid']}", token="vendor")
    check("INT-18", "Vendor portal", "Vendor cannot see interviews of other vendors", st == 404, st)
    st, j = api("POST", "/api/interviews", {"candidate_id": 4}, token="recruiter")
    check("INT-19", "Interviews", "Interview date required", st == 400, (st, j))
    # delete with invites -> cancellation
    st, j = api("POST", "/api/interviews", {"candidate_id": 3, "interview_date": d.isoformat(), "interview_time": "3:00 PM", "interviewer_user_id": 4}, token="recruiter")
    del_id = j.get("id")
    st, j = api("DELETE", f"/api/interviews/{del_id}", token="recruiter")
    canc = [m for m in outbox() if m["subject"].startswith("Cancelled interview")]
    check("INT-20", "Interviews", "Deleting an interview sends cancellation invites", st == 200 and canc, (st, len(canc)))
    st, j = api("POST", "/api/interviews/check-clash", {"date": d.isoformat(), "time": "10:00 AM", "duration": "abc"}, token="recruiter")
    check("INT-21", "Interviews", "Clash check handles a non-numeric duration without a server error", st in (200, 400), (st, j))


@section("Scorecards")
def t_scorecards():
    iid = STATE["iid"]
    st, j = api("POST", f"/api/interviews/{iid}/scorecards", {"technical": 4, "communication": 5, "problem_solving": 4, "culture_fit": 3, "recommendation": "yes", "comments": "Solid"}, token="hm")
    check("SCR-01", "Interview scorecards", "Panel member submits a scorecard", st == 200, (st, j))
    st, j = api("POST", f"/api/interviews/{iid}/scorecards", {"technical": 5, "communication": 5, "problem_solving": 5, "culture_fit": 5, "recommendation": "strong_yes"}, token="recruiter")
    st, j = api("GET", f"/api/interviews/{iid}/scorecards", token="recruiter")
    check("SCR-02", "Interview scorecards", "Averages across panel scorecards", st == 200 and len(j["scorecards"]) == 2 and j["averages"]["technical"] == 4.5, j)
    st, j = api("POST", f"/api/interviews/{iid}/scorecards", {"technical": 4, "communication": 4, "problem_solving": 4, "culture_fit": 4, "recommendation": "no"}, token="hm")
    st, j = api("GET", f"/api/interviews/{iid}/scorecards", token="recruiter")
    check("SCR-03", "Interview scorecards", "Re-submitting updates own scorecard (no duplicate)", len(j["scorecards"]) == 2, len(j["scorecards"]))
    st, j = api("POST", f"/api/interviews/{iid}/scorecards", {"technical": 7, "communication": 4, "problem_solving": 4, "culture_fit": 4, "recommendation": "yes"}, token="hm")
    check("SCR-04", "Interview scorecards", "Ratings outside 1 to 5 rejected", st == 400, (st, j))
    st, j = api("POST", f"/api/interviews/{iid}/scorecards", {"technical": 4, "communication": 4, "problem_solving": 4, "culture_fit": 4, "recommendation": "maybe"}, token="hm")
    check("SCR-05", "Interview scorecards", "Invalid recommendation rejected", st == 400, (st, j))
    st, j = api("GET", "/api/candidates/4/scorecards", token="recruiter")
    check("SCR-06", "Interview scorecards", "Candidate scorecards list", st == 200 and len(j) == 2, j)
    st, j = api("GET", f"/api/interviews/{iid}/scorecards", token="mgmt")
    check("SCR-07", "Interview scorecards", "Management can read scorecards", st == 200, st)
    st, j = api("POST", f"/api/interviews/{iid}/scorecards", {"technical": 4, "communication": 4, "problem_solving": 4, "culture_fit": 4, "recommendation": "yes"}, token="mgmt")
    check("SCR-08", "Interview scorecards", "Management cannot submit scorecards", st == 403, st)


@section("Offers, offer letters and e-signature")
def t_offers():
    # Liam (3), req 2 -> recruiter creates contract offer
    jd = nxt_weekday(TODAY + dt.timedelta(days=14), 0).isoformat()
    st, j = api("POST", "/api/offers", {"candidate_id": 3, "offer_type": "Contract", "compensation": 140, "compensation_unit": "per hour", "currency": "USD",
                                         "bill_rate": 170, "joining_date": jd, "notes": "6 month contract"}, token="recruiter")
    oid = j.get("id") if isinstance(j, dict) else None
    STATE["oid"] = oid
    check("OFF-01", "Offers", "Recruiter creates offer (goes to pending approval)", st == 201 and j.get("status") == "pending_approval", (st, j))
    c = api("GET", "/api/candidates/3", token="admin")[1]
    check("OFF-02", "Hiring pipeline", "Creating an offer moves candidate to Offer stage", c.get("stage") == "offer", c.get("stage"))
    st, j = api("POST", "/api/offers", {"candidate_id": 3, "compensation": 1}, token="recruiter")
    check("OFF-03", "Offers", "Only one open offer per candidate", st == 400, (st, j))
    st, j = api("POST", "/api/offers", {"candidate_id": 6}, token="recruiter")
    check("OFF-04", "Offers", "Compensation required", st == 400, (st, j))
    st, j = api("POST", f"/api/offers/{oid}/approve", {}, token="recruiter")
    check("OFF-05", "Offers", "Recruiter cannot approve offers", st == 403, st)
    notif = api("GET", "/api/notifications", token="hr")[1]
    check("OFF-06", "Notifications", "HR is notified that an offer needs approval", any("needs approval" in n["title"] and "Liam" in n["title"] for n in notif["items"]), [n["title"] for n in notif["items"]][:5])
    st, j = api("PATCH", f"/api/offers/{oid}", {"compensation": 145}, token="recruiter")
    check("OFF-07", "Offers", "Edit a pending offer", st == 200 and j.get("compensation") == 145, (st, j))
    st, j = api("POST", f"/api/offers/{oid}/approve", {"note": "OK within budget"}, token="hr")
    check("OFF-08", "Offers", "HR approves offer", st == 200 and j.get("status") == "approved", (st, j))
    notif = api("GET", "/api/notifications", token="recruiter")[1]
    check("OFF-09", "Notifications", "Offer creator is notified of approval", any("approved" in n["title"] and "Liam" in n["title"] for n in notif["items"]), [n["title"] for n in notif["items"]][:5])
    st, j = api("GET", f"/api/offers/{oid}/letter", token="recruiter")
    check("OFF-10", "Offer letters", "Offer letter generated from template", st == 200 and "Offer of Employment" in j.get("html", "") and "Liam Chen" in j.get("html", ""), (st, (j or {}).get("html", "")[:100] if isinstance(j, dict) else j))
    st, j = api("POST", f"/api/offers/{oid}/send", {}, token="recruiter")
    link = (j or {}).get("sign_link") if isinstance(j, dict) else None
    check("OFF-11", "Offer letters", "Send offer creates a secure signing link", st == 200 and j.get("status") == "sent" and link and "offer.html?t=" in link, (st, j))
    m = [x for x in outbox("liam@email.com") if x["category"] == "offer_letter"]
    check("OFF-12", "Offer letters", "Offer email with link sent to the candidate", m and link.split("t=")[-1] in m[0]["body_text"], m[:1])
    token = link.split("t=")[-1]
    STATE["offer_token"] = token
    st, j = api("GET", f"/api/public/offer/{token}")
    check("OFF-13", "Offer letters", "Candidate opens offer page without signing in", st == 200 and j.get("can_respond") and "Offer of Employment" in j.get("letter_html", ""), (st, j.get("status") if isinstance(j, dict) else j))
    st, j = api("POST", f"/api/public/offer/{token}/accept", {"full_name": "Wrong Name", "agree": True})
    check("OFF-14", "Offer letters", "Signature must match the candidate's name", st == 400, (st, j))
    st, j = api("POST", f"/api/public/offer/{token}/accept", {"full_name": "Liam Chen"})
    check("OFF-15", "Offer letters", "Candidate must tick the agreement box", st == 400, (st, j))
    st, j = api("POST", f"/api/public/offer/{token}/accept", {"full_name": "liam  chen", "agree": True}, headers={"User-Agent": "TestBrowser"})
    check("OFF-16", "Offer letters", "Candidate signs and accepts online", st == 200 and j.get("status") == "accepted" and "electronic signature" in j.get("letter_html", ""), (st, j.get("status") if isinstance(j, dict) else j))
    c = api("GET", "/api/candidates/3", token="admin")[1]
    check("OFF-17", "Offers", "Accepted offer marks candidate Hired/placed", c.get("stage") == "hired" and c.get("status") == "placed", (c.get("stage"), c.get("status")))
    emps = api("GET", "/api/employees", token="hr")[1]
    e = [x for x in emps if x.get("candidate_id") == 3]
    STATE["new_emp"] = e[0]["id"] if e else None
    check("OFF-18", "Employees", "Employee record created on hire (Consultant for contract)", e and e[0]["status"] == "onboarding" and e[0]["employment_type"] == "Consultant", e)
    det = api("GET", f"/api/employees/{STATE['new_emp']}", token="hr")[1] if e else {}
    check("OFF-19", "Onboarding", "Onboarding checklist created (with client tasks)", len(det.get("onboarding", [])) == 11, len(det.get("onboarding", [])))
    pl = det.get("placements") or []
    check("OFF-20", "Placements", "Client placement created from the contract offer", pl and pl[0]["bill_rate"] == 170 and pl[0]["pay_rate"] == 145 and pl[0]["client"] == "DataDriven Co.", pl)
    st, j = api("POST", f"/api/public/offer/{token}/accept", {"full_name": "Liam Chen", "agree": True})
    check("OFF-21", "Offer letters", "A signed offer cannot be answered again", st == 400, (st, j))
    signed = [x for x in outbox("liam@email.com") if x["category"] == "offer_response"]
    check("OFF-22", "Offer letters", "Signed copy emailed to candidate", bool(signed), len(signed))
    st, j = api("GET", "/api/public/offer/invalidtoken123")
    check("OFF-23", "Offer letters", "Invalid offer link returns 404", st == 404, st)
    # Decline path: Noah Kim (7). Admin can approve own.
    st, j = api("POST", "/api/offers", {"candidate_id": 7, "offer_type": "Full-time", "compensation": 2400000, "compensation_unit": "per annum", "currency": "INR"}, token="admin")
    o2 = j["id"]
    st, j = api("POST", f"/api/offers/{o2}/approve", {}, token="admin")
    check("OFF-24", "Offers", "Admin may approve own offer", st == 200 and j.get("status") == "approved", (st, j))
    st, j = api("POST", f"/api/offers/{o2}/send", {}, token="admin")
    tok2 = j["sign_link"].split("t=")[-1]
    st, j = api("POST", f"/api/public/offer/{tok2}/decline", {"reason": "Accepted another offer"})
    check("OFF-25", "Offer letters", "Candidate declines online with a reason", st == 200 and j.get("status") == "declined", (st, j))
    st, j = api("GET", f"/api/candidates/7/notes", token="admin")
    check("OFF-26", "Offers", "Decline is recorded as a note", any("declined" in n["body"] for n in j), j)
    # HR cannot approve own offer
    st, j = api("POST", "/api/offers", {"candidate_id": 6, "compensation": 90, "compensation_unit": "per hour", "currency": "USD", "offer_type": "Contract"}, token="hr")
    o3 = j["id"]
    st, j = api("POST", f"/api/offers/{o3}/approve", {}, token="hr")
    check("OFF-27", "Offers", "HR cannot approve an offer they created", st == 403, (st, j))
    st, j = api("POST", f"/api/offers/{o3}/reject", {"note": "Rate too high"}, token="admin")
    check("OFF-28", "Offers", "Reject an offer", st == 200 and j.get("status") == "rejected", (st, j))
    st, j = api("PATCH", f"/api/offers/{o3}", {"compensation": 85}, token="hr")
    check("OFF-29", "Offers", "Editing a rejected offer resubmits it for approval", st == 200 and j.get("status") == "pending_approval", (st, j))
    st, j = api("POST", f"/api/offers/{o3}/withdraw", {}, token="hr")
    check("OFF-30", "Offers", "Withdraw an offer", st == 200 and j.get("status") == "withdrawn", (st, j))
    st, j = api("GET", "/api/offers?status=pending_approval", token="hr")
    check("OFF-31", "Offers", "Filter offers by status", st == 200 and all(o["status"] == "pending_approval" for o in j), "")
    # resend link (seeded offer 2 for Priya: approve then send then resend)
    st, j = api("POST", "/api/offers/2/approve", {}, token="hr")
    st, j = api("POST", "/api/offers/2/send", {}, token="recruiter")
    t_old = j.get("sign_link") if isinstance(j, dict) else None
    st, j = api("POST", "/api/offers/2/resend-link", {}, token="recruiter")
    check("OFF-32", "Offer letters", "Resend link issues a new link and the old link stops working",
          st == 200 and j.get("sign_link") != t_old and api("GET", "/api/public/offer/" + t_old.split("t=")[-1])[0] == 404, (st, j))
    st, j = api("GET", "/api/offers/1", token="hm")
    check("OFF-33", "Hiring manager", "Hiring manager cannot open offers outside own requirements", st == 404, st)


@section("Careers page and applications")
def t_careers():
    st, j = api("GET", "/api/public/jobs")
    ids = [x["id"] for x in j] if isinstance(j, list) else []
    check("CAR-01", "Careers page", "Public jobs list (published, open requirements)", st == 200 and 1 in ids and STATE["rid"] in ids and 4 not in ids, ids)
    leak = [k for x in (j or []) for k in ("client", "budget", "vendor_id", "hiring_manager_id") if k in x]
    check("CAR-02", "Careers page", "Client, budget and internal fields never shown publicly", not leak, leak)
    st, j = api("GET", "/api/public/jobs/1")
    check("CAR-03", "Careers page", "Job detail", st == 200 and j.get("title") == "Senior React Developer" and "client" not in j, j)
    st, j = api("GET", "/api/public/jobs/4")
    check("CAR-04", "Careers page", "Closed or unpublished job returns 404", st == 404, st)
    cv = base64.b64encode(b"Neel Joshi\nneel@x.io\nReact, TypeScript, AWS developer with 6 years of experience\nSKILLS\nReact, TypeScript, AWS, Redux\nEXPERIENCE\nReact Developer, Foo (2018 - Present)\nEDUCATION\nB.Tech 2018").decode()
    st, j = api("POST", "/api/public/apply", {"job_id": 1, "name": "Neel Joshi", "email": "neel@x.io", "filename": "neel.txt", "content": cv})
    check("CAR-05", "Careers page", "Application without consent rejected", st == 400 and "consent" in str(j).lower(), (st, j))
    st, j = api("POST", "/api/public/apply", {"job_id": 1, "name": "Neel Joshi", "email": "neel@x.io", "phone": "+91 99999 11111", "filename": "neel.txt",
                                               "content": cv, "consent": True, "cover_note": "Keen to join"})
    check("CAR-06", "Careers page", "Application with CV and consent accepted with a reference", st == 200 and str(j.get("reference", "")).startswith("APP-"), (st, j))
    cid = int(j["reference"][4:]) if st == 200 else None
    STATE["careers_cid"] = cid
    c = api("GET", f"/api/candidates/{cid}", token="admin")[1]
    check("CAR-07", "Careers page", "Applicant appears as Sourced, scored, with source careers", c.get("stage") == "sourced" and c.get("source") == "careers" and c.get("score") is not None and c.get("requirement_id") == 1, {k: c.get(k) for k in ("stage", "source", "score", "requirement_id")})
    check("CAR-08", "Data privacy", "Consent time, IP and wording stored", c.get("consent_source") == "careers" and c.get("consent_ip") and c.get("consent_text"), {k: c.get(k) for k in ("consent_source", "consent_ip")})
    notes = api("GET", f"/api/candidates/{cid}/notes", token="admin")[1]
    check("CAR-09", "Careers page", "Cover note saved on the candidate", any("Keen to join" in n["body"] for n in notes), notes)
    ack = [m for m in outbox("neel@x.io") if m["category"] == "application_ack"]
    check("CAR-10", "Candidate communication", "Acknowledgement email sent on application", bool(ack), len(ack))
    nt = api("GET", "/api/notifications", token="recruiter")[1]
    check("CAR-11", "Notifications", "Recruiter notified of new careers application", any("Neel Joshi" in n["title"] for n in nt["items"]), [n["title"] for n in nt["items"]][:4])
    st, j = api("POST", "/api/public/apply", {"job_id": 1, "name": "Bot", "email": "bot@x.io", "website": "spam", "content": cv})
    check("CAR-12", "Careers page", "Honeypot field silently drops bot submissions", st == 200 and not [m for m in outbox("bot@x.io")], (st, j))
    st, j = api("POST", "/api/public/apply", {"job_id": 1, "name": "", "email": "bad", "content": cv, "consent": True})
    check("CAR-13", "Careers page", "Name and valid email required", st == 400, (st, j))
    st, j = api("GET", "/api/public/privacy")
    check("CAR-14", "Data privacy", "Privacy notice and consent text served publicly", st == 200 and j.get("privacy_notice") and j.get("consent_text"), j)
    st, j = api("POST", "/api/public/privacy-request", {"request_type": "access", "email": "neel@x.io", "name": "Neel Joshi", "details": "Copy please"})
    check("CAR-15", "Data privacy", "Data request from the careers page", st == 200 and j.get("reference", "").startswith("PR-"), (st, j))
    STATE["preq_ref"] = j.get("reference")
    big = base64.b64encode(b"Big Applicant\nbig@x.io\n" + b"React developer. " * 60000).decode()  # ~1 MB
    st, j = api("POST", "/api/public/apply", {"job_id": 1, "name": "Big Applicant", "email": "big@x.io", "filename": "big.txt", "content": big, "consent": True})
    check("CAR-16", "Careers page", "Applications with CVs larger than 750 KB are accepted", st == 200, (st, j))


@section("Requisitions")
def t_requisitions():
    st, j = api("GET", "/api/requisitions", token="hm")
    check("RQN-01", "Requisitions", "Hiring manager sees own requisitions (seeded pending one)", st == 200 and len(j) == 1 and j[0]["status"] == "pending_approval", j)
    st, j = api("POST", "/api/requisitions", {"title": "Data Analyst", "department": "Analytics", "client": "InsightCo", "headcount": 2, "stack": "SQL, Python, Tableau",
                                               "justification": "New BI programme", "employment_type": "Full-time", "priority": "high", "is_public": True,
                                               "target_date": (TODAY + dt.timedelta(days=40)).isoformat()}, token="hm")
    rq = j.get("id") if isinstance(j, dict) else None
    check("RQN-02", "Requisitions", "Hiring manager raises a requisition", st == 201 and j.get("status") == "pending_approval" and j.get("hiring_manager_id") == 4, (st, j))
    st, j = api("POST", "/api/requisitions", {"title": "No reason"}, token="hm")
    check("RQN-03", "Requisitions", "Business justification required", st == 400, (st, j))
    st, j = api("POST", f"/api/requisitions/{rq}/approve", {}, token="hm")
    check("RQN-04", "Requisitions", "Hiring manager cannot approve", st == 403, st)
    st, j = api("POST", f"/api/requisitions/{rq}/reject", {}, token="hr")
    check("RQN-05", "Requisitions", "Rejecting requires a reason", st == 400, (st, j))
    st, j = api("PATCH", f"/api/requisitions/{rq}", {"headcount": 3}, token="hm")
    check("RQN-06", "Requisitions", "Requester edits a pending requisition", st == 200 and j.get("headcount") == 3, (st, j))
    st, j = api("POST", f"/api/requisitions/{rq}/approve", {"note": "Approved for Q1"}, token="hr")
    rid = j.get("requirement_id") if isinstance(j, dict) else None
    check("RQN-07", "Requisitions", "HR approves: requisition approved and requirement created", st == 200 and j.get("status") == "approved" and rid, (st, j))
    r = api("GET", f"/api/requirements/{rid}", token="admin")[1]
    check("RQN-08", "Requisitions", "New requirement carries headcount, stack, hiring manager and careers flag",
          r.get("headcount") == 3 and r.get("stack") == ["SQL", "Python", "Tableau"] and r.get("hiring_manager_id") == 4 and r.get("is_public") == 1 and r.get("status") == "open", r)
    nt = api("GET", "/api/notifications", token="hm")[1]
    check("RQN-09", "Notifications", "Requester notified of the decision", any("Requisition approved" in n["title"] for n in nt["items"]), [n["title"] for n in nt["items"]][:4])
    st, j = api("POST", "/api/requisitions/1/reject", {"note": "Budget freeze"}, token="hr")
    check("RQN-10", "Requisitions", "HR rejects with a reason", st == 200 and j.get("status") == "rejected", (st, j))
    st, j = api("POST", "/api/requisitions/1/submit", {}, token="hm")
    check("RQN-11", "Requisitions", "Requester resubmits a rejected requisition", st == 200 and j.get("status") == "pending_approval", (st, j))
    st, j = api("POST", "/api/requisitions/1/cancel", {}, token="hm")
    check("RQN-12", "Requisitions", "Requester cancels a requisition", st == 200 and j.get("status") == "cancelled", (st, j))
    st, j = api("POST", "/api/requisitions", {"title": "Draft only", "justification": "x", "draft": True}, token="recruiter")
    check("RQN-13", "Requisitions", "Save requisition as draft", st == 201 and j.get("status") == "draft", (st, j))
    # requisition_required rule
    api("PATCH", "/api/settings", {"ats": {"requisition_required": True}}, token="admin")
    st, j = api("POST", "/api/requirements", {"title": "Blocked", "client": "X"}, token="recruiter")
    st2, j2 = api("POST", "/api/requirements", {"title": "Admin allowed", "client": "X"}, token="admin")
    api("PATCH", "/api/settings", {"ats": {"requisition_required": False}}, token="admin")
    check("RQN-14", "Requisitions", "Rule 'requirements must come from a requisition' blocks direct creation (Admin exempt)", st == 403 and st2 == 201, (st, st2))
    if st2 == 201:
        api("DELETE", f"/api/requirements/{j2['id']}", token="admin")


@section("Talent pool and reports")
def t_talent():
    st, j = api("GET", "/api/talent", token="recruiter")
    check("TAL-01", "Talent pool", "Talent pool lists past candidates", st == 200 and j["total"] >= 10, (st, j.get("total") if isinstance(j, dict) else j))
    st, j = api("GET", "/api/talent?skills=react,typescript", token="recruiter")
    ok = st == 200 and j["total"] > 0 and all(any("react" in s.lower() for s in c["skills"]) for c in j["candidates"])
    check("TAL-02", "Talent pool", "Search by skills", ok, [c["name"] for c in j.get("candidates", [])])
    st, j = api("GET", "/api/talent?q=kubernetes", token="recruiter")
    check("TAL-03", "Talent pool", "Keyword search (includes CV text)", st == 200 and j["total"] > 0, j.get("total"))
    st, j = api("GET", "/api/talent?location=boston", token="recruiter")
    check("TAL-04", "Talent pool", "Filter by location", st == 200 and all("boston" in (c["location"] or "").lower() for c in j["candidates"]), [c["location"] for c in j["candidates"]])
    st, j = api("GET", "/api/talent?min_exp=8", token="recruiter")
    check("TAL-05", "Talent pool", "Filter by minimum experience", st == 200 and all((float(re.search(r"\d+", c["experience"] or "0").group()) if re.search(r"\d+", c["experience"] or "") else 0) >= 8 for c in j["candidates"]), [c["experience"] for c in j["candidates"]])
    st, j = api("GET", f"/api/talent?requirement={STATE['rid']}", token="recruiter")
    check("TAL-06", "Talent pool", "Rank for a requirement (fit score)", st == 200 and all("fit" in c for c in j["candidates"]) and j["candidates"] == sorted(j["candidates"], key=lambda x: (-x["fit"], -(x["score"] or 0))), "")
    rej = (STATE["cv"].get("carlos_mendes_resume.pdf") or {}).get("id")
    st, j = api("POST", f"/api/talent/{rej}/reengage", {"requirement_id": STATE["rid"], "note": "Good fit for QA"}, token="recruiter")
    check("TAL-07", "Talent pool", "Re-engage a past candidate for a new requirement", st == 200 and j.get("stage") == "sourced" and j.get("requirement_id") == STATE["rid"], (st, j if st != 200 else ""))
    st, j = api("POST", "/api/talent/3/reengage", {"requirement_id": 1}, token="recruiter")
    check("TAL-08", "Talent pool", "Hired candidates cannot be re-engaged", st == 400, (st, j))
    st, j = api("GET", "/api/reports/recruitment", token="recruiter")
    keys = {"overall", "sources", "vendors", "time_to_hire", "stage_days", "offers", "requirements", "rejection_reasons", "current_stages"}
    check("TAL-09", "Recruitment reports", "Recruitment report: funnels, time to hire, stage days, offers, ageing, reasons", st == 200 and keys <= set(j), (st, list(j) if isinstance(j, dict) else j))
    if st == 200:
        check("TAL-10", "Recruitment reports", "Offer acceptance rate calculated", j["offers"]["acceptance_rate_pct"] is not None, j["offers"])
        check("TAL-11", "Recruitment reports", "Rejection reasons listed", any("Over budget" in (r["note"] or "") for r in j["rejection_reasons"]), j["rejection_reasons"][:3])
        check("TAL-12", "Recruitment reports", "Time to hire computed from stage history", j["time_to_hire"]["hires"] >= 1, j["time_to_hire"])
    st, j = api("GET", "/api/reports/recruitment?from=2020-01-01&to=2020-12-31", token="mgmt")
    check("TAL-13", "Recruitment reports", "Date range filter", st == 200 and j["overall"]["candidates"] == 0, j.get("overall") if isinstance(j, dict) else j)


@section("Email templates and candidate communication")
def t_comms():
    st, j = api("GET", "/api/email-templates", token="recruiter")
    check("COM-01", "Email templates", "Six built-in templates", st == 200 and len([t for t in j if t["is_system"]]) == 6, len(j) if isinstance(j, list) else j)
    sys_id = [t for t in j if t["key"] == "shortlisted"][0]["id"]
    st, j = api("POST", "/api/email-templates", {"name": "Follow up", "subject": "Following up on {{job_title}}", "body": "Hi {{candidate_first_name}},\nChecking in.\n{{sender_name}}"}, token="recruiter")
    tid = j.get("id")
    check("COM-02", "Email templates", "Create custom template", st == 201, (st, j))
    st, j = api("PATCH", f"/api/email-templates/{tid}", {"subject": "Update on {{job_title}}"}, token="recruiter")
    check("COM-03", "Email templates", "Edit template", st == 200 and j["subject"] == "Update on {{job_title}}", j)
    st, j = api("POST", f"/api/email-templates/{tid}/render", {"candidate_id": 4}, token="recruiter")
    check("COM-04", "Email templates", "Render placeholders for a candidate", st == 200 and "Python ML Engineer" in j["subject"] and "Sophie" in j["body"] and "Neha Shah" in j["body"], j)
    st, j = api("DELETE", f"/api/email-templates/{sys_id}", token="recruiter")
    check("COM-05", "Email templates", "System templates cannot be deleted", st == 400, (st, j))
    st, j = api("DELETE", f"/api/email-templates/{tid}", token="recruiter")
    check("COM-06", "Email templates", "Delete custom template", st == 200, st)
    st, j = api("POST", "/api/candidates/4/email", {"subject": "Hello Sophie", "body": "Quick note", "cc": "cc@example.com"}, token="recruiter")
    check("COM-07", "Candidate communication", "Send email from candidate record", st == 200 and j.get("id"), (st, j))
    st, j = api("GET", "/api/candidates/4/communications", token="recruiter")
    check("COM-08", "Candidate communication", "Email history on candidate", st == 200 and any(m["subject"] == "Hello Sophie" for m in j), [m["subject"] for m in j] if isinstance(j, list) else j)
    st, j = api("POST", "/api/candidates/4/email", {"subject": "", "body": ""}, token="recruiter")
    check("COM-09", "Candidate communication", "Subject and message required", st == 400, st)
    st, j = api("POST", "/api/candidates/4/email", {"subject": "x", "body": "y"}, token="mgmt")
    check("COM-10", "Candidate communication", "Management cannot send emails", st == 403, st)


@section("Notifications")
def t_notifications():
    st, j = api("GET", "/api/notifications", token="hr")
    check("NOT-01", "Notifications", "Notification list with unread count", st == 200 and "unread" in j and j["unread"] > 0, (st, j.get("unread") if isinstance(j, dict) else j))
    first = j["items"][0]["id"]
    st, _ = api("POST", "/api/notifications/read", {"ids": [first]}, token="hr")
    st2, j2 = api("GET", "/api/notifications", token="hr")
    check("NOT-02", "Notifications", "Mark one notification as read", j2["unread"] == j["unread"] - 1, (j["unread"], j2["unread"]))
    api("POST", "/api/notifications/read", {"all": True}, token="hr")
    st, j = api("GET", "/api/notifications", token="hr")
    check("NOT-03", "Notifications", "Mark all as read", j["unread"] == 0, j["unread"])
    notif_mails = [m for m in outbox() if m["category"] == "notification"]
    check("NOT-04", "Notifications", "Notification email copies placed in the outbox", len(notif_mails) > 0, len(notif_mails))
    st, j = api("GET", "/api/notifications", token="admin")
    titles = " | ".join(n["title"] for n in j["items"])
    check("NOT-05", "Notifications", "Daily checks raise contract-ending reminders", "Contract ending" in titles or "Contract ending" in " ".join(n["title"] for n in api("GET", "/api/notifications", token="hr")[1]["items"]), titles[:300])


@section("Admin settings, outbox and SMTP")
def t_settings():
    st, j = api("GET", "/api/settings", token="admin")
    check("SET-01", "Admin settings", "Read settings (all sections)", st == 200 and {"company", "smtp", "privacy", "leave_policy", "invoice", "offer_letter", "ats"} <= set(j), list(j) if isinstance(j, dict) else j)
    st, j = api("PATCH", "/api/settings", {"company": {"name": "Thinkwik Staffing QA", "utc_offset": "+05:30"}}, token="admin")
    check("SET-02", "Admin settings", "Update company details", st == 200 and j["company"]["name"] == "Thinkwik Staffing QA", (st, j.get("company") if isinstance(j, dict) else j))
    st, j = api("PATCH", "/api/settings", {"company": {"utc_offset": "IST"}}, token="admin")
    check("SET-03", "Admin settings", "Invalid time zone offset rejected", st == 400, (st, j))
    st, j = api("PATCH", "/api/settings", {"bogus": {}}, token="admin")
    check("SET-04", "Admin settings", "Unknown settings section rejected", st == 400, (st, j))
    st, j = api("POST", "/api/settings/test-email", {"to": "x@y.io"}, token="admin")
    check("SET-05", "Email delivery", "Test email without SMTP gives a clear message", st == 400, (st, j))
    st, j = api("GET", "/api/outbox", token="admin")
    check("SET-06", "Email outbox", "Outbox lists logged emails while SMTP is off", st == 200 and not j["smtp_enabled"] and j["counts"].get("logged", 0) > 0, (j.get("counts"), j.get("smtp_enabled")))
    st, j = api("GET", "/api/outbox?status=logged&q=sophie", token="admin")
    check("SET-07", "Email outbox", "Outbox filters by status and search", st == 200 and all("sophie" in (m["to_email"] + m["subject"]).lower() and m["status"] == "logged" for m in j["emails"]) and j["emails"], len(j.get("emails", [])))
    st, j = api("POST", f"/api/outbox/{j['emails'][0]['id']}/retry", {}, token="admin")
    check("SET-08", "Email outbox", "Retry without SMTP asks to switch it on", st == 400, (st, j))
    # SMTP delivery through a local sink
    sink = SmtpSink(2525)
    st, j = api("PATCH", "/api/settings", {"smtp": {"enabled": True, "host": "127.0.0.1", "port": 2525, "security": "none", "username": "", "password": "pw123",
                                                    "from_email": "noreply@thinkwik.test", "from_name": "Vendora QA"}}, token="admin")
    check("SET-09", "Email delivery", "SMTP password is never returned", st == 200 and j["smtp"]["password"] == "" and j["smtp"]["password_set"] is True, j.get("smtp") if isinstance(j, dict) else j)
    st, j = api("POST", "/api/settings/test-email", {"to": "qa@thinkwik.test"}, token="admin")
    time.sleep(0.5)
    check("SET-10", "Email delivery", "SMTP test email delivered", st == 200 and any(b"Vendora AI test email" in m["data"] for m in sink.messages), (st, j, len(sink.messages)))
    st, j = api("POST", "/api/candidates/4/email", {"subject": "Via SMTP", "body": "Delivered through the sink"}, token="recruiter")
    eid = j.get("id")
    ok = False
    for _ in range(30):
        time.sleep(0.5)
        e = [m for m in outbox("Via SMTP") if m["id"] == eid]
        if e and e[0]["status"] == "sent":
            ok = True
            break
    check("SET-11", "Email delivery", "Queued email is delivered by the background worker", ok and any(b"Via SMTP" in m["data"] for m in sink.messages), e[:1] if 'e' in dir() else "")
    # attachment (calendar invite) via SMTP
    st, j = api("POST", f"/api/interviews/{STATE['iid']}/send-invite", {}, token="recruiter")
    time.sleep(3)
    check("SET-12", "Email delivery", "Calendar invite attachments delivered via SMTP", any(b"text/calendar" in m["data"] for m in sink.messages), len(sink.messages))
    st, j = api("PATCH", "/api/settings", {"smtp": {"enabled": False}}, token="admin")
    st, j = api("PATCH", "/api/settings", {"invoice": {"tax_pct": 18, "bank_details": "HDFC 0001"}, "privacy": {"retention_months": 24}}, token="admin")
    check("SET-13", "Admin settings", "Update invoice and privacy settings", st == 200 and j["invoice"]["bank_details"] == "HDFC 0001", "")
    st, j = api("PATCH", "/api/settings", {"privacy": {"retention_months": 0}}, token="admin")
    check("SET-14", "Admin settings", "Retention months validated (1 to 120)", st == 400, st)
    st, j = api("PATCH", "/api/settings", {"offer_letter": {"template": "Dear {{candidate_name}},\n\nWelcome to {{company_name}} as {{job_title}}.\n\nRegards,"}}, token="admin")
    o = api("GET", "/api/offers/3/letter", token="admin")[1]  # Noah's declined offer keeps its snapshot
    check("SET-15", "Offer letters", "Edited offer template saved; sent letters keep their original text", st == 200 and "We are pleased" in o.get("html", ""), "")
    api("PATCH", "/api/settings", {"offer_letter": {"template": __import__("importlib").import_module("ops").DEFAULT_SETTINGS["offer_letter"]["template"]}} if False else {}, token="admin")


@section("Audit trail")
def t_audit():
    st, j = api("GET", "/api/audit", token="admin")
    check("AUD-01", "Audit trail", "Audit list with total and users", st == 200 and j["total"] > 20 and j["users"], (st, j.get("total") if isinstance(j, dict) else j))
    st, j = api("GET", "/api/audit?action=login_failed", token="admin")
    check("AUD-02", "Audit trail", "Failed sign-ins recorded", st == 200 and j["total"] >= 5, j.get("total"))
    st, j = api("GET", f"/api/audit?entity=vendors&entity_id={STATE['vid']}", token="admin")
    ch = [e for e in j["entries"] if e["changes"] and "rating" in e["changes"]]
    check("AUD-03", "Audit trail", "Field-level change history (old and new value)", any(e["changes"]["rating"] == ["4.2", "4.9"] for e in ch), [e["changes"] for e in j["entries"]][:3])
    st, j = api("GET", "/api/audit?action=download_cv", token="admin")
    check("AUD-04", "Audit trail", "CV downloads recorded", st == 200 and j["total"] >= 1, j.get("total"))
    st, j = api("GET", "/api/audit?q=thinkwik", token="admin")
    check("AUD-05", "Audit trail", "Settings changes audited and searchable", st == 200 and j["total"] >= 1, j.get("total"))
    st, j = api("GET", f"/api/audit?from={TODAY.isoformat()}&to={TODAY.isoformat()}&user_id=1", token="mgmt")
    check("AUD-06", "Audit trail", "Management reads audit with date and user filters", st == 200 and all(e["user_id"] == 1 for e in j["entries"]), j.get("total"))
    st, j = api("GET", "/api/audit", token="hr")
    check("AUD-07", "Audit trail", "HR cannot read the audit trail", st == 403, st)
    st, j = api("GET", "/api/audit?action=login", token="admin")
    ips = {e["ip"] for e in j["entries"]}
    check("AUD-08", "Audit trail", "IP address recorded", ips and None not in ips, ips)
    st, j = api("GET", "/api/audit?limit=5&offset=5", token="admin")
    check("AUD-09", "Audit trail", "Paging", st == 200 and len(j["entries"]) == 5, len(j.get("entries", [])))


@section("Data privacy")
def t_privacy():
    st, j = api("GET", "/api/privacy/overview", token="hr")
    check("PRV-01", "Data privacy", "Privacy overview (consent register, retention, open requests)", st == 200 and "consent" in j and j["open_requests"] >= 1, j)
    st, j = api("GET", "/api/privacy/requests", token="hr")
    rq = [r for r in j if r["email"] == "neel@x.io"]
    check("PRV-02", "Data privacy", "Careers data request listed and linked to candidate", rq and rq[0]["candidate_id"] == STATE["careers_cid"], rq)
    st, j = api("GET", f"/api/privacy/candidates/{STATE['careers_cid']}/export", token="hr")
    check("PRV-03", "Data privacy", "JSON export of a candidate's data", st == 200 and j["candidate"]["email"] == "neel@x.io" and "stage_history" in j and "cv_file" not in j["candidate"], list(j) if isinstance(j, dict) else j)
    st, j = api("PATCH", f"/api/privacy/requests/{rq[0]['id']}", {"status": "completed", "resolution_note": "Export emailed"}, token="hr")
    m = [x for x in outbox("neel@x.io") if "privacy request" in x["subject"].lower()]
    check("PRV-04", "Data privacy", "Completing a request notifies the requester", st == 200 and j["status"] == "completed" and len(m) >= 2, (st, len(m)))
    st, j = api("POST", "/api/privacy/requests", {"request_type": "erasure", "candidate_id": STATE["careers_cid"], "details": "Phone request"}, token="hr")
    check("PRV-05", "Data privacy", "Staff log a request for a candidate", st == 201 and j["email"] == "neel@x.io" and j["due_date"], (st, j))
    preq = j["id"]
    st, j = api("POST", f"/api/privacy/candidates/{STATE['careers_cid']}/anonymise", {}, token="hr")
    check("PRV-06", "Data privacy", "Anonymisation requires a reason", st == 400, st)
    st, j = api("POST", f"/api/privacy/candidates/{STATE['careers_cid']}/anonymise", {"reason": "Erasure request", "request_id": preq}, token="hr")
    c = api("GET", f"/api/candidates/{STATE['careers_cid']}", token="admin")[1]
    check("PRV-07", "Data privacy", "Anonymise: personal data removed, CV deleted, request closed",
          st == 200 and c["name"].startswith("Anonymised") and not c.get("email") and not c.get("cv_filename") and api("GET", f"/api/candidates/{STATE['careers_cid']}/cv", token="admin")[0] == 404, {k: c.get(k) for k in ("name", "email", "cv_filename")})
    rqs = api("GET", "/api/privacy/requests", token="hr")[1]
    check("PRV-08", "Data privacy", "Linked request marked completed", [r for r in rqs if r["id"] == preq][0]["status"] == "completed", "")
    st, j = api("POST", f"/api/privacy/candidates/{STATE['careers_cid']}/anonymise", {"reason": "again"}, token="hr")
    check("PRV-09", "Data privacy", "Cannot anonymise twice", st == 400, st)
    st, j = api("POST", "/api/privacy/candidates/5/anonymise", {"reason": "test"}, token="hr")
    check("PRV-10", "Data privacy", "Current employees cannot be anonymised as candidates", st == 400, (st, j))
    # retention: back-date a candidate via sqlite (test-only) and run
    import sqlite3
    db = sqlite3.connect(os.environ.get("VENDORA_DB", os.path.join(VENDORA_HOME, "server", "vendora.db")))
    db.execute("UPDATE candidates SET updated_at='2022-01-01 00:00:00', created_at='2022-01-01 00:00:00' WHERE id=8")
    db.commit()
    db.close()
    st, j = api("GET", "/api/privacy/overview", token="hr")
    due = [c["id"] for c in j["retention_due"]]
    check("PRV-11", "Data privacy", "Records past the retention period are listed", 8 in due, due)
    st, j = api("POST", "/api/privacy/retention/run", {"ids": [8]}, token="hr")
    check("PRV-12", "Data privacy", "Run retention anonymises the selected records", st == 200 and j["anonymised"] == 1, (st, j))
    st, j = api("GET", "/api/talent", token="recruiter")
    check("PRV-13", "Talent pool", "Anonymised candidates are excluded from the talent pool", all(c["id"] not in (8, STATE["careers_cid"]) for c in j["candidates"]), "")
    st, j = api("POST", f"/api/candidates/{STATE['careers_cid']}/email", {"subject": "x", "body": "y"}, token="recruiter")
    check("PRV-14", "Data privacy", "Cannot email an anonymised candidate", st == 400, (st, j))


@section("Holidays and leave")
def t_leave():
    st, j = api("GET", f"/api/holidays?year={TODAY.year}", token="emp")
    check("LEV-01", "Holiday calendar", "Holidays pre-filled (national dates)", st == 200 and len(j) >= 4, len(j) if isinstance(j, list) else j)
    st, j = api("POST", "/api/holidays", {"holiday_date": f"{TODAY.year}-12-24", "name": "Christmas Eve"}, token="hr")
    hid = j.get("id")
    check("LEV-02", "Holiday calendar", "HR adds a holiday", st == 200 and hid, (st, j))
    st, j = api("POST", "/api/holidays", {"holiday_date": f"{TODAY.year}-12-24", "name": "Dup"}, token="hr")
    check("LEV-03", "Holiday calendar", "Duplicate date rejected", st == 409, st)
    st, j = api("PATCH", f"/api/holidays/{hid}", {"optional": True}, token="hr")
    check("LEV-04", "Holiday calendar", "Mark holiday optional", st == 200 and j["optional"] == 1, j)
    st, j = api("POST", "/api/holidays", {"holiday_date": "x", "name": "Bad"}, token="hr")
    check("LEV-05", "Holiday calendar", "Invalid date rejected", st == 400, st)
    st, j = api("POST", "/api/holidays", {"holiday_date": f"{TODAY.year}-12-30", "name": "Test"}, token="recruiter")
    check("LEV-06", "Holiday calendar", "Recruiter cannot edit holidays", st == 403, st)
    # leave: Neha (recruiter) applies own leave Thu 24 Dec -> Mon 28 Dec (25 holiday, 24 optional now -> counts)
    st, j = api("POST", "/api/leaves", {"leave_type": "earned", "start_date": f"{TODAY.year}-12-24", "end_date": f"{TODAY.year}-12-28", "reason": "Year end"}, token="recruiter")
    check("LEV-07", "Leave", "Leave days exclude weekends and holidays (optional holidays count)", st == 201 and j.get("days") == 2, (st, j))
    lid = j.get("id")
    st, j = api("POST", "/api/leaves", {"leave_type": "earned", "start_date": f"{TODAY.year}-12-28", "end_date": f"{TODAY.year}-12-28"}, token="recruiter")
    check("LEV-08", "Leave", "Overlapping leave rejected", st == 400, (st, j))
    sat = nxt_weekday(TODAY + dt.timedelta(days=1), 5)
    st, j = api("POST", "/api/leaves", {"leave_type": "casual", "start_date": sat.isoformat(), "end_date": (sat + dt.timedelta(days=1)).isoformat()}, token="recruiter")
    check("LEV-09", "Leave", "Weekend-only leave rejected", st == 400, (st, j))
    st, j = api("POST", "/api/leaves", {"leave_type": "casual", "start_date": "2026-13-01"}, token="recruiter")
    check("LEV-10", "Leave", "Invalid date rejected", st == 400, st)
    st, j = api("POST", "/api/leaves", {"leave_type": "sick", "start_date": f"{TODAY.year + 1}-01-05", "end_date": f"{TODAY.year + 1}-02-27"}, token="recruiter")
    check("LEV-11", "Leave", "Leave beyond the balance rejected", st == 400 and "balance" in str(j), (st, j))
    st, j = api("POST", "/api/leaves", {"leave_type": "casual", "employee_id": 3, "start_date": f"{TODAY.year}-12-01"}, token="recruiter")
    check("LEV-12", "Leave", "Cannot apply for someone else without HR rights", st == 403, st)
    st, j = api("GET", "/api/leaves", token="recruiter")
    check("LEV-13", "Leave", "Employee sees own leave and balance", st == 200 and all(l["employee_id"] == 2 for l in j["leaves"]) and j["my_balance"]["earned"]["allocated"] == 15, (st, j.get("my_balance") if isinstance(j, dict) else j))
    st, j = api("GET", "/api/leaves", token="hr")
    check("LEV-14", "Leave", "HR sees everyone's leave", st == 200 and len({l["employee_id"] for l in j["leaves"]}) >= 2, "")
    st, j = api("POST", f"/api/leaves/{lid}/approve", {"note": "Enjoy"}, token="recruiter")
    check("LEV-15", "Leave", "Recruiter cannot approve leave", st == 403, st)
    st, j = api("POST", f"/api/leaves/{lid}/approve", {"note": "Enjoy"}, token="hr")
    check("LEV-16", "Leave", "HR approves leave", st == 200 and j.get("status") == "approved", (st, j))
    nt = api("GET", "/api/notifications", token="recruiter")[1]
    check("LEV-17", "Notifications", "Employee notified of leave decision", any("leave request was approved" in n["title"] for n in nt["items"]), [n["title"] for n in nt["items"]][:4])
    st, j = api("POST", "/api/leaves", {"leave_type": "casual", "start_date": f"{TODAY.year}-12-01", "half_day": True}, token="hr")
    hr_lid = j.get("id")
    check("LEV-18", "Leave", "Half-day leave counts 0.5 days", st == 201 and j.get("days") == 0.5, (st, j))
    st, j = api("POST", f"/api/leaves/{hr_lid}/approve", {}, token="hr")
    check("LEV-19", "Leave", "HR cannot approve own leave", st == 403, st)
    st, j = api("POST", f"/api/leaves/{hr_lid}/cancel", {}, token="hr")
    check("LEV-20", "Leave", "Cancel own leave", st == 200 and j.get("status") == "cancelled", (st, j))
    st, j = api("POST", "/api/leaves", {"leave_type": "unpaid", "employee_id": 4, "start_date": f"{TODAY.year}-12-02", "auto_approve": True}, token="hr")
    check("LEV-21", "Leave", "HR records leave for someone else (approved directly)", st == 201 and j.get("status") == "approved", (st, j))
    st, j = api("POST", "/api/leaves", {"leave_type": "casual", "start_date": f"{TODAY.year}-12-03"}, token="vendor")
    check("LEV-22", "Leave", "Vendor user (no employee record) cannot apply", st in (400, 403), (st, j))
    # policy: pro-rata for joiner Rahul (employee login), adjustments
    st, j = api("GET", "/api/leaves", token="emp")
    b = j["my_balance"]
    check("LEV-23", "Leave policy", "Pro-rata allocation for a joiner this year", b["casual"]["prorated"] and b["casual"]["allocated"] < 8, b["casual"])
    st, j = api("POST", "/api/employees/6/leave-adjustments", {"leave_type": "casual", "days": 2, "reason": "Opening balance"}, token="hr")
    b2 = api("GET", "/api/leaves", token="emp")[1]["my_balance"]
    check("LEV-24", "Leave policy", "Leave adjustment adds to the balance", st == 200 and b2["casual"]["allocated"] == b["casual"]["allocated"] + 2, (b["casual"]["allocated"], b2["casual"]["allocated"]))
    adj = j[0]["id"] if isinstance(j, list) and j else None
    st, j = api("POST", "/api/employees/6/leave-adjustments", {"leave_type": "unpaid", "days": 2, "reason": "x"}, token="hr")
    check("LEV-25", "Leave policy", "Adjustments not allowed for unpaid leave", st == 400, st)
    st, j = api("POST", "/api/employees/6/leave-adjustments", {"leave_type": "casual", "days": 2}, token="hr")
    check("LEV-26", "Leave policy", "Adjustment requires a reason", st == 400, st)
    st, j = api("DELETE", f"/api/leave-adjustments/{adj}", token="hr")
    check("LEV-27", "Leave policy", "Delete adjustment", st == 200, st)
    st, j = api("PATCH", "/api/settings", {"leave_policy": {"types": {"casual": {"allocation": 12, "carry_forward": 0}}}}, token="admin")
    bal = api("GET", "/api/leaves", token="recruiter")[1]["my_balance"]
    check("LEV-28", "Leave policy", "Changing the policy allocation updates balances", st == 200 and bal["casual"]["allocated"] == 12, bal["casual"])
    api("PATCH", "/api/settings", {"leave_policy": {"types": {"casual": {"allocation": 8, "carry_forward": 0}}}}, token="admin")
    st, j = api("PATCH", "/api/settings", {"leave_policy": {"types": {"bogus": {"allocation": 1}}}}, token="admin")
    check("LEV-29", "Leave policy", "Unknown leave type rejected", st == 400, st)
    st, j = api("GET", f"/api/employees/2", token="hr")
    lb = j.get("leave_balance", {}).get("earned", {})
    check("LEV-30", "Leave policy", "Employee detail shows leave balance from policy", lb.get("used") == 2, lb)


@section("Employees, onboarding, documents, invites")
def t_employees():
    st, j = api("GET", "/api/employees", token="hr")
    check("EMP-01", "Employees", "Employee directory", st == 200 and len(j) >= 8, len(j) if isinstance(j, list) else j)
    st, j = api("GET", "/api/employees?status=onboarding", token="hr")
    check("EMP-02", "Employees", "Filter by status", st == 200 and all(e["status"] == "onboarding" for e in j), "")
    st, j = api("GET", "/api/employees?type=Consultant&q=rahul", token="hr")
    check("EMP-03", "Employees", "Filter by type and search", st == 200 and len(j) == 1 and j[0]["current_client"] == "CloudFirst", j)
    st, j = api("POST", "/api/employees", {"name": "Test Joiner", "email": "joiner@test.io", "designation": "Developer", "employment_type": "Full-time",
                                            "join_date": TODAY.isoformat(), "compensation": "INR 12 LPA"}, token="hr")
    eid = j.get("id")
    STATE["joiner"] = eid
    check("EMP-04", "Employees", "Add employee (onboarding checklist created)", st == 201 and j["status"] == "onboarding" and j["employee_code"], (st, j))
    st, j = api("GET", f"/api/employees/{eid}", token="hr")
    tasks = j.get("onboarding", [])
    check("EMP-05", "Onboarding", "Full-time checklist has 9 tasks, 4 owned by the employee", len(tasks) == 9 and sum(1 for t in tasks if t["owner"] == "employee") == 4, [(t["title"], t["owner"]) for t in tasks])
    st, j = api("PATCH", f"/api/employees/{eid}", {"designation": "Senior Developer", "join_date": "bad"}, token="hr")
    check("EMP-06", "Employees", "Invalid join date rejected", st == 400, st)
    st, j = api("PATCH", f"/api/employees/{eid}", {"designation": "Senior Developer", "department": "Engineering"}, token="hr")
    check("EMP-07", "Employees", "Edit employee", st == 200 and j["designation"] == "Senior Developer", j)
    st, j = api("GET", "/api/onboarding", token="hr")
    check("EMP-08", "Onboarding", "Onboarding tracker lists joiners with progress", st == 200 and any(r["id"] == eid and r["tasks_total"] == 9 for r in j), "")
    st, j = api("POST", f"/api/employees/{eid}/onboarding", {"title": "Security training", "category": "Compliance", "due_date": TODAY.isoformat()}, token="hr")
    check("EMP-09", "Onboarding", "Add custom onboarding task", st == 200, st)
    # invite employee
    st, j = api("POST", f"/api/employees/{eid}/invite", {}, token="hr")
    temp = j.get("temp_password") if isinstance(j, dict) else None
    check("EMP-10", "Self-service", "Invite employee to the portal (temporary password emailed)", st == 201 and temp and any("portal login" in m["subject"] for m in outbox("joiner@test.io")), (st, j))
    st, j = api("POST", f"/api/employees/{eid}/invite", {}, token="hr")
    check("EMP-11", "Self-service", "Second invite rejected (already has a login)", st == 400, st)
    st, j = api("POST", "/api/auth/login", {"email": "joiner@test.io", "password": temp})
    jt = j.get("token")
    check("EMP-12", "Account security", "Temporary password must be changed at first sign-in", st == 200 and j["user"]["must_change_password"], j.get("user"))
    st, j = api("GET", "/api/my/dashboard", token=jt)
    check("EMP-13", "Account security", "Other pages blocked until the password is changed", st == 403, (st, j))
    st, j = api("PATCH", "/api/me", {"password": "Joiner-Pass-1"}, token=jt)
    st2, j2 = api("GET", "/api/my/dashboard", token=jt)
    check("EMP-14", "Account security", "After changing the password the portal opens", st == 200 and st2 == 200, (st, st2, j2 if st2 != 200 else ""))
    TOKENS["joiner"] = jt
    # self-service tasks + documents
    prof = api("GET", "/api/my/profile", token=jt)[1]
    emp_tasks = [t for t in prof["onboarding"] if t["owner"] == "employee"]
    st, j = api("POST", f"/api/my/tasks/{emp_tasks[0]['id']}/done", {}, token=jt)
    check("EMP-15", "Self-service", "Document-required task cannot be ticked without upload", st == 400, (st, j))
    pdf = base64.b64encode(b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF").decode()
    st, j = api("POST", "/api/my/documents", {"task_id": emp_tasks[0]["id"], "filename": "offer_signed.pdf", "content": pdf}, token=jt)
    did = j.get("id")
    check("EMP-16", "Self-service", "Employee uploads a document for a task (task completed)", st == 201 and j["status"] == "pending", (st, j))
    prof = api("GET", "/api/my/profile", token=jt)[1]
    t0 = [t for t in prof["onboarding"] if t["id"] == emp_tasks[0]["id"]][0]
    check("EMP-17", "Self-service", "Upload marks the onboarding task done", t0["done"] == 1 and t0["document_id"] == did, t0)
    st, j = api("POST", "/api/my/documents", {"filename": "virus.exe", "content": pdf}, token=jt)
    check("EMP-18", "Documents", "Unsupported document type rejected", st == 400, st)
    nt = api("GET", "/api/notifications", token="hr")[1]
    check("EMP-19", "Notifications", "HR notified of document upload", any("Document uploaded by Test Joiner" in n["title"] for n in nt["items"]), "")
    st, j = api("PATCH", f"/api/documents/{did}", {"status": "rejected"}, token="hr")
    check("EMP-20", "Documents", "Rejecting a document needs a reason", st == 400, st)
    st, j = api("PATCH", f"/api/documents/{did}", {"status": "rejected", "review_note": "Unsigned copy"}, token="hr")
    prof = api("GET", "/api/my/profile", token=jt)[1]
    t0 = [t for t in prof["onboarding"] if t["id"] == emp_tasks[0]["id"]][0]
    check("EMP-21", "Documents", "Rejected document re-opens the onboarding task", st == 200 and t0["done"] == 0, t0)
    st, b, hd = api("GET", f"/api/documents/{did}/file", token=jt, raw=True)
    check("EMP-22", "Documents", "Employee downloads own document", st == 200 and b.startswith(b"%PDF"), st)
    st, b, hd = api("GET", f"/api/documents/{did}/file", token="emp", raw=True)
    check("EMP-23", "Documents", "Another employee cannot download it (404)", st == 404, st)
    st, j = api("POST", f"/api/employees/{eid}/documents", {"filename": "pan.png", "content": base64.b64encode(b"\x89PNG....").decode(), "doc_type": "PAN card",
                                                             "expiry_date": (TODAY + dt.timedelta(days=10)).isoformat()}, token="hr")
    hd_id = j.get("id")
    check("EMP-24", "Documents", "HR uploads a document (auto-verified, with expiry)", st == 201 and j["status"] == "verified", (st, j))
    st, j = api("GET", f"/api/employees/{eid}/documents", token="hr")
    check("EMP-25", "Documents", "List employee documents", st == 200 and len(j) == 2, len(j) if isinstance(j, list) else j)
    st, j = api("PATCH", f"/api/documents/{did}", {"status": "verified"}, token="hr")
    check("EMP-26", "Documents", "Verify a document", st == 200 and j["status"] == "verified" and j["verified_by_name"] == "Kavita Desai", j)
    st, j = api("DELETE", f"/api/documents/{hd_id}", token="hr")
    check("EMP-27", "Documents", "Delete a document", st == 200, st)
    # complete all onboarding tasks via HR -> active
    det = api("GET", f"/api/employees/{eid}", token="hr")[1]
    last = None
    for t in det["onboarding"]:
        if not t["done"]:
            last = api("PATCH", f"/api/onboarding/{t['id']}", {"done": True}, token="hr")
    emp = api("GET", f"/api/employees/{eid}", token="hr")[1]
    check("EMP-28", "Onboarding", "Employee becomes Active when every task is done", emp["status"] == "active" and last and last[1].get("onboarding_completed"), (emp["status"], last))
    st, j = api("PATCH", f"/api/onboarding/{det['onboarding'][0]['id']}", {"due_date": TODAY.isoformat(), "title": "Renamed"}, token="hr")
    check("EMP-29", "Onboarding", "Edit onboarding task title and due date", st == 200, st)
    st, j = api("DELETE", f"/api/onboarding/{det['onboarding'][-1]['id']}", token="hr")
    check("EMP-30", "Onboarding", "Delete onboarding task", st == 200, st)
    # self-service profile edit
    st, j = api("PATCH", "/api/my/profile", {"phone": "+91 90000 00000", "address": "Ahmedabad", "emergency_contact": "Mom 999", "designation": "CEO"}, token=jt)
    check("EMP-31", "Self-service", "Employee edits phone/address/emergency contact only", st == 200 and j["phone"] == "+91 90000 00000" and j["designation"] == "Senior Developer", (st, j.get("designation") if isinstance(j, dict) else j))
    st, j = api("GET", "/api/my/profile", token="emp")
    check("EMP-32", "Self-service", "Consultant profile shows placements", st == 200 and j["placements"] and j["placements"][0]["client"] == "CloudFirst", (st, j.get("placements") if isinstance(j, dict) else j))
    st, j = api("GET", "/api/my/dashboard", token="emp")
    check("EMP-33", "Self-service", "Employee dashboard (balance, timesheet, tasks, holidays)", st == 200 and {"leave_balance", "timesheets", "tasks", "upcoming_holidays"} <= set(j), list(j) if isinstance(j, dict) else j)
    st, j = api("GET", "/api/my/dashboard", token="mgmt")
    check("EMP-34", "Self-service", "Staff with a linked employee record can use self-service", st == 200, (st, j))
    st, j = api("GET", "/api/employees", token="emp")
    check("EMP-35", "Role based access", "Employee cannot list employees", st == 403, st)
    st, j = api("POST", "/api/employees", {"name": ""}, token="hr")
    check("EMP-36", "Employees", "Employee name required", st == 400, st)


@section("Placements and timesheets")
def t_timesheets():
    st, j = api("GET", "/api/placements", token="hr")
    check("PLC-01", "Placements", "Placements list with summary (active, ending soon, margin)", st == 200 and j["summary"]["active"] >= 3 and j["summary"]["ending_soon"] >= 1, (st, j.get("summary") if isinstance(j, dict) else j))
    p2 = [p for p in j["placements"] if p["id"] == 2][0]
    check("PLC-02", "Placements", "Margin and margin % calculated", p2["margin"] == 18 and p2["margin_pct"] == 23.1 and p2["ending_soon"], p2)
    st, j = api("POST", "/api/placements", {"employee_id": STATE["joiner"], "client": "Acme Retail", "role": "Developer", "start_date": (TODAY - dt.timedelta(days=30)).isoformat(),
                                             "end_date": (TODAY + dt.timedelta(days=200)).isoformat(), "bill_rate": 50, "pay_rate": 35, "rate_unit": "hour", "currency": "USD"}, token="hr")
    plid = j.get("id")
    STATE["plid"] = plid
    check("PLC-03", "Placements", "Create placement", st == 201 and j["margin"] == 15, (st, j))
    st, j = api("POST", "/api/placements", {"client": "X"}, token="hr")
    check("PLC-04", "Placements", "Employee and client required", st == 400, st)
    st, j = api("POST", "/api/placements", {"employee_id": STATE["joiner"], "client": "X", "start_date": "2026-05-01", "end_date": "2026-04-01"}, token="hr")
    check("PLC-05", "Placements", "End date before start rejected", st == 400, st)
    st, j = api("PATCH", f"/api/placements/{plid}", {"bill_rate": 55}, token="hr")
    check("PLC-06", "Placements", "Edit placement rate", st == 200 and j["margin"] == 20, j)
    st, j = api("GET", "/api/placements", token="mgmt")
    leak = [p for p in j["placements"] if "pay_rate" in p]
    check("PLC-07", "Data privacy", "Management sees placements (pay rate visibility)", st == 200, (st, len(leak)))
    # timesheets for last week
    mon = TODAY - dt.timedelta(days=TODAY.weekday())
    last = (mon - dt.timedelta(days=7)).isoformat()
    STATE["ts_week"] = last
    st, j = api("GET", f"/api/timesheets?week={last}", token="hr")
    rows = {r["placement"]["id"]: r for r in j["rows"]}
    check("PLC-08", "Timesheets", "Weekly grid lists active placements with billable amount", st == 200 and 1 in rows and rows[1]["billable_amount"] == 4800, {k: (v["timesheet"]["status"], v["billable_amount"]) for k, v in rows.items()})
    st, j = api("POST", "/api/timesheets", {"placement_id": plid, "week_start": last, "hours": [8, 8, 8, 8, 8, 0, 0], "note": "Week 1"}, token="hr")
    tid = j.get("id")
    check("PLC-09", "Timesheets", "Save timesheet as draft", st == 200 and j["status"] == "draft", (st, j))
    st, j = api("POST", "/api/timesheets", {"placement_id": plid, "week_start": last, "hours": [8, 8, 8, 8, 25, 0, 0]}, token="hr")
    check("PLC-10", "Timesheets", "More than 24 hours a day rejected", st == 400, st)
    st, j = api("POST", f"/api/timesheets/{tid}/submit", {}, token="hr")
    check("PLC-11", "Timesheets", "Submit timesheet", st == 200, st)
    st, j = api("POST", "/api/timesheets", {"placement_id": plid, "week_start": last, "hours": [1, 1, 1, 1, 1, 0, 0]}, token="hr")
    check("PLC-12", "Timesheets", "Submitted timesheet cannot be edited", st == 400, st)
    st, j = api("POST", f"/api/timesheets/{tid}/reject", {"note": "Fix Friday"}, token="hr")
    check("PLC-13", "Timesheets", "Reject submitted timesheet", st == 200, st)
    st, j = api("POST", "/api/timesheets", {"placement_id": plid, "week_start": last, "hours": [8, 8, 8, 8, 6, 0, 0], "submit": True}, token="hr")
    check("PLC-14", "Timesheets", "Correct and resubmit rejected timesheet", st == 200 and j["status"] == "submitted", (st, j))
    st, j = api("POST", f"/api/timesheets/{tid}/approve", {}, token="hr")
    check("PLC-15", "Timesheets", "Approve timesheet", st == 200, st)
    # employee self-service timesheet (Rahul, placement 1): current week draft -> submit
    st, j = api("GET", "/api/my/timesheets", token="emp")
    check("PLC-16", "Self-service", "Employee sees own timesheet week with holidays", st == 200 and len(j["rows"]) == 1 and "holidays" in j, (st, j if st != 200 else len(j["rows"])))
    st, j = api("POST", "/api/my/timesheets", {"placement_id": 2, "week_start": mon.isoformat(), "hours": [8] * 5 + [0, 0]}, token="emp")
    check("PLC-17", "Self-service", "Employee cannot fill another consultant's timesheet", st == 404, st)
    st, j = api("POST", "/api/my/timesheets", {"placement_id": 1, "week_start": mon.isoformat(), "hours": [0] * 7, "submit": True}, token="emp")
    check("PLC-18", "Self-service", "Empty timesheet cannot be submitted", st == 400, st)
    st, j = api("POST", "/api/my/timesheets", {"placement_id": 1, "week_start": mon.isoformat(), "hours": [8, 8, 8, 8, 8, 0, 0], "submit": True}, token="emp")
    check("PLC-19", "Self-service", "Employee submits own timesheet", st == 200 and j["status"] == "submitted", (st, j))
    nt = api("GET", "/api/notifications", token="hr")[1]
    check("PLC-20", "Notifications", "Approvers notified of timesheet submission", any("Timesheet submitted" in n["title"] for n in nt["items"]), "")
    st, j = api("POST", f"/api/timesheets/{j.get('id')}/approve", {}, token="hr")
    ne = api("GET", "/api/notifications", token="emp")[1]
    check("PLC-21", "Notifications", "Employee notified when timesheet approved", any("approved" in n["title"] and "Timesheet" in n["title"] for n in ne["items"]), [n["title"] for n in ne["items"]][:3])
    st, j = api("POST", "/api/timesheets/1/approve", {}, token="recruiter")
    check("PLC-22", "Timesheets", "Recruiter cannot approve timesheets", st == 403, st)


@section("Clients and invoicing")
def t_invoices():
    last = STATE["ts_week"]
    ps, pe = (dt.date.fromisoformat(last) - dt.timedelta(days=7)).isoformat(), (dt.date.fromisoformat(last) + dt.timedelta(days=6)).isoformat()
    st, j = api("GET", "/api/clients", token="hr")
    names = [c["name"] for c in j] if isinstance(j, list) else []
    check("INV-01", "Invoicing", "Clients list includes placement clients with unbilled hours", st == 200 and "CloudFirst" in names and "Acme Retail" in names, names)
    st, j = api("POST", "/api/clients", {"name": "Acme Retail", "billing_address": "Mumbai", "email": "ap@acme.test", "tax_id": "27ABCDE1234F1Z5", "payment_terms_days": 15}, token="hr")
    cid = j.get("id")
    check("INV-02", "Invoicing", "Save client billing details", st == 200 and j["payment_terms_days"] == 15, (st, j))
    st, j = api("PATCH", f"/api/clients/{cid}", {"billing_address": "Mumbai, MH"}, token="hr")
    check("INV-03", "Invoicing", "Edit client", st == 200 and j["billing_address"] == "Mumbai, MH", j)
    st, j = api("POST", "/api/invoices/preview", {"client": "Acme Retail", "period_start": ps, "period_end": pe}, token="hr")
    check("INV-04", "Invoicing", "Invoice preview from approved timesheets with tax", st == 200 and len(j["lines"]) == 1 and j["subtotal"] == 38 * 55 and j["tax_amount"] == round(38 * 55 * 0.18, 2), (st, j if st != 200 else (j["subtotal"], j["tax_amount"])))
    st, j = api("POST", "/api/invoices", {"client": "Acme Retail", "period_start": ps, "period_end": pe, "notes": "Thanks"}, token="hr")
    iid = j.get("id")
    check("INV-05", "Invoicing", "Create draft invoice with number", st == 201 and re.match(r"INV-\d{4}-\d{4}", j.get("number", "")) and j["status"] == "draft" and j["bill_to"] == "Mumbai, MH", (st, j))
    st, j = api("POST", "/api/invoices", {"client": "Acme Retail", "period_start": ps, "period_end": pe}, token="hr")
    check("INV-06", "Invoicing", "Each timesheet billed only once", st == 400, (st, j))
    st, j = api("POST", f"/api/timesheets/{api('GET', '/api/invoices/' + str(iid), token='hr')[1]['lines'][0]['timesheet_id']}/reject", {}, token="hr")
    check("INV-07", "Invoicing", "Invoiced timesheet is locked", st == 400, (st, j))
    st, j = api("PATCH", f"/api/invoices/{iid}", {"tax_pct": 0, "due_date": (TODAY + dt.timedelta(days=5)).isoformat()}, token="hr")
    check("INV-08", "Invoicing", "Edit draft invoice tax and due date", st == 200 and j["total"] == j["subtotal"], (st, j.get("total") if isinstance(j, dict) else j))
    st, j = api("POST", f"/api/invoices/{iid}/email", {}, token="hr")
    check("INV-09", "Invoicing", "Draft cannot be emailed", st == 400, st)
    st, j = api("POST", f"/api/invoices/{iid}/issue", {}, token="hr")
    check("INV-10", "Invoicing", "Issue invoice (keeps chosen due date)", st == 200 and j["status"] == "issued" and j["issue_date"] == TODAY.isoformat(), (st, j))
    st, j = api("PATCH", f"/api/invoices/{iid}", {"notes": "x"}, token="hr")
    check("INV-11", "Invoicing", "Issued invoice cannot be edited", st == 400, st)
    st, j = api("POST", f"/api/invoices/{iid}/email", {}, token="hr")
    m = [x for x in outbox("ap@acme.test") if x["category"] == "invoice"]
    check("INV-12", "Invoicing", "Email issued invoice to the client", st == 200 and m, (st, len(m)))
    st, j = api("GET", f"/api/invoices/{iid}/html", token="mgmt")
    check("INV-13", "Invoicing", "Printable invoice HTML (Management read access)", st == 200 and "INVOICE" in j["html"] and "Acme Retail" in j["html"], st)
    st, j = api("POST", f"/api/invoices/{iid}/paid", {"note": "NEFT ref 123"}, token="hr")
    check("INV-14", "Invoicing", "Mark invoice paid", st == 200 and j["status"] == "paid", (st, j))
    st, j = api("POST", f"/api/invoices/{iid}/cancel", {}, token="hr")
    check("INV-15", "Invoicing", "Paid invoice cannot be cancelled", st == 400, st)
    # CloudFirst seeded approved timesheet -> invoice -> cancel -> re-invoice
    st, j = api("POST", "/api/invoices", {"client": "CloudFirst", "period_start": ps, "period_end": pe}, token="hr")
    i2 = j.get("id")
    check("INV-16", "Invoicing", "Invoice for seeded consultant timesheet", st == 201 and j["subtotal"] == 4800, (st, j))
    st, j = api("POST", f"/api/invoices/{i2}/cancel", {"note": "Wrong period"}, token="hr")
    st2, j2 = api("POST", "/api/invoices/preview", {"client": "CloudFirst", "period_start": ps, "period_end": pe}, token="hr")
    check("INV-17", "Invoicing", "Cancelling releases timesheets for re-billing", st == 200 and len(j2["lines"]) == 1, (st, j2))
    st, j = api("POST", "/api/invoices", {"client": "CloudFirst", "period_start": ps, "period_end": pe}, token="hr")
    i3 = j.get("id")
    st, j = api("DELETE", f"/api/invoices/{i3}", token="hr")
    check("INV-18", "Invoicing", "Delete a draft invoice", st == 200, st)
    st, j = api("GET", "/api/invoices", token="hr")
    check("INV-19", "Invoicing", "Invoice list with summary", st == 200 and "summary" in j and len(j["invoices"]) >= 2, j.get("summary") if isinstance(j, dict) else j)
    st, j = api("POST", "/api/invoices/preview", {"client": "", "period_start": ps, "period_end": pe}, token="hr")
    check("INV-20", "Invoicing", "Client and valid period required", st == 400, st)
    st, j = api("DELETE", f"/api/placements/{STATE['plid']}", token="hr")
    check("INV-21", "Invoicing", "Placement with invoiced timesheets cannot be deleted", st == 400, (st, j))
    st, j = api("POST", "/api/invoices/preview", {"client": "Acme Retail", "period_start": ps, "period_end": pe}, token="recruiter")
    check("INV-22", "Invoicing", "Recruiter cannot access invoicing", st == 403, st)


@section("Offboarding")
def t_offboarding():
    eid = STATE["joiner"]
    lwd = (TODAY + dt.timedelta(days=20)).isoformat()
    st, j = api("POST", f"/api/employees/{eid}/offboarding", {"reason": "resignation", "last_working_day": lwd, "notes": "Moving city"}, token="hr")
    oid = j.get("id")
    check("OFB-01", "Offboarding", "Start offboarding (checklist, employee on notice)", st == 201 and len(j["tasks"]) == 7, (st, j))
    emp = api("GET", f"/api/employees/{eid}", token="hr")[1]
    check("OFB-02", "Offboarding", "Employee status set to On notice with exit date", emp["status"] == "on_notice" and emp["exit_date"] == lwd, (emp["status"], emp["exit_date"]))
    st, j = api("POST", f"/api/employees/{eid}/offboarding", {"last_working_day": lwd}, token="hr")
    check("OFB-03", "Offboarding", "Only one offboarding at a time", st == 400, st)
    st, j = api("GET", "/api/offboarding", token="hr")
    check("OFB-04", "Offboarding", "Offboarding list with progress", st == 200 and any(o["id"] == oid for o in j), "")
    st, j = api("PATCH", f"/api/offboarding/{oid}", {"exit_interview": "Positive", "rehire_eligible": True}, token="hr")
    check("OFB-05", "Offboarding", "Record exit interview and rehire eligibility", st == 200 and j["rehire_eligible"] == 1, j)
    st, j = api("POST", f"/api/offboarding/{oid}/tasks", {"title": "Return access card", "owner": "employee"}, token="hr")
    check("OFB-06", "Offboarding", "Add offboarding task", st == 200 and len(j["tasks"]) == 8, st)
    jt = TOKENS["joiner"]
    st, j = api("GET", "/api/my/profile", token=jt)
    my_tasks = [t for t in (j.get("offboarding") or {}).get("tasks", []) if t["owner"] == "employee"]
    check("OFB-07", "Self-service", "Employee sees own offboarding tasks", st == 200 and len(my_tasks) == 3, len(my_tasks))
    st, j = api("POST", f"/api/my/offboarding-tasks/{my_tasks[0]['id']}/done", {}, token=jt)
    check("OFB-08", "Self-service", "Employee completes own offboarding task", st == 200, (st, j))
    st, j = api("POST", f"/api/offboarding/{oid}/complete", {}, token="hr")
    check("OFB-09", "Offboarding", "Completing with open tasks needs confirmation", st == 400, st)
    det = api("GET", f"/api/offboarding/{oid}", token="hr")[1]
    res = None
    for t in det["tasks"]:
        if not t["done"]:
            res = api("PATCH", f"/api/offboarding-tasks/{t['id']}", {"done": True}, token="hr")
    emp = api("GET", f"/api/employees/{eid}", token="hr")[1]
    check("OFB-10", "Offboarding", "Last task done: employee Exited, placements ended", res and res[1].get("offboarding_completed") and emp["status"] == "exited" and all(p["status"] == "ended" for p in emp["placements"]), (res, emp["status"], [p["status"] for p in emp["placements"]]))
    st, j = api("GET", "/api/me", token=jt)
    st2, j2 = api("POST", "/api/auth/login", {"email": "joiner@test.io", "password": "Joiner-Pass-1"})
    check("OFB-11", "Offboarding", "Login switched off after exit", st == 401 and st2 == 403, (st, st2))
    # cancel path on Ankit (7)
    st, j = api("POST", "/api/employees/7/offboarding", {"reason": "contract_end", "last_working_day": (TODAY + dt.timedelta(days=18)).isoformat()}, token="hr")
    o2 = j.get("id")
    check("OFB-12", "Offboarding", "Consultant offboarding includes client tasks", st == 201 and len(j["tasks"]) == 9, (st, len(j.get("tasks", [])) if isinstance(j, dict) else j))
    st, j = api("POST", f"/api/offboarding/{o2}/cancel", {}, token="hr")
    emp = api("GET", "/api/employees/7", token="hr")[1]
    check("OFB-13", "Offboarding", "Cancel offboarding restores Active status", st == 200 and emp["status"] == "active", (st, emp["status"]))
    st, j = api("POST", "/api/employees/7/offboarding", {"reason": "contract_end", "last_working_day": (TODAY + dt.timedelta(days=18)).isoformat()}, token="hr")
    o3 = j.get("id")
    st, j = api("POST", f"/api/offboarding/{o3}/complete", {"force": True}, token="hr")
    emp = api("GET", "/api/employees/7", token="hr")[1]
    check("OFB-14", "Offboarding", "Force-complete offboarding", st == 200 and j["status"] == "completed" and emp["status"] == "exited", (st, emp["status"]))
    st, j = api("DELETE", f"/api/offboarding-tasks/{det['tasks'][0]['id']}", token="hr")
    check("OFB-15", "Offboarding", "Delete offboarding task", st == 200, st)


@section("Dashboards, analytics, search, activity")
def t_misc():
    st, j = api("GET", "/api/stats", token="admin")
    check("DSH-01", "Dashboard", "KPI stats", st == 200 and j["total_vendors"] == 11 and "top_vendors" in j and "upcoming_interviews" in j, (st, {k: j.get(k) for k in ("total_vendors", "total_candidates")} if isinstance(j, dict) else j))
    st, j = api("GET", "/api/my-dashboard", token="hr")
    check("DSH-02", "Dashboard", "HR summary (headcount, leave, timesheets, contracts ending)", st == 200 and "hr" in j and "offers" in j and "pipeline" in j, list(j) if isinstance(j, dict) else j)
    st, j = api("GET", "/api/analytics", token="mgmt")
    keys = {"vendors_by_status", "top_stacks", "candidate_pipeline", "score_distribution", "requirements_by_status", "interviews_by_type"}
    check("DSH-03", "Analytics", "Analytics data for charts", st == 200 and keys <= set(j), list(j) if isinstance(j, dict) else j)
    st, j = api("GET", "/api/search?q=react", token="recruiter")
    check("DSH-04", "Global search", "Search across vendors, requirements, candidates and interviews", st == 200 and j["vendors"] and j["requirements"] and j["candidates"], {k: len(v) for k, v in j.items()} if isinstance(j, dict) else j)
    st, j = api("GET", "/api/search?q=react", token="emp")
    check("DSH-05", "Global search", "Employee search returns nothing", st == 200 and not any(j.values()), j)
    st, j = api("GET", "/api/activity?limit=5", token="recruiter")
    check("DSH-06", "Dashboard", "Activity feed", st == 200 and len(j) == 5, len(j) if isinstance(j, list) else j)
    st, j = api("GET", "/api/activity?limit=50", token="hm")
    check("DSH-07", "Hiring manager", "Activity feed scoped for hiring manager", st == 200, st)
    st, j = api("GET", "/api/meta", token="recruiter")
    check("DSH-08", "Platform", "Meta: stages, offer types, leave types, internal users", st == 200 and len(j["stages"]) == 7 and all(u["role"] != "vendor" for u in j["users"]), "")
    st, j = api("GET", "/api/stats", token="emp")
    check("DSH-09", "Dashboard", "Employee gets no company-wide numbers", st == 200 and j["total_candidates"] == 0, j)


@section("Deletes and cascades")
def t_deletes():
    # candidate delete cascade
    cid = STATE["cv"]["Tom_Becker.docx"]["id"]
    api("POST", "/api/interviews", {"candidate_id": cid, "interview_date": (TODAY + dt.timedelta(days=9)).isoformat()}, token="recruiter")
    api("POST", f"/api/candidates/{cid}/notes", {"body": "temp"}, token="recruiter")
    st, j = api("DELETE", f"/api/candidates/{cid}", token="recruiter")
    ivs = [i for i in api("GET", "/api/interviews", token="admin")[1] if i["candidate_id"] == cid]
    check("DEL-01", "Candidates", "Deleting a candidate removes interviews, notes and CV file", st == 200 and not ivs and api("GET", f"/api/candidates/{cid}", token="admin")[0] == 404, (st, len(ivs)))
    # requirement delete unlinks
    st, j = api("DELETE", f"/api/requirements/{STATE['rid']}", token="recruiter")
    cs = api("GET", "/api/candidates", token="admin")[1]
    check("DEL-02", "Requirements", "Deleting a requirement unlinks its candidates", st == 200 and all(c["requirement_id"] != STATE["rid"] for c in cs), st)
    st, j = api("DELETE", f"/api/vendors/{STATE['vid']}", token="admin")
    check("DEL-03", "Vendors", "Delete vendor unlinks records", st == 200 and api("GET", f"/api/vendors/{STATE['vid']}", token="admin")[0] == 404, st)
    st, j = api("DELETE", "/api/vendors/9999", token="admin")
    check("DEL-04", "Vendors", "Delete unknown vendor returns 404", st == 404, st)
    st, j = api("DELETE", "/api/placements/9999", token="hr")
    check("DEL-05", "Placements", "Delete unknown placement returns 404", st == 404, (st, j))
    st, j = api("DELETE", "/api/employees/5", token="hr")
    check("DEL-06", "Employees", "Delete employee", st == 200, (st, j))
    st, j = api("DELETE", "/api/holidays/99999", token="hr")
    check("DEL-07", "Holiday calendar", "Delete unknown holiday returns 404", st == 404, (st, j))


@section("Validation and business-rule edge cases")
def t_edge():
    d = nxt_weekday(TODAY + dt.timedelta(days=10), 2).isoformat()
    st, j = api("POST", "/api/interviews", {"candidate_id": 6, "interview_date": "2026-02-30"}, token="recruiter")
    check("EDG-01", "Interviews", "Impossible interview date (30 Feb) rejected", st == 400, (st, j))
    st, j = api("POST", "/api/interviews", {"candidate_id": 6, "interview_date": "next tuesday"}, token="recruiter")
    check("EDG-02", "Interviews", "Free-text interview date rejected", st == 400, (st, j))
    st, j = api("POST", "/api/interviews", {"candidate_id": 6, "interview_date": d, "interview_time": "25:99"}, token="recruiter")
    check("EDG-03", "Interviews", "Impossible interview time rejected", st == 400, (st, j))
    st, j = api("POST", "/api/interviews", {"candidate_id": 6, "interview_date": d, "interview_time": "14:30", "send_invites": False}, token="recruiter")
    ok = st == 201
    st2, b, _ = api("GET", f"/api/interviews/{j.get('id')}/ics", token="recruiter", raw=True) if ok else (0, b"", {})
    check("EDG-04", "Interviews", "24-hour time accepted and calendar file builds", ok and st2 == 200 and b"DTSTART:" in b, (st, st2))
    st, j = api("PATCH", f"/api/interviews/{j.get('id')}", {"interview_date": "2026-13-01"}, token="recruiter") if ok else (0, None)
    check("EDG-05", "Interviews", "Rescheduling to an impossible date rejected", st == 400, (st, j))
    st, j = api("POST", "/api/offers", {"candidate_id": 6, "compensation": 10, "joining_date": "2026-02-30"}, token="recruiter")
    check("EDG-06", "Offers", "Impossible joining date rejected", st == 400, (st, j))
    st, j = api("POST", "/api/holidays", {"holiday_date": "2026-02-30", "name": "Bad"}, token="hr")
    check("EDG-07", "Holiday calendar", "Impossible holiday date rejected", st == 400, (st, j))
    st, j = api("POST", "/api/employees/6/offboarding", {"last_working_day": "2026-02-30"}, token="hr")
    check("EDG-08", "Offboarding", "Impossible last working day rejected (no server error)", st == 400, (st, j))
    st, j = api("POST", "/api/placements", {"employee_id": 6, "client": "X", "start_date": "2026-02-30"}, token="hr")
    check("EDG-09", "Placements", "Impossible placement date rejected", st == 400, (st, j))
    st, j = api("POST", "/api/requirements", {"title": "T", "client": "C", "deadline": "31/12/2026"}, token="recruiter")
    check("EDG-10", "Requirements", "Deadline must be a real date", st == 400, (st, j))
    st, j = api("POST", "/api/employees/6/onboarding", {"title": "X", "due_date": "soon"}, token="hr")
    check("EDG-11", "Onboarding", "Onboarding task due date validated", st == 400, (st, j))
    st, j = api("PATCH", "/api/candidates/6", {"status": "placed"}, token="recruiter")
    check("EDG-12", "Hiring pipeline", "Recruiter cannot mark a candidate placed (same rule as Hired)", st == 403, (st, j))
    st, j = api("PATCH", "/api/bulk", {"entity": "candidates", "ids": [6], "updates": {"status": "placed"}}, token="recruiter")
    check("EDG-13", "Hiring pipeline", "Recruiter cannot bulk-mark candidates placed", st == 403, (st, j))
    st, j = api("POST", "/api/candidates", {"name": "Direct Placed", "status": "placed"}, token="recruiter")
    check("EDG-14", "Hiring pipeline", "Recruiter cannot create a candidate as placed", st == 403, (st, j))
    st, j = api("PATCH", "/api/candidates/6", {"status": "review"}, token="recruiter")
    check("EDG-15", "Candidates", "Recruiter still changes other statuses", st == 200, (st, j))
    st, j = api("GET", "/api/notifications?limit=abc", token="admin")
    st2, j2 = api("GET", "/api/audit?limit=abc", token="admin")
    check("EDG-16", "Platform", "Bad paging values give a 400, not a server error", st == 400 and st2 == 400, (st, st2))
    st, j = api("DELETE", "/api/leave-adjustments/99999", token="hr")
    check("EDG-17", "Leave policy", "Deleting an unknown adjustment returns 404", st == 404, st)
    api("POST", "/api/users", {"name": "Lock Two", "email": "lock2@test.io", "role": "recruiter", "password": "Secret-Pass-1"}, token="admin")
    for _ in range(5):
        api("POST", "/api/auth/login", {"email": "lock2@test.io", "password": "bad"})
    uid = [u for u in api("GET", "/api/users", token="admin")[1] if u["email"] == "lock2@test.io"][0]["id"]
    api("POST", f"/api/users/{uid}/reset-password", {"password": "Fresh-Pass-1"}, token="admin")
    st, j = api("POST", "/api/auth/login", {"email": "lock2@test.io", "password": "Fresh-Pass-1"})
    check("EDG-18", "Account security", "Admin password reset lifts the sign-in lockout", st == 200, (st, j))


@section("Careers rate limit")
def t_ratelimit():
    cv = base64.b64encode(b"Rate Tester\nrate@x.io\nSenior React developer with 6 years of experience.\nSKILLS\nReact, TypeScript, AWS\nEXPERIENCE\nReact Developer, Foo (2019 - Present)\nEDUCATION\nB.Tech 2019").decode()
    codes = []
    for i in range(12):
        st, j = api("POST", "/api/public/apply", {"job_id": 1, "name": f"Rate {i}", "email": f"rate{i}@x.io", "filename": "r.txt", "content": cv, "consent": True})
        codes.append(st)
    check("CAR-17", "Careers page", "Applications rate limited per connection (429 after 10 an hour)", 429 in codes, codes)


if __name__ == "__main__":
    order = [t_auth, t_users, t_password, t_rbac, t_scope, t_vendors, t_requirements, t_candidates, t_cv, t_pipeline, t_interviews,
             t_scorecards, t_offers, t_careers, t_requisitions, t_talent, t_comms, t_notifications, t_settings, t_audit, t_privacy,
             t_leave, t_employees, t_timesheets, t_invoices, t_offboarding, t_misc, t_edge, t_deletes, t_ratelimit]
    only = sys.argv[1:]
    for fn in order:
        if only and fn.__name__ not in only:
            continue
        fn()
    save(os.environ.get("OUT", os.path.join(os.path.dirname(os.path.abspath(__file__)), "results_api.json")))
