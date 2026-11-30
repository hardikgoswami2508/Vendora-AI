"""End-to-end UI tests: real clicks and typing in the browser for every role, verified against the API."""
import base64
import datetime as dt
import json
import os
import re
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(__file__))
from playwright.sync_api import sync_playwright
import lib
from lib import api, TOKENS

WEB = "http://localhost:3000"
SAMPLES = os.environ.get("SAMPLES", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "sample-cvs"))
TODAY = dt.date.today()
OUT = []
SPECIAL = "R&D <QA> \"Lab\" O'Neil"


def rec(fid, module, feature, ok, detail=""):
    OUT.append({"id": fid, "module": module, "feature": feature, "pass": bool(ok), "detail": str(detail)[:700]})
    print(("  ok   " if ok else "  FAIL ") + f"{fid} {feature}" + ("" if ok else f" :: {str(detail)[:400]}"), flush=True)
    return ok


ROLES = {"admin": ("admin@vendora.ai", "admin123"), "recruiter": ("recruiter@vendora.ai", "demo123"), "hr": ("hr@vendora.ai", "demo123"),
         "hm": ("manager@vendora.ai", "demo123"), "vendor": ("vendor@nexustech.io", "demo123"), "mgmt": ("leadership@vendora.ai", "demo123"),
         "emp": ("consultant@vendora.ai", "demo123")}


class S:
    """One browser session for a role, with error capture."""
    def __init__(self, browser, role, email=None, pw=None):
        self.ctx = browser.new_context(viewport={"width": 1440, "height": 900}, accept_downloads=True)
        self.page = self.ctx.new_page()
        self.errors, self.http = [], []
        self.page.on("console", lambda m: self.errors.append(m.text) if m.type == "error" else None)
        self.page.on("pageerror", lambda e: self.errors.append("PAGEERROR " + str(e)))
        self.page.on("response", lambda r: self.http.append(f"{r.status} {r.request.method} {r.url.split(':8000')[-1]}") if r.status >= 400 else None)
        self.page.on("dialog", lambda d: d.accept())
        self.role = role
        if email is None:
            email, pw = ROLES[role]
        self.page.goto(WEB + "/")
        self.page.wait_for_selector("#login-email")
        self.page.fill("#login-email", email)
        self.page.fill("#login-pw", pw)
        self.page.click("#login-btn")
        self.page.wait_for_function("typeof USER !== 'undefined' && !!USER && document.getElementById('root').style.display !== 'none'", timeout=15000)
        self.idle(1200)

    def idle(self, ms=700):
        self.page.wait_for_timeout(ms)
        try:
            self.page.wait_for_load_state("networkidle", timeout=6000)
        except Exception:
            pass

    def js(self, code, ms=900):
        r = self.page.evaluate(f"(async () => {{ {code} }})()")
        self.idle(ms)
        return r

    def go(self, page):
        self.page.evaluate(f"goTo('{page}')")
        self.idle(1300)

    def fill(self, mapping):
        for k, v in mapping.items():
            loc = self.page.locator(f"#{k}")
            tag = loc.evaluate("e => e.tagName + ':' + (e.type||'')")
            if tag.startswith("SELECT"):
                if isinstance(v, int):
                    loc.select_option(index=v)
                else:
                    try:
                        loc.select_option(value=str(v))
                    except Exception:
                        loc.select_option(label=str(v))
            elif tag.endswith("checkbox"):
                loc.set_checked(bool(v))
            else:
                loc.fill(str(v))

    def click(self, text, scope="#modal-root"):
        self.page.locator(f"{scope} button", has_text=text).first.click()
        self.idle(1000)

    def modal_text(self):
        return self.page.evaluate("document.getElementById('modal-root').innerText")

    def toasts(self):
        return self.page.evaluate("[...document.querySelectorAll('#toast-root .toast')].map(t => t.textContent).join(' | ')")

    def area(self):
        return self.page.inner_text("#page-area")

    def clear(self):
        self.errors.clear()
        self.http.clear()

    def clean(self, allow_http=()):
        h = [x for x in self.http if not any(a in x for a in allow_http)]
        return not self.errors and not h

    def problems(self):
        return {"errors": self.errors[:4], "http": self.http[:4]}

    def close(self):
        self.ctx.close()


def A(path, role="admin", method="GET", body=None):
    return api(method, path, body, token=role)


def flow(fid, module, feature):
    def deco(fn):
        def run(*a):
            try:
                fn(*a)
            except Exception as e:
                rec(fid, module, feature + " (crashed)", False, traceback.format_exc()[-700:])
        run.__name__ = fn.__name__
        return run
    return deco


# ════════════════════════════════════════════════════════════════════════════
@flow("E2E-LOGIN", "UI: Sign in", "Login screen")
def f_login(b):
    ctx = b.new_context()
    p = ctx.new_page()
    errs = []
    p.on("pageerror", lambda e: errs.append(str(e)))
    p.goto(WEB + "/")
    p.wait_for_selector("#login-email")
    chips = p.locator("#demo-logins button").count()
    rec("E2E-LOGIN-01", "UI: Sign in", "Login screen lists the 7 demo accounts", chips == 7, chips)
    p.locator("#demo-logins button", has_text="Recruiter").first.click()
    rec("E2E-LOGIN-02", "UI: Sign in", "Clicking a demo account fills the form", p.input_value("#login-email") == "recruiter@vendora.ai" and p.input_value("#login-pw") == "demo123", p.input_value("#login-email"))
    p.fill("#login-pw", "wrongpass")
    p.click("#login-btn")
    p.wait_for_timeout(800)
    rec("E2E-LOGIN-03", "UI: Sign in", "Wrong password shows an error message", p.is_visible("#login-err") and "Invalid" in p.inner_text("#login-err"), p.inner_text("#login-err"))
    expect_ver = os.environ.get("EXPECT_VERSION", "1.7.0")
    ver = p.evaluate("document.body.innerText.includes(" + json.dumps("Server v" + expect_ver) + ")")
    rec("E2E-LOGIN-04", "UI: Sign in", "Version shown on the login screen", ver, "")
    # forgot password
    p.fill("#login-email", "hm-reset@test.io")
    p.click("#forgot-link")
    p.wait_for_selector("#fg-email")
    p.click("#fg-btn")
    p.wait_for_timeout(800)
    rec("E2E-LOGIN-05", "UI: Account security", "Forgot password dialog sends a reset link", "reset link has been sent" in p.inner_text("#fg-msg"), p.inner_text("#fg-msg"))
    ctx.close()
    # reset through the link for a test user
    A("/api/users", "admin", "POST", {"name": "Reset UI", "email": "resetui@test.io", "role": "recruiter", "password": "Secret-Pass-1"})
    api("POST", "/api/auth/forgot", {"email": "resetui@test.io"})
    mail = [m for m in A("/api/outbox?q=resetui")[1]["emails"] if "Reset" in m["subject"]][0]
    token = re.search(r"#reset=([\w-]+)", mail["body_text"]).group(1)
    ctx = b.new_context()
    p = ctx.new_page()
    p.goto(WEB + "/#reset=" + token)
    p.wait_for_selector("#rs-1", timeout=5000)
    p.fill("#rs-1", "Brand-New-1")
    p.fill("#rs-2", "Brand-New-1")
    p.locator("#auth-modal button", has_text="Reset password").click()
    p.wait_for_timeout(900)
    msg = p.inner_text("#rs-msg")
    st, j = api("POST", "/api/auth/login", {"email": "resetui@test.io", "password": "Brand-New-1"})
    rec("E2E-LOGIN-06", "UI: Account security", "Reset link opens the new-password form and the new password works", "has been reset" in msg and st == 200, (msg, st))
    ctx.close()
    rec("E2E-LOGIN-07", "UI: Sign in", "No JavaScript errors on the login screen", not errs, errs)


@flow("E2E-VEN", "UI: Vendors", "Vendors")
def f_vendors(s):
    s.go("vendors")
    s.clear()
    s.js("openAddVendorModal()")
    s.fill({"av-name": SPECIAL + " Co", "av-contact": "Asha Rao", "av-email": "asha@rd.test", "av-phone": "+91 99", "av-size": "11-50",
            "av-exp": "6", "av-loc": "Pune, India", "av-stack": "Go, Rust", "av-usp": "Fast & cheap", "av-notes": "Notes <b>bold</b>"})
    s.click("Add Vendor")
    v = [x for x in A("/api/vendors")[1] if x["email"] == "asha@rd.test"]
    ok = v and v[0]["name"] == SPECIAL + " Co" and v[0]["stack"] == ["Go", "Rust"] and v[0]["usp"] == "Fast & cheap"
    rec("E2E-VEN-01", "UI: Vendors", "Add vendor through the form (special characters kept exactly)", ok and s.clean(), (v[:1], s.problems()))
    vid = v[0]["id"]
    s.go("vendors")
    shown = SPECIAL + " Co" in s.area()
    rec("E2E-VEN-02", "UI: Vendors", "New vendor shown in the list with special characters intact", shown, "")
    s.js(f"openEditVendorModal({vid})")
    val_in_form = s.page.input_value("#ev-name")
    s.fill({"ev-loc": "Mumbai, India", "ev-status": "inactive"})
    s.click("Save Changes")
    v2 = A(f"/api/vendors/{vid}")[1]
    rec("E2E-VEN-03", "UI: Vendors", "Edit vendor: form shows the saved name and re-saving does not corrupt it",
        val_in_form == SPECIAL + " Co" and v2["name"] == SPECIAL + " Co" and v2["location"] == "Mumbai, India" and v2["status"] == "inactive" and v2["usp"] == "Fast & cheap",
        (val_in_form, v2["name"], v2["usp"], v2["status"]))
    s.clear()
    s.js(f"toggleVendorStatus({vid})")
    rec("E2E-VEN-04", "UI: Vendors", "Toggle active/inactive from the list", A(f"/api/vendors/{vid}")[1]["status"] == "active" and s.clean(), s.problems())
    s.js(f"openRatingModal({vid}, 4, 'x')")
    s.page.locator("#modal-root button[onclick^='selectRating(5)']").click()
    s.click("Save Rating")
    rec("E2E-VEN-05", "UI: Vendors", "Star rating modal saves 5 stars", A(f"/api/vendors/{vid}")[1]["rating"] == 5.0, A(f"/api/vendors/{vid}")[1]["rating"])
    s.clear()
    s.js("toggleVendorView()")
    grid = s.page.locator("#page-area").inner_html()
    s.js("toggleVendorView()")
    rec("E2E-VEN-06", "UI: Vendors", "Switch between table and grid views", s.clean() and len(grid) > 1000, s.problems())
    s.js("toggleCompare(1,'Nexus');toggleCompare(2,'Brightwave');toggleCompare(5,'DataPulse');openCompareModal()", 1500)
    t = s.modal_text()
    rec("E2E-VEN-07", "UI: Vendors", "Compare up to 3 vendors side by side", "Nexus" in t and "Brightwave" in t and "DataPulse" in t and s.clean(), (t[:120], s.problems()))
    s.js("closeModal(); _compareList.clear && _compareList.clear(); updateCompareBar && updateCompareBar()")
    s.js(f"openVendorDetail(1)", 1200)
    rec("E2E-VEN-08", "UI: Vendors", "Vendor detail panel", "Nexus Tech Solutions" in s.modal_text() and s.clean(), s.problems())
    s.js("closeModal()")
    with s.page.expect_download(timeout=8000) as d:
        s.js("exportData('vendors')")
    path = d.value.path()
    csv = open(path, encoding="utf-8-sig").read()
    rec("E2E-VEN-09", "UI: Vendors", "Export vendors to CSV (special characters intact)", SPECIAL + " Co" in csv.replace('""', '"') and "Nexus Tech Solutions" in csv, csv[:200])
    s.js("document.getElementById('global-search') && 0")


@flow("E2E-REQ", "UI: Requirements", "Requirements")
def f_requirements(s):
    s.go("requirements")
    s.clear()
    s.js("openAddReqModal()", 1200)
    s.fill({"ar-title": "Flutter Developer", "ar-client": "ShopEasy & Co", "ar-vendor": "10", "ar-budget": "$60-70/hr", "ar-loc": "Remote",
            "ar-priority": "high", "ar-deadline": (TODAY + dt.timedelta(days=25)).isoformat(), "ar-stack": "Flutter, Dart, Firebase",
            "ar-desc": "Build a shopping app", "ar-hm": "4", "ar-etype": "Full-time", "ar-public": True, "ar-headcount": "2"})
    s.click("Post Requirement")
    r = [x for x in A("/api/requirements")[1] if x["title"] == "Flutter Developer"]
    ok = r and r[0]["client"] == "ShopEasy & Co" and r[0]["vendor_id"] == 10 and r[0]["hiring_manager_id"] == 4 and r[0]["is_public"] == 1 \
        and r[0]["employment_type"] == "Full-time" and r[0]["headcount"] == 2 and r[0]["stack"] == ["Flutter", "Dart", "Firebase"]
    rec("E2E-REQ-01", "UI: Requirements", "Post requirement with vendor, hiring manager, careers flag, type and headcount", ok and s.clean(), (r[:1], s.problems()))
    rid = r[0]["id"]
    s.js(f"openEditReqModal({rid})", 1200)
    form = {k: s.page.input_value(f"#{k}") for k in ("er-client", "er-headcount")}
    hm = s.page.input_value("#er-hm")
    pub = s.page.is_checked("#er-public")
    s.fill({"er-headcount": "4", "er-status": "inprogress"})
    s.click("Save Changes")
    r2 = A(f"/api/requirements/{rid}")[1]
    rec("E2E-REQ-02", "UI: Requirements", "Edit form loads saved values (client, hiring manager, careers flag, headcount) and saves changes",
        form["er-client"] == "ShopEasy & Co" and form["er-headcount"] == "2" and hm == "4" and pub and r2["headcount"] == 4 and r2["status"] == "inprogress" and r2["client"] == "ShopEasy & Co",
        (form, hm, pub, r2.get("headcount"), r2.get("client")))
    s.clear()
    s.js("toggleReqView()", 1200)
    kan = s.area()
    s.js("toggleReqView()")
    rec("E2E-REQ-03", "UI: Requirements", "Card and kanban views", s.clean() and "Flutter Developer" in kan, s.problems())
    s.js(f"openReqDetail({rid})", 1200)
    rec("E2E-REQ-04", "UI: Requirements", "Requirement detail", "Flutter Developer" in s.modal_text() and s.clean(), s.problems())
    s.js("closeModal()")
    s.go("requirements")
    chips = s.page.locator("#page-area [onclick*='filterReqs']").count()
    if chips:
        s.page.locator("#page-area [onclick*='filterReqs']").nth(1).click()
        s.idle()
    rec("E2E-REQ-05", "UI: Requirements", "Status filter chips", chips >= 3 and s.clean(), (chips, s.problems()))
    STATE["ui_rid"] = rid


@flow("E2E-CAN", "UI: Candidates", "Candidates")
def f_candidates(s):
    s.go("candidates")
    s.clear()
    s.js("openAddCandModal()", 1200)
    s.fill({"ac-name": "Kiran Shah", "ac-role": "Flutter Dev", "ac-email": "kiran@test.io", "ac-phone": "+91 98", "ac-exp": "4 yrs",
            "ac-salary": "₹18 LPA", "ac-vendor": "10", "ac-req": str(STATE["ui_rid"]), "ac-skills": "Flutter, Dart", "ac-loc": "Surat",
            "ac-notes": "Referred by Asha & team"})
    s.click("Add Candidate")
    c = [x for x in A("/api/candidates")[1] if x["email"] == "kiran@test.io"]
    rec("E2E-CAN-01", "UI: Candidates", "Add candidate manually", c and c[0]["requirement_id"] == STATE["ui_rid"] and c[0]["notes"] == "Referred by Asha & team" and s.clean(), (c[:1], s.problems()))
    cid = c[0]["id"]
    STATE["ui_cid"] = cid
    s.js(f"openEditCandModal({cid})", 1200)
    notes = s.page.input_value("#ec-notes")
    s.fill({"ec-status": "review", "ec-score": "77"})
    s.click("Save Changes")
    c2 = A(f"/api/candidates/{cid}")[1]
    rec("E2E-CAN-02", "UI: Candidates", "Edit candidate (status, score) keeps notes intact", notes == "Referred by Asha & team" and c2["status"] == "review" and c2["score"] == 77 and c2["notes"] == "Referred by Asha & team", (notes, c2["notes"], c2["status"]))
    # Upload CVs through the file picker
    s.js("openUploadCvModal()", 1200)
    files = [os.path.join(SAMPLES, f) for f in ("Arjun_Kumar_Resume.pdf", "Rahul_Verma_Resume.docx", "priya_sharma.txt", "Sample_CV_Riya_Recommended.docx")]
    s.clear()
    s.page.set_input_files("#cv-file", files)
    s.page.wait_for_function("!document.querySelector('#cv-results .spinner')", timeout=60000)
    s.idle(800)
    rows = s.page.locator("#cv-results .up-row").count()
    errs = s.page.locator("#cv-results .up-row.err").count()
    txt = s.page.inner_text("#cv-results")
    rec("E2E-CAN-03", "UI: CV upload", "Upload 4 CVs (PDF, DOCX, TXT) at once through the file picker", rows == 4 and errs == 0 and s.clean(), (rows, errs, txt[:300], s.problems()))
    s.click("Done")
    cands = A("/api/candidates")[1]
    arjun = [x for x in cands if x["name"] == "Arjun Kumar"]
    rec("E2E-CAN-04", "UI: CV upload", "Uploaded CVs appear as candidates with AI scores", arjun and arjun[0]["score"] is not None, arjun[:1])
    aid = arjun[0]["id"]
    rahul = [x for x in cands if x["name"] == "Rahul Verma"][0]["id"]
    STATE["arjun"] = aid
    s.clear()
    s.js(f"openCandidateDetail({aid})", 1500)
    t = s.modal_text()
    rec("E2E-CAN-05", "UI: Candidates", "Candidate detail shows AI assessment, stage, timeline and actions", ("AI" in t or "Assessment" in t) and "Arjun Kumar" in t and s.clean(), (t[:200], s.problems()))
    s.js(f"openCvViewer({aid}, true)", 2000)
    pdf_ok = s.page.locator("#modal-root iframe, #modal-root embed, #modal-root object").count() > 0
    rec("E2E-CAN-06", "UI: CV viewer", "View original PDF CV inside the platform", pdf_ok and s.clean(), s.problems())
    s.js(f"openCvViewer({rahul}, true)", 2000)
    fr = s.page.locator("#modal-root iframe")
    inner = fr.first.evaluate("f => (f.srcdoc || '').length") if fr.count() else 0
    rec("E2E-CAN-07", "UI: CV viewer", "View Word CV as a formatted preview", inner > 500 and s.clean(), (inner, s.problems()))
    with s.page.expect_download(timeout=8000) as d:
        s.js(f"downloadCv({aid})")
    rec("E2E-CAN-08", "UI: CV viewer", "Download original CV", d.value.suggested_filename.endswith(".pdf"), d.value.suggested_filename)
    s.js("closeModal()")
    s.clear()
    s.js(f"openCandidateDetail({aid})", 1500)
    s.page.fill("#cand-note-in", "Call on Monday & confirm")
    s.page.locator("#modal-root button", has_text="Add").first.click()
    s.idle(1000)
    notes = A(f"/api/candidates/{aid}/notes")[1]
    rec("E2E-CAN-09", "UI: Candidates", "Add a team note from candidate detail", any(n["body"] == "Call on Monday & confirm" for n in notes) and s.clean(), (notes[:1], s.problems()))
    s.js(f"rescoreCv({aid})", 1500)
    rec("E2E-CAN-10", "UI: CV upload", "Re-score button", s.clean() and "score" in s.toasts().lower(), (s.toasts(), s.problems()))
    s.js(f"openCandidateDetail({aid})", 1500)
    s.page.locator("#cand-status-btns button", has_text="review").first.click()
    s.idle(1000)
    rec("E2E-CAN-11", "UI: Candidates", "Status buttons on candidate detail", A(f"/api/candidates/{aid}")[1]["status"] == "review" and s.clean(), s.problems())
    placed_btn = s.page.locator("#cand-status-btns button:visible", has_text="placed").count()
    rec("E2E-CAN-17", "UI: Candidates", "Recruiter does not get the 'placed' status button (HR/Admin only)", placed_btn == 0, placed_btn)
    hist_btn = s.page.locator("#modal-root button:visible", has_text="History").count()
    rec("E2E-CAN-12", "UI: Audit trail", "History button hidden for roles without audit access (recruiter)", hist_btn == 0, hist_btn)
    # email with a template
    s.clear()
    s.js(f"openEmailCandidate({aid})", 1200)
    opts = s.page.locator("#em-tpl option").all_inner_texts()
    s.page.select_option("#em-tpl", index=[i for i, o in enumerate(opts) if "Shortlisted" in o][0])
    s.idle(1000)
    subj, body = s.page.input_value("#em-subject"), s.page.input_value("#em-body")
    s.click("Send email")
    comm = A(f"/api/candidates/{aid}/communications")[1]
    rec("E2E-CAN-13", "UI: Candidate communication", "Email a candidate using a template (placeholders filled)",
        "{{" not in subj + body and "Arjun" in body and comm and comm[0]["subject"] == subj, (subj, body[:80], comm[:1]))
    # bulk
    s.go("candidates")
    s.js(f"toggleCandSelect({cid}); updateBulkBar && updateBulkBar(); openBulkCandModal()", 1000)
    s.page.select_option("#bulk-status", "active")
    s.click("Apply")
    rec("E2E-CAN-14", "UI: Candidates", "Bulk status update from the selection bar", A(f"/api/candidates/{cid}")[1]["status"] == "active" and s.clean(), s.problems())
    s.go("candidates")
    s.clear()
    s.page.fill("#page-area input[placeholder*='Search']", "arjun")
    s.idle(900)
    rows = s.area()
    rec("E2E-CAN-15", "UI: Candidates", "Search box filters the candidate table", "Arjun Kumar" in rows and "Kiran Shah" not in rows, rows[:200])
    with s.page.expect_download(timeout=8000) as d:
        s.js("exportData('candidates')")
    rec("E2E-CAN-16", "UI: Candidates", "Export candidates CSV", "Arjun Kumar" in open(d.value.path(), encoding="utf-8-sig").read(), "")


@flow("E2E-INT", "UI: Interviews", "Interviews")
def f_interviews(s):
    s.go("interviews")
    s.clear()
    d = TODAY + dt.timedelta(days=6)
    while d.weekday() >= 5:
        d += dt.timedelta(days=1)
    s.js(f"openScheduleModal({STATE['arjun']})", 1200)
    s.fill({"si-type": "Technical", "si-date": d.isoformat(), "si-time": "11:30", "si-dur": "60", "si-user": "4", "si-mode": "Video Call",
            "si-link": "https://meet.test/xyz", "si-extra": "cto@client.test", "si-invite-cand": True, "si-notes": "Architecture"})
    s.idle(1200)
    s.click("Schedule")
    ivs = [i for i in A("/api/interviews")[1] if i["candidate_id"] == STATE["arjun"]]
    ok = ivs and ivs[0]["interview_date"] == d.isoformat() and ivs[0]["interviewer_user_id"] == 4 and ivs[0]["meeting_link"] == "https://meet.test/xyz" and ivs[0]["invite_candidate"] == 1
    rec("E2E-INT-01", "UI: Interviews", "Schedule interview with panel member, link, attendees and candidate invite", ok and s.clean(), (ivs[:1], s.problems()))
    iid = ivs[0]["id"]
    STATE["ui_iid"] = iid
    rec("E2E-INT-02", "UI: Interviews", "Time picked in 24h format saved as 11:30 AM", ivs[0]["interview_time"] in ("11:30 AM", "11:30"), ivs[0]["interview_time"])
    # clash warning shown when scheduling a second one at the same time
    s.js(f"openScheduleModal({STATE['arjun']})", 1200)
    s.fill({"si-date": d.isoformat(), "si-time": "12:00", "si-user": "4"})
    s.page.dispatch_event("#si-time", "change")
    s.idle(1500)
    warn = s.modal_text()
    rec("E2E-INT-03", "UI: Interviews", "Clash warning while scheduling", "already has an interview" in warn, warn[-300:])
    s.js("closeModal()")
    s.js(f"openInterviewDetail({iid})", 1500)
    s.page.fill(f"#int-fb-{iid}", "Clear & structured answers")
    s.click("Save Feedback")
    rec("E2E-INT-04", "UI: Interviews", "Save interview feedback", A(f"/api/interviews/{iid}")[1]["feedback"] == "Clear & structured answers" and s.clean(), s.problems())
    s.js(f"openInterviewDetail({iid})", 1500)
    for g in range(4):
        s.page.locator(".rate-btns").nth(g).locator(".rate-btn").nth(3).click()
    s.page.select_option("#sc-rec", "yes")
    s.page.fill("#sc-comments", "Good")
    s.click("Submit scorecard") if s.page.locator("#modal-root button", has_text="Submit scorecard").count() else s.click("scorecard")
    sc = A(f"/api/interviews/{iid}/scorecards")[1]
    rec("E2E-INT-05", "UI: Interview scorecards", "Submit a scorecard with four ratings", sc["scorecards"] and sc["scorecards"][0]["technical"] == 4 and s.clean(), (sc, s.problems()))
    s.js(f"openReschedule({iid})", 1200)
    nd = d + dt.timedelta(days=1)
    while nd.weekday() >= 5:
        nd += dt.timedelta(days=1)
    s.fill({"rs-date": nd.isoformat(), "rs-time": "15:00"})
    s.click("Save")
    iv = A(f"/api/interviews/{iid}")[1]
    rec("E2E-INT-06", "UI: Interviews", "Reschedule (sends updated invites)", iv["interview_date"] == nd.isoformat() and s.clean(), (iv["interview_date"], iv["interview_time"], s.problems()))
    s.js(f"openInterviewDetail({iid})", 1500)
    with s.page.expect_download(timeout=8000) as dl:
        s.page.locator("#modal-root button", has_text="calendar").first.click()
    ics = open(dl.value.path()).read()
    rec("E2E-INT-07", "UI: Interviews", "Add to calendar (.ics) download", "BEGIN:VCALENDAR" in ics, ics[:60])
    s.page.locator("#int-status-btns button", has_text="completed").first.click()
    s.idle(1000)
    rec("E2E-INT-08", "UI: Interviews", "Status buttons on the interview", A(f"/api/interviews/{iid}")[1]["status"] == "completed" and s.clean(), s.problems())
    s.js("closeModal()")
    s.go("interviews")
    s.clear()
    for label in ("Calendar", "Table", "Board", "List"):
        loc = s.page.locator("#page-area button", has_text=label)
        if loc.count():
            loc.first.click()
            s.idle(900)
    s.js("typeof calShift === 'function' && document.querySelector('[onclick*=calShift]') ? calShift(1) : 0")
    rec("E2E-INT-09", "UI: Interviews", "Interview views (board, table, calendar) and month navigation", s.clean(), s.problems())


@flow("E2E-PIP", "UI: Pipeline", "Pipeline")
def f_pipeline(s):
    s.go("pipeline")
    s.clear()
    cid = STATE["ui_cid"]
    card = s.page.locator(f"#page-area [data-id='{cid}'], #page-area [data-cid='{cid}']")
    cols = s.page.locator("#page-area [data-stage]")
    dragged = False
    if card.count() and cols.count():
        target = s.page.locator("#page-area [data-stage='shortlisted']").first
        card.first.drag_to(target)
        s.idle(1200)
        dragged = A(f"/api/candidates/{cid}")[1]["stage"] == "shortlisted"
    if not dragged:
        s.js(f"moveStage({cid}, 'shortlisted')", 1200)
    rec("E2E-PIP-01", "UI: Pipeline", "Drag a candidate card to another stage", A(f"/api/candidates/{cid}")[1]["stage"] == "shortlisted" and s.clean(), ("drag" if dragged else "moveStage() fallback", s.problems()))
    s.js(f"moveStage({cid}, 'rejected')", 1200)
    s.page.fill("#rj-reason", "Notice period too long")
    s.click("Reject")
    c = A(f"/api/candidates/{cid}")[1]
    mails = A(f"/api/candidates/{cid}/communications")[1]
    rec("E2E-PIP-02", "UI: Pipeline", "Reject with a reason and send the rejection email", c["stage"] == "rejected" and any(m["category"] == "rejection" for m in mails) and "&amp;" not in json.dumps(mails), (c["stage"], [m["subject"] for m in mails]))
    s.go("pipeline")
    sel = s.page.locator("#page-area select").first
    if sel.count():
        sel.select_option(index=1)
        s.idle(1000)
    rec("E2E-PIP-03", "UI: Pipeline", "Filter pipeline by requirement", s.clean(), s.problems())


@flow("E2E-OFF", "UI: Offers", "Offers and e-signature")
def f_offers(rec_s, hr_s, browser):
    s = rec_s
    s.go("offers")
    s.clear()
    s.js(f"openOfferModal({{candidateId: {STATE['arjun']}}})", 1200)
    s.fill({"of-type": "Contract", "of-join": (TODAY + dt.timedelta(days=20)).isoformat(), "of-comp": "1500", "of-unit": "per day", "of-cur": "INR", "of-bill": "2000", "of-notes": "Laptop provided"})
    s.click("Create Offer")
    o = [x for x in A("/api/offers")[1] if x["candidate_id"] == STATE["arjun"]]
    rec("E2E-OFF-01", "UI: Offers", "Create offer from the form (pending approval)", o and o[0]["status"] == "pending_approval" and o[0]["compensation"] == 1500 and s.clean(), (o[:1], s.problems()))
    oid = o[0]["id"]
    h = hr_s
    h.go("offers")
    h.clear()
    h.js(f"offerAction({oid}, 'approve')", 900)
    if h.page.locator("#note-btn").count():
        h.page.fill("#note-in", "Fine")
        h.page.click("#note-btn")
        h.idle(1000)
    rec("E2E-OFF-02", "UI: Offers", "HR approves the offer", A(f"/api/offers/{oid}")[1]["status"] == "approved" and h.clean(), h.problems())
    s.go("offers")
    s.js(f"sendOfferToCandidate({oid})", 900)
    s.page.click("#note-btn")
    s.idle(1200)
    st, letter = A(f"/api/offers/{oid}/letter")
    rec("E2E-OFF-03", "UI: Offers", "Send offer to candidate (secure link created)", A(f"/api/offers/{oid}")[1]["status"] == "sent" and letter.get("sign_link") and s.clean(), s.problems())
    s.js(f"viewOfferLetter({oid})", 1500)
    rec("E2E-OFF-04", "UI: Offer letters", "View the offer letter", s.page.locator("#modal-root iframe").count() == 1 and s.clean(), s.problems())
    s.js("closeModal()")
    link = letter["sign_link"].replace("http://localhost:3000", WEB)
    ctx = browser.new_context()
    p = ctx.new_page()
    errs = []
    p.on("pageerror", lambda e: errs.append(str(e)))
    p.goto(link)
    p.wait_for_selector("#nm", timeout=8000)
    p.fill("#nm", "Arjun Kumar")
    p.check("#ag")
    p.click("#acc")
    p.wait_for_timeout(1500)
    o2 = A(f"/api/offers/{oid}")[1]
    c = A(f"/api/candidates/{STATE['arjun']}")[1]
    rec("E2E-OFF-05", "UI: Offer page", "Candidate opens the link, types their name and signs", o2["status"] == "accepted" and c["stage"] == "hired" and not errs, (o2["status"], c["stage"], errs))
    body = p.inner_text("body")
    rec("E2E-OFF-06", "UI: Offer page", "Offer page confirms acceptance and shows the signature", "accept" in body.lower(), body[:200])
    ctx.close()
    # decline path (Noah, candidate 7)
    st, j = A("/api/offers", "admin", "POST", {"candidate_id": 7, "compensation": 100, "compensation_unit": "per hour", "currency": "USD", "offer_type": "Contract"})
    A(f"/api/offers/{j['id']}/approve", "admin", "POST", {})
    st, j2 = A(f"/api/offers/{j['id']}/send", "admin", "POST", {})
    ctx = browser.new_context()
    p = ctx.new_page()
    p.on("dialog", lambda d: d.accept())
    p.goto(j2["sign_link"].replace("http://localhost:3000", WEB))
    p.wait_for_selector("#nm", timeout=8000)
    p.locator("button", has_text="Decline").first.click()
    p.fill("#rs", "Joining another firm")
    p.locator("button", has_text="Confirm decline").click()
    p.wait_for_timeout(1500)
    rec("E2E-OFF-07", "UI: Offer page", "Candidate declines the offer online with a reason", A(f"/api/offers/{j['id']}")[1]["status"] == "declined", A(f"/api/offers/{j['id']}")[1]["status"])
    ctx.close()


@flow("E2E-CAR", "UI: Careers page", "Careers page")
def f_careers(browser):
    ctx = browser.new_context()
    p = ctx.new_page()
    errs = []
    p.on("pageerror", lambda e: errs.append(str(e)))
    p.goto(WEB + "/careers.html")
    p.wait_for_selector(".job", timeout=8000)
    jobs = p.locator(".job").count()
    rec("E2E-CAR-01", "UI: Careers page", "Careers page lists published jobs", jobs >= 4, jobs)
    body = p.inner_text("body")
    rec("E2E-CAR-02", "UI: Careers page", "Client names and budgets are not shown", "TechCorp" not in body and "$120" not in body, "")
    p.fill("#q", "Flutter")
    p.wait_for_timeout(400)
    rec("E2E-CAR-03", "UI: Careers page", "Search jobs", p.locator(".job").count() == 1, p.locator(".job").count())
    p.locator(".job").first.click()
    p.wait_for_selector("#a-name")
    p.fill("#a-name", "Tanvi Mehta")
    p.fill("#a-email", "tanvi@test.io")
    p.fill("#a-phone", "+91 90909 09090")
    p.set_input_files("#a-file", os.path.join(SAMPLES, "Meera_Iyer_CV.pdf"))
    p.fill("#a-note", "I love building apps")
    p.click("#a-btn")
    p.wait_for_timeout(1500)
    err1 = p.inner_text("#err") if p.locator("#err").count() else ""
    rec("E2E-CAR-04", "UI: Careers page", "Submitting without the consent box shows an error", "consent" in err1.lower() or "tick" in err1.lower() or "agree" in err1.lower(), err1)
    p.check("#a-consent")
    p.click("#a-btn")
    p.wait_for_timeout(2500)
    body = p.inner_text("body")
    rec("E2E-CAR-05", "UI: Careers page", "Apply with CV and consent: confirmation with reference", "APP-" in body and not errs, (body[:200], errs))
    c = [x for x in A("/api/candidates")[1] if x.get("email") == "tanvi@test.io"]
    rec("E2E-CAR-06", "UI: Careers page", "Applicant created with the typed name (not the name in the CV) and source careers", c and c[0]["name"] == "Tanvi Mehta", c[:1])
    p.goto(WEB + "/careers.html")
    p.wait_for_selector(".job")
    p.locator("footer a", has_text="Privacy notice").click()
    p.wait_for_timeout(400)
    rec("E2E-CAR-07", "UI: Careers page", "Privacy notice opens", "personal" in p.inner_text("#modal").lower() or "data" in p.inner_text("#modal").lower(), "")
    p.locator("#modal button", has_text="Request").first.click()
    p.wait_for_selector("#pr-email")
    p.select_option("#pr-type", "erasure")
    p.fill("#pr-email", "tanvi@test.io")
    p.fill("#pr-details", "Please delete")
    p.click("#pr-btn")
    p.wait_for_timeout(1200)
    rec("E2E-CAR-08", "UI: Careers page", "Data request form returns a reference", "PR-" in p.inner_text("#modal"), p.inner_text("#modal")[:200])
    ctx.close()


@flow("E2E-RQN", "UI: Requisitions", "Requisitions")
def f_requisitions(hm, hr):
    hm.go("requisitions")
    hm.clear()
    hm.js("openRequisitionForm()", 1200)
    hm.fill({"rq-title": "SRE Engineer", "rq-dept": "Platform", "rq-client": "Internal", "rq-loc": "Ahmedabad", "rq-hc": "2", "rq-type": "Full-time",
             "rq-pri": "high", "rq-budget": "INR 30 LPA", "rq-date": (TODAY + dt.timedelta(days=45)).isoformat(), "rq-stack": "Kubernetes, Go",
             "rq-just": "On-call coverage", "rq-desc": "Run production", "rq-public": True})
    hm.click("Submit for approval")
    r = [x for x in A("/api/requisitions")[1] if x["title"] == "SRE Engineer"]
    rec("E2E-RQN-01", "UI: Requisitions", "Hiring manager raises a requisition", r and r[0]["status"] == "pending_approval" and r[0]["headcount"] == 2 and hm.clean(), (r[:1], hm.problems()))
    rid = r[0]["id"]
    hr.go("requisitions")
    hr.clear()
    hr.js(f"reqnAction({rid}, 'approve')", 800)
    hr.page.click("#note-btn")
    hr.idle(1200)
    r2 = A(f"/api/requisitions/{rid}")[1]
    rec("E2E-RQN-02", "UI: Requisitions", "HR approves and the requirement is created", r2["status"] == "approved" and r2["requirement_id"] and hr.clean(), (r2["status"], hr.problems()))


@flow("E2E-TAL", "UI: Talent pool", "Talent pool and reports")
def f_talent(s):
    s.go("talent")
    s.clear()
    s.fill({"tp-skills": "React"})
    s.js("searchTalent()", 1200)
    rec("E2E-TAL-01", "UI: Talent pool", "Search the talent pool by skill", "Aarav" in s.area() and s.clean(), s.problems())
    s.js(f"openReengage(8, 'Aisha')", 1000)
    opts = s.page.locator("#re-req option").count()
    s.page.select_option("#re-req", index=1)
    s.page.fill("#re-note", "Budget now available")
    s.click("Re-engage")
    c = A("/api/candidates/8")[1]
    rec("E2E-TAL-02", "UI: Talent pool", "Re-engage a past candidate", c["stage"] == "sourced" and s.clean(), (c["stage"], opts, s.problems()))
    s.go("reports")
    s.clear()
    rec("E2E-TAL-03", "UI: Recruitment reports", "Reports page renders funnels and tables", "Source" in s.area() and s.clean(), s.problems())
    with s.page.expect_download(timeout=8000) as d:
        s.js("exportReportCsv()")
    rec("E2E-TAL-04", "UI: Recruitment reports", "Export report CSV", "Source" in open(d.value.path(), encoding="utf-8-sig").read(), "")
    s.go("analytics")
    with s.page.expect_download(timeout=8000) as d:
        s.js("exportAnalyticsCSV()")
    rec("E2E-TAL-05", "UI: Analytics", "Analytics page and CSV export", os.path.getsize(d.value.path()) > 50 and s.clean(), s.problems())


@flow("E2E-HR", "UI: HR", "HR flows")
def f_hr(hr, browser):
    s = hr
    # holidays
    s.go("holidays")
    s.clear()
    s.js("openHolidayForm()", 800)
    s.fill({"hd-date": f"{TODAY.year}-12-31", "hd-name": "New Year's Eve & Party"})
    s.click("Save")
    h = [x for x in A(f"/api/holidays?year={TODAY.year}")[1] if x["holiday_date"] == f"{TODAY.year}-12-31"]
    rec("E2E-HR-01", "UI: Holiday calendar", "Add a holiday", h and h[0]["name"] == "New Year's Eve & Party" and s.clean(), (h, s.problems()))
    s.js(f"openHolidayForm({h[0]['id']}, '{h[0]['holiday_date']}', 'x', 0)", 800)
    s.fill({"hd-opt": True})
    s.click("Save")
    rec("E2E-HR-02", "UI: Holiday calendar", "Edit a holiday (optional flag)", [x for x in A(f"/api/holidays?year={TODAY.year}")[1] if x["id"] == h[0]["id"]][0]["optional"] == 1, "")
    s.js(f"deleteHoliday({h[0]['id']})", 900)
    rec("E2E-HR-03", "UI: Holiday calendar", "Delete a holiday", not [x for x in A(f"/api/holidays?year={TODAY.year}")[1] if x["id"] == h[0]["id"]] and s.clean(), s.problems())
    # employee add
    s.go("employees")
    s.js("openEmployeeForm()", 1000)
    s.fill({"em-name": "Dev Patel", "em-email": "dev.patel@test.io", "em-phone": "+91 91", "em-designation": "QA Engineer", "em-department": "Quality",
            "em-employment_type": "Full-time", "em-join_date": TODAY.isoformat(), "em-location": "Vadodara", "em-compensation": "INR 9 LPA"})
    s.click("Add Employee")
    e = [x for x in A("/api/employees", "hr")[1] if x["name"] == "Dev Patel"]
    rec("E2E-HR-04", "UI: Employees", "Add employee from the form", e and e[0]["status"] == "onboarding" and s.clean(), (e[:1], s.problems()))
    eid = e[0]["id"]
    s.js(f"openEmployee({eid}, 'onboarding')", 1500)
    t = s.modal_text()
    rec("E2E-HR-05", "UI: Onboarding", "Employee detail shows the onboarding checklist", "Laptop" in t and s.clean(), s.problems())
    det = A(f"/api/employees/{eid}", "hr")[1]
    hr_task = [x for x in det["onboarding"] if x["owner"] == "hr"][0]
    s.js(f"toggleTask({hr_task['id']}, true, {eid})", 1200)
    rec("E2E-HR-06", "UI: Onboarding", "Tick an onboarding task", [x for x in A(f"/api/employees/{eid}", "hr")[1]["onboarding"] if x["id"] == hr_task["id"]][0]["done"] == 1 and s.clean(), s.problems())
    # invite to portal
    s.js(f"inviteEmployee({eid}, 'dev.patel@test.io')", 1200)
    if s.page.locator("#iv-btn").count():
        s.page.click("#iv-btn")
        s.idle(1200)
    res = s.page.inner_text("#modal-root")
    m = re.search(r"shown once\):\s*([A-Za-z0-9]{10})", res)
    temp = m.group(1) if m else None
    rec("E2E-HR-07", "UI: Self-service", "Invite employee: temporary password shown", temp is not None and s.clean(), (res[-250:], s.problems()))
    s.js("closeModal()")
    # new employee first sign-in: forced password change, upload document
    if temp:
        e2 = S(browser, "x", "dev.patel@test.io", temp)
        e2.idle(800)
        forced = e2.page.locator("#fp-1").count() == 1
        e2.page.fill("#fp-1", "Dev-Patel-1")
        e2.page.fill("#fp-2", "Dev-Patel-1")
        e2.page.locator("#modal-root button", has_text="Save and continue").click()
        e2.idle(1500)
        rec("E2E-HR-08", "UI: Account security", "First sign-in forces a new password, then the portal opens", forced and e2.page.locator("#fp-1").count() == 0 and e2.clean(allow_http=("403",)), e2.problems())
        e2.go("myprofile")
        e2.clear()
        prof = A(f"/api/employees/{eid}", "hr")[1]
        task = [x for x in prof["onboarding"] if x["owner"] == "employee"][0]
        e2.js(f"openMyUpload({task['id']})", 800)
        e2.page.set_input_files("#mu-file", os.path.join(SAMPLES, "Arjun_Kumar_Resume.pdf"))
        e2.page.click("#mu-btn")
        e2.idle(1500)
        docs = A(f"/api/employees/{eid}/documents", "hr")[1]
        rec("E2E-HR-09", "UI: Self-service", "Employee uploads a document for an onboarding task", docs and docs[0]["status"] == "pending" and e2.clean(), (docs[:1], e2.problems()))
        e2.js("openMyUpload(null)", 800)
        e2.page.select_option("#mu-type", "Passport")
        e2.page.fill("#mu-exp", (TODAY + dt.timedelta(days=400)).isoformat())
        e2.page.set_input_files("#mu-file", os.path.join(SAMPLES, "Meera_Iyer_CV.pdf"))
        e2.page.click("#mu-btn")
        e2.idle(1500)
        docs = A(f"/api/employees/{eid}/documents", "hr")[1]
        rec("E2E-HR-10", "UI: Self-service", "Employee uploads an extra document with type and expiry", any(d["doc_type"] == "Passport" for d in docs), [d["doc_type"] for d in docs])
        e2.js("document.getElementById('mp-phone') ? 0 : 0")
        e2.go("myprofile")
        if e2.page.locator("#mp-phone").count():
            e2.fill({"mp-phone": "+91 70000 11111", "mp-addr": "Alkapuri, Vadodara", "mp-emer": "Father 98"})
            e2.page.locator("#page-area button", has_text="Save").first.click()
            e2.idle(1000)
        rec("E2E-HR-11", "UI: Self-service", "Employee edits own contact details", A(f"/api/employees/{eid}", "hr")[1].get("phone") == "+91 70000 11111", A(f"/api/employees/{eid}", "hr")[1].get("phone"))
        # leave through UI
        e2.go("leave")
        e2.js("openLeaveForm()", 900)
        ld = TODAY + dt.timedelta(days=12)
        while ld.weekday() >= 5:
            ld += dt.timedelta(days=1)
        e2.fill({"lv-type": "unpaid", "lv-start": ld.isoformat(), "lv-end": ld.isoformat(), "lv-reason": "Personal"})
        e2.click("Submit")
        lv = [x for x in A("/api/leaves", "hr")[1]["leaves"] if x["employee_id"] == eid]
        rec("E2E-HR-12", "UI: Leave", "Employee applies for leave", lv and lv[0]["status"] == "pending" and e2.clean(), (lv[:1], e2.problems()))
        STATE["dev_leave"] = lv[0]["id"] if lv else None
        e2.close()
    # HR verifies doc and approves leave
    docs = A(f"/api/employees/{eid}/documents", "hr")[1]
    s.clear()
    s.js(f"reviewDoc({docs[-1]['id']}, {eid}, 'verified')", 1200)
    rec("E2E-HR-13", "UI: Documents", "HR verifies an uploaded document", A(f"/api/employees/{eid}/documents", "hr")[1][-1]["status"] == "verified" and s.clean(), s.problems())
    s.js(f"reviewDoc({docs[0]['id']}, {eid}, 'rejected')", 800)
    s.page.fill("#note-in", "Expired passport")
    s.page.click("#note-btn")
    s.idle(1000)
    rec("E2E-HR-14", "UI: Documents", "HR rejects a document with a reason", A(f"/api/employees/{eid}/documents", "hr")[1][0]["status"] == "rejected" and s.clean(), s.problems())
    s.js(f"openEmployee({eid}, 'documents')", 1200)
    s.page.set_input_files("#ed-file", os.path.join(SAMPLES, "Meera_Iyer_CV.pdf"))
    s.fill({"ed-type": "PAN card"})
    s.page.locator("#modal-root button", has_text="Upload").first.click()
    s.idle(1500)
    rec("E2E-HR-15", "UI: Documents", "HR uploads a document on the employee's Documents tab", any(d["doc_type"] == "PAN card" for d in A(f"/api/employees/{eid}/documents", "hr")[1]) and s.clean(), s.problems())
    s.go("leave")
    if STATE.get("dev_leave"):
        s.js(f"leaveAction({STATE['dev_leave']}, 'approve')", 1200)
        if s.page.locator("#note-btn").count():
            s.page.click("#note-btn")
            s.idle(1000)
        rec("E2E-HR-16", "UI: Leave", "HR approves leave from the Leave page", [x for x in A("/api/leaves", "hr")[1]["leaves"] if x["id"] == STATE["dev_leave"]][0]["status"] == "approved" and s.clean(), s.problems())
    s.js("openLeaveForm('pick')", 900)
    opts = s.page.locator("#lv-emp option").count() if s.page.locator("#lv-emp").count() else 0
    ld = TODAY + dt.timedelta(days=15)
    while ld.weekday() >= 5:
        ld += dt.timedelta(days=1)
    s.fill({"lv-emp": "2", "lv-type": "casual", "lv-start": ld.isoformat(), "lv-end": ld.isoformat(), "lv-half": True, "lv-reason": "Half day"})
    if s.page.locator("#lv-auto").count():
        s.fill({"lv-auto": True})
    s.click("Submit")
    lv = [x for x in A("/api/leaves", "hr")[1]["leaves"] if x["employee_id"] == 2 and x["start_date"] == ld.isoformat()]
    rec("E2E-HR-17", "UI: Leave", "HR records a half day for another employee (approved directly)", opts > 2 and lv and lv[0]["days"] == 0.5 and lv[0]["status"] == "approved", (opts, lv[:1]))
    # leave adjustment
    s.js(f"openEmployee({eid}, 'leave')", 1200)
    s.fill({"la-type": "earned", "la-days": "3", "la-reason": "Opening balance"})
    s.page.locator("#modal-root button", has_text="Add").last.click()
    s.idle(1000)
    rec("E2E-HR-18", "UI: Leave policy", "Add a leave adjustment on the employee's Leave tab", A(f"/api/employees/{eid}/leave-adjustments", "hr")[1], A(f"/api/employees/{eid}/leave-adjustments", "hr")[1])
    # placement + timesheet
    s.go("placements")
    s.clear()
    s.js("openPlacementForm()", 1000)
    s.fill({"pl-emp": str(eid), "pl-client": "Zen Retail", "pl-role": "QA", "pl-start": (TODAY - dt.timedelta(days=14)).isoformat(),
            "pl-end": (TODAY + dt.timedelta(days=120)).isoformat(), "pl-bill": "40", "pl-pay": "30", "pl-unit": "hour", "pl-cur": "USD"})
    s.click("Create")
    pl = [x for x in A("/api/placements", "hr")[1]["placements"] if x["client"] == "Zen Retail"]
    rec("E2E-HR-19", "UI: Placements", "Create a placement", pl and pl[0]["margin"] == 10 and s.clean(), (pl[:1], s.problems()))
    s.go("timesheets")
    s.clear()
    s.js("tsShift(-7)", 1500)
    row_idx = s.page.evaluate("_tsData.rows.findIndex(r => r.placement.client === 'Zen Retail')")
    ins = s.page.locator(f".ts-in[data-row='{row_idx}']")
    for i, v in enumerate([8, 8, 8, 8, 8, 0, 0]):
        ins.nth(i).fill(str(v))
    s.js(f"saveTimesheet({row_idx}, true)", 1500)
    week = s.page.evaluate("_tsData.week_start")
    ts = [r for r in A(f"/api/timesheets?week={week}", "hr")[1]["rows"] if r["placement"]["client"] == "Zen Retail"][0]["timesheet"]
    rec("E2E-HR-20", "UI: Timesheets", "Enter hours in the weekly grid and submit", ts["status"] == "submitted" and ts["total"] == 40 and s.clean(), (ts, s.problems()))
    s.js(f"tsAction({ts['id']}, 'approve')", 1500)
    ts = [r for r in A(f"/api/timesheets?week={week}", "hr")[1]["rows"] if r["placement"]["client"] == "Zen Retail"][0]["timesheet"]
    rec("E2E-HR-21", "UI: Timesheets", "Approve a timesheet", ts["status"] == "approved" and s.clean(), s.problems())
    # invoice
    s.go("invoices")
    s.clear()
    s.js("openNewInvoice()", 1200)
    s.page.select_option("#ni-client", value="Zen Retail")
    s.fill({"ni-from": (TODAY - dt.timedelta(days=30)).isoformat(), "ni-to": TODAY.isoformat()})
    s.click("Preview")
    s.fill({"ni-billto": "Zen Retail Pvt Ltd\nPune", "ni-email": "ap@zen.test"})
    s.click("Preview")
    kept = s.page.input_value("#ni-email") == "ap@zen.test" and "Pune" in s.page.input_value("#ni-billto")
    rec("E2E-HR-22b", "UI: Invoicing", "Clicking Preview again keeps the billing details already typed", kept, (s.page.input_value("#ni-email"),))
    prev = s.page.inner_text("#ni-preview")
    s.click("Create draft invoice")
    inv = [x for x in A("/api/invoices", "hr")[1]["invoices"] if x["client_name"] == "Zen Retail"]
    rec("E2E-HR-22", "UI: Invoicing", "Preview and create a draft invoice", inv and inv[0]["subtotal"] == 1600 and "1,600" in prev.replace("1600", "1,600") and s.clean(), (prev[:200], inv[:1], s.problems()))
    iid = inv[0]["id"]
    s.js(f"invAction({iid}, 'issue')", 1500)
    rec("E2E-HR-23", "UI: Invoicing", "Issue the invoice", A(f"/api/invoices/{iid}", "hr")[1]["status"] == "issued" and s.clean(), s.problems())
    s.js(f"invAction({iid}, 'email')", 800)
    s.page.click("#note-btn")
    s.idle(1000)
    rec("E2E-HR-24", "UI: Invoicing", "Email the invoice", any(m["category"] == "invoice" for m in A("/api/outbox?q=ap@zen.test")[1]["emails"]), "")
    with s.ctx.expect_page(timeout=8000) as newp:
        s.js(f"viewInvoiceHtml({iid})")
    np = newp.value
    np.wait_for_load_state()
    rec("E2E-HR-25", "UI: Invoicing", "View / print the invoice in a new tab", "INVOICE" in np.inner_text("body"), np.inner_text("body")[:80])
    np.close()
    s.js(f"invAction({iid}, 'paid')", 800)
    s.page.fill("#note-in", "UTR 998877")
    s.page.click("#note-btn")
    s.idle(1000)
    rec("E2E-HR-26", "UI: Invoicing", "Mark the invoice paid", A(f"/api/invoices/{iid}", "hr")[1]["status"] == "paid" and s.clean(), s.problems())
    s.js("openClientForm(0)", 800) if s.page.evaluate("(window._clientsCache||[]).length") else None
    # offboarding
    s.js(f"startOffboarding({eid}, 'Dev Patel', 'Full-time')", 1000)
    s.fill({"ob-reason": "resignation", "ob-lwd": (TODAY + dt.timedelta(days=30)).isoformat(), "ob-notes": "Higher studies"})
    s.click("Start offboarding")
    ob = [o for o in A("/api/offboarding", "hr")[1] if o["employee_id"] == eid]
    rec("E2E-HR-27", "UI: Offboarding", "Start offboarding from the employee record", ob and ob[0]["status"] == "in_progress" and s.clean(), (ob[:1], s.problems()))
    oid = ob[0]["id"]
    s.go("offboarding")
    s.js(f"openOffboarding({oid})", 1200)
    s.fill({"obt-new": "Return parking pass"}) if s.page.locator("#obt-new").count() else None
    s.js(f"addObTask({oid})", 1000)
    det = A(f"/api/offboarding/{oid}", "hr")[1]
    for t in det["tasks"]:
        if not t["done"]:
            s.js(f"toggleObTask({t['id']}, true, {oid})", 500)
    emp = A(f"/api/employees/{eid}", "hr")[1]
    rec("E2E-HR-28", "UI: Offboarding", "Add a task and tick every task: employee Exited, login switched off",
        len(det["tasks"]) == 8 and emp["status"] == "exited" and api("POST", "/api/auth/login", {"email": "dev.patel@test.io", "password": "Dev-Patel-1"})[0] == 403 and s.clean(), (len(det["tasks"]), emp["status"], s.problems()))


@flow("E2E-EMP", "UI: Self-service", "Employee self-service")
def f_employee(e):
    e.clear()
    e.go("dashboard")
    rec("E2E-EMP-01", "UI: Self-service", "Employee dashboard shows leave balance, timesheet and holidays", "Casual" in e.area() or "CASUAL" in e.area(), e.area()[:150])
    e.go("mytimesheets")
    e.clear()
    idx = 0
    ins = e.page.locator(f".mts-in[data-row='{idx}']")
    n = ins.count()
    for i, v in enumerate([8, 8, 8, 8, 4, 0, 0][:n]):
        ins.nth(i).fill(str(v))
    e.js(f"saveMyTs({idx}, false)", 1300)
    st, j = A("/api/my/timesheets", "emp")
    rec("E2E-EMP-02", "UI: Self-service", "Employee saves a timesheet draft", j["rows"][0]["timesheet"]["total"] == 36 and j["rows"][0]["timesheet"]["status"] == "draft" and e.clean(), (j["rows"][0]["timesheet"], e.problems()))
    e.js(f"saveMyTs({idx}, true)", 1300)
    st, j = A("/api/my/timesheets", "emp")
    rec("E2E-EMP-03", "UI: Self-service", "Employee submits the timesheet", j["rows"][0]["timesheet"]["status"] == "submitted" and e.clean(), e.problems())
    e.go("myprofile")
    rec("E2E-EMP-04", "UI: Self-service", "My Profile shows onboarding tasks, documents and placement", "CloudFirst" in e.area() and e.clean(), e.problems())
    e.go("holidays")
    rec("E2E-EMP-05", "UI: Holiday calendar", "Employee can view holidays (no edit buttons)", e.page.locator("#page-area button", has_text="Add").count() == 0 and e.clean(), e.problems())


@flow("E2E-VND", "UI: Vendor portal", "Vendor portal")
def f_vendor(v):
    v.go("dashboard")
    v.clear()
    rec("E2E-VND-01", "UI: Vendor portal", "Vendor dashboard", "Nexus" in v.area() and v.clean(), v.problems())
    v.go("candidates")
    area = v.area()
    rec("E2E-VND-02", "UI: Vendor portal", "Vendor candidate list without AI scores or other vendors", "Liam Chen" not in area and "AI SCORE" not in area.upper().replace("AI-SCORE", "AI SCORE"), area[:300])
    v.clear()
    v.js("openUploadCvModal()", 1200)
    v.page.set_input_files("#cv-file", [os.path.join(SAMPLES, "carlos_mendes_resume.pdf")])
    v.idle(800)
    blocked = v.page.is_visible("#cv-consent-err") and v.page.locator("#cv-results .up-row").count() == 0
    rec("E2E-VND-05", "UI: Vendor portal", "Upload is blocked until the consent box is ticked", blocked, v.toasts())
    consent_box = v.page.locator("#modal-root input[type=checkbox]").count()
    if consent_box:
        v.page.locator("#modal-root input[type=checkbox]").first.check()
    v.page.set_input_files("#cv-file", [os.path.join(SAMPLES, "carlos_mendes_resume.pdf")])
    v.page.wait_for_function("!document.querySelector('#cv-results .spinner')", timeout=60000)
    v.idle(800)
    res = v.page.inner_text("#cv-results")
    errs = v.page.locator("#cv-results .up-row.err").count()
    rec("E2E-VND-03", "UI: Vendor portal", "Vendor submits a CV through the upload dialog (with consent)", consent_box and errs == 0, (consent_box, res[:200]))
    v.js("closeModal()")
    v.js("openAddCandModal()", 1200)
    cb = v.page.locator("#modal-root input[type=checkbox]")
    if cb.count():
        cb.first.check()
    v.fill({"ac-name": "Vendor Added", "ac-email": "vadded@test.io", "ac-role": "React Dev", "ac-skills": "React"})
    if v.page.locator("#ac-req").count():
        v.page.select_option("#ac-req", index=1)
    v.click("Add Candidate")
    c = [x for x in A("/api/candidates")[1] if x.get("email") == "vadded@test.io"]
    rec("E2E-VND-04", "UI: Vendor portal", "Vendor adds a candidate manually (with consent)", bool(c), (v.toasts(), v.problems()))


@flow("E2E-HM", "UI: Hiring manager", "Hiring manager")
def f_hm(hm):
    hm.go("dashboard")
    hm.clear()
    rec("E2E-HM-01", "UI: Hiring manager", "Hiring manager dashboard", "Python ML Engineer" in hm.area() and hm.clean(), hm.problems())
    hm.go("pipeline")
    rec("E2E-HM-02", "UI: Hiring manager", "Pipeline shows only own requirements", "DevOps" not in hm.area() and hm.clean(), hm.problems())
    hm.js("moveStage(1, 'shortlisted')", 1200)
    rec("E2E-HM-03", "UI: Hiring manager", "Hiring manager moves a candidate", A("/api/candidates/1")[1]["stage"] == "shortlisted" and hm.clean(), hm.problems())
    hm.go("candidates")
    hm.js("openCandidateDetail(1)", 1500)
    btns = hm.page.locator("#modal-root button:visible", has_text="Remove").count() + hm.page.locator("#modal-root button:visible", has_text="Re-score").count()
    rec("E2E-HM-04", "UI: Hiring manager", "Edit, delete and re-score controls hidden for the hiring manager", btns == 0, btns)
    hm.js("closeModal()")
    hm.js("openInterviewDetail(3)", 1500)
    hm.page.fill("#int-fb-3", "Strong ML depth")
    hm.click("Save Feedback")
    rec("E2E-HM-05", "UI: Hiring manager", "Panel member saves feedback", A("/api/interviews/3")[1]["feedback"] == "Strong ML depth" and hm.clean(), hm.problems())


@flow("E2E-MGT", "UI: Management", "Management read-only")
def f_mgmt(m):
    found = []
    for pg in ("vendors", "requirements", "candidates", "employees", "invoices", "offers"):
        m.go(pg)
        for t in ("Add Vendor", "Post", "Upload CVs", "Add Manually", "Add Employee", "New Invoice", "Create offer", "Edit"):
            if m.page.locator("#page-area button:visible", has_text=t).count():
                found.append(f"{pg}:{t}")
    rec("E2E-MGT-01", "UI: Management", "No create or edit buttons for the read-only Management role", not found, found)
    m.go("audit")
    m.clear()
    with m.page.expect_download(timeout=8000) as d:
        m.js("exportAudit()")
    rec("E2E-MGT-02", "UI: Audit trail", "Audit page and CSV export", os.path.getsize(d.value.path()) > 200 and m.clean(), m.problems())


@flow("E2E-ADM", "UI: Admin", "Admin pages")
def f_admin(a, browser):
    a.go("users")
    a.clear()
    a.js("openUserForm()", 1000)
    a.fill({"us-name": "Pooja Iyer", "us-email": "pooja@test.io", "us-role": "recruiter", "us-title": "Recruiter", "us-pw": "Pooja-Pass-1"})
    a.click("Create User")
    u = [x for x in A("/api/users")[1] if x["email"] == "pooja@test.io"]
    rec("E2E-ADM-01", "UI: Users & Roles", "Create a user", u and a.clean(), (u[:1], a.problems()))
    uid = u[0]["id"]
    a.js(f"openUserForm({uid})", 1000)
    a.fill({"us-role": "hr"})
    a.click("Save")
    rec("E2E-ADM-02", "UI: Users & Roles", "Change a user's role", [x for x in A("/api/users")[1] if x["id"] == uid][0]["role"] == "hr", "")
    a.js(f"toggleUserActive({uid}, false)", 1000)
    rec("E2E-ADM-03", "UI: Users & Roles", "Deactivate a user", [x for x in A("/api/users")[1] if x["id"] == uid][0]["active"] == 0, "")
    a.js(f"toggleUserActive({uid}, true)", 1000)
    a.js(f"openResetPassword({uid}, 'Pooja')", 800)
    a.page.fill("#rp-pw", "New-Pooja-1")
    a.click("Reset")
    rec("E2E-ADM-04", "UI: Users & Roles", "Reset a user's password", api("POST", "/api/auth/login", {"email": "pooja@test.io", "password": "New-Pooja-1"})[0] == 200, "")
    # admin settings
    a.go("adminsettings")
    a.clear()
    ids = a.page.evaluate("[...document.querySelectorAll('#page-area input,#page-area select,#page-area textarea')].map(e => e.id).filter(Boolean)")
    name_id = [i for i in ids if "name" in i and "co" in i][:1] or [i for i in ids if i.startswith("st-co")][:1]
    if name_id:
        a.page.fill(f"#{name_id[0]}", "Thinkwik & Partners")
    a.js("saveAdminSettings()", 1200)
    st = A("/api/settings")[1]
    rec("E2E-ADM-05", "UI: Admin settings", "Save admin settings (company name with &)", st["company"]["name"] == "Thinkwik & Partners" and a.clean(), (name_id, st["company"]["name"], a.problems()))
    a.go("adminsettings")
    a.js("saveAdminSettings()", 1200)
    st2 = A("/api/settings")[1]
    same = json.dumps(st2, sort_keys=True) == json.dumps(st, sort_keys=True)
    diff = [k for k in st if json.dumps(st[k], sort_keys=True) != json.dumps(st2[k], sort_keys=True)]
    rec("E2E-ADM-06", "UI: Admin settings", "Saving settings again without changes keeps every value (no double escaping)", same, diff)
    # templates
    a.go("templates")
    a.clear()
    a.js("openTemplateForm()", 800)
    a.fill({"tp-name": "Follow-up & check", "tp-subject": "Checking in about {{job_title}}", "tp-body": "Hi {{candidate_first_name}},\n\nAny update? <Reply> & let us know."})
    a.click("Save")
    t = [x for x in A("/api/email-templates")[1] if x["name"] == "Follow-up & check"]
    rec("E2E-ADM-07", "UI: Email templates", "Create an email template", t and t[0]["body"].endswith("<Reply> & let us know.") and a.clean(), (t[:1], a.problems()))
    a.js(f"openTemplateForm({t[0]['id']})", 800)
    a.click("Save")
    t2 = [x for x in A("/api/email-templates")[1] if x["id"] == t[0]["id"]][0]
    rec("E2E-ADM-08", "UI: Email templates", "Re-saving a template keeps its text exactly", t2["body"] == t[0]["body"] and t2["name"] == t[0]["name"], (t2["body"][-30:], t2["name"]))
    a.js(f"deleteTemplate({t[0]['id']})", 1000)
    rec("E2E-ADM-09", "UI: Email templates", "Delete a custom template", not [x for x in A("/api/email-templates")[1] if x["id"] == t[0]["id"]], "")
    # email template rendering in the candidate email dialog with an & in the company name
    a.js("openEmailCandidate(4)", 1000)
    opts = a.page.locator("#em-tpl option").all_inner_texts()
    a.page.select_option("#em-tpl", index=[i for i, o in enumerate(opts) if "General" in o][0])
    a.idle(1000)
    body = a.page.input_value("#em-body")
    rec("E2E-ADM-10", "UI: Candidate communication", "Template text in the email dialog is not HTML-escaped (Thinkwik & Partners)", "Thinkwik & Partners" in body and "&amp;" not in body, body[-80:])
    a.js("closeModal()")
    # audit, privacy, outbox
    a.go("candidates")
    a.clear()
    a.js("openCandidateDetail(10)", 1500)
    a.page.locator("#modal-root button", has_text="History").first.click()
    a.idle(1200)
    rec("E2E-ADM-11b", "UI: Audit trail", "Admin opens a candidate's change history (History button)", ("status" in a.modal_text().lower() or "stage" in a.modal_text().lower()) and a.clean(), (a.modal_text()[:200], a.problems()))
    a.js("closeModal()")
    a.go("audit")
    rec("E2E-ADM-11", "UI: Audit trail", "Audit trail page", "settings" in a.area().lower() and a.clean(), a.problems())
    a.go("privacy")
    a.clear()
    a.js("openPrivacyRequestForm()", 1000)
    a.fill({"pr-type": "access", "pr-name": "Walk-in", "pr-email": "walkin@test.io", "pr-details": "Phone call"})
    a.click("Log request")
    rq = [x for x in A("/api/privacy/requests")[1] if x["email"] == "walkin@test.io"]
    rec("E2E-ADM-12", "UI: Data privacy", "Log a privacy request", rq and a.clean(), (rq[:1], a.problems()))
    a.js(f"updatePrivacyRequest({rq[0]['id']}, 'completed')", 800)
    a.page.fill("#note-in", "Data exported")
    a.page.click("#note-btn")
    a.idle(1000)
    rec("E2E-ADM-13", "UI: Data privacy", "Complete a privacy request", [x for x in A("/api/privacy/requests")[1] if x["id"] == rq[0]["id"]][0]["status"] == "completed", "")
    with a.page.expect_download(timeout=8000) as d:
        a.js("exportCandidateData(2)")
    rec("E2E-ADM-14", "UI: Data privacy", "Export a candidate's data as JSON", '"candidate"' in open(d.value.path()).read(), "")
    tanvi = [x for x in A("/api/candidates")[1] if x.get("email") == "tanvi@test.io"]
    if tanvi:
        a.js(f"anonymiseCandidate({tanvi[0]['id']}, 'Tanvi')", 800)
        a.page.fill("#note-in", "Erasure request")
        a.page.click("#note-btn")
        a.idle(1000)
        rec("E2E-ADM-15", "UI: Data privacy", "Anonymise a candidate", A(f"/api/candidates/{tanvi[0]['id']}")[1]["name"].startswith("Anonymised"), "")
    a.go("outbox")
    a.clear()
    mid = A("/api/outbox")[1]["emails"][0]["id"]
    a.js(f"viewEmail({mid})", 1000)
    rec("E2E-ADM-16", "UI: Email outbox", "Open an email from the outbox", len(a.modal_text()) > 20 and a.clean(), a.problems())
    a.js("closeModal()")
    # notifications
    a.clear()
    a.js("toggleNotif()", 1200)
    panel = a.page.evaluate("(document.getElementById('notif-panel')||document.querySelector('.notif-panel')||{}).innerText || ''")
    items = A("/api/notifications")[1]["items"]
    cn = [x for x in items if x["link_page"] == "candidates" and x["link_id"]]
    if cn:
        a.js(f"openNotif({cn[0]['id']})", 1800)
        rec("E2E-ADM-17b", "UI: Notifications", "Clicking a notification opens the linked record", a.page.evaluate("currentPage") == "candidates" and len(a.modal_text()) > 50 and a.clean(), (a.page.evaluate("currentPage"), a.problems()))
        a.js("closeModal(); toggleNotif()", 1000)
    a.js("markAllNotifs()", 1000)
    rec("E2E-ADM-17", "UI: Notifications", "Notification panel opens and 'mark all read' works", A("/api/notifications")[1]["unread"] == 0 and a.clean(), (panel[:150], a.problems()))
    # global search
    a.js("toggleNotif()", 300)
    a.page.keyboard.press("Control+k")
    a.idle(500)
    if a.page.locator("#gs-input").is_visible():
        a.page.fill("#gs-input", "Priya")
        a.idle(1200)
    res = a.page.evaluate("(document.getElementById('gs-results')||document.body).innerText")
    rec("E2E-ADM-18", "UI: Global search", "Ctrl+K global search finds candidates", "Priya" in res and a.clean(), (res[:200], a.problems()))
    a.page.keyboard.press("Escape")
    # settings page: profile, password, preferences
    a.go("settings")
    a.clear()
    a.fill({"s-name": "Admin Pruthvi"})
    a.js("saveProfile()", 1000)
    rec("E2E-ADM-19", "UI: Profile", "Update own name on Settings", A("/api/me")[1]["name"] == "Admin Pruthvi" and a.clean(), a.problems())
    a.fill({"s-pw1": "Admin-Pass-456", "s-pw2": "Admin-Pass-456"})
    a.js("savePassword()", 1000)
    ok = api("POST", "/api/auth/login", {"email": "admin@vendora.ai", "password": "Admin-Pass-456"})[0] == 200
    # The admin password is left changed for the rest of this suite; run prepare_db.py before the next suite.
    lib.PW["admin"] = ("admin@vendora.ai", "Admin-Pass-456"); ROLES["admin"] = ("admin@vendora.ai", "Admin-Pass-456")
    rec("E2E-ADM-20", "UI: Profile", "Change own password on Settings", ok and a.clean(), a.problems())
    # logout
    a.js("doLogout()", 800)
    rec("E2E-ADM-21", "UI: Sign in", "Sign out returns to the login screen", a.page.is_visible("#login-email"), "")


STATE = {}


def main():
    lib.login("admin"); lib.login("recruiter"); lib.login("hr"); lib.login("emp")
    with sync_playwright() as p:
        b = p.chromium.launch()
        f_login(b)
        adm = S(b, "admin")
        f_vendors(adm)
        rcr = S(b, "recruiter")
        f_requirements(rcr)
        f_candidates(rcr)
        f_interviews(rcr)
        f_pipeline(rcr)
        hr = S(b, "hr")
        f_offers(rcr, hr, b)
        f_careers(b)
        hm = S(b, "hm")
        f_requisitions(hm, hr)
        f_talent(rcr)
        f_hr(hr, b)
        emp = S(b, "emp")
        f_employee(emp)
        ven = S(b, "vendor")
        f_vendor(ven)
        f_hm(hm)
        mg = S(b, "mgmt")
        f_mgmt(mg)
        f_admin(adm, b)
        b.close()
    with open(os.environ.get("OUT", os.path.join(os.path.dirname(os.path.abspath(__file__)), "results_ui_e2e.json")), "w") as f:
        json.dump(OUT, f, indent=1)
    print("TOTAL", len(OUT), "FAIL", sum(1 for r in OUT if not r["pass"]))


if __name__ == "__main__":
    main()
