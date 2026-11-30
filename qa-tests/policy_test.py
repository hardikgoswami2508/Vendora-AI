#!/usr/bin/env python3
"""
Phase 1 security regression checks (account policy, passwords, sign-in throttling, response headers, CORS,
careers consent versions, manual candidate scores, Singapore field encryption, CSV escaping, HSTS).

Starts its own API servers on separate, temporary databases, so it does not disturb the other suites:

    python3 qa-tests/policy_test.py
"""
import base64
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SERVER = os.path.join(ROOT, "server", "index.py")
DEMO_EMAILS = ["admin@vendora.ai", "recruiter@vendora.ai", "hr@vendora.ai", "manager@vendora.ai",
               "vendor@nexustech.io", "leadership@vendora.ai", "consultant@vendora.ai"]
FIELD_KEY = "policy-test-field-key-0123456789-abcdefgh"
RESULTS = []


def check(fid, feature, cond, detail=""):
    RESULTS.append({"id": fid, "feature": feature, "pass": bool(cond), "detail": str(detail)[:300]})
    print(f"  {'PASS' if cond else 'FAIL'} {fid} {feature}" + ("" if cond else f" :: {str(detail)[:300]}"), flush=True)


class Server:
    def __init__(self, port, env, workdir=None):
        self.dir = workdir or tempfile.mkdtemp(prefix="vendora-policy-")
        self.base = f"http://127.0.0.1:{port}"
        self.db = os.path.join(self.dir, "vendora.db")
        env_all = {"PATH": os.environ.get("PATH", ""), "VENDORA_DB": self.db,
                   "VENDORA_UPLOADS": os.path.join(self.dir, "uploads"), "VENDORA_API_PORT": str(port),
                   "VENDORA_NO_BROWSER": "1"}
        env_all.update(env)
        self.log_path = os.path.join(self.dir, "server.log")
        self.proc = subprocess.Popen([sys.executable, "-I", SERVER], env=env_all,
                                     stdout=open(self.log_path, "w", encoding="utf-8"), stderr=subprocess.STDOUT)
        for _ in range(120):
            time.sleep(0.5)
            try:
                urllib.request.urlopen(self.base + "/api/health", timeout=1)
                return
            except Exception:
                pass
        raise RuntimeError("server did not start; see " + self.log_path)

    def log(self):
        return open(self.log_path, encoding="utf-8", errors="replace").read()

    def stop(self):
        self.proc.terminate()
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        time.sleep(0.5)

    def call(self, method, path, body=None, token=None, headers=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method)
        if data is not None:
            req.add_header("Content-Type", "application/json")
        if token:
            req.add_header("Authorization", "Bearer " + token)
        for k, v in (headers or {}).items():
            req.add_header(k, v)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                raw, status, hdrs = r.read(), r.status, r.headers
        except urllib.error.HTTPError as e:
            raw, status, hdrs = e.read(), e.code, e.headers
        try:
            payload = json.loads(raw) if raw else {}
        except ValueError:
            payload = {}
        return status, payload, hdrs

    def login(self, email, password):
        st, j, _ = self.call("POST", "/api/auth/login", {"email": email, "password": password})
        return st, j

    def sql(self, query, args=()):
        conn = sqlite3.connect(self.db)
        try:
            return conn.execute(query, args).fetchall()
        finally:
            conn.close()


def section_hosted_default():
    print("A. Hosted defaults: no demo accounts, no administrator configured", flush=True)
    s = Server(8791, {})
    try:
        st, j, _ = s.call("GET", "/api/health")
        check("POL-01", "Demo sign-in panel hidden on hosted defaults", st == 200 and j.get("demo_logins") is False, j)
        st, j = s.login("admin@vendora.ai", "admin123")
        check("POL-02", "Printed demo admin password no longer works without VENDORA_DEMO", st == 401, (st, j))
        st, j = s.login("recruiter@vendora.ai", "demo123")
        check("POL-03", "No demo accounts exist without VENDORA_DEMO", st == 401, (st, j))
        check("POL-04", "Start-up warns when no administrator exists", "no active administrator" in s.log(), "")
        out = s.sql("SELECT COUNT(*) FROM users")[0][0]
        check("POL-05", "Fresh hosted database has no user accounts", out == 0, out)
    finally:
        s.stop()


def section_hosted_admin():
    print("B. Hosted with a bootstrap administrator: policy, headers, CORS, scores", flush=True)
    s = Server(8792, {"VENDORA_ADMIN_EMAIL": "ops@example.com", "VENDORA_ADMIN_PASSWORD": "Correct-Horse-42",
                      "VENDORA_FIELD_KEY": FIELD_KEY})
    try:
        st, j = s.login("ops@example.com", "Correct-Horse-42")
        check("POL-06", "Bootstrap administrator signs in with the configured password", st == 200 and j.get("token"), (st, j))
        tok = j.get("token")
        demo_rows = s.sql("SELECT COUNT(*) FROM users WHERE LOWER(email) IN (%s)" % ",".join("?" * len(DEMO_EMAILS)),
                          [e.lower() for e in DEMO_EMAILS])[0][0]
        check("POL-07", "No demo accounts created on a hosted instance", demo_rows == 0, demo_rows)

        weak = [s.call("POST", "/api/users", {"name": "W", "email": f"w{i}@test.io", "role": "recruiter", "password": pw}, tok)[0]
                for i, pw in enumerate(["Short-1", "password123", "123456789012"])]
        check("POL-08", "Passwords under 10 characters or common ones are refused (400)", weak == [400, 400, 201], weak)
        st, j, _ = s.call("POST", "/api/users", {"name": "Ok", "email": "ok@test.io", "role": "recruiter", "password": "Ten-Chars-1"}, tok)
        check("POL-09", "A ten-character password is accepted", st == 201, (st, j))

        st, j, hdrs = s.call("GET", "/api/health")
        csp = hdrs.get("Content-Security-Policy", "")
        check("POL-10", "Content-Security-Policy restricts scripts, objects and framing",
              "default-src 'self'" in csp and "object-src 'none'" in csp and "frame-ancestors 'self'" in csp, csp[:120])
        check("POL-11", "Anti-sniffing, referrer and permissions headers present",
              hdrs.get("X-Content-Type-Options") == "nosniff" and hdrs.get("Referrer-Policy") and hdrs.get("Permissions-Policy"),
              (hdrs.get("X-Content-Type-Options"), hdrs.get("Referrer-Policy")))
        st, _, hdrs = s.call("GET", "/", headers={"Origin": "https://evil.example"})
        check("POL-12", "Unlisted origin gets no CORS grant", "Access-Control-Allow-Origin" not in hdrs, hdrs.get("Access-Control-Allow-Origin"))

        ids = []
        for n in range(3):
            st, j, _ = s.call("POST", "/api/candidates", {"name": f"Manual {n}", "role": "Developer"}, tok)
            ids.append(j.get("score", "missing"))
        check("POL-13", "Manual candidates are not given a random AI score", ids == [None, None, None], ids)
        st, j, _ = s.call("POST", "/api/candidates", {"name": "Typed Score", "score": "81"}, tok)
        check("POL-14", "A score typed by the team is kept", st == 201 and j.get("score") == 81, (st, j.get("score")))

        st, j, _ = s.call("POST", "/api/employees", {"name": "Field Test", "email": "field.test@test.io", "designation": "Engineer",
                                                    "employment_type": "Full-time", "join_date": "2026-01-05"}, tok)
        eid = j.get("id")
        if eid:
            st, j, _ = s.call("POST", f"/api/sg/employees/{eid}/profile", {"nric": "S1234567D", "work_pass_number": "G7654321"}, tok)
            stored = s.sql("SELECT nric_enc, work_pass_number_enc FROM sg_employee_profile WHERE employee_id=?", (eid,))
            check("POL-15", "NRIC and work pass number stored with AES-GCM (v2: prefix)",
                  stored and all(v.startswith("v2:") for v in stored[0] if v), stored)
            st, j, _ = s.call("GET", f"/api/sg/employees/{eid}/profile/reveal", None, tok)
            check("POL-16", "Revealed values match what was entered",
                  st == 200 and j.get("nric") == "S1234567D" and j.get("work_pass_number") == "G7654321", (st, j))
            check("POL-17", "Plain NRIC is not stored in the database",
                  "S1234567D" not in json.dumps(stored), "")
        else:
            check("POL-15", "Employee created for field encryption checks", False, (st, j))

        keyrow = s.sql("SELECT COUNT(*) FROM app_meta WHERE key='sg_field_key'")[0][0]
        check("POL-18", "No field key is stored in the database", keyrow == 0, keyrow)
    finally:
        s.stop()


def section_demo_flow():
    print("C. Demo mode: forced password change, careers consent versions, sign-in throttling", flush=True)
    s = Server(8793, {"VENDORA_DEMO": "1"})
    try:
        st, j = s.login("admin@vendora.ai", "admin123")
        check("POL-19", "Demo administrator signs in with the demo password", st == 200 and j.get("token"), (st, j))
        tok = j.get("token")
        st, j, _ = s.call("PATCH", "/api/settings", {"company": {"name": "Vendora Staffing Pvt. Ltd."}}, tok)
        check("POL-20", "First sign-in blocks everything except changing the password (403)", st == 403, (st, j))
        st, j, _ = s.call("PATCH", "/api/me", {"password": "Admin-Pass-2026"}, tok)
        check("POL-21", "Demo administrator sets a new password", st == 200, (st, j))
        st, j = s.login("admin@vendora.ai", "Admin-Pass-2026")
        tok = j.get("token")
        st, j, _ = s.call("PATCH", "/api/settings", {"company": {"name": "Vendora Staffing Pvt. Ltd."}}, tok)
        check("POL-22", "After the change the administrator works normally", st == 200, (st, j))

        st, j, _ = s.call("GET", "/api/public/jobs")
        job = j[0]["id"] if isinstance(j, list) and j else None
        content = base64.b64encode(b"Ann Test\nReact developer with five years of delivery experience.\n"
                                  b"Skills: React, TypeScript, Node.js, AWS. Led a team of four engineers.\n").decode()
        st, j, _ = s.call("POST", "/api/public/apply", {"job_id": job, "name": "Ann Test", "email": "ann.qa@test.io",
                                                        "phone": "+1 555 000 1111", "consent": True, "filename": "ann.txt",
                                                        "content": content})
        ref = j.get("reference", "")
        cid = int(ref.split("-")[1]) if ref.startswith("APP-") else None
        v1 = s.sql("SELECT consent_notice_version FROM candidates WHERE id=?", (cid,))[0][0] if cid else None
        check("POL-23", "Careers application records the notice version it was shown", v1 == "2026-11-27", (st, j, v1))

        st, j, _ = s.call("PATCH", "/api/settings", {"privacy": {"careers_consent_text": "QA changed wording for the consent statement.",
                                                              "notice_version": "hacker"}}, tok)
        v2 = j.get("privacy", {}).get("notice_version")
        check("POL-24", "Editing the consent wording bumps the version; a client-sent version is ignored",
              v2 and v2 != "2026-11-27" and v2 != "hacker", v2)
        st, j, _ = s.call("POST", "/api/public/apply", {"job_id": job, "name": "Ben Test", "email": "ben.qa@test.io",
                                                        "phone": "+1 555 000 2222", "consent": True, "filename": "ben.txt",
                                                        "content": content})
        ref2 = j.get("reference", "")
        cid2 = int(ref2.split("-")[1]) if ref2.startswith("APP-") else None
        v3 = s.sql("SELECT consent_notice_version FROM candidates WHERE id=?", (cid2,))[0][0] if cid2 else None
        check("POL-25", "Later applications record the new version", v3 == v2, (v3, v2))
        archived = s.sql("SELECT COUNT(*) FROM privacy_notice_versions WHERE version IN (?, ?)", ("2026-11-27", v2))[0][0]
        check("POL-26", "Both notice versions are kept on record", archived == 2, archived)

        st, j, _ = s.call("POST", "/api/users", {"name": "Lock QA", "email": "lock.qa@test.io", "role": "recruiter",
                                                 "password": "Lock-Pass-2026"}, tok)
        uid = j.get("id")
        codes = [s.login("lock.qa@test.io", "wrong-guess-%d" % i)[0] for i in range(5)]
        st, j = s.login("lock.qa@test.io", "Lock-Pass-2026")
        check("POL-27", "Five failed sign-ins start a short wait (even the correct password waits)",
              codes == [401] * 5 and st == 429 and "try again" in str(j.get("error", "")), (codes, st, j))
        st, j, _ = s.call("POST", f"/api/users/{uid}/unlock", None, tok)
        st2, j2 = s.login("lock.qa@test.io", "Lock-Pass-2026")
        check("POL-28", "Administrator unlock ends the wait at once", st == 200 and st2 == 200, (st, st2))

        for i in range(30):
            s.login(f"nobody{i}.qa@test.io", "x")
        st, j = s.login("nobody-last.qa@test.io", "x")
        check("POL-29", "Thirty failures from one address pause that address (429)", st == 429, (st, j))
    finally:
        s.stop()
    # Turn demo accounts off on the same database
    print("D. Demo mode switched off on an existing database", flush=True)
    conn = sqlite3.connect(s.db)  # clear the failed sign-ins of section C (its address was paused on purpose)
    conn.execute("DELETE FROM login_attempts")
    conn.commit()
    conn.close()
    s2 = Server(8794, {"VENDORA_DEMO": "0", "VENDORA_ADMIN_EMAIL": "ops2@example.com", "VENDORA_ADMIN_PASSWORD": "Correct-Horse-43"},
                workdir=s.dir)
    try:
        st, j = s2.login("recruiter@vendora.ai", "demo123")
        check("POL-30", "Demo account still on its demo password is deactivated when demo mode is off", st == 403, (st, j))
        st, j = s2.login("admin@vendora.ai", "Admin-Pass-2026")
        check("POL-31", "An administrator who chose a new password keeps access", st == 200, (st, j))
        st, j, _ = s2.call("GET", "/api/health")
        check("POL-32", "Health reports demo sign-in off", j.get("demo_logins") is False, j.get("demo_logins"))
    finally:
        s2.stop()


def section_static():
    print("E. Static checks: HSTS, CSV escaping", flush=True)
    caddy = open(os.path.join(ROOT, "deploy", "Caddyfile"), encoding="utf-8").read()
    check("POL-33", "Caddy sends Strict-Transport-Security", "Strict-Transport-Security" in caddy, "")
    node = shutil.which("node")
    if not node:
        check("POL-34", "CSV escaping checks skipped (node not installed)", True, "skipped")
        return
    script = os.path.join(ROOT, "qa-tests", "csv_escape_check.js")
    out = subprocess.run([node, script], capture_output=True, text=True, timeout=60)
    check("POL-34", "Spreadsheet formulas are neutralised in CSV exports", out.returncode == 0 and "mismatches 0" in out.stdout,
          out.stdout + out.stderr)


def main():
    t0 = time.time()
    section_hosted_default()
    section_hosted_admin()
    section_demo_flow()
    section_static()
    failed = [r for r in RESULTS if not r["pass"]]
    print(f"\nPolicy checks: {len(RESULTS) - len(failed)} passed, {len(failed)} failed ({time.time() - t0:.0f}s)")
    with open(os.path.join(os.path.dirname(__file__), "results_policy.json"), "w", encoding="utf-8") as f:
        json.dump(RESULTS, f, indent=1)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
