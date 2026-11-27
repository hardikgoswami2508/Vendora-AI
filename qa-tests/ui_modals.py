"""Open every modal / detail view as Admin (and some as other roles); record JS errors and dump the form fields."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from playwright.sync_api import sync_playwright
from lib import api, login as api_login, TOKENS
from ui_crawl import login, wait_idle, rec, OUT, ROLES

MAP = {}


def ids():
    for r in ("admin",):
        api_login(r)
    g = lambda p: api("GET", p, token="admin")[1]
    cands = g("/api/candidates")
    cv = [c for c in cands if c.get("cv_filename")]
    docx = [c for c in cv if c["cv_filename"].endswith(".docx")]
    out = {
        "vendor": g("/api/vendors")[0]["id"], "req": g("/api/requirements")[0]["id"], "cand": cands[0]["id"],
        "cand_cv": cv[0]["id"] if cv else cands[0]["id"], "cand_docx": docx[0]["id"] if docx else cands[0]["id"],
        "iv": g("/api/interviews")[0]["id"], "offer": g("/api/offers")[0]["id"], "emp": g("/api/employees")[0]["id"],
        "user": g("/api/users")[1]["id"], "tpl": g("/api/email-templates")[0]["id"], "rqn": g("/api/requisitions")[0]["id"],
        "inv": (g("/api/invoices")["invoices"] or [{"id": 0}])[0]["id"], "hol": g("/api/holidays")[0]["id"],
        "ob": (g("/api/offboarding") or [{"id": 0}])[0]["id"], "placement": g("/api/placements")["placements"][0]["id"],
        "mail": g("/api/outbox")["emails"][0]["id"],
    }
    return out


def main():
    I = ids()
    calls = [
        ("vendors", "openAddVendorModal()"), ("vendors", f"openEditVendorModal({I['vendor']})"), ("vendors", f"openVendorDetail({I['vendor']})"),
        ("vendors", f"openRatingModal({I['vendor']}, 4, 'X')"), ("vendors", "toggleCompare(1,'A');toggleCompare(2,'B');openCompareModal()"),
        ("requirements", "openAddReqModal()"), ("requirements", f"openEditReqModal({I['req']})"), ("requirements", f"openReqDetail({I['req']})"),
        ("candidates", "openAddCandModal()"), ("candidates", f"openEditCandModal({I['cand']})"), ("candidates", f"openCandidateDetail({I['cand_cv']})"),
        ("candidates", "openUploadCvModal()"), ("candidates", f"openCvViewer({I['cand_cv']})"), ("candidates", f"openCvViewer({I['cand_docx']})"),
        ("candidates", f"toggleCandSelect({I['cand']});openBulkCandModal()"), ("candidates", f"openEmailCandidate({I['cand']})"),
        ("candidates", f"openHistory('candidates', {I['cand']}, 'X')"),
        ("interviews", f"openScheduleModal({I['cand']})"), ("interviews", f"openInterviewDetail({I['iv']})"), ("interviews", f"openReschedule({I['iv']})"),
        ("offers", f"openOfferModal({{candidateId: {I['cand']}}})"), ("offers", f"viewOfferLetter({I['offer']})"),
        ("leave", "openLeaveForm()"), ("placements", "openPlacementForm()"), ("placements", f"openPlacementForm({I['placement']})"),
        ("employees", f"openEmployee({I['emp']})"), ("employees", "openEmployeeForm()"), ("employees", f"openEmployeeForm({I['emp']})"),
        ("employees", f"openEmployee({I['emp']}, 'docs')"), ("employees", f"openEmployee({I['emp']}, 'leave')"),
        ("employees", f"startOffboarding({I['emp']}, 'X', 'Full-time')"),
        ("users", "openUserForm()"), ("users", f"openUserForm({I['user']})"), ("users", f"openResetPassword({I['user']}, 'X')"),
        ("templates", "openTemplateForm()"), ("templates", f"openTemplateForm({I['tpl']})"),
        ("requisitions", "openRequisitionForm()"), ("requisitions", f"openRequisition({I['rqn']})"),
        ("talent", f"openReengage({I['cand']}, 'X')"), ("offboarding", f"openOffboarding({I['ob']})"),
        ("holidays", "openHolidayForm()"), ("invoices", "openNewInvoice()"), ("invoices", f"openInvoice({I['inv']})"), ("invoices", f"viewInvoiceHtml({I['inv']})"),
        ("invoices", "openClientForm(0)"), ("privacy", "openPrivacyRequestForm()"), ("outbox", f"viewEmail({I['mail']})"),
        ("dashboard", "openGlobalSearch()"), ("dashboard", "toggleNotif()"), ("dashboard", "toggleProfile()"),
    ]
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        page = ctx.new_page()
        errors = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append("PAGEERROR " + str(e)))
        bad = []
        page.on("response", lambda r: bad.append(f"{r.status} {r.request.method} {r.url}") if r.status >= 400 else None)
        login(page, "admin")
        for pg, js in calls:
            errors.clear()
            bad.clear()
            page.evaluate("closeModal(); if (typeof closeGlobalSearch==='function') closeGlobalSearch();")
            page.evaluate(f"goTo('{pg}')")
            wait_idle(page, 900)
            try:
                page.evaluate(f"(async () => {{ {js} }})()")
            except Exception as e:
                errors.append("EVAL " + str(e))
            wait_idle(page, 1200)
            info = page.evaluate("""() => {
              const root = document.getElementById('modal-root');
              const scope = (root && root.innerHTML.trim()) ? root : document;
              const fields = [...scope.querySelectorAll('input,select,textarea')].filter(e => e.id).map(e => e.id + ':' + (e.type||e.tagName.toLowerCase()) + (e.tagName==='SELECT' ? '['+e.options.length+']' : ''));
              const btns = [...scope.querySelectorAll('button')].map(b => (b.textContent||'').trim().slice(0,30) + ' => ' + (b.getAttribute('onclick')||'').slice(0,70)).filter(x => x.length > 4);
              return {modal: !!(root && root.innerHTML.trim()), fields, btns: btns.slice(0, 25), text: (root && root.innerText || '').slice(0, 200)};
            }""")
            MAP[js] = info
            name = js.split("(")[0] if ";" not in js else js.split(";")[-1].split("(")[0]
            opened = info["modal"] or name in ("toggleNotif", "toggleProfile", "openGlobalSearch")
            rec(f"UI-MODAL-{js[:40]}", "UI: Modals", f"Admin opens {name} ({pg})", opened and not errors and not bad, {"errors": errors[:4], "http": bad[:4], "modal": info["modal"]})
            page.screenshot(path=os.path.join(os.path.dirname(os.path.abspath(__file__)), "shots", f"modal_{name}_{len(MAP)}.png"))
        browser.close()
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "modal_map.json"), "w") as f:
        json.dump(MAP, f, indent=1)
    with open(os.environ.get("OUT", os.path.join(os.path.dirname(os.path.abspath(__file__)), "results_ui_modals.json")), "w") as f:
        json.dump(OUT, f, indent=1)
    print("TOTAL", len(OUT), "FAIL", sum(1 for r in OUT if not r["pass"]))


if __name__ == "__main__":
    main()
